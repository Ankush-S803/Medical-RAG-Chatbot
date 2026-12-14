import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from conftest import ScriptedLLM, verdict
from pipeline import RAGPipeline

DOC = Document(page_content="### Stroke\nUse BE FAST: Balance, Eyes, Face, Arms, Speech, Time.", metadata={"source": "kb.txt"})


@pytest.fixture
def client():
    import main

    def make(llm_replies, judge_replies, hits=((DOC, 0.88),)):
        main.app.state.pipeline = RAGPipeline(
            ScriptedLLM(llm_replies), lambda q, k: list(hits)[:k], ScriptedLLM(judge_replies)
        )
        main.app.state.index_meta = {"embedding_model": "test", "chunks": 1}
        return TestClient(main.app)

    yield make
    main.app.state.pipeline = None


def test_health(client):
    with client([], []) as c:
        body = c.get("/health").json()
    assert body["status"] == "ok" and body["chunks"] == 1


def test_chat_returns_answer_sources_and_evaluation(client):
    with client(["Remember **BE FAST** [1]"], [verdict(0.9, 0.95)]) as c:
        r = c.post("/chat", json={"question": "Warning signs of a stroke?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"].startswith("Remember")
    assert body["sources"][0]["section"] == "Stroke" and body["sources"][0]["score"] == 0.88
    assert body["evaluation"] == {"grounded": True, "grounding": 0.9, "relevance": 0.95, "attempts": 1, "threshold": 0.6}
    assert body["rewritten_query"] is None
    assert "total" in body["latency_ms"]


def test_chat_with_history_reports_rewritten_query(client):
    with client(["What are the warning signs of a stroke?", "BE FAST [1]"], [verdict(0.9)]) as c:
        r = c.post("/chat", json={"question": "what are its signs?", "history": [{"role": "user", "content": "tell me about stroke"}, {"role": "bot", "content": "..."}]})
    assert r.json()["rewritten_query"] == "What are the warning signs of a stroke?"


def test_empty_question_rejected(client):
    with client([], []) as c:
        assert c.post("/chat", json={"question": "   "}).status_code == 400


def test_overlong_question_rejected(client):
    with client([], []) as c:
        assert c.post("/chat", json={"question": "a" * 2001}).status_code == 422


def test_llm_failure_returns_502(client):
    with client([], []) as c:  # ScriptedLLM with no replies raises
        r = c.post("/chat", json={"question": "stroke?"})
    assert r.status_code == 502 and "language model" in r.json()["detail"]


def test_metrics_track_latency_and_grounding(client):
    with client(["a", "b", "c", "d"], [verdict(0.9), verdict(0.3), verdict(0.2), verdict(0.1)]) as c:
        c.post("/chat", json={"question": "q1"})
        c.post("/chat", json={"question": "q2"})
        m = c.get("/metrics").json()
    assert m["requests"] == 2 and m["grounded"] == 1 and m["retried"] == 1
    assert m["latency_ms"]["samples"] == 2 and m["latency_ms"]["p50"] is not None


class RateLimitError(Exception):
    pass


class APITimeoutError(Exception):
    pass


@pytest.mark.parametrize("exc,status", [(RateLimitError, 429), (APITimeoutError, 504), (RuntimeError, 502)])
def test_llm_errors_map_to_clear_statuses(exc, status):
    import main

    class Failing:
        async def ainvoke(self, *_a, **_k):
            raise exc("boom")

    main.app.state.pipeline = RAGPipeline(Failing(), lambda q, k: [(DOC, 0.9)], Failing())
    main.app.state.index_meta = {}
    try:
        with TestClient(main.app) as c:
            r = c.post("/chat", json={"question": "stroke?"})
    finally:
        main.app.state.pipeline = None
    assert r.status_code == status and "boom" not in r.json()["detail"]
