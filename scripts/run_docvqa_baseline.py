from __future__ import annotations

import json
import argparse
from pathlib import Path
from typing import Any

import requests

ROOT = Path(r"E:\Kyle\Workspace\graph_rag")
READY = ROOT / "benchmark" / "optional" / "docvqa_ready"
REPORT = READY / "reports" / "baseline_report.json"
BASE = "http://127.0.0.1:8000"


def post_json(url: str, payload: dict[str, Any], timeout_sec: int) -> dict[str, Any]:
    r = requests.post(url, json=payload, timeout=timeout_sec)
    r.raise_for_status()
    return r.json()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DocVQA baseline against local graph_rag API.")
    parser.add_argument("--max-queries", type=int, default=20)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--timeout-sec", type=int, default=45)
    args = parser.parse_args()

    READY.joinpath("reports").mkdir(parents=True, exist_ok=True)

    # health checks
    h = requests.get(f"{BASE}/healthz", timeout=30)
    h.raise_for_status()

    # reset test data
    rr = requests.post(f"{BASE}/api/jobs/test/hard-reset", timeout=120)
    rr.raise_for_status()

    corpus_dir = READY / "corpus"
    corpus_files = sorted(corpus_dir.glob("*.md"))

    uploads = []
    for f in corpus_files:
        with f.open("rb") as fp:
            r = requests.post(
                f"{BASE}/api/documents/upload",
                files={"file": (f.name, fp, "text/markdown")},
                timeout=args.timeout_sec,
            )
        r.raise_for_status()
        j = r.json()
        job_id = j["ingestion_job"]["id"]
        run = requests.post(f"{BASE}/api/jobs/ingestion/{job_id}/run", timeout=300)
        run.raise_for_status()
        uploads.append({
            "file": f.name,
            "document_id": j["document"]["id"],
            "job_id": job_id,
            "run": run.json(),
        })

    # load 1k profile and run first 100 queries for quick baseline
    qf = READY / "profiles" / "profile_1k.jsonl"
    queries = []
    with qf.open("r", encoding="utf-8") as fp:
        for i, line in enumerate(fp):
            if i >= args.max_queries:
                break
            rec = json.loads(line)
            if rec.get("answers"):
                queries.append(rec)

    outcomes = []
    hit_nonempty = 0
    hit_answer_contains = 0
    for rec in queries:
        payload = {"query": rec["question"], "top_k": args.top_k}
        r = post_json(f"{BASE}/api/search/query", payload, timeout_sec=args.timeout_sec)
        answer = (r.get("answer") or "")
        results = r.get("results") or []
        nonempty = len(results) > 0
        if nonempty:
            hit_nonempty += 1
        contains = False
        for a in rec.get("answers", [])[:3]:
            if a and a.lower() in answer.lower():
                contains = True
                break
        if contains:
            hit_answer_contains += 1
        outcomes.append(
            {
                "question": rec["question"],
                "answers": rec.get("answers", [])[:3],
                "result_count": len(results),
                "answer_preview": answer[:300],
                "answer_contains_any_gt": contains,
            }
        )

    summary = {
        "config": {
            "max_queries": args.max_queries,
            "top_k": args.top_k,
            "timeout_sec": args.timeout_sec,
        },
        "uploads": uploads,
        "query_sample_size": len(queries),
        "nonempty_retrieval_rate": (hit_nonempty / len(queries)) if queries else 0.0,
        "answer_contains_gt_rate": (hit_answer_contains / len(queries)) if queries else 0.0,
        "outcomes": outcomes,
    }

    REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "query_sample_size": summary["query_sample_size"],
        "nonempty_retrieval_rate": summary["nonempty_retrieval_rate"],
        "answer_contains_gt_rate": summary["answer_contains_gt_rate"],
        "report": str(REPORT),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
