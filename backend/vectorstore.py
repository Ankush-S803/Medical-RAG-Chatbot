"""Embedding model + FAISS helpers shared by the index builder and the API."""
from __future__ import annotations

import json
import os

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

import config

META_FILE = "medibot_index.json"


class FastEmbedBGE(Embeddings):
    """BGE via fastembed (ONNX Runtime): the same model as sentence-transformers,
    without PyTorch. ~220 MB of RAM instead of ~950 MB, so it fits a 512 MB
    instance (Render Free/Starter)."""

    def __init__(self, model_name: str, cache_dir: str | None = None) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name, cache_dir=cache_dir)

    @staticmethod
    def _unit(vec) -> list[float]:
        import numpy as np

        v = np.asarray(vec, dtype="float32")
        n = float(np.linalg.norm(v)) or 1.0
        return (v / n).tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._unit(v) for v in self._model.embed(list(texts), batch_size=32)]

    def embed_query(self, text: str) -> list[float]:
        return self._unit(next(iter(self._model.embed([text]))))


def get_embedding_model(model_name: str = config.EMBEDDING_MODEL) -> Embeddings:
    # Unit-length vectors: squared L2 distance maps exactly to cosine similarity.
    return FastEmbedBGE(model_name, cache_dir=config.MODEL_CACHE_DIR)


def query_text(query: str, model_name: str = config.EMBEDDING_MODEL) -> str:
    """BGE models retrieve better when the query carries their instruction prefix."""
    return config.BGE_QUERY_INSTRUCTION + query if "bge" in model_name.lower() else query


def distance_to_cosine(squared_l2: float) -> float:
    """For unit vectors, ||a - b||^2 = 2 - 2cos(a, b)."""
    return max(0.0, min(1.0, 1.0 - float(squared_l2) / 2.0))


def make_search_fn(db: FAISS, model_name: str = config.EMBEDDING_MODEL):
    def search(query: str, k: int) -> list[tuple[Document, float]]:
        hits = db.similarity_search_with_score(query_text(query, model_name), k=k)
        return [(doc, distance_to_cosine(dist)) for doc, dist in hits]

    return search


def save_index(db: FAISS, path: str, model_name: str, chunks: int) -> None:
    db.save_local(path)
    with open(os.path.join(path, META_FILE), "w") as f:
        json.dump({"embedding_model": model_name, "chunks": chunks, "normalized": True}, f, indent=2)


def load_index(path: str, embeddings: Embeddings, model_name: str = config.EMBEDDING_MODEL) -> tuple[FAISS, dict]:
    if not os.path.exists(path):
        raise RuntimeError(
            f"FAISS vector store not found at {path}\n   Run `python create_memory_for_llm.py` first."
        )
    meta_path = os.path.join(path, META_FILE)
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    if meta.get("embedding_model") != model_name:
        raise RuntimeError(
            f"The index at {path} was built with {meta.get('embedding_model', 'an unknown model')}, "
            f"but EMBEDDING_MODEL is {model_name}.\n   Rebuild it: `python create_memory_for_llm.py`."
        )
    # The index is created locally by create_memory_for_llm.py; never load one from an untrusted source.
    db = FAISS.load_local(path, embeddings, allow_dangerous_deserialization=True)
    return db, meta
