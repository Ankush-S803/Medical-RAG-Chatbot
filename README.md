# 🏥 MediBot - AI Medical Assistant

A RAG-based medical Q&A chatbot. It answers questions from a curated medical knowledge base, cites its sources, and has every answer checked by an LLM judge before you see it.

### 🌐 Live demo: **https://medibot-web-r6gn.onrender.com**

| | URL |
|---|---|
| Website | https://medibot-web-r6gn.onrender.com |
| API health check | https://medibot-api-bk2t.onrender.com/health |
| Interactive API docs | https://medibot-api-bk2t.onrender.com/docs |

> Hosted on Render's free plan: if nobody has used it for 15 minutes, the first question takes about a minute while the server wakes up. After that, answers take 2–3 seconds.

---

## 🔄 Pipeline

```
history + question
  → 1. Conversational query rewriting      (follow-ups → standalone query)
  → 2. FAISS search, BGE-small embeddings  (drop chunks below MIN_RETRIEVAL_SCORE;
                                            nothing relevant → refuse, no LLM call)
  → 3. Context packing                     (dedupe, top-k, character cap)
  → 4. Grounded generation                 (numbered sources, inline [1] citations)
  → 5. LLM-as-a-Judge                      (grounding + relevance 0..1; below 0.60 →
                                            regenerate with feedback, up to 2 retries)
  → answer + sources + scores + latency breakdown
```

See [docs/FEATURE_EVALUATION.md](docs/FEATURE_EVALUATION.md) for a feature-by-feature comparison with the Fizzi AI RAG service.

---

## ⚙️ Tech Stack

- **Frontend:** React 19 + Vite, Markdown answers, light/dark themes
- **Backend:** FastAPI (async) + Uvicorn
- **LLM:** Groq API (`openai/gpt-oss-20b`), used for generation, query rewriting and judging
- **Embeddings:** `BAAI/bge-small-en-v1.5` via fastembed (ONNX, no PyTorch; about 250 MB of RAM)
- **Vector store:** FAISS
- **Tests/CI:** pytest (offline, no API key needed) + GitHub Actions

---

## ✨ UI features

- Saved conversations in a sidebar, plus one-click knowledge-base topics
- Inline citation chips that open and highlight the matching source
- Sources with section names and relevance bars
- A "Verified 92%" or "Low confidence" badge from the judge, and a "revised 1×" note when an answer was retried
- "Searched for: …" when a follow-up was rewritten
- A per-answer latency breakdown (hover the timer)
- Emergency banner for messages such as "chest pain" or "can't breathe"
- Stop, regenerate, copy and 👍/👎 buttons, plus a backend status card
- Responsive layout with a slide-in sidebar on mobile

---

## 🚀 Setup

**1. Clone the repo**
```bash
git clone https://github.com/Ankush-S803/Medical-RAG-Chatbot.git
cd Medical-RAG-Chatbot
```

**2. Install the backend dependencies**
```bash
pip install -r backend/requirements.txt
```
Or run the backend with Docker, after creating `backend/.env` (step 3):
```bash
docker build -t medibot-api . && docker run -p 8000:8000 --env-file backend/.env medibot-api
```

**3. Add your API key** (free key: https://console.groq.com)
```bash
cp backend/.env.example backend/.env
```
Then set `GROQ_API_KEY=gsk_...` in `backend/.env`.

**4. Build the vector store.** Rerun this whenever `data/` or `EMBEDDING_MODEL` changes.
```bash
python create_memory_for_llm.py
```

**5. Start the backend**
```bash
cd backend
uvicorn main:app --reload --port 8000
```

**6. Start the frontend**
```bash
cd frontend
npm install
npm run dev
```

**7. Open** http://localhost:5173

These steps run MediBot on your own machine; to use the hosted version, open the [live demo](https://medibot-web-r6gn.onrender.com).

To point the UI at another backend, set `VITE_API_URL` when you build the frontend.

---

## ☁️ Deploy on Render

The repo includes a `Dockerfile` for the backend and a `render.yaml` Blueprint for both services. The embedding model and the FAISS index are built into the Docker image, so the backend needs no setup at runtime and fits a 512 MB instance (it uses about 280 MB).

1. On [render.com](https://render.com), choose **New → Blueprint**, select this repository and click **Apply**. This creates two services: **medibot-api** (the backend) and **medibot-web** (the website).
2. Open **medibot-api → Environment** and add **`GROQ_API_KEY`** with your Groq key (it starts with `gsk_`; no quotes or spaces). Without it the API stops at startup and the deploy shows **Failed**. Save, then **Manual Deploy → Deploy latest commit**.
3. Copy the API's URL from the top of the **medibot-api** page. Render adds a random suffix, such as `https://medibot-api-bk2t.onrender.com`. Check it by opening `<that URL>/health`, which should show `"status":"ok"`. The bare URL shows `{"detail":"Not Found"}`, which is expected: the API has no home page.
4. Open **medibot-web → Environment**, add **`VITE_API_URL`** with that URL, save, then **Manual Deploy → Deploy latest commit**. The value is built into the website, so it only takes effect after a redeploy.
5. Open the **medibot-web** URL. The status card at the bottom left should show **Connected**.

**Troubleshooting**

| What you see | Cause and fix |
|---|---|
| medibot-api deploy **Failed** | `GROQ_API_KEY` is missing or invalid. Fix it in Environment and redeploy. |
| `{"detail":"Not Found"}` | You opened the API's bare URL. Use the **medibot-web** URL for the website, or `/health` and `/docs` on the API. |
| Website says **Backend offline** or "can't reach the server" | `VITE_API_URL` is unset or wrong on medibot-web, or the API is waking up. Fix the variable and redeploy medibot-web, or wait a minute. |
| Answers suddenly fail with "model not found" | Groq retired the model. Set `LLM_MODEL` on medibot-api to a current model from the Groq console. |

The free plan's API sleeps after 15 minutes without traffic (first request about 1 minute). The free Groq tier handles about 3 questions per minute before answers slow down.

## 🧪 Tests

```bash
cd backend
pip install -r requirements-test.txt
pytest -q
```

The suite covers query rewriting, relevance filtering, context packing, judge parsing, the retry loop, the API, and a 20-question golden retrieval evaluation over the real knowledge base. It uses an offline hashing embedder, so no model download is needed.

## 📈 Endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/chat` | `{question, history[]}` → answer, sources (with scores), evaluation, latency, rewritten query |
| `GET` | `/health` | Status, embedding model, LLM, number of indexed chunks |
| `GET` | `/metrics` | P50/P95 latency, grounded, refused and retried counts, context characters saved |

## 🔧 Configuration (`backend/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Rebuild the index after changing it |
| `MIN_RETRIEVAL_SCORE` | `0.58` | Cosine score below which chunks are dropped. Calibrated for BGE-small on this knowledge base; recheck it if you change the data. |
| `JUDGE_ENABLED` | `true` | Turns the LLM-as-a-Judge step on or off |
| `JUDGE_THRESHOLD` | `0.60` | Minimum of grounding and relevance needed to pass |
| `MAX_RETRIES` | `2` | Regenerations after a failed judgment |

---

## 💡 Sample Questions

- What causes high blood pressure?
- What are symptoms of Type 2 diabetes? → *What medicine is used for it?*
- How is anemia treated?
- What are warning signs of a stroke?

---

## ⚠️ Disclaimer

For educational purposes only. Always consult a healthcare professional for medical advice.
