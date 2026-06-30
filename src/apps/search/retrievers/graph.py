"""
GraphRetriever — traverses a pre-built decision-relation graph.

The graph is stored in a SQLite file (built by pkm/decision_graph.py).
Schema:
    nodes(id TEXT PK, label TEXT, content TEXT, tier TEXT, file_path TEXT)
    edges(src TEXT, dst TEXT, relation TEXT, weight REAL)

When graph_db_path is None the retriever returns [] (safe no-op),
which preserves backward compatibility with the original stub.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .base import BaseRetriever
from .types import RetrievalResult

_MAX_HOP = 2          # graph traversal depth
_MIN_EDGE_WEIGHT = 0.3


class GraphRetriever(BaseRetriever):
    def __init__(self, graph_db_path: str | Path | None = None) -> None:
        self.graph_db_path = Path(graph_db_path) if graph_db_path else None

    def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        if not self.graph_db_path or not self.graph_db_path.exists():
            return []

        conn = sqlite3.connect(self.graph_db_path)
        conn.row_factory = sqlite3.Row
        try:
            return self._graph_search(conn, query, top_k)
        finally:
            conn.close()

    # ------------------------------------------------------------------

    def _graph_search(
        self, conn: sqlite3.Connection, query: str, top_k: int
    ) -> list[RetrievalResult]:
        # Step 1: find seed nodes by keyword match on content
        seeds = _keyword_match(conn, query)
        if not seeds:
            return []

        # Step 2: BFS out from seeds up to _MAX_HOP edges
        visited: dict[str, sqlite3.Row] = {n["id"]: n for n in seeds}
        frontier = [n["id"] for n in seeds]

        for _ in range(_MAX_HOP):
            if not frontier:
                break
            next_frontier: list[str] = []
            for node_id in frontier:
                neighbors = conn.execute(
                    """
                    SELECT n.id, n.label, n.content, n.tier, n.file_path, e.relation, e.weight
                    FROM edges e
                    JOIN nodes n ON n.id = e.dst
                    WHERE e.src = ? AND e.weight >= ?
                    UNION
                    SELECT n.id, n.label, n.content, n.tier, n.file_path, e.relation, e.weight
                    FROM edges e
                    JOIN nodes n ON n.id = e.src
                    WHERE e.dst = ? AND e.weight >= ?
                    """,
                    (node_id, _MIN_EDGE_WEIGHT, node_id, _MIN_EDGE_WEIGHT),
                ).fetchall()
                for nb in neighbors:
                    if nb["id"] not in visited:
                        visited[nb["id"]] = nb
                        next_frontier.append(nb["id"])
            frontier = next_frontier

        # Step 3: score by distance from seed (seeds score highest)
        seed_ids = {n["id"] for n in seeds}
        results: list[RetrievalResult] = []
        for node_id, node in visited.items():
            base_score = 1.0 if node_id in seed_ids else 0.5
            results.append(
                RetrievalResult(
                    source_id=f"graph:{node_id}",
                    source_type="graph",
                    score=base_score,
                    content=f"[{node['label']}]\n{node['content']}",
                    metadata={
                        "node_id": node_id,
                        "label": node["label"],
                        "tier": node["tier"],
                        "file_path": node["file_path"] or "",
                        "is_seed": node_id in seed_ids,
                    },
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]


# ------------------------------------------------------------------

def _keyword_match(conn: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    """Find nodes whose label or content contains query keywords."""
    terms = [t.lower() for t in re.split(r"\W+", query) if len(t) >= 3]
    if not terms:
        return []
    # try each term, collect distinct hits
    seen: set[str] = set()
    rows: list[sqlite3.Row] = []
    for term in terms[:5]:
        hits = conn.execute(
            "SELECT id, label, content, tier, file_path FROM nodes "
            "WHERE lower(label) LIKE ? OR lower(content) LIKE ?",
            (f"%{term}%", f"%{term}%"),
        ).fetchall()
        for h in hits:
            if h["id"] not in seen:
                seen.add(h["id"])
                rows.append(h)
    return rows
