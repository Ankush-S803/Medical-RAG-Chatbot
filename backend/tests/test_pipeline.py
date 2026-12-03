import asyncio

from langchain_core.documents import Document

from conftest import ScriptedLLM, verdict
from pipeline import (
    normalize_citations,
    NO_CONTEXT_ANSWER,
    RAGPipeline,
    build_context,
    format_history,
    parse_verdict,
    select_chunks,
)

DOC_A = Document(page_content="### Type 2 Diabetes\nMetformin is generally the first medication.", metadata={"source": "kb.txt"})
DOC_B = Document(page_content="### Anemia\nIron deficiency anemia is treated with iron supplements.")


def fixed_search(hits):
    def search(query, k):
        search.queries.append(query)
        return hits[:k]

    search.queries = []
    return search


def run(pipeline, question, history=None):
    return asyncio.run(pipeline.run(question, history))


# ── Relevance filtering & context packing ─────────────────────────
def test_select_chunks_drops_low_scores_and_duplicates():
    dup = Document(page_content=DOC_A.page_content)
    chunks = select_chunks([(DOC_B, 0.30), (DOC_A, 0.82), (dup, 0.80)], min_score=0.45, top_k=4)
    assert [c.score for c in chunks] == [0.82]
    assert chunks[0].section == "Type 2 Diabetes"


def test_select_chunks_respects_top_k_and_order():
    docs = [(Document(page_content=f"chunk {i}"), 0.5 + i / 100) for i in range(6)]
    chunks = select_chunks(docs, min_score=0.0, top_k=3)
    assert [c.content for c in chunks] == ["chunk 5", "chunk 4", "chunk 3"]


def test_build_context_numbers_sources_and_caps_length():
    chunks = select_chunks([(Document(page_content="word " * 200), 0.9), (DOC_A, 0.8)], 0.0, 4)
    ctx = build_context(chunks, max_chars=300)
    assert ctx.startswith("[1] ")
    assert len(ctx) < 340


def test_format_history_keeps_recent_turns():
    history = [{"role": "user", "content": f"q{i}"} for i in range(20)]
    text = format_history(history, max_turns=2)
    assert text.splitlines() == ["User: q16", "User: q17", "User: q18", "User: q19"]
    assert format_history([]) == "(none)"


# ── Judge parsing ─────────────────────────────────────────────────
def test_parse_verdict_handles_prose_around_json():
    v = parse_verdict('Sure! {"grounding": 0.9, "relevance": 1.4, "feedback": "ok"} done')
    assert (v.grounding, v.relevance) == (0.9, 1.0)
    assert v.passed(0.6)


def test_parse_verdict_failure_counts_as_ungrounded():
    v = parse_verdict("I think it is fine")
    assert v.score == 0.0 and not v.passed(0.6)


# ── Query rewriting ───────────────────────────────────────────────
def test_no_rewrite_without_history():
    llm = ScriptedLLM(["Answer [1]"])
    judge = ScriptedLLM([verdict(0.9)])
    search = fixed_search([(DOC_A, 0.9)])
    result = run(RAGPipeline(llm, search, judge), "What treats type 2 diabetes?")
    assert not result.rewritten
    assert search.queries == ["What treats type 2 diabetes?"]
    assert len(llm.calls) == 1  # generation only


def test_follow_up_is_rewritten_before_retrieval():
    llm = ScriptedLLM(["What is the first-line medication for type 2 diabetes?", "Metformin [1]"])
    judge = ScriptedLLM([verdict(0.95)])
    search = fixed_search([(DOC_A, 0.9)])
    history = [{"role": "user", "content": "Tell me about type 2 diabetes"}, {"role": "assistant", "content": "..."}]
    result = run(RAGPipeline(llm, search, judge), "What medicine is used for it?", history)
    assert result.rewritten
    assert search.queries == ["What is the first-line medication for type 2 diabetes?"]
    assert "Tell me about type 2 diabetes" in llm.calls[0][1].content


def test_runaway_rewrite_falls_back_to_original_question():
    llm = ScriptedLLM(["x " * 500, "Answer"])
    judge = ScriptedLLM([verdict(0.9)])
    search = fixed_search([(DOC_A, 0.9)])
    run(RAGPipeline(llm, search, judge), "and the dose?", [{"role": "user", "content": "metformin"}])
    assert search.queries == ["and the dose?"]


# ── Hallucination guard ───────────────────────────────────────────
def test_no_relevant_context_refuses_without_calling_llm():
    llm, judge = ScriptedLLM([]), ScriptedLLM([])
    result = run(RAGPipeline(llm, fixed_search([(DOC_B, 0.2)]), judge, min_score=0.45), "Who won the 1998 World Cup?")
    assert result.answer == NO_CONTEXT_ANSWER
    assert not result.grounded and result.attempts == 0
    assert llm.calls == [] and judge.calls == []


# ── LLM-as-a-Judge retries ────────────────────────────────────────
def test_passing_answer_is_not_retried():
    llm = ScriptedLLM(["Good answer [1]"])
    judge = ScriptedLLM([verdict(0.8)])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), judge), "q")
    assert result.attempts == 1 and result.grounded
    assert result.verdict.grounding == 0.8


def test_failing_answer_is_retried_with_feedback():
    llm = ScriptedLLM(["Metformin cures diabetes", "Metformin is the first medication [1]"])
    judge = ScriptedLLM([verdict(0.3, feedback="remove cure claim", claims=["cures diabetes"]), verdict(0.9)])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), judge, max_retries=2), "q")
    assert result.attempts == 2 and result.grounded
    assert result.answer == "Metformin is the first medication [1]"
    retry_system_prompt = llm.calls[1][0].content
    assert "remove cure claim" in retry_system_prompt and "cures diabetes" in retry_system_prompt


def test_retries_stop_at_max_and_return_best_attempt():
    llm = ScriptedLLM(["a1", "a2", "a3"])
    judge = ScriptedLLM([verdict(0.2), verdict(0.5), verdict(0.4)])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), judge, max_retries=2, judge_threshold=0.6), "q")
    assert result.attempts == 3  # 1 try + 2 retries
    assert result.answer == "a2" and not result.grounded


def test_relevance_counts_toward_threshold():
    llm = ScriptedLLM(["off-topic", "on-topic"])
    judge = ScriptedLLM([verdict(0.95, relevance=0.3), verdict(0.95, relevance=0.9)])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), judge), "q")
    assert result.answer == "on-topic"


def test_judge_can_be_disabled():
    llm = ScriptedLLM(["answer"])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), ScriptedLLM([]), judge_enabled=False), "q")
    assert result.verdict is None and result.grounded and result.attempts == 1


def test_timings_are_reported():
    llm = ScriptedLLM(["a"])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), ScriptedLLM([verdict(0.9)])), "q")
    assert {"rewrite", "retrieval", "generation", "judge", "total"} <= result.timings_ms.keys()


def test_normalize_citations():
    assert normalize_citations("Metformin【1】【2】 and [ 3 ] but not [link](x)") == "Metformin[1][2] and [3] but not [link](x)"


def test_generated_answer_citations_are_normalized():
    llm = ScriptedLLM(["Metformin is first-line【1】"])
    result = run(RAGPipeline(llm, fixed_search([(DOC_A, 0.9)]), ScriptedLLM([verdict(0.9)])), "q")
    assert result.answer == "Metformin is first-line[1]"
