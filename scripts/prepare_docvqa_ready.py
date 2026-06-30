from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

ROOT = Path(r"E:\Kyle\Workspace\graph_rag")
RAW = ROOT / "benchmark" / "optional" / "docvqa_raw"
META = RAW / "extracted_meta"
LARGE = RAW / "extracted_large"
READY = ROOT / "benchmark" / "optional" / "docvqa_ready"


def load_json(path: Path) -> dict[str, Any] | list[Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_dirs() -> None:
    for p in [
        READY,
        READY / "indexes",
        READY / "profiles",
        READY / "corpus",
        READY / "reports",
        READY / "sources",
    ]:
        p.mkdir(parents=True, exist_ok=True)


def collect_qa_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    sources = [
        (META / "task1_spdocvqa" / "spdocvqa_qas" / "train_v1.0_withQT.json", "task1_train"),
        (META / "task1_spdocvqa" / "spdocvqa_qas" / "val_v1.0_withQT.json", "task1_val"),
        (META / "task1_spdocvqa" / "spdocvqa_qas" / "test_v1.0.json", "task1_test"),
        (META / "task2_docvqa" / "sample_public_v02" / "sample_public_v02.json", "task2_sample"),
        (META / "task3_infographicvqa" / "infographicsvqa_qas" / "infographicsVQA_train_v1.0.json", "task3_train"),
        (META / "task3_infographicvqa" / "infographicsvqa_qas" / "infographicsVQA_val_v1.0_withQT.json", "task3_val"),
        (META / "task3_infographicvqa" / "infographicsvqa_qas" / "infographicsVQA_test_v1.0.json", "task3_test"),
    ]

    for path, source in sources:
        if not path.exists():
            continue
        obj = load_json(path)
        data = obj.get("data", []) if isinstance(obj, dict) else []
        for item in data:
            q = (item.get("question") or "").strip()
            if not q:
                continue
            ans = item.get("answers") or item.get("answer") or item.get("ground_truth") or []
            if isinstance(ans, str):
                ans_list = [ans]
            elif isinstance(ans, list):
                ans_list = [str(x) for x in ans if str(x).strip()]
            else:
                ans_list = []
            records.append(
                {
                    "source": source,
                    "question_id": item.get("questionId") or item.get("question_id"),
                    "question": q,
                    "answers": ans_list,
                    "image": item.get("image") or item.get("image_local_name") or item.get("docId") or "",
                }
            )
    return records


def build_profiles(records: list[dict[str, Any]]) -> dict[str, int]:
    rnd = random.Random(42)
    shuffled = records[:]
    rnd.shuffle(shuffled)

    profiles = {
        "profile_1k.jsonl": min(1000, len(shuffled)),
        "profile_5k.jsonl": min(5000, len(shuffled)),
        "profile_full.jsonl": len(shuffled),
    }

    for fname, n in profiles.items():
        out = READY / "profiles" / fname
        with out.open("w", encoding="utf-8") as f:
            for rec in shuffled[:n]:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {k: v for k, v in profiles.items()}


def build_corpus(records: list[dict[str, Any]]) -> list[str]:
    by_source: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        by_source.setdefault(r["source"], []).append(r)

    written: list[str] = []
    for source, items in by_source.items():
        out = READY / "corpus" / f"{source}.md"
        parts = [f"# {source}", ""]
        for it in items[:3000]:
            parts.append(f"Q: {it['question']}")
            if it["answers"]:
                parts.append("A: " + " | ".join(it["answers"][:3]))
            else:
                parts.append("A: <unknown>")
            if it.get("image"):
                parts.append(f"Ref: {it['image']}")
            parts.append("")
        out.write_text("\n".join(parts), encoding="utf-8")
        written.append(str(out))
    return written


def build_source_index() -> dict[str, Any]:
    files = []
    for p in sorted(RAW.rglob("*")):
        if p.is_file():
            files.append({"path": str(p), "size": p.stat().st_size})
    return {
        "raw_root": str(RAW),
        "meta_root": str(META),
        "large_root": str(LARGE),
        "file_count": len(files),
        "files": files,
    }


def main() -> None:
    ensure_dirs()
    records = collect_qa_records()
    profile_sizes = build_profiles(records)
    corpus_files = build_corpus(records)
    source_index = build_source_index()

    (READY / "indexes" / "source_index.json").write_text(
        json.dumps(source_index, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = {
        "qa_record_count": len(records),
        "profile_sizes": profile_sizes,
        "corpus_file_count": len(corpus_files),
        "corpus_files": corpus_files,
    }
    (READY / "indexes" / "ready_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
