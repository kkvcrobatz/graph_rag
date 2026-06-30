"""
GrepRetriever — file-system ripgrep search, no index needed.

Unlike other retrievers this one operates on a directory of files,
not on the Django Chunk DB. Pass base_path at construction time so
the same class works for PKM knowledge/ as well as any raw corpus.

Falls back to pure-Python regex scan when ripgrep is not installed.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .base import BaseRetriever
from .types import RetrievalResult

_CONTEXT_LINES = 3          # lines of context around each match
_MAX_FILE_MATCHES = 20      # cap matches per file before truncation


class GrepRetriever(BaseRetriever):
    def __init__(self, base_path: str | Path, glob: str = "*.md") -> None:
        self.base_path = Path(base_path)
        self.glob = glob

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        terms = _extract_identifiers(query)
        if not terms:
            return []

        if _has_ripgrep():
            raw = self._rg_search(terms)
        else:
            raw = self._python_search(terms)

        results = _build_results(raw, terms)
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    # ------------------------------------------------------------------
    # ripgrep path
    # ------------------------------------------------------------------

    def _rg_search(self, terms: list[str]) -> dict[str, list[str]]:
        """Return {file_path: [matched_line_contexts]}."""
        pattern = "|".join(re.escape(t) for t in terms)
        cmd = [
            "rg", "--json",
            f"--context={_CONTEXT_LINES}",
            "--max-count", str(_MAX_FILE_MATCHES),
            "--glob", self.glob,
            "--ignore-case",
            pattern,
            str(self.base_path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return self._python_search(terms)

        file_contexts: dict[str, list[str]] = {}
        current_file: str | None = None
        block: list[str] = []

        for line in proc.stdout.splitlines():
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = obj.get("type")
            if t == "begin":
                current_file = obj["data"]["path"]["text"]
                block = []
            elif t in ("match", "context") and current_file:
                block.append(obj["data"]["lines"].get("text", "").rstrip("\n"))
            elif t == "end" and current_file:
                if block:
                    file_contexts.setdefault(current_file, []).append("\n".join(block))
                current_file = None
                block = []

        return file_contexts

    # ------------------------------------------------------------------
    # pure-Python fallback
    # ------------------------------------------------------------------

    def _python_search(self, terms: list[str]) -> dict[str, list[str]]:
        pattern = re.compile("|".join(re.escape(t) for t in terms), re.IGNORECASE)
        results: dict[str, list[str]] = {}

        for path in self.base_path.rglob(self.glob):
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            contexts: list[str] = []
            for i, line in enumerate(lines):
                if pattern.search(line):
                    start = max(0, i - _CONTEXT_LINES)
                    end = min(len(lines), i + _CONTEXT_LINES + 1)
                    contexts.append("\n".join(lines[start:end]))
                    if len(contexts) >= _MAX_FILE_MATCHES:
                        break
            if contexts:
                results[str(path)] = contexts

        return results


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _has_ripgrep() -> bool:
    try:
        subprocess.run(["rg", "--version"], capture_output=True, timeout=3)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _extract_identifiers(query: str) -> list[str]:
    """
    Pull out code-like identifiers and quoted phrases from the query.
    Prioritises CamelCase, snake_case, dotted.paths over generic words.
    """
    # quoted phrases first
    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', query)
    phrases = [a or b for a, b in quoted]

    # CamelCase / snake_case / dotted identifiers
    identifiers = re.findall(r'\b[A-Za-z_][A-Za-z0-9_.]{2,}\b', query)

    # deduplicate, preserve order
    seen: set[str] = set()
    out: list[str] = []
    for term in phrases + identifiers:
        if term not in seen:
            seen.add(term)
            out.append(term)
    return out or query.split()[:5]


def _score_file(contexts: list[str], terms: list[str], rel_path: str) -> float:
    """Simple term-density score + filename bonus."""
    text = " ".join(contexts).lower()
    hits = sum(text.count(t.lower()) for t in terms)
    density = hits / max(len(text.split()), 1)
    # small boost if a term appears in the file name itself
    name_bonus = 0.1 * sum(1 for t in terms if t.lower() in rel_path.lower())
    return density + name_bonus


def _build_results(
    raw: dict[str, list[str]],
    terms: list[str],
) -> list[RetrievalResult]:
    results: list[RetrievalResult] = []
    for file_path, contexts in raw.items():
        p = Path(file_path)
        score = _score_file(contexts, terms, p.name)
        content = "\n---\n".join(contexts[:5])  # top 5 context blocks
        results.append(
            RetrievalResult(
                source_id=f"grep:{file_path}",
                source_type="grep",
                score=score,
                content=content,
                metadata={
                    "file_path": file_path,
                    "file_name": p.name,
                    "match_count": len(contexts),
                    "terms": terms,
                },
            )
        )
    return results
