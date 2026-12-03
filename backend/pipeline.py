"""MediBot RAG pipeline.

    history + question
        │
        ▼
    1. Conversational query rewriting   (LLM, only when there is chat history)
        │
        ▼
    2. FAISS retrieval + relevance filter (BGE-small, cosine score >= MIN_RETRIEVAL_SCORE)
        │            └── nothing relevant → refuse instead of guessing (no LLM call)
        ▼
    3. Context packing                   (dedupe, keep top-k, cap characters)
        │
        ▼
    4. Grounded answer generation        (numbered sources, cite as [1], [2])
        │
        ▼
    5. LLM-as-a-Judge                    (grounding + relevance scores, 0..1)
             └── score < JUDGE_THRESHOLD → regenerate with judge feedback,
                 up to MAX_RETRIES times; best attempt is returned.

The pipeline takes its LLMs and search function as arguments, so it can be
unit-tested with fakes and no network access.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate

import config

# A search function returns (document, relevance score in 0..1), best first.
SearchFn = Callable[[str, int], list[tuple[Document, float]]]


class ChatModel(Protocol):
    async def ainvoke(self, input: Any, **kwargs: Any) -> Any: ...


# ── Prompts ───────────────────────────────────────────────────────
REWRITE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You rewrite follow-up questions into standalone search queries for a medical "
            "knowledge base. Resolve pronouns and references (\"it\", \"that\", \"those "
            "symptoms\") using the conversation. Keep medical terms exact. If the question is "
            "already standalone, return it unchanged. Reply with the query only: no quotes, "
            "no explanation.",
        ),
        ("human", "Conversation:\n{history}\n\nFollow-up question: {question}\n\nStandalone query:"),
    ]
)

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are MediBot, a careful medical information assistant.\n"
            "Rules:\n"
            "- Answer ONLY from the numbered sources below. Do not add facts that are not in them.\n"
            "- Cite the sources you use inline, like [1] or [2][3].\n"
            "- If the sources do not cover part of the question, say so plainly.\n"
            "- Use short paragraphs and bullet lists; bold key terms with **markdown**.\n"
            "- Do not diagnose. End with a one-line reminder to consult a healthcare professional.\n"
            "{feedback}",
        ),
        (
            "human",
            "Sources:\n{context}\n\nConversation so far:\n{history}\n\nQuestion: {question}",
        ),
    ]
)

JUDGE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a strict evaluator of a medical RAG system. Score the ANSWER against the "
            "SOURCES and the QUESTION.\n"
            "- grounding (0..1): fraction of the answer's factual claims that are directly "
            "supported by the sources. Unsupported medical claims must lower this sharply.\n"
            "- relevance (0..1): how well the answer addresses the question.\n"
            "Return ONLY a JSON object: "
            '{{"grounding": <float>, "relevance": <float>, "unsupported_claims": [<string>], '
            '"feedback": "<one sentence on how to fix the answer>"}}',
        ),
        ("human", "QUESTION:\n{question}\n\nSOURCES:\n{context}\n\nANSWER:\n{answer}"),
    ]
)

NO_CONTEXT_ANSWER = (
    "I couldn't find information about this in my medical knowledge base, so I won't guess. "
    "My reference material currently covers topics such as diabetes, hypertension, anemia, "
    "asthma, arthritis, colds and flu, allergies, migraine, pneumonia, depression, UTIs, "
    "cholesterol, GERD, thyroid disorders, osteoporosis and stroke.\n\n"
    "Please consult a healthcare professional for advice about your situation."
)


# ── Result types ──────────────────────────────────────────────────
@dataclass
class RetrievedChunk:
    content: str
    score: float
    source: str | None = None
    section: str | None = None


@dataclass
class JudgeVerdict:
    grounding: float
    relevance: float
    feedback: str = ""
    unsupported_claims: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        return min(self.grounding, self.relevance)

    def passed(self, threshold: float) -> bool:
        return self.score >= threshold


@dataclass
class PipelineResult:
    answer: str
    query: str
    rewritten: bool
    chunks: list[RetrievedChunk]
    verdict: JudgeVerdict | None
    attempts: int
    grounded: bool
    context_chars: int
    raw_context_chars: int
    timings_ms: dict[str, float]


# ── Helpers ───────────────────────────────────────────────────────
def _text(message: Any) -> str:
    return getattr(message, "content", message if isinstance(message, str) else str(message)).strip()


_CITE_RE = re.compile(r"[【\[]\s*(\d{1,2})\s*[】\]]")


def normalize_citations(text: str) -> str:
    """Some models cite as 【1】 or [ 1 ]; the UI expects [1]."""
    return _CITE_RE.sub(r"[\1]", text)


def format_history(history: list[dict[str, str]], max_turns: int = config.MAX_HISTORY_TURNS) -> str:
    recent = history[-max_turns * 2 :] if max_turns > 0 else []
    lines = []
    for turn in recent:
        role = "User" if turn.get("role") == "user" else "Assistant"
        content = (turn.get("content") or "").strip()
        if content:
            lines.append(f"{role}: {content[:600]}")
    return "\n".join(lines) or "(none)"


_SECTION_RE = re.compile(r"^#{2,3}\s+(.+)$", re.MULTILINE)


def section_of(doc: Document) -> str | None:
    if doc.metadata.get("section"):
        return doc.metadata["section"]
    match = _SECTION_RE.search(doc.page_content)
    return match.group(1).strip() if match else None


def select_chunks(
    hits: list[tuple[Document, float]],
    min_score: float = config.MIN_RETRIEVAL_SCORE,
    top_k: int = config.RETRIEVAL_TOP_K,
) -> list[RetrievedChunk]:
    """Drop low-relevance and duplicate chunks; keep the best top_k."""
    seen: set[str] = set()
    chunks: list[RetrievedChunk] = []
    for doc, score in sorted(hits, key=lambda h: h[1], reverse=True):
        key = " ".join(doc.page_content.split())[:200]
        if score < min_score or key in seen:
            continue
        seen.add(key)
        chunks.append(
            RetrievedChunk(
                content=doc.page_content.strip(),
                score=round(float(score), 4),
                source=doc.metadata.get("source"),
                section=section_of(doc),
            )
        )
        if len(chunks) >= top_k:
            break
    return chunks


def build_context(chunks: list[RetrievedChunk], max_chars: int = config.MAX_CONTEXT_CHARS) -> str:
    parts, used = [], 0
    for i, chunk in enumerate(chunks, start=1):
        remaining = max_chars - used
        if remaining <= 80:
            break
        body = chunk.content if len(chunk.content) <= remaining else chunk.content[:remaining].rsplit(" ", 1)[0] + "…"
        parts.append(f"[{i}] {body}")
        used += len(body)
    return "\n\n".join(parts)


def parse_verdict(raw: str) -> JudgeVerdict:
    """Parse the judge's JSON. An unparseable verdict counts as a failure (score 0)."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    try:
        data = json.loads(match.group(0) if match else raw)

        def clamp(value: Any) -> float:
            return max(0.0, min(1.0, float(value)))

        return JudgeVerdict(
            grounding=clamp(data.get("grounding", 0)),
            relevance=clamp(data.get("relevance", 0)),
            feedback=str(data.get("feedback", ""))[:500],
            unsupported_claims=[str(c) for c in data.get("unsupported_claims", [])][:5],
        )
    except (ValueError, TypeError, AttributeError):
        return JudgeVerdict(0.0, 0.0, feedback="Judge returned an unreadable verdict.")


# ── Pipeline ──────────────────────────────────────────────────────
class RAGPipeline:
    def __init__(
        self,
        llm: ChatModel,
        search: SearchFn,
        judge_llm: ChatModel | None = None,
        *,
        judge_enabled: bool = config.JUDGE_ENABLED,
        judge_threshold: float = config.JUDGE_THRESHOLD,
        max_retries: int = config.MAX_RETRIES,
        min_score: float = config.MIN_RETRIEVAL_SCORE,
        top_k: int = config.RETRIEVAL_TOP_K,
        candidates: int = config.RETRIEVAL_CANDIDATES,
        max_context_chars: int = config.MAX_CONTEXT_CHARS,
    ) -> None:
        self.llm = llm
        self.judge_llm = judge_llm or llm
        self.search = search
        self.judge_enabled = judge_enabled
        self.judge_threshold = judge_threshold
        self.max_retries = max_retries
        self.min_score = min_score
        self.top_k = top_k
        self.candidates = candidates
        self.max_context_chars = max_context_chars

    async def rewrite(self, question: str, history: list[dict[str, str]]) -> str:
        if not history:
            return question
        messages = REWRITE_PROMPT.format_messages(history=format_history(history), question=question)
        rewritten = _text(await self.llm.ainvoke(messages)).strip().strip('"').splitlines()
        rewritten_query = rewritten[0].strip() if rewritten else ""
        # Guard against the model answering instead of rewriting.
        if not rewritten_query or len(rewritten_query) > 4 * len(question) + 200:
            return question
        return rewritten_query

    async def _judge(self, question: str, context: str, answer: str) -> JudgeVerdict:
        messages = JUDGE_PROMPT.format_messages(question=question, context=context, answer=answer)
        return parse_verdict(_text(await self.judge_llm.ainvoke(messages)))

    async def run(self, question: str, history: list[dict[str, str]] | None = None) -> PipelineResult:
        history = history or []
        timings: dict[str, float] = {}
        start = time.perf_counter()

        def lap(name: str, since: float) -> float:
            now = time.perf_counter()
            timings[name] = round((now - since) * 1000, 1)
            return now

        # 1. Query rewriting
        query = await self.rewrite(question, history)
        t = lap("rewrite", start)

        # 2. Retrieval + relevance filter (FAISS search is CPU-bound: keep it off the event loop)
        hits = await asyncio.to_thread(self.search, query, self.candidates)
        chunks = select_chunks(hits, self.min_score, self.top_k)
        raw_context_chars = sum(len(doc.page_content) for doc, _ in hits[: self.top_k])
        t = lap("retrieval", t)

        if not chunks:
            timings["total"] = round((time.perf_counter() - start) * 1000, 1)
            return PipelineResult(
                answer=NO_CONTEXT_ANSWER,
                query=query,
                rewritten=query != question,
                chunks=[],
                verdict=None,
                attempts=0,
                grounded=False,
                context_chars=0,
                raw_context_chars=raw_context_chars,
                timings_ms=timings,
            )

        # 3. Context packing
        context = build_context(chunks, self.max_context_chars)
        history_text = format_history(history)

        # 4 + 5. Generate, judge, retry
        best: tuple[str, JudgeVerdict | None] | None = None
        attempts, feedback = 0, ""
        gen_ms = judge_ms = 0.0
        for attempt in range(1 + (self.max_retries if self.judge_enabled else 0)):
            attempts = attempt + 1
            g0 = time.perf_counter()
            messages = ANSWER_PROMPT.format_messages(
                context=context, history=history_text, question=question, feedback=feedback
            )
            answer = normalize_citations(_text(await self.llm.ainvoke(messages)))
            gen_ms += (time.perf_counter() - g0) * 1000

            if not self.judge_enabled:
                best = (answer, None)
                break

            j0 = time.perf_counter()
            verdict = await self._judge(question, context, answer)
            judge_ms += (time.perf_counter() - j0) * 1000

            if best is None or best[1] is None or verdict.score > best[1].score:
                best = (answer, verdict)
            if verdict.passed(self.judge_threshold):
                break
            claims = "; ".join(verdict.unsupported_claims) or "none listed"
            feedback = (
                "\nA reviewer rejected your previous draft. "
                f"Reviewer feedback: {verdict.feedback or 'stay closer to the sources'}. "
                f"Unsupported claims to remove: {claims}. "
                "Write a new answer that uses only facts stated in the sources."
            )

        assert best is not None
        answer, verdict = best
        timings["generation"] = round(gen_ms, 1)
        if self.judge_enabled:
            timings["judge"] = round(judge_ms, 1)
        timings["total"] = round((time.perf_counter() - start) * 1000, 1)

        return PipelineResult(
            answer=answer,
            query=query,
            rewritten=query != question,
            chunks=chunks,
            verdict=verdict,
            attempts=attempts,
            grounded=verdict.passed(self.judge_threshold) if verdict else True,
            context_chars=len(context),
            raw_context_chars=raw_context_chars,
            timings_ms=timings,
        )

