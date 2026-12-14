"""Shared configuration for the MediBot RAG pipeline.

Every value can be overridden with an environment variable (or backend/.env),
so the index builder and the API server always agree on the embedding model.
"""
import os

from dotenv import load_dotenv

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BACKEND_DIR)

load_dotenv(os.path.join(BACKEND_DIR, ".env"))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


# ── Models ────────────────────────────────────────────────────────
# BGE-small (run with fastembed/ONNX): 384-dim, ~33M params, stronger retrieval than all-MiniLM-L6-v2
# at the same size. Embeddings are L2-normalised so FAISS relevance scores
# behave like cosine similarity (0..1).
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
# BGE recommends this instruction prefix on *queries* (not on passages).
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

# Groq retired llama-3.1-8b-instant; gpt-oss-20b is its fast, low-cost successor.
# Where the ONNX embedding model is cached (baked into the Docker image).
MODEL_CACHE_DIR = os.getenv("MODEL_CACHE_DIR", os.path.join(PROJECT_DIR, ".models"))

LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", LLM_MODEL)

# ── Paths ─────────────────────────────────────────────────────────
DATA_PATH = os.getenv("DATA_PATH", os.path.join(PROJECT_DIR, "data"))
DB_FAISS_PATH = os.getenv("DB_FAISS_PATH", os.path.join(PROJECT_DIR, "vectorstore", "db_faiss"))

# ── Chunking ──────────────────────────────────────────────────────
CHUNK_SIZE = _int("CHUNK_SIZE", 500)
CHUNK_OVERLAP = _int("CHUNK_OVERLAP", 50)

# ── Retrieval ─────────────────────────────────────────────────────
RETRIEVAL_CANDIDATES = _int("RETRIEVAL_CANDIDATES", 8)  # fetched from FAISS
RETRIEVAL_TOP_K = _int("RETRIEVAL_TOP_K", 4)  # kept after filtering
# Calibrated on BGE-small over this knowledge base: medical questions score >= 0.62,
# off-topic ones <= 0.53. Chunks below the cutoff are dropped.
MIN_RETRIEVAL_SCORE = _float("MIN_RETRIEVAL_SCORE", 0.58)
MAX_CONTEXT_CHARS = _int("MAX_CONTEXT_CHARS", 2400)  # hard cap on prompt context

# ── Conversation ──────────────────────────────────────────────────
MAX_HISTORY_TURNS = _int("MAX_HISTORY_TURNS", 6)

# ── LLM-as-a-Judge ────────────────────────────────────────────────
JUDGE_ENABLED = os.getenv("JUDGE_ENABLED", "true").lower() == "true"
JUDGE_THRESHOLD = _float("JUDGE_THRESHOLD", 0.60)
MAX_RETRIES = _int("MAX_RETRIES", 2)
