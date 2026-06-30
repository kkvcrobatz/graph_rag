import math
import re
from collections import Counter

from apps.documents.models import Chunk

from .base import BaseRetriever
from .types import RetrievalResult


class BM25Retriever(BaseRetriever):
    _TOKEN_RE = re.compile(r"[A-Za-z0-9_]+", re.UNICODE)

    @classmethod
    def _tokenize(cls, text: str) -> list[str]:
        return [t.lower() for t in cls._TOKEN_RE.findall(text or "")]

    def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        chunks = list(
            Chunk.objects.values("id", "document_id", "content", "source_type", "section_title")
        )
        if not chunks:
            return []

        docs_tokens = [self._tokenize(item["content"]) for item in chunks]
        doc_lengths = [len(toks) for toks in docs_tokens]
        avgdl = (sum(doc_lengths) / len(doc_lengths)) if doc_lengths else 0.0
        if avgdl <= 0:
            return []

        query_terms = Counter(query_tokens)
        df: dict[str, int] = {}
        for toks in docs_tokens:
            for term in set(toks):
                df[term] = df.get(term, 0) + 1

        n_docs = len(chunks)
        k1 = 1.5
        b = 0.75
        scored: list[RetrievalResult] = []

        for idx, item in enumerate(chunks):
            tf = Counter(docs_tokens[idx])
            dl = doc_lengths[idx]
            score = 0.0
            for term, qf in query_terms.items():
                if term not in tf:
                    continue
                term_df = df.get(term, 0)
                idf = math.log(1 + (n_docs - term_df + 0.5) / (term_df + 0.5))
                term_tf = tf[term]
                denom = term_tf + k1 * (1 - b + b * dl / avgdl)
                score += idf * ((term_tf * (k1 + 1)) / denom) * qf

            if score <= 0:
                continue

            scored.append(
                RetrievalResult(
                    source_id=f"chunk:{item['id']}",
                    source_type="bm25",
                    score=score,
                    content=item["content"],
                    metadata={
                        "chunk_id": item["id"],
                        "document_id": item["document_id"],
                        "source_type": item["source_type"],
                        "section_title": item["section_title"] or "",
                    },
                )
            )

        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:top_k]
