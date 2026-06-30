from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BENCH_ROOT = ROOT / "benchmark"
MANIFEST_PATH = BENCH_ROOT / "_indexes" / "datasets_manifest.json"
HF_HOME = BENCH_ROOT / "_raw" / "hf_home"

# Set cache location before importing huggingface_hub to avoid default user cache permission issues.
os.environ.setdefault("HF_HOME", str(HF_HOME))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(HF_HOME / "hub"))

from huggingface_hub import HfApi, snapshot_download



def load_manifest() -> list[dict[str, Any]]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))


def ensure_layout() -> None:
    for name in ["baseline", "advanced", "optional", "_indexes", "_raw", "_scripts"]:
        (BENCH_ROOT / name).mkdir(parents=True, exist_ok=True)


def write_catalog(entries: list[dict[str, Any]]) -> None:
    lines = [
        "# Benchmark Catalog",
        "",
        "This catalog is generated from `benchmark/_indexes/datasets_manifest.json`.",
        "",
        "| id | stage | source | local_path | notes |",
        "|---|---|---|---|---|",
    ]
    for e in entries:
        stage = e["stage"]
        local_path = f"benchmark/{stage}/{e['id']}"
        source = e.get("repo", "")
        notes = e.get("description", "")
        lines.append(f"| {e['id']} | {stage} | {source} | {local_path} | {notes} |")
    (BENCH_ROOT / "_indexes" / "catalog.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def download_hf_dataset(entry: dict[str, Any], force: bool = False) -> dict[str, Any]:
    stage = entry["stage"]
    dataset_id = entry["id"]
    out_dir = BENCH_ROOT / stage / dataset_id
    out_dir.mkdir(parents=True, exist_ok=True)

    patterns = entry.get("default_patterns") or ["README*", "*.md"]
    result: dict[str, Any] = {
        "id": dataset_id,
        "stage": stage,
        "repo": entry["repo"],
        "status": "skipped",
        "out_dir": str(out_dir),
        "patterns": patterns,
    }

    try:
        snapshot_download(
            repo_id=entry["repo"],
            repo_type=entry.get("repo_type", "dataset"),
            local_dir=out_dir,
            allow_patterns=patterns,
            force_download=force,
        )
        result["status"] = "downloaded"
    except Exception as exc:  # noqa: BLE001
        result["status"] = "error"
        result["error"] = str(exc)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare benchmark datasets in staged folders.")
    parser.add_argument("--profile", choices=["small", "full"], default="small")
    parser.add_argument("--stage", choices=["baseline", "advanced", "optional", "all"], default="all")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    ensure_layout()
    HF_HOME.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(HF_HOME))
    os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(HF_HOME / "hub"))
    manifest = load_manifest()

    if args.stage != "all":
        manifest = [e for e in manifest if e["stage"] == args.stage]

    api = HfApi()
    _ = api  # keeps import explicit for future metadata extension

    results: list[dict[str, Any]] = []
    for entry in manifest:
        if entry.get("repo_type") == "external":
            results.append(
                {
                    "id": entry["id"],
                    "stage": entry["stage"],
                    "repo": entry["repo"],
                    "status": "manual",
                    "note": "External source; use project site/challenge portal.",
                }
            )
            continue

        current_entry = dict(entry)
        if args.profile == "small":
            current_entry["default_patterns"] = entry.get("default_patterns") or ["README*", "*.md"]
        else:
            current_entry["default_patterns"] = ["**"]

        results.append(download_hf_dataset(current_entry, force=args.force))

    report = {
        "profile": args.profile,
        "stage": args.stage,
        "results": results,
    }
    (BENCH_ROOT / "_indexes" / "download_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    write_catalog(load_manifest())
    print("Wrote:", BENCH_ROOT / "_indexes" / "download_report.json")
    print("Wrote:", BENCH_ROOT / "_indexes" / "catalog.md")


if __name__ == "__main__":
    main()
