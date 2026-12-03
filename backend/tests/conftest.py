import hashlib
import json
import math
import os
import re
import sys

import pytest
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
sys.path.insert(0, os.path.dirname(BACKEND))


class HashingEmbeddings(Embeddings):
    """Offline, deterministic bag-of-words embedder (unit-normalised).

    Stands in for BGE in CI so retrieval tests need no model download.
    """

    dim = 512
    stop = set("the a an and or of to in is are for with what how does do can i my it on be by as at from that this which".split())

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            if tok in self.stop or len(tok) < 3:
                continue
            tok = tok[:6]  # crude stemming: diabetes/diabetic → diabet
            v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


class ScriptedLLM:
    """Fake chat model. `replies` is a list of strings or callables(messages) -> str."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def ainvoke(self, messages, **_):
        self.calls.append(messages)
        if not self.replies:
            raise AssertionError("ScriptedLLM ran out of replies")
        reply = self.replies.pop(0)
        return AIMessage(content=reply(messages) if callable(reply) else reply)


def verdict(grounding, relevance=0.9, feedback="", claims=()):
    return json.dumps({"grounding": grounding, "relevance": relevance, "feedback": feedback, "unsupported_claims": list(claims)})


@pytest.fixture(scope="session")
def kb_index():
    from langchain_community.vectorstores import FAISS

    import create_memory_for_llm as builder
    import config

    chunks = builder.create_chunks(builder.load_documents(config.DATA_PATH))
    db = FAISS.from_documents(chunks, HashingEmbeddings())
    return db, chunks


@pytest.fixture(scope="session")
def kb_search(kb_index):
    from vectorstore import make_search_fn

    return make_search_fn(kb_index[0], model_name="hashing-test")
