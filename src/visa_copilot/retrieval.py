"""A small, dependency-free BM25 retriever over the markdown knowledge base.

Each article in data/kb is split into chunks at its `## ` headings, so a search
returns a focused passage plus the article's official source URL for citation.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_DATA_DIR

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an and are as at be by can for from has have how i in is it its me my of on or "
    "the their there this to was what when where which who will with you your do does".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    heading: str
    text: str
    source: str
    visa_id: str


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    score: float

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk.chunk_id,
            "title": self.chunk.title,
            "heading": self.chunk.heading,
            "text": self.chunk.text,
            "source": self.chunk.source,
            "visa_id": self.chunk.visa_id,
            "score": round(self.score, 3),
        }


def parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    _, header, body = raw.split("---", 2)
    meta = {}
    for line in header.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, body


def chunk_document(doc_id: str, raw: str) -> list[Chunk]:
    meta, body = parse_front_matter(raw)
    title = meta.get("title", doc_id)
    chunks: list[Chunk] = []
    for i, section in enumerate(re.split(r"^## ", body, flags=re.MULTILINE)):
        section = section.strip()
        if not section:
            continue
        heading, _, text = section.partition("\n")
        chunks.append(
            Chunk(
                chunk_id=f"{doc_id}#{i}",
                doc_id=doc_id,
                title=title,
                heading=heading.strip(),
                text=text.strip(),
                source=meta.get("source", ""),
                visa_id=meta.get("visa_id", "general"),
            )
        )
    return chunks


class KnowledgeBase:
    """BM25 (Okapi) ranking over knowledge-base chunks."""

    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        if not chunks:
            raise ValueError("Knowledge base is empty")
        self.chunks = chunks
        self.k1, self.b = k1, b
        # Title and heading are indexed with the body so "DTV fee" matches the DTV article.
        self._docs = [tokenize(f"{c.title} {c.heading} {c.text}") for c in chunks]
        self._tf = [Counter(d) for d in self._docs]
        self._avgdl = sum(len(d) for d in self._docs) / len(self._docs)
        df: Counter[str] = Counter()
        for d in self._docs:
            df.update(set(d))
        n = len(self._docs)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @classmethod
    def from_directory(cls, kb_dir: Path = DEFAULT_DATA_DIR / "kb") -> KnowledgeBase:
        chunks: list[Chunk] = []
        for path in sorted(kb_dir.glob("*.md")):
            chunks.extend(chunk_document(path.stem, path.read_text(encoding="utf-8")))
        return cls(chunks)

    def _score(self, query_terms: list[str], i: int) -> float:
        tf, dl = self._tf[i], len(self._docs[i])
        score = 0.0
        for term in query_terms:
            f = tf.get(term)
            if not f:
                continue
            norm = f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self._avgdl))
            score += self._idf[term] * norm
        return score

    def search(self, query: str, top_k: int = 4, visa_id: str | None = None) -> list[SearchHit]:
        terms = tokenize(query)
        if not terms:
            return []
        hits = []
        for i, chunk in enumerate(self.chunks):
            if visa_id and chunk.visa_id != visa_id:
                continue
            score = self._score(terms, i)
            if score > 0:
                hits.append(SearchHit(chunk, score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]
