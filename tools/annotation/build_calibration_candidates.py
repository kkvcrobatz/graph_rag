from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ROOT = Path(r"E:\\Kyle\\Workspace\\graph_rag")
DEFAULT_REPORT = ROOT / "benchmark" / "_tier_eval" / "tier_eval_report.json"
OUT_DIR = ROOT / "benchmark" / "_tier_eval" / "calibration"


def load_report(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def collect_rows(report: dict) -> list[dict]:
    rows = []
    tiers = report.get("tiers", {})
    for tier_name, tier in tiers.items():
        for o in tier.get("outcomes", []):
            if o.get("status") != "ok":
                continue
            q = str(o.get("question") or "").strip()
            if not q:
                continue
            rows.append(
                {
                    "tier": tier_name,
                    "question": q,
                    "answer": str(o.get("answer_text") or ""),
                    "retrieved_context": str(o.get("context_text") or ""),
                    "references": [str(x) for x in (o.get("references") or []) if str(x).strip()],
                }
            )
    return rows


def dedupe_by_question(rows: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for r in rows:
        k = r["question"].strip().lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=str(OUT_DIR / "calibration_questions_source_v1.jsonl"))
    parser.add_argument("--md-out", default=str(OUT_DIR / "calibration_questions_packet_for_llm_v1.md"))
    args = parser.parse_args()

    report_path = Path(args.report)
    out_path = Path(args.out)
    md_out_path = Path(args.md_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    report = load_report(report_path)
    rows = dedupe_by_question(collect_rows(report))
    random.Random(args.seed).shuffle(rows)
    rows = rows[: args.count]

    labeled_rows: list[dict] = []
    with out_path.open("w", encoding="utf-8") as f:
        for i, r in enumerate(rows, start=1):
            rec = {
                "id": f"cal-{i:03d}",
                "tier": r["tier"],
                "question": r["question"],
                "answer": r["answer"],
                "retrieved_context": r["retrieved_context"],
                "references": r["references"],
                "gold_should_abstain": None,
                "gold_is_correct": None,
                "gold_is_grounded": None,
                "gold_has_hallucination": None,
                "note": "",
            }
            labeled_rows.append(rec)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Export an LLM-friendly annotation packet (Markdown) for external labeling.
    md_lines = [
        "# Judge Calibration Labeling Packet",
        "",
        "Please return labeled results as JSONL and save to:",
        f"- `benchmark/_tier_eval/calibration/calibration_labels_by_llm_v1.jsonl`",
        "",
        "Please label each item using ONLY the provided fields:",
        "- `gold_should_abstain`: 1 or 0",
        "- `gold_is_correct`: 1 or 0",
        "- `gold_is_grounded`: 1 or 0",
        "- `gold_has_hallucination`: 1 or 0",
        "- `note`: short rationale",
        "",
        "Output format requirement:",
        "- Return JSONL with one object per item.",
        "- Keep original `id` and include all five gold fields.",
        "- Do not include markdown/code fences in the final JSONL.",
        "",
    ]
    for i, r in enumerate(labeled_rows, start=1):
        md_lines.extend(
            [
                f"## Item {i}: {r['id']}",
                "",
                f"- tier: `{r['tier']}`",
                f"- question: {r['question']}",
                "",
                "### Answer",
                "",
                r["answer"] or "(empty)",
                "",
                "### References",
                "",
                "\n".join(f"- {x}" for x in (r["references"] or [])) or "- (none)",
                "",
                "### Retrieved Context",
                "",
                (r["retrieved_context"] or "(empty)"),
                "",
                "### Fill This JSON",
                "",
                "```json",
                json.dumps(
                    {
                        "id": r["id"],
                        "gold_should_abstain": None,
                        "gold_is_correct": None,
                        "gold_is_grounded": None,
                        "gold_has_hallucination": None,
                        "note": "",
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                "```",
                "",
            ]
        )
    md_out_path.write_text("\n".join(md_lines), encoding="utf-8")

    print(
        json.dumps(
            {"out": str(out_path), "md_out": str(md_out_path), "count": len(rows)},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
