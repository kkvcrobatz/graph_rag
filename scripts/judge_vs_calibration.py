from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def safe_int(x: Any, default: int = 0) -> int:
    try:
        return int(x)
    except Exception:
        return default


def accuracy(y_true: list[int], y_pred: list[int]) -> float:
    if not y_true:
        return 0.0
    hit = sum(1 for a, b in zip(y_true, y_pred) if a == b)
    return hit / len(y_true)


def binary_f1(y_true: list[int], y_pred: list[int]) -> float:
    tp = sum(1 for a, b in zip(y_true, y_pred) if a == 1 and b == 1)
    fp = sum(1 for a, b in zip(y_true, y_pred) if a == 0 and b == 1)
    fn = sum(1 for a, b in zip(y_true, y_pred) if a == 1 and b == 0)
    if tp == 0 and (fp > 0 or fn > 0):
        return 0.0
    if tp == 0 and fp == 0 and fn == 0:
        return 1.0
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    return (2 * p * r / (p + r)) if (p + r) else 0.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--labels",
        default=r"E:\Kyle\Workspace\graph_rag\benchmark\_tier_eval\calibration\calibration_labels_by_llm_v1.jsonl",
    )
    parser.add_argument(
        "--judge",
        default=r"E:\Kyle\Workspace\graph_rag\benchmark\_tier_eval\judge_report_dev.jsonl",
    )
    parser.add_argument(
        "--source",
        default=r"E:\Kyle\Workspace\graph_rag\benchmark\_tier_eval\calibration\calibration_questions_source_v1.jsonl",
        help="Optional source file containing id/question pairs used to enrich labels.",
    )
    parser.add_argument(
        "--out-json",
        default=r"E:\Kyle\Workspace\graph_rag\benchmark\_tier_eval\calibration\judge_vs_calibration_report.json",
    )
    parser.add_argument(
        "--out-md",
        default=r"E:\Kyle\Workspace\graph_rag\benchmark\_tier_eval\calibration\judge_vs_calibration_report.md",
    )
    args = parser.parse_args()

    labels_path = Path(args.labels)
    judge_path = Path(args.judge)
    source_path = Path(args.source)
    out_json = Path(args.out_json)
    out_md = Path(args.out_md)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    gold_rows = load_jsonl(labels_path)
    judge_rows = load_jsonl(judge_path)
    source_rows = load_jsonl(source_path)

    source_by_id = {str(r.get("id", "")).strip(): r for r in source_rows if str(r.get("id", "")).strip()}

    # Enrich labels: if question missing in labels, recover from source by id.
    for r in gold_rows:
        q = str(r.get("question", "")).strip()
        if q:
            continue
        rid = str(r.get("id", "")).strip()
        if rid and rid in source_by_id:
            r["question"] = str(source_by_id[rid].get("question", "")).strip()
            # keep tier/reference/context if missing
            if not r.get("tier"):
                r["tier"] = source_by_id[rid].get("tier")
            if not r.get("references"):
                r["references"] = source_by_id[rid].get("references")
            if not r.get("retrieved_context"):
                r["retrieved_context"] = source_by_id[rid].get("retrieved_context")

    def norm_q(x: Any) -> str:
        return " ".join(str(x or "").strip().lower().split())

    gold_by_q = {norm_q(r.get("question")): r for r in gold_rows if norm_q(r.get("question"))}
    judge_by_q = {norm_q(r.get("question")): r for r in judge_rows if norm_q(r.get("question"))}

    common_q = [q for q in gold_by_q.keys() if q in judge_by_q]
    common_q.sort()

    def gold_rate(key: str) -> float:
        vals = [safe_int(gold_by_q[q].get(key), 0) for q in common_q]
        return (sum(vals) / len(vals)) if vals else 0.0

    pairs = [
        ("gold_should_abstain", "should_abstain"),
        ("gold_is_correct", "correctness_score"),
        ("gold_is_grounded", "groundedness_score"),
        ("gold_has_hallucination", "hallucination_flag"),
    ]

    comp: dict[str, dict[str, float]] = {}
    mismatches: list[dict[str, Any]] = []

    for gk, jk in pairs:
        y_true: list[int] = []
        y_pred: list[int] = []

        for q in common_q:
            g = gold_by_q[q]
            j = judge_by_q[q].get("judge", {})

            gt = safe_int(g.get(gk), 0)
            if jk == "correctness_score":
                # Binary correctness derived from score + abstention policy:
                # if model should abstain and did abstain, treat as correct behavior.
                abstain_pred = safe_int(j.get("should_abstain"), 0)
                score = float(j.get(jk, 0.0))
                if abstain_pred == 1:
                    pv = 1
                else:
                    pv = 1 if score >= 0.5 else 0
            elif jk == "groundedness_score":
                pv = 1 if float(j.get(jk, 0.0)) >= 0.5 else 0
            else:
                pv = safe_int(j.get(jk), 0)

            y_true.append(gt)
            y_pred.append(pv)

            if gt != pv:
                mismatches.append(
                    {
                        "question": q,
                        "field": gk,
                        "gold": gt,
                        "pred": pv,
                    }
                )

        comp[gk] = {
            "accuracy": accuracy(y_true, y_pred),
            "f1": binary_f1(y_true, y_pred),
            "support": len(y_true),
        }

    # Add score-style correctness agreement (0 / 0.5 / 1.0), for smoother calibration signal.
    score_true: list[float] = []
    score_pred: list[float] = []
    for q in common_q:
        g = gold_by_q[q]
        j = judge_by_q[q].get("judge", {})
        g_abs = safe_int(g.get("gold_should_abstain"), 0)
        g_cor = safe_int(g.get("gold_is_correct"), 0)
        # Gold 3-level proxy:
        # - abstain and correct => 1.0
        # - not abstain and correct => 1.0
        # - not correct => 0.0
        gt_score = 1.0 if g_cor == 1 else 0.0
        score_true.append(gt_score)

        if "correctness_level" in j:
            pd_score = float(j.get("correctness_level", 0.0))
        else:
            pd_score = float(j.get("correctness_score", 0.0))
            pd_score = 1.0 if pd_score >= 0.75 else (0.5 if pd_score >= 0.35 else 0.0)
        score_pred.append(pd_score)

    mae = 0.0
    if score_true:
        mae = sum(abs(a - b) for a, b in zip(score_true, score_pred)) / len(score_true)

    report = {
        "labels_file": str(labels_path),
        "judge_file": str(judge_path),
        "source_file": str(source_path),
        "labels_count": len(gold_rows),
        "judge_count": len(judge_rows),
        "common_count": len(common_q),
        "gold_distribution": {
            "abstain_rate_gold": gold_rate("gold_should_abstain"),
            "correct_rate_gold": gold_rate("gold_is_correct"),
            "grounded_rate_gold": gold_rate("gold_is_grounded"),
            "hallucination_rate_gold": gold_rate("gold_has_hallucination"),
        },
        "comparison": comp,
        "correctness_score_alignment": {
            "mae_0_05_1": mae,
            "support": len(score_true),
        },
        "mismatch_count": len(mismatches),
        "mismatch_examples": mismatches[:30],
    }

    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Judge vs Calibration Report",
        "",
        f"- labels_file: {labels_path}",
        f"- judge_file: {judge_path}",
        f"- common_count: {len(common_q)}",
        "",
        "## Gold Distribution",
        "",
        f"- abstain_rate_gold: {report['gold_distribution']['abstain_rate_gold']:.3f}",
        f"- correct_rate_gold: {report['gold_distribution']['correct_rate_gold']:.3f}",
        f"- grounded_rate_gold: {report['gold_distribution']['grounded_rate_gold']:.3f}",
        f"- hallucination_rate_gold: {report['gold_distribution']['hallucination_rate_gold']:.3f}",
        "",
        "## Agreement",
        "",
        "| Field | Accuracy | F1 | Support |",
        "|---|---:|---:|---:|",
    ]
    for k, v in comp.items():
        lines.append(f"| {k} | {v['accuracy']:.3f} | {v['f1']:.3f} | {v['support']} |")

    lines.extend(
        [
            "",
            "## Correctness Score Alignment",
            "",
            f"- mae_0_05_1: {report['correctness_score_alignment']['mae_0_05_1']:.3f}",
            f"- support: {report['correctness_score_alignment']['support']}",
            "",
            "## Mismatch",
            "",
            f"- mismatch_count: {len(mismatches)}",
            "",
            "First examples:",
            "```json",
            json.dumps(mismatches[:10], ensure_ascii=False, indent=2),
            "```",
        ]
    )
    out_md.write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({"out_json": str(out_json), "out_md": str(out_md)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
