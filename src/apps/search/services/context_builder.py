from apps.search.retrievers.types import RetrievalResult


def build_context(results: list[RetrievalResult], max_items: int = 8) -> str:
    selected = results[:max_items]
    lines: list[str] = []
    for idx, item in enumerate(selected, start=1):
        lines.append(
            "\n".join(
                [
                    f"[Evidence {idx}]",
                    f"source_type: {item.source_type}",
                    f"source_id: {item.source_id}",
                    f"score: {item.score:.6f}",
                    f"content: {item.content}",
                ]
            )
        )
    return "\n\n".join(lines)

