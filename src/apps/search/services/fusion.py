from collections import defaultdict
import re

from apps.search.retrievers.types import RetrievalResult


def reciprocal_rank_fusion(result_lists: list[list[RetrievalResult]], k: int = 60) -> list[RetrievalResult]:
    scores: dict[tuple[str, str], float] = defaultdict(float)
    payload: dict[tuple[str, str], RetrievalResult] = {}

    for results in result_lists:
        for rank, item in enumerate(results, start=1):
            key = (item.source_type, item.source_id)
            scores[key] += 1.0 / (k + rank)
            payload[key] = item

    reranked: list[RetrievalResult] = []
    for key, score in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
        item = payload[key]
        item.score = score
        reranked.append(item)
    return reranked


def _tokenize(text: str) -> set[str]:
    return {t for t in re.split(r"\W+", text.lower()) if len(t) >= 2}


def apply_section_title_boost(
    results: list[RetrievalResult], query: str, boost: float = 0.15
) -> list[RetrievalResult]:
    if boost <= 0:
        return results

    q_tokens = _tokenize(query)
    if not q_tokens:
        return results

    for item in results:
        section_title = ""
        if isinstance(item.metadata, dict):
            section_title = str(item.metadata.get("section_title", "") or "")
        # Future compatibility if retrievers expose direct field.
        if not section_title and hasattr(item, "section_title"):
            section_title = str(getattr(item, "section_title") or "")

        if not section_title:
            continue

        s_tokens = _tokenize(section_title)
        if not s_tokens:
            continue

        overlap = q_tokens.intersection(s_tokens)
        if not overlap:
            continue

        overlap_ratio = len(overlap) / max(len(q_tokens), 1)
        item.score += boost * overlap_ratio

    results.sort(key=lambda r: r.score, reverse=True)
    return results


def dedupe_by_chunk_id(results: list[RetrievalResult]) -> list[RetrievalResult]:
    deduped: list[RetrievalResult] = []
    seen_chunk_ids: set[str] = set()
    seen_source_ids: set[str] = set()

    for item in results:
        chunk_id = ""
        if isinstance(item.metadata, dict):
            raw = item.metadata.get("chunk_id")
            if raw is not None:
                chunk_id = str(raw)

        if chunk_id:
            if chunk_id in seen_chunk_ids:
                continue
            seen_chunk_ids.add(chunk_id)
            deduped.append(item)
            continue

        # Fallback dedupe key when chunk_id is unavailable.
        if item.source_id in seen_source_ids:
            continue
        seen_source_ids.add(item.source_id)
        deduped.append(item)

    return deduped
