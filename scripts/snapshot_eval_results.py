from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path


ROOT = Path(r"E:\Kyle\Workspace\graph_rag")
TIER_EVAL = ROOT / "benchmark" / "_tier_eval"
SNAPSHOT_ROOT = TIER_EVAL / "snapshots"


def copy_matches(pattern: str, dst: Path) -> list[str]:
    copied: list[str] = []
    for src in TIER_EVAL.glob(pattern):
        if src.is_file():
            target = dst / src.name
            shutil.copy2(src, target)
            copied.append(str(target))
    return copied


def copy_calibration_reports(dst: Path) -> list[str]:
    copied: list[str] = []
    calibration = TIER_EVAL / "calibration"
    if not calibration.exists():
        return copied
    for src in calibration.glob("judge_vs_calibration_report.*"):
        if src.is_file():
            target = dst / src.name
            shutil.copy2(src, target)
            copied.append(str(target))
    return copied


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="", help="Snapshot tag, e.g. pre_ocr_20260524_01")
    args = parser.parse_args()

    tag = args.tag.strip()
    if not tag:
        tag = "snapshot_" + datetime.now().strftime("%Y%m%d_%H%M%S")

    dst = SNAPSHOT_ROOT / tag
    dst.mkdir(parents=True, exist_ok=True)

    copied: list[str] = []
    copied.extend(copy_matches("tier_eval_report*.json", dst))
    copied.extend(copy_matches("tier_eval_report*.md", dst))
    copied.extend(copy_matches("judge_report_*.jsonl", dst))
    copied.extend(copy_matches("judge_report_*.summary.json", dst))
    copied.extend(copy_calibration_reports(dst))

    manifest = {
        "tag": tag,
        "path": str(dst),
        "copied_count": len(copied),
        "copied_files": copied,
    }
    (dst / "snapshot_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
