"""Retrieval evaluation over the real knowledge base.

Builds the index with the production chunker and an offline hashing embedder
(no model download), then checks that each golden question retrieves a chunk
from the right section.
"""
import json
import os

import pytest

from pipeline import select_chunks

EVAL = json.load(open(os.path.join(os.path.dirname(__file__), "eval_set.json")))


def test_chunks_carry_section_metadata(kb_index):
    _, chunks = kb_index
    assert len(chunks) > 50
    assert all(c.metadata.get("section") for c in chunks)
    assert all(len(c.page_content) <= 500 for c in chunks)


@pytest.mark.parametrize("case", EVAL, ids=[c["section"] for c in EVAL])
def test_golden_question_hits_expected_section(kb_search, case):
    hits = select_chunks(kb_search(case["question"], 8), min_score=0.0, top_k=4)
    sections = [h.section or "" for h in hits]
    assert any(case["section"].lower() in s.lower() for s in sections), sections


def test_off_topic_question_scores_low(kb_search):
    hits = kb_search("Who won the football world cup in 1998?", 4)
    assert max(score for _, score in hits) < 0.45


def test_no_heading_only_chunks(kb_index):
    import re

    _, chunks = kb_index
    for c in chunks:
        body = re.sub(r"^#{1,6}\s.*$", "", c.page_content, flags=re.M).strip()
        assert len(body) >= 40, c.page_content
