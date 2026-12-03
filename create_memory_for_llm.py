"""Build the FAISS index from the .txt files in data/.

Chunks are split along the knowledge base's markdown headings first, so each
chunk carries its topic (e.g. "Type 2 Diabetes") as metadata for citations.
"""
import logging
import os
import re
import sys
import warnings

warnings.filterwarnings("ignore")
logging.getLogger("pypdf").setLevel(logging.ERROR)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))

from langchain_community.document_loaders import DirectoryLoader, TextLoader  # noqa: E402
from langchain_community.vectorstores import FAISS  # noqa: E402
from langchain_text_splitters import (  # noqa: E402
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

import config  # noqa: E402
from vectorstore import get_embedding_model, save_index  # noqa: E402


def load_documents(path):
    loader = DirectoryLoader(path, glob="*.txt", loader_cls=TextLoader, loader_kwargs={"encoding": "utf-8"})
    return [d for d in loader.load() if d.page_content and d.page_content.strip()]


def create_chunks(documents):
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("##", "topic"), ("###", "subtopic")], strip_headers=False
    )
    size_splitter = RecursiveCharacterTextSplitter(chunk_size=config.CHUNK_SIZE, chunk_overlap=config.CHUNK_OVERLAP)
    chunks = []
    for doc in documents:
        for section in header_splitter.split_text(doc.page_content):
            section.metadata["source"] = os.path.basename(doc.metadata.get("source", ""))
            topic, sub = section.metadata.get("topic"), section.metadata.get("subtopic")
            section.metadata["section"] = " › ".join(p for p in (topic, sub) if p) or None
            chunks.extend(size_splitter.split_documents([section]))
    # Drop chunks that are only a heading (or a separator): they carry no facts.
    return [c for c in chunks if len(re.sub(r"^#{1,6}\s.*$|^-{3,}$", "", c.page_content, flags=re.M).strip()) >= 40]


def main():
    print(f"[1/4] Loading text files from {config.DATA_PATH} ...")
    documents = load_documents(config.DATA_PATH)
    if not documents:
        sys.exit("ERROR: no .txt files with content found in data/.")
    print(f"      {len(documents)} document(s)")

    chunks = create_chunks(documents)
    print(f"[2/4] {len(chunks)} chunks (size={config.CHUNK_SIZE}, overlap={config.CHUNK_OVERLAP})")

    print(f"[3/4] Loading embedding model {config.EMBEDDING_MODEL} (first run downloads it) ...")
    embeddings = get_embedding_model()

    print("[4/4] Building FAISS index ...")
    db = FAISS.from_documents(chunks, embeddings)
    save_index(db, config.DB_FAISS_PATH, config.EMBEDDING_MODEL, len(chunks))
    print(f"DONE. {len(chunks)} chunks indexed at {config.DB_FAISS_PATH}")


if __name__ == "__main__":
    main()
