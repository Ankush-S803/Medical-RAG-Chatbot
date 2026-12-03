# MediBot vs. the "Fizzi AI" RAG feature list

This compares MediBot against each feature named in the Fizzi AI résumé bullet. It shows where the repository stood **before** this change (commit `728f3b1`) and where it stands **now**.

Legend: ✅ implemented · 🟡 partial, or measurable but not yet measured · ❌ missing · ➖ not applicable to this project

| # | Fizzi AI feature | Before | Now | Notes |
|---|---|---|---|---|
| 1 | FastAPI-based RAG service | ✅ | ✅ | Now has typed request/response schemas, `/health`, `/metrics`, input limits and clean 4xx/502 errors. |
| 2 | FAISS vector search | ✅ | ✅ | Relevance is now computed as true cosine similarity (unit-normalised vectors). |
| 3 | BGE-small-en embeddings | ❌ `all-MiniLM-L6-v2` | ✅ `BAAI/bge-small-en-v1.5` | Uses BGE's query instruction prefix. The index records which model built it, and the API refuses to start on a mismatched index. |
| 4 | PostgreSQL queries across 10+ tables | ❌ | ➖ | MediBot's knowledge is one curated text file, with no structured data to query. Add it only if you add patient, drug or appointment tables. |
| 5 | asyncpg connection pooling | ❌ | ➖ / ✅ async | No database means no pool. The *async* part is fixed: the old endpoint was `async` but made blocking LLM calls on the event loop. LLM calls now use `ainvoke`, and FAISS runs in a worker thread. |
| 6 | 450 ms P50 latency | ❌ not measured | 🟡 measured, not yet benchmarked | `GET /metrics` reports P50/P95. Each answer shows a per-stage latency breakdown (rewrite, retrieval, generation, review). The real number needs a run with your Groq key. The judge adds an LLM call, so expect more than 450 ms with it on (`JUDGE_ENABLED=false` turns it off). |
| 7 | Reduced context tokens by 58% | ❌ | 🟡 mechanism in place | Low-relevance chunks are dropped (`MIN_RETRIEVAL_SCORE`), duplicates are removed, and the context is capped (`MAX_CONTEXT_CHARS`). Each response reports `context_reduction`, and `/metrics` totals the characters saved. The percentage depends on real traffic. |
| 8 | Conversational query rewriting | ❌ no chat history at all | ✅ | Follow-ups such as "what medicine is used for it?" are rewritten into standalone queries before retrieval. The UI shows "Searched for: …". |
| 9 | LLM-as-a-Judge evaluation step | ❌ | ✅ | A separate temperature-0 judge scores **grounding** and **relevance** from 0 to 1 and lists unsupported claims. |
| 10 | Grounding checks | ❌ | ✅ | This is a judge score, plus a hard guard: if no passage clears the retrieval threshold, MediBot refuses without calling the LLM. |
| 11 | 0.60 relevance threshold | ❌ | ✅ | `JUDGE_THRESHOLD=0.60`, applied to `min(grounding, relevance)`. |
| 12 | 2 retries | ❌ | ✅ | `MAX_RETRIES=2`. A failed draft is regenerated with the judge's feedback, and the best-scoring attempt is returned. If every attempt fails, the UI shows a "Low confidence" warning. |
| 13 | 67-test CI suite | ❌ 0 tests, no CI | 🟡 46 tests + GitHub Actions | Unit tests for every pipeline stage, API tests, and a 20-question golden retrieval evaluation over the real knowledge base. They run offline with no API key or model download. CI also lints and builds the frontend. |
| 14 | Reduced hallucinations by 84% | ❌ | 🟡 not measured | This needs a labelled before/after evaluation with the real LLM. The judge's grounding scores, collected over the golden set, are the natural way to measure it. |
| 15 | Docker | ❌ | ❌ | Not added yet. |

**Score:** before, 2 of 13 applicable features. Now 9 are fully implemented and 3 are implemented but still need real-model numbers (P50 latency, token reduction, hallucination rate). The tests are short of the 67 count, and Docker is still missing.

## Bugs found in the original code

- **Retrieval ran twice per request.** The endpoint called `retriever.invoke()` for the sources, then `rag_chain.invoke()` retrieved again. The sources shown could differ from the context the LLM actually used.
- **The event loop was blocked.** The `async def chat` endpoint made synchronous LLM calls, so one slow request stalled every other request.
- **The model answered with no relevant context.** Off-topic questions still went to the LLM with unrelated chunks.
- **Dependency drift.** The `Pipfile` listed `langchain-openai`, which the code never used, and omitted `langchain-groq`, which it needs.
- **Root `.env` is committed** even though `.gitignore` lists `.env`. Its value is not a real `gsk_` key and the backend reads `backend/.env`, but remove it from git (`git rm --cached .env`) so a real key is never pushed by accident.
- **Sources showed `Page N`** for a plain-text knowledge base that has no pages. They now show the section, such as "Diabetes › Type 2 Diabetes".

## Measuring the remaining numbers

With `backend/.env` holding a Groq key and the index rebuilt:

1. Run the golden questions in `backend/tests/eval_set.json` through `POST /chat`.
2. Read `GET /metrics`: `latency_ms.p50`, `grounded / requests`, `retried`, `context_saved_chars`.
3. Hallucination reduction: `retried` counts answers whose *first* draft failed the grounding check. Answered requests that still failed after the retries are `requests - grounded - refused`. The reduction is `1 - final_failures / retried`. Spot-check a sample by hand before quoting it.

Put only numbers you have measured on a résumé.
