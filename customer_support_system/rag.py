"""Agent 1's retrieval layer: a FAISS vector store over the knowledge base folder.

The index is saved to disk and rebuilt only when a knowledge-base file changes,
so restarts do not pay for re-embedding every document.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from langchain_community.document_loaders import TextLoader
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

log = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = {".txt", ".md"}
FINGERPRINT_FILE = "fingerprint.txt"


@dataclass(frozen=True)
class Passage:
    content: str
    source: str
    relevance: float  # 0..1, higher is more relevant


class KnowledgeBase:
    def __init__(
        self,
        kb_dir: Path,
        index_dir: Path,
        embedding_model: str,
        chunk_size: int = 800,
        chunk_overlap: int = 150,
    ) -> None:
        self.kb_dir = kb_dir
        self.index_dir = index_dir
        self.embeddings = OpenAIEmbeddings(model=embedding_model)
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        self._store: FAISS | None = None

    # ---------- building / loading ----------

    def _files(self) -> list[Path]:
        return sorted(
            p for p in self.kb_dir.rglob("*") if p.is_file() and p.suffix in SUPPORTED_SUFFIXES
        )

    def _fingerprint(self, files: list[Path]) -> str:
        digest = hashlib.sha256()
        for path in files:
            digest.update(str(path.relative_to(self.kb_dir)).encode())
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def load_or_build(self) -> "KnowledgeBase":
        files = self._files()
        if not files:
            raise RuntimeError(f"No .txt/.md documents found in {self.kb_dir}")

        fingerprint = self._fingerprint(files)
        fp_path = self.index_dir / FINGERPRINT_FILE
        if fp_path.exists() and fp_path.read_text().strip() == fingerprint:
            log.info("Loading cached FAISS index from %s", self.index_dir)
            # Safe: the pickle was written by this app (see build below), not downloaded.
            self._store = FAISS.load_local(
                str(self.index_dir), self.embeddings, allow_dangerous_deserialization=True
            )
            return self

        log.info("Building FAISS index from %d documents", len(files))
        docs = []
        for path in files:
            for doc in TextLoader(str(path), encoding="utf-8").load():
                doc.metadata["source"] = path.name
                docs.append(doc)
        chunks = self.splitter.split_documents(docs)
        self._store = FAISS.from_documents(chunks, self.embeddings)

        self.index_dir.mkdir(parents=True, exist_ok=True)
        self._store.save_local(str(self.index_dir))
        fp_path.write_text(fingerprint)
        return self

    # ---------- querying ----------

    def search(self, query: str, k: int = 4, min_relevance: float = 0.0) -> list[Passage]:
        if self._store is None:
            raise RuntimeError("Call load_or_build() before search().")
        hits = self._store.similarity_search_with_score(query, k=k)
        passages = [
            Passage(doc.page_content, doc.metadata.get("source", "unknown"), _cosine(distance))
            for doc, distance in hits
        ]
        return [p for p in passages if p.relevance >= min_relevance]


def _cosine(squared_l2: float) -> float:
    """FAISS returns squared L2 distance. OpenAI embeddings are unit length, so
    cosine similarity = 1 - d²/2. (LangChain's default relevance formula assumes
    plain L2 and produces negative scores here.)"""
    return max(0.0, min(1.0, 1.0 - float(squared_l2) / 2.0))


def format_passages(passages: list[Passage]) -> str:
    """Render passages for the LLM, or a clear sentinel when nothing matched."""
    if not passages:
        return "NO_RELEVANT_DOCUMENTS: the knowledge base has nothing about this question."
    return "\n\n---\n\n".join(
        f"[Source: {p.source} | relevance {p.relevance:.2f}]\n{p.content}" for p in passages
    )
