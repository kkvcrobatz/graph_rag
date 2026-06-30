from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(r"E:\Kyle\Workspace\graph_rag")
SNAPSHOT_ROOT = ROOT / "benchmark" / "_tier_eval" / "snapshots"


METRIC_KEYS = [
    "nonempty_retrieval_rate",
    "answer_contains_gt_rate",
    "exact_match_rate",
    "avg_token_f1",
    "abstention_rate",
    "grounded_rate_heuristic",
    "hallucination_rate_heuristic",
    "timeout_count",
    "error_count",
    "elapsed_seconds",
    "total_chunk_count",
    "ocr_chunk_count",
    "ocr_document_count",
    "chunk_inspection_errors",
]


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_snapshot(tag: str) -> dict[str, Any]:
    path = SNAPSHOT_ROOT / tag / "tier_eval_report.json"
    if not path.exists():
        raise FileNotFoundError(path)
    return read_json(path)


def get_metric(report: dict[str, Any], tier: str, key: str) -> float | int | None:
    value = report.get("tiers", {}).get(tier, {}).get(key)
    if isinstance(value, (int, float)):
        return value
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True, help="Snapshot tag before change")
    parser.add_argument("--after", required=True, help="Snapshot tag after change")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    before = load_snapshot(args.before)
    after = load_snapshot(args.after)
    tiers = sorted(set(before.get("tiers", {}).keys()) | set(after.get("tiers", {}).keys()))

    rows: list[dict[str, Any]] = []
    for tier in tiers:
        for key in METRIC_KEYS:
            b = get_metric(before, tier, key)
            a = get_metric(after, tier, key)
            if b is None and a is None:
                continue
            rows.append({"tier": tier, "metric": key, "before": b, "after": a, "delta": None if b is None or a is None else a - b})

    report = {"before": args.before, "after": args.after, "rows": rows}

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
