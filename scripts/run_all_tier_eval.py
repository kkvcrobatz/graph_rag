from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from mimetypes import guess_type
from pathlib import Path
from typing import Iterable

import requests
try:
    from tqdm import tqdm
except Exception:
    tqdm = None

ROOT = Path(r"E:\Kyle\Workspace\graph_rag")
BASE_URL = "http://127.0.0.1:8000"
OUT_ROOT = ROOT / "benchmark" / "_tier_eval"
CORPUS_ROOT = OUT_ROOT / "corpus"
REPORT_JSON = OUT_ROOT / "tier_eval_report.json"
REPORT_MD = OUT_ROOT / "tier_eval_report.md"


def load_dotenv_if_present(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        # Keep explicitly-set process env vars as higher priority.
        if key and key not in os.environ:
            os.environ[key] = val


def read_text_safe(path: Path, max_chars: int = 400_000) -> str:
    try:
        t = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    t = re.sub(r"\s+", " ", t)
    return t[:max_chars]


def take_jsonl(path: Path, max_lines: int = 120) -> str:
    out = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            for i, line in enumerate(f):
                if i >= max_lines:
                    break
                out.append(line.strip())
    except Exception:
        return ""
    return "\n".join(out)


def build_baseline_docs() -> list[Path]:
    # Keep baseline semantics: core text retrieval/RAG wiring datasets.
    b = ROOT / "benchmark" / "baseline"
    docs: list[tuple[str, str]] = []

    readmes = [
        b / "beir" / "README.md",
        b / "vectara_open_ragbench" / "README.md",
    ]
    for p in readmes:
        if p.exists():
            docs.append((p.stem, read_text_safe(p, 120_000)))

    qfiles = list((b / "vectara_open_ragbench").rglob("queries.jsonl"))
    if qfiles:
        docs.append(("vectara_queries_sample", take_jsonl(qfiles[0], 200)))

    return write_docs("baseline", docs)


def build_advanced_docs() -> list[Path]:
    a = ROOT / "benchmark" / "advanced"
    docs: list[tuple[str, str]] = []

    paths = [
        a / "parsebench" / "README.md",
        a / "parsebench" / "text_content.jsonl",
        a / "parsebench" / "table.jsonl",
        a / "parsebench" / "layout.jsonl",
        a / "chartqa" / "README.md",
    ]
    for p in paths:
        if not p.exists():
            continue
        if p.suffix == ".jsonl":
            txt = take_jsonl(p, 180)
        else:
            txt = read_text_safe(p, 120_000)
        docs.append((p.stem, txt))

    return write_docs("advanced", docs)


def build_optional_docs(scope: str = "quick") -> list[Path]:
    o = ROOT / "benchmark" / "optional" / "docvqa_ready" / "corpus"
    docs: list[tuple[str, str]] = []
    paths = sorted(o.glob("*.md"))
    if scope == "quick":
        paths = paths[:2]
    for p in paths:
        docs.append((p.stem, read_text_safe(p, 200_000)))
    return write_docs("optional", docs)


def build_ocr_docs() -> list[Path]:
    # OCR tier intentionally uses image-only / scan-like PDFs so OCR impact is measurable.
    src = ROOT / "storage" / "test_pdfs"
    names = [
        "tier3_scanned_like_cuda.pdf",
        "tier3_rotated_scanned_cuda.pdf",
        "tier3_image_heavy_scanned_cuda.pdf",
        "tier3_mixed_layout_scanned_cuda.pdf",
    ]
    return [src / name for name in names if (src / name).exists()]


def build_ocr_sampled_docs() -> list[Path]:
    src = ROOT / "benchmark" / "ocr_sampled" / "scanned_variants"
    return sorted(src.glob("*.scanned.pdf"))


def write_docs(tier: str, named_texts: Iterable[tuple[str, str]]) -> list[Path]:
    out_dir = CORPUS_ROOT / tier
    out_dir.mkdir(parents=True, exist_ok=True)
    # Ensure deterministic corpus per run: remove previous generated markdown files.
    for old in out_dir.glob("*.md"):
        try:
            old.unlink()
        except Exception:
            pass
    out: list[Path] = []
    used: dict[str, int] = {}
    for name, text in named_texts:
        if not text.strip():
            continue
        base = re.sub(r"[^A-Za-z0-9_\-]+", "_", name).strip("_") or "doc"
        if base in used:
            used[base] += 1
            safe = f"{base}_{used[base]}"
        else:
            used[base] = 1
            safe = base
        p = out_dir / f"{safe}.md"
        p.write_text(text, encoding="utf-8")
        out.append(p)
    return out


def _load_docvqa_queries(max_queries: int) -> list[dict]:
    qf = ROOT / "benchmark" / "optional" / "docvqa_ready" / "profiles" / "profile_1k.jsonl"
    if not qf.exists():
        return []
    qs: list[dict] = []
    with qf.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i >= max_queries:
                break
            rec = json.loads(line)
            if rec.get("question"):
                qs.append(rec)
    return qs


def _mk_query(q: str, answers: list[str] | None = None) -> dict:
    return {"question": q, "answers": answers or []}


def load_queries_for_tier(tier: str, max_queries: int) -> list[dict]:
    # Maintain tier semantics: each tier uses its own query style/pool.
    if tier == "optional":
        return _load_docvqa_queries(max_queries)

    if tier == "ocr":
        base = [
            _mk_query(
                "What CUDA optimization basics are mentioned in the scanned document?",
                ["memory coalescing", "shared memory", "occupancy tuning", "warp divergence"],
            ),
            _mk_query(
                "Which Nsight tools are mentioned for profiling CUDA kernels?",
                ["Nsight Systems", "Nsight Compute"],
            ),
            _mk_query(
                "What does the scanned document say tiled matrix multiplication improves?",
                ["L2 reuse", "global memory pressure"],
            ),
            _mk_query(
                "What should be checked when migrating from CUDA 11.x to CUDA 12.x?",
                ["driver compatibility", "PTX", "architecture flags"],
            ),
            _mk_query(
                "Does the scanned OCR corpus mention warp divergence?",
                ["warp divergence"],
            ),
        ]
        return base[:max_queries]

    if tier == "ocr-sampled":
        qf = ROOT / "benchmark" / "ocr_sampled" / "scanned_variants" / "queries.json"
        if not qf.exists():
            return []
        data = json.loads(qf.read_text(encoding="utf-8"))
        return data[:max_queries]

    if tier == "advanced":
        base = [
            _mk_query("What does ParseBench evaluate?"),
            _mk_query("Which dimensions are covered in parsebench jsonl files?"),
            _mk_query("What is ChartQA mainly used to evaluate?"),
            _mk_query("What file types in advanced tier are used for table/layout stress?"),
            _mk_query("Does advanced tier focus more on multimodal parsing than baseline?"),
            _mk_query("What are common chart understanding challenges in ChartQA?"),
            _mk_query("Why is layout information important for document understanding?"),
            _mk_query("How can table extraction errors impact downstream QA?"),
            _mk_query("What is the role of text_content.jsonl in advanced evaluation?"),
            _mk_query("What does a stronger multimodal stress test usually include?"),
        ]
        return base[:max_queries]

    # baseline
    base = [
        _mk_query("What is BEIR?"),
        _mk_query("What does Open RAG Benchmark evaluate?"),
        _mk_query("Why use baseline tier for quick regression checks?"),
        _mk_query("What is the purpose of retrieval benchmarks in RAG?"),
        _mk_query("How is baseline different from advanced tier?"),
        _mk_query("What kinds of failures can baseline quickly catch?"),
        _mk_query("Why keep baseline datasets relatively small?"),
        _mk_query("What is the relation between retrieval quality and final answer quality?"),
        _mk_query("What does a core RAG wiring check usually verify?"),
        _mk_query("Why run baseline on every PR?"),
    ]
    return base[:max_queries]


def reset_data() -> None:
    r = requests.post(f"{BASE_URL}/api/jobs/test/hard-reset", timeout=120)
    r.raise_for_status()


def upload_and_ingest(files: list[Path]) -> list[dict]:
    runs = []
    seq = enumerate(files, start=1)
    if tqdm:
        seq = enumerate(
            tqdm(files, total=len(files), desc="ingest", unit="file", dynamic_ncols=True, leave=False),
            start=1,
        )
    for idx, f in seq:
        content_type = guess_type(str(f))[0] or "application/octet-stream"
        with f.open("rb") as fp:
            r = requests.post(
                f"{BASE_URL}/api/documents/upload",
                files={"file": (f.name, fp, content_type)},
                timeout=120,
            )
        r.raise_for_status()
        j = r.json()
        job_id = j["ingestion_job"]["id"]
        run = requests.post(f"{BASE_URL}/api/jobs/ingestion/{job_id}/run", timeout=600)
        run.raise_for_status()
        run_json = run.json()
        runs.append(
            {
                "file": str(f),
                "document_id": j["document"]["id"],
                "job_id": job_id,
                "run": run_json,
            }
        )
    return runs


def inspect_ingested_chunks(runs: list[dict]) -> dict:
    total_chunks = 0
    ocr_chunks = 0
    ocr_documents = 0
    source_type_counts: dict[str, int] = {}
    errors = 0
    for run in runs:
        doc_id = run.get("document_id")
        if not doc_id:
            continue
        try:
            r = requests.get(f"{BASE_URL}/api/documents/{doc_id}/chunks", timeout=120)
            r.raise_for_status()
            payload = r.json()
        except Exception:
            errors += 1
            continue
        doc_has_ocr = False
        for chunk in payload.get("chunks") or []:
            total_chunks += 1
            source_type = str(chunk.get("source_type") or "")
            source_type_counts[source_type] = source_type_counts.get(source_type, 0) + 1
            if source_type in {"page_ocr", "image_ocr"}:
                ocr_chunks += 1
                doc_has_ocr = True
        if doc_has_ocr:
            ocr_documents += 1
    return {
        "chunk_inspection_errors": errors,
        "total_chunk_count": total_chunks,
        "ocr_chunk_count": ocr_chunks,
        "ocr_document_count": ocr_documents,
        "source_type_counts": source_type_counts,
    }


def eval_queries(queries: list[dict], top_k: int, timeout_sec: int) -> dict:
    outcomes = []
    nonempty = 0
    contains_gt = 0
    timeout_count = 0
    error_count = 0
    abstain_count = 0
    grounded_count = 0
    non_abstain_count = 0

    abstain_markers = [
        # English — original
        "insufficient evidence",
        "not enough information",
        "cannot determine",
        "can't determine",
        "unable to determine",
        "i don't know",
        # English — added: common RAG system abstention phrases
        "cannot answer",
        "can't answer",
        "i cannot answer",
        "unable to answer",
        "does not contain",
        "do not contain",
        "not present in",
        "not found in",
        "no information about",
        "no mention of",
        "no relevant information",
        "not mentioned in",
        "not available in",
        "context does not",
        "provided context does not",
        "evidence is insufficient",
        "based on the provided",  # often precedes an abstention explanation
        "cannot be answered",
        "cannot be determined",
        # Chinese — original
        "無法判斷",
        "資訊不足",
        "不知道",
        "無法確認",
        # Chinese — added
        "無法回答",
        "沒有相關資訊",
        "找不到",
        "無法從",
        "沒有提到",
        "上下文中沒有",
        "無相關資訊",
    ]

    def tokenize(text: str) -> set[str]:
        # Simple, language-agnostic-ish tokenizer for heuristic grounding.
        # Keeps latin words and longer CJK runs.
        parts = re.findall(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]{2,}", text.lower())
        return {p for p in parts if len(p) >= 2}

    def is_abstain(text: str) -> bool:
        low = text.lower()
        return any(m in low for m in abstain_markers)

    def is_grounded(answer: str, results: list[dict]) -> bool:
        if not answer.strip():
            return False
        evidence_text = " ".join((r.get("content") or "")[:1200] for r in results[:top_k])
        ans_toks = tokenize(answer)
        ev_toks = tokenize(evidence_text)
        if not ans_toks or not ev_toks:
            return False
        overlap = len(ans_toks & ev_toks)
        # Heuristic threshold: at least 3 shared tokens means likely grounded.
        return overlap >= 3

    seq = queries
    if tqdm:
        seq = tqdm(queries, total=len(queries), desc="query", unit="q", dynamic_ncols=True, leave=False)
    for rec in seq:
        payload = {"query": rec["question"], "top_k": top_k}
        try:
            r = requests.post(f"{BASE_URL}/api/search/query", json=payload, timeout=timeout_sec)
            r.raise_for_status()
            j = r.json()
        except requests.exceptions.Timeout:
            timeout_count += 1
            outcomes.append(
                {
                    "question": rec["question"],
                    "result_count": 0,
                    "answer_contains_any_gt": False,
                    "status": "timeout",
                }
            )
            continue
        except Exception:
            error_count += 1
            outcomes.append(
                {
                    "question": rec["question"],
                    "result_count": 0,
                    "answer_contains_any_gt": False,
                    "status": "error",
                }
            )
            continue
        res = j.get("results") or []
        ans = (j.get("answer") or "")
        ctx_text = str(j.get("context") or "")
        if res:
            nonempty += 1
        abstain = is_abstain(ans)
        if abstain:
            abstain_count += 1
        else:
            non_abstain_count += 1

        grounded = is_grounded(ans, res)
        if grounded:
            grounded_count += 1

        gt = rec.get("answers") or []
        hit = False
        for a in gt[:3]:
            a = str(a).strip()
            if a and a.lower() in ans.lower():
                hit = True
                break
        if hit:
            contains_gt += 1
        outcomes.append(
            {
                "question": rec["question"],
                "result_count": len(res),
                "answer_contains_any_gt": hit,
                "answer_text": ans,
                "context_text": ctx_text[:12000],
                "references": [str(x) for x in (rec.get("answers") or []) if str(x).strip()],
                "abstain": abstain,
                "grounded_heuristic": grounded,
                "status": "ok",
            }
        )
    n = len(queries) or 1
    hallucination_count = max(0, non_abstain_count - grounded_count)
    exact_match_hits = 0
    token_f1_sum = 0.0

    def normalize_answer(text: str) -> str:
        if text is None:
            return ""
        t = unicodedata.normalize("NFKC", str(text))
        t = t.lower()
        t = t.replace("/", "-")
        # remove thousands separators between digits, e.g. 1,200 -> 1200
        t = re.sub(r"(?<=\d),(?=\d)", "", t)
        # keep cjk / latin / digits / whitespace / hyphen / dot / colon
        t = re.sub(r"[^0-9a-z\u4e00-\u9fff\s\-\:\.]", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t

    def tokenize_norm(text: str) -> list[str]:
        n = normalize_answer(text)
        if not n:
            return []
        parts = re.findall(r"[a-z0-9\-\:\.]+|[\u4e00-\u9fff]{1}", n)
        return [p for p in parts if p.strip()]

    def token_f1(pred: str, gt: str) -> float:
        p = tokenize_norm(pred)
        g = tokenize_norm(gt)
        if not p and not g:
            return 1.0
        if not p or not g:
            return 0.0
        # multiset overlap
        pc: dict[str, int] = {}
        gc: dict[str, int] = {}
        for t in p:
            pc[t] = pc.get(t, 0) + 1
        for t in g:
            gc[t] = gc.get(t, 0) + 1
        overlap = 0
        for t, c in pc.items():
            overlap += min(c, gc.get(t, 0))
        if overlap == 0:
            return 0.0
        precision = overlap / max(1, len(p))
        recall = overlap / max(1, len(g))
        if precision + recall == 0:
            return 0.0
        return 2 * precision * recall / (precision + recall)

    # second pass for EM/F1 so we can keep main query loop readable
    for o, rec in zip(outcomes, queries):
        if o.get("status") != "ok":
            o["exact_match"] = False
            o["token_f1"] = 0.0
            continue
        ans = str(o.get("answer_text") or "")
        gt_list = [str(x) for x in (rec.get("answers") or []) if str(x).strip()]
        norm_pred = normalize_answer(ans)
        em = any(norm_pred == normalize_answer(gt) for gt in gt_list) if gt_list else False
        best_f1 = max((token_f1(ans, gt) for gt in gt_list), default=0.0)
        o["exact_match"] = em
        o["token_f1"] = round(best_f1, 6)
        if em:
            exact_match_hits += 1
        token_f1_sum += best_f1

    avg_token_f1 = token_f1_sum / max(1, len(queries))
    return {
        "query_sample_size": len(queries),
        "nonempty_retrieval_rate": nonempty / n,
        "answer_contains_gt_rate": contains_gt / n,
        "exact_match_rate": exact_match_hits / n,
        "avg_token_f1": avg_token_f1,
        "abstention_rate": abstain_count / n,
        "grounded_rate_heuristic": grounded_count / n,
        "hallucination_rate_heuristic": hallucination_count / n,
        "timeout_count": timeout_count,
        "error_count": error_count,
        "outcomes": outcomes,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--profile",
        choices=["smoke", "dev", "pre-release", "ocr-smoke", "ocr-sampled"],
        default="dev",
        help="Evaluation preset controlling tiers and sample size.",
    )
    parser.add_argument("--max-queries", type=int, default=20)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--timeout-sec", type=int, default=60)
    parser.add_argument(
        "--optional-scope",
        choices=["quick", "full"],
        default="quick",
        help="quick: smaller optional corpus subset, full: all optional corpus docs.",
    )
    parser.add_argument("--with-judge", action="store_true", help="Run LLM-as-judge after tier eval.")
    parser.add_argument("--judge-max-samples", type=int, default=0, help="0 means all outcomes.")
    parser.add_argument("--judge-timeout-sec", type=int, default=120)
    args = parser.parse_args()

    load_dotenv_if_present(ROOT / ".env")

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    CORPUS_ROOT.mkdir(parents=True, exist_ok=True)

    health = requests.get(f"{BASE_URL}/healthz", timeout=30)
    health.raise_for_status()

    profile_defaults = {
        "smoke": {"tiers": ["baseline"], "max_queries": 5, "optional_scope": "quick"},
        "dev": {"tiers": ["baseline", "advanced"], "max_queries": 20, "optional_scope": "quick"},
        "ocr-smoke": {"tiers": ["ocr"], "max_queries": 5, "optional_scope": "quick"},
        "ocr-sampled": {"tiers": ["ocr-sampled"], "max_queries": 10, "optional_scope": "quick"},
        "pre-release": {
            "tiers": ["baseline", "advanced", "optional"],
            "max_queries": 100,
            "optional_scope": "full",
        },
    }
    resolved = profile_defaults[args.profile].copy()
    # If user explicitly passes a different optional scope, keep user value.
    if "--optional-scope" in sys.argv:
        resolved["optional_scope"] = args.optional_scope
    # If user explicitly passes max-queries, keep user value.
    if "--max-queries" in sys.argv:
        resolved["max_queries"] = args.max_queries

    builders = {
        "baseline": lambda: build_baseline_docs(),
        "advanced": lambda: build_advanced_docs(),
        "optional": lambda: build_optional_docs(resolved["optional_scope"]),
        "ocr": lambda: build_ocr_docs(),
        "ocr-sampled": lambda: build_ocr_sampled_docs(),
    }

    summary = {
        "config": {
            **vars(args),
            "resolved_max_queries": resolved["max_queries"],
            "resolved_optional_scope": resolved["optional_scope"],
            "resolved_tiers": resolved["tiers"],
        },
        "tiers": {},
    }

    run_t0 = time.perf_counter()
    tier_seq = resolved["tiers"]
    if tqdm:
        tier_seq = tqdm(resolved["tiers"], total=len(resolved["tiers"]), desc="tier", unit="tier", dynamic_ncols=True)
    for tier in tier_seq:
        tier_t0 = time.perf_counter()
        builder = builders[tier]
        files = builder()
        queries = load_queries_for_tier(tier, resolved["max_queries"])
        reset_data()
        runs = upload_and_ingest(files)
        chunk_inspection = inspect_ingested_chunks(runs)
        metrics = eval_queries(queries, args.top_k, args.timeout_sec)
        tier_elapsed = time.perf_counter() - tier_t0
        if tqdm and hasattr(tier_seq, "set_postfix"):
            tier_seq.set_postfix(
                tier=tier,
                sec=f"{tier_elapsed:.1f}",
                em=f"{metrics.get('exact_match_rate',0):.3f}",
                f1=f"{metrics.get('avg_token_f1',0):.3f}",
            )
        summary["tiers"][tier] = {
            "corpus_file_count": len(files),
            "ingestion_runs": runs,
            "elapsed_seconds": round(tier_elapsed, 3),
            **chunk_inspection,
            **metrics,
        }
    summary["total_elapsed_seconds"] = round(time.perf_counter() - run_t0, 3)

    lines = [
        "# Tier Eval Report",
        "",
        f"- profile: {args.profile}",
        f"- resolved_tiers: {', '.join(resolved['tiers'])}",
        f"- resolved_max_queries: {resolved['max_queries']}",
        f"- optional_scope: {resolved['optional_scope']}",
        f"- top_k: {args.top_k}",
        "",
        "| Tier | Corpus Files | Query Sample | Nonempty Retrieval | Answer Contains GT | Timeout | Error |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for tier, d in summary["tiers"].items():
        lines.append(
            f"| {tier} | {d['corpus_file_count']} | {d['query_sample_size']} | {d['nonempty_retrieval_rate']:.3f} | {d['answer_contains_gt_rate']:.3f} | {d['timeout_count']} | {d['error_count']} |"
        )
    lines.extend(
        [
            "",
            "## Chunk Source Metrics",
            "",
            "| Tier | Total Chunks | OCR Chunks | OCR Documents | Source Types |",
            "|---|---:|---:|---:|---|",
        ]
    )
    for tier, d in summary["tiers"].items():
        source_types = ", ".join(f"{k}:{v}" for k, v in sorted((d.get("source_type_counts") or {}).items()))
        lines.append(
            f"| {tier} | {d.get('total_chunk_count', 0)} | {d.get('ocr_chunk_count', 0)} | {d.get('ocr_document_count', 0)} | {source_types} |"
        )
    lines.extend(
        [
            "",
            "## Correctness Metrics",
            "",
            "| Tier | Exact Match Rate | Avg Token F1 |",
            "|---|---:|---:|",
        ]
    )
    for tier, d in summary["tiers"].items():
        lines.append(f"| {tier} | {d['exact_match_rate']:.3f} | {d['avg_token_f1']:.3f} |")
    lines.extend(
        [
            "",
            "## Extra Metrics (Heuristic)",
            "",
            "| Tier | Abstention Rate | Grounded Rate (heuristic) | Hallucination Rate (heuristic) |",
            "|---|---:|---:|---:|",
        ]
    )
    for tier, d in summary["tiers"].items():
        lines.append(
            f"| {tier} | {d['abstention_rate']:.3f} | {d['grounded_rate_heuristic']:.3f} | {d['hallucination_rate_heuristic']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## Timing",
            "",
            f"- total_elapsed_seconds: {summary['total_elapsed_seconds']:.3f}",
            "",
            "| Tier | Elapsed Seconds |",
            "|---|---:|",
        ]
    )
    for tier, d in summary["tiers"].items():
        lines.append(f"| {tier} | {d['elapsed_seconds']:.3f} |")

    if args.with_judge:
        judge_out = OUT_ROOT / f"judge_report_{args.profile}.jsonl"
        cmd = [
            str(ROOT / ".venv" / "Scripts" / "python.exe"),
            str(ROOT / "scripts" / "run_llm_judge.py"),
            "--report-json",
            str(REPORT_JSON),
            "--out-jsonl",
            str(judge_out),
            "--timeout-sec",
            str(args.judge_timeout_sec),
        ]
        if args.judge_max_samples > 0:
            cmd.extend(["--max-samples", str(args.judge_max_samples)])

        # Persist current summary first so judge script can read it.
        REPORT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
        lines.extend(["", "## Judge", ""])
        if proc.returncode == 0:
            lines.append("- status: ok")
            judge_summary = None
            try:
                summary_path = judge_out.with_suffix(".summary.json")
                if summary_path.exists():
                    judge_summary = json.loads(summary_path.read_text(encoding="utf-8"))
            except Exception:
                judge_summary = None
            if judge_summary:
                summary["judge_summary"] = judge_summary
                lines.append(f"- evaluated_rows: {judge_summary.get('evaluated_rows', 0)}")
                lines.append(f"- avg_correctness_score: {judge_summary.get('avg_correctness_score', 0):.3f}")
                lines.append(f"- avg_groundedness_score: {judge_summary.get('avg_groundedness_score', 0):.3f}")
                lines.append(f"- hallucination_rate_judge: {judge_summary.get('hallucination_rate_judge', 0):.3f}")
                lines.append(f"- should_abstain_rate_judge: {judge_summary.get('should_abstain_rate_judge', 0):.3f}")
                lines.append(f"- output_jsonl: {judge_summary.get('output_jsonl', str(judge_out))}")
        else:
            summary["judge_summary"] = {
                "status": "error",
                "returncode": proc.returncode,
                "stderr": (proc.stderr or "")[-1200:],
            }
            lines.append("- status: error")
            lines.append("```text")
            lines.append((proc.stderr or "Judge failed with unknown error.")[-1200:])
            lines.append("```")

    REPORT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({"report_json": str(REPORT_JSON), "report_md": str(REPORT_MD)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
