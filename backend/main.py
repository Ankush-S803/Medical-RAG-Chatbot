import logging
import os
import statistics
import time
import warnings
from collections import deque
from contextlib import asynccontextmanager
from typing import Literal

warnings.filterwarnings("ignore")
logging.getLogger("pypdf").setLevel(logging.ERROR)

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import config  # noqa: E402
from pipeline import PipelineResult, RAGPipeline  # noqa: E402

log = logging.getLogger("medibot")


def build_pipeline() -> tuple[RAGPipeline, dict]:
    from langchain_groq import ChatGroq

    from vectorstore import get_embedding_model, load_index, make_search_fn

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or not api_key.startswith("gsk_"):
        raise RuntimeError("Set GROQ_API_KEY=gsk_... in backend/.env (free key: https://console.groq.com)")

    print(f"Loading embedding model {config.EMBEDDING_MODEL} ...")
    embeddings = get_embedding_model()
    print("Loading FAISS vector store ...")
    db, meta = load_index(config.DB_FAISS_PATH, embeddings)
    print(f"Index ready: {meta.get('chunks', '?')} chunks")

    llm = ChatGroq(model=config.LLM_MODEL, temperature=0.2, api_key=api_key, max_retries=2, timeout=45)
    judge = ChatGroq(model=config.JUDGE_MODEL, temperature=0.0, api_key=api_key, max_retries=2, timeout=45)
    return RAGPipeline(llm=llm, search=make_search_fn(db), judge_llm=judge), meta


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Tests set app.state.pipeline before startup to inject fakes.
    if getattr(app.state, "pipeline", None) is None:
        app.state.pipeline, app.state.index_meta = build_pipeline()
    app.state.latencies = deque(maxlen=500)
    app.state.stats = {"requests": 0, "grounded": 0, "refused": 0, "retried": 0, "context_saved_chars": 0}
    yield


app = FastAPI(title="MediBot RAG API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ── Schemas ───────────────────────────────────────────────────────
class Turn(BaseModel):
    role: Literal["user", "bot", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    question: str = Field(max_length=2000)
    history: list[Turn] = Field(default_factory=list, max_length=40)


class SourceDoc(BaseModel):
    content: str
    score: float
    section: str | None = None
    source: str | None = None


class Evaluation(BaseModel):
    grounded: bool
    grounding: float | None = None
    relevance: float | None = None
    attempts: int
    threshold: float


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceDoc]
    rewritten_query: str | None = None
    evaluation: Evaluation
    latency_ms: dict[str, float]
    context_reduction: float | None = None


def to_response(result: PipelineResult) -> ChatResponse:
    reduction = None
    if result.raw_context_chars:
        reduction = round(1 - result.context_chars / result.raw_context_chars, 3)
    return ChatResponse(
        answer=result.answer,
        sources=[
            SourceDoc(
                content=c.content if len(c.content) <= 600 else c.content[:600] + "…",
                score=c.score,
                section=c.section,
                source=c.source,
            )
            for c in result.chunks
        ],
        rewritten_query=result.query if result.rewritten else None,
        evaluation=Evaluation(
            grounded=result.grounded,
            grounding=result.verdict.grounding if result.verdict else None,
            relevance=result.verdict.relevance if result.verdict else None,
            attempts=result.attempts,
            threshold=config.JUDGE_THRESHOLD,
        ),
        latency_ms=result.timings_ms,
        context_reduction=reduction,
    )


def llm_error(exc: Exception) -> HTTPException:
    name = type(exc).__name__
    if "RateLimit" in name:
        return HTTPException(429, "MediBot is receiving too many questions right now. Please wait a minute and try again.")
    if "Timeout" in name:
        return HTTPException(504, "The language model took too long to answer. Please try again.")
    if "Authentication" in name or "PermissionDenied" in name:
        return HTTPException(502, "The server's Groq API key is missing or invalid.")
    return HTTPException(502, f"The language model request failed ({name}). Please try again.")


# ── Routes ────────────────────────────────────────────────────────
@app.get("/health")
def health_check(request: Request):
    meta = getattr(request.app.state, "index_meta", {}) or {}
    return {
        "status": "ok",
        "embedding_model": meta.get("embedding_model", config.EMBEDDING_MODEL),
        "chunks": meta.get("chunks"),
        "llm": config.LLM_MODEL,
        "judge_enabled": config.JUDGE_ENABLED,
    }


@app.get("/metrics")
def metrics(request: Request):
    lat = list(request.app.state.latencies)
    stats = request.app.state.stats

    def pct(p: float) -> float | None:
        if not lat:
            return None
        if len(lat) == 1:
            return lat[0]
        return round(statistics.quantiles(lat, n=100, method="inclusive")[int(p) - 1], 1)

    return {
        **stats,
        "latency_ms": {"p50": pct(50), "p95": pct(95), "samples": len(lat)},
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, request: Request):
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    history = [{"role": "user" if t.role == "user" else "assistant", "content": t.content} for t in body.history]
    t0 = time.perf_counter()
    try:
        result = await request.app.state.pipeline.run(question, history)
    except Exception as exc:  # surface a clean message to the UI, keep details in the log
        log.exception("chat failed")
        raise llm_error(exc)

    state = request.app.state
    state.latencies.append((time.perf_counter() - t0) * 1000)
    state.stats["requests"] += 1
    state.stats["grounded"] += int(result.grounded)
    state.stats["refused"] += int(not result.chunks)
    state.stats["retried"] += int(result.attempts > 1)
    state.stats["context_saved_chars"] += max(0, result.raw_context_chars - result.context_chars)
    return to_response(result)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
