# Benchmark Datasets

This folder organizes benchmark datasets into three release-oriented tiers:

- `baseline/`: must-pass core benchmarks for pre-release gates.
- `advanced/`: stronger multimodal/document-layout stress tests.
- `optional/`: large or externally gated datasets for extended evaluation.

## Structure

- `benchmark/baseline/`
- `benchmark/advanced/`
- `benchmark/optional/`
- `benchmark/_indexes/datasets_manifest.json`
- `benchmark/_indexes/catalog.md`
- `benchmark/_indexes/download_report.json`

## Tier Comparison

Current local size snapshot (this workspace):

| Tier | Approx Size | Main Datasets | Primary Purpose |
|---|---:|---|---|
| `baseline` | 0.693 GiB (~709.1 MiB) | `vectara_open_ragbench`, `beir` | Fast core regression check for retrieval + RAG wiring. |
| `advanced` | 1.450 GiB (~1484.4 MiB) | `chartqa`, `parsebench` | Harder multimodal/document parsing validation (charts + layout/text extraction quality). |
| `optional` | 123.538 GiB (~126502.7 MiB) | `docvqa_info` (manual portal packages and expanded assets) | Large-scale, realism-heavy evaluation for pre-release hardening and stress testing. |

How to use these tiers:

- Use `baseline` on every iteration/PR to catch major regressions quickly.
- Use `advanced` before release candidates to validate multimodal quality.
- Use `optional` for scheduled deep runs (nightly/weekly) due to storage and runtime cost.

## Optional Sub-Tiers (DocVQA)

`optional/docvqa` is useful but does not fully replace `baseline` and `advanced`:

- `baseline` still covers core text retrieval/RAG wiring (BeIR + open_ragbench style checks).
- `advanced` still stresses chart/layout-specific parsing behavior (ChartQA + ParseBench).
- `optional/docvqa` mainly adds document VQA realism: OCR noise, form-like layouts, multi-page behavior.

Recommended internal split for `optional`:

- `optional-quick`: small DocVQA subset for periodic sanity checks.
- `optional-full`: full DocVQA-ready corpus for deep pre-release runs.

## Test Profiles (smoke/dev/pre-release)

Use `scripts/run_all_tier_eval.py` with profile presets:

| Profile | Included Tiers | Optional Scope | Default Query Sample | Typical Use |
|---|---|---|---:|---|
| `smoke` | `baseline` | `quick` | 5 | Fast check after code changes. |
| `dev` | `baseline`, `advanced` | `quick` | 20 | Main local/dev regression loop. |
| `pre-release` | `baseline`, `advanced`, `optional` | `full` | 100 | Release candidate validation. |
| `ocr-smoke` | `ocr` | `quick` | 5 | Fast OCR regression check for image-only / scan-like PDFs. |
| `ocr-sampled` | `ocr-sampled` | `quick` | 10 | OCR ON/OFF comparison using scanned variants sampled from existing benchmark PDFs. |

Examples:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile smoke
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile dev
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile pre-release
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile ocr-smoke
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile ocr-sampled
```

Optional overrides:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile pre-release --max-queries 150 --optional-scope full --top-k 5 --timeout-sec 120
```

Query policy:
- `baseline` uses baseline-oriented retrieval/RAG wiring queries.
- `advanced` uses multimodal/layout/chart-oriented queries.
- `optional` uses DocVQA profile queries.
- `ocr` uses generated scan-like PDFs from `storage/test_pdfs` and expects OCR-derived chunks (`page_ocr` / `image_ocr`).
- `ocr-sampled` uses image-only PDF variants created from existing benchmark PDFs under `benchmark/ocr_sampled/scanned_variants`.

Build or refresh sampled scanned PDFs:

```powershell
.\.venv\Scripts\python.exe .\scripts\build_scanned_pdf_variants.py --count 8 --max-pages 1 --dpi 180
```

Run with LLM-as-judge:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile dev --with-judge --judge-max-samples 30 --judge-timeout-sec 120
```

Required env vars for judge:

- `LLM_BASE_URL` (OpenAI-compatible base, e.g. `https://api.minimax.io/v1`)
- `LLM_API_KEY`
- `LLM_MODEL`

`run_all_tier_eval.py` will auto-load these from project `.env` when not already set in current shell env.

Judge outputs:

- `benchmark/_tier_eval/judge_report_<profile>.jsonl`
- `benchmark/_tier_eval/judge_report_<profile>.summary.json`

## Metrics

All metrics are produced by `scripts/run_all_tier_eval.py`.

### A) Hard Metrics (primary release gates)

1. `nonempty_retrieval_rate`
- Meaning: how often retrieval returns at least one result.
- Formula:
  - `nonempty_retrieval_rate = (#queries where result_count > 0) / (#queries)`
- Interpretation:
  - High value means retrieval pipeline is functioning and index is reachable.

2. `answer_contains_gt_rate`
- Meaning: weak answer correctness proxy.
- Current implementation:
  - For each query, script checks whether any of the first 3 ground-truth answers is a case-insensitive substring of model answer.
- Formula:
  - `answer_contains_gt_rate = (#queries where any_gt_substring_match = true) / (#queries)`
- Interpretation:
  - Useful for rough trend only.
- Can undercount correct paraphrases and overcount accidental substring matches.

3. `exact_match_rate`
- Meaning: normalized exact answer match rate.
- Method:
  - Normalize prediction and each GT answer (`NFKC`, lowercase, punctuation cleanup, number/date-friendly cleanup).
  - Mark hit if normalized prediction equals any normalized GT answer.
- Formula:
  - `exact_match_rate = (#queries with normalized exact match) / (#queries)`

4. `avg_token_f1`
- Meaning: average token-level F1 against references (best-of-GT per query).
- Method:
  - Normalize and tokenize prediction / GT.
  - Compute precision/recall/F1 with multiset overlap.
  - For each query, take max F1 over all GT answers.
- Formula:
  - `avg_token_f1 = mean(best_f1_per_query)`

5. `timeout_count`
- Meaning: number of query calls that exceeded timeout.
- Formula:
  - `timeout_count = count(request_timeout_exceptions)`
- Interpretation:
  - Higher value indicates latency instability or overloaded pipeline.

6. `error_count`
- Meaning: number of non-timeout failures (HTTP errors, parsing errors, etc.).
- Formula:
  - `error_count = count(other_query_exceptions)`
- Interpretation:
  - Tracks reliability regressions.

### B) Heuristic Metrics (secondary diagnostics)

These are rule-based approximations designed for before/after comparison (e.g., OCR OFF vs ON), not leaderboard-grade absolute scoring.

1. `abstention_rate`
- Meaning: how often model explicitly refuses/abstains due to insufficient evidence.
- Method:
  - Detects predefined abstention markers in answer text (e.g. `insufficient evidence`, `not enough information`, `無法判斷`, `資訊不足`).
- Formula:
  - `abstention_rate = (#queries where abstain_marker_found) / (#queries)`

2. `grounded_rate_heuristic`
- Meaning: rough estimate of whether answer is supported by retrieved evidence.
- Method:
  - Tokenize answer and top-k evidence text.
  - Count token overlap.
  - If overlap >= 3 tokens, mark as grounded.
- Formula:
  - `grounded_rate_heuristic = (#queries marked grounded) / (#queries)`

3. `hallucination_rate_heuristic`
- Meaning: rough estimate of non-abstained answers that are likely unsupported.
- Method:
  - `hallucination_count = max(0, non_abstain_count - grounded_count)`
- Formula:
  - `hallucination_rate_heuristic = hallucination_count / (#queries)`

### C) Recommended Usage

For `smoke/dev/pre-release`:
- Gate primarily on hard metrics:
  - `nonempty_retrieval_rate`, `timeout_count`, `error_count`
- Track heuristic metrics for trend:
  - `abstention_rate`, `grounded_rate_heuristic`, `hallucination_rate_heuristic`

For stricter release scoring (future):
- Add normalized `Exact Match / F1` evaluators.
- Add rubric-based judge evaluation with fixed prompt and deterministic settings.

## Phase-4 Plan: LLM-as-Judge (Hallucination/Correctness)

Goal: add judge-based scoring on top of deterministic metrics.

1. Judge rubric (fixed schema)
- `correctness_score` (0-1)
- `groundedness_score` (0-1)
- `hallucination_flag` (0/1)
- `should_abstain` (0/1)
- `supported_claims` (claim + evidence_quote)
- `unsupported_claims` (claim + missing_evidence_note)
- `reason` (short text)

2. Deterministic judge setup
- Temperature = 0
- Fixed system prompt + strict JSON output schema
- Evaluate with `question + retrieved context + answer + references(optional)`

3. Sampling strategy
- `smoke`: skip judge (or 5 samples)
- `dev`: evaluate 20-50 sampled queries
- `pre-release`: evaluate full sample and keep artifact jsonl

4. Quality controls
- Periodic human audit on a random subset (e.g., 30 items/run)
- Track judge-human agreement (target threshold)
- Version pin judge prompt and model in report metadata

Annotation helper tools:

- `tools/annotation/build_calibration_candidates.py`
- exports `benchmark/_tier_eval/calibration/judge_calibration_for_llm.md` for external LLM labeling

### Timing Metrics

The report also records runtime:

- `total_elapsed_seconds`: full run wall-clock seconds.
- `tiers.<tier>.elapsed_seconds`: wall-clock seconds for each tier pipeline (build corpus + reset + upload/ingest + query eval).

Use timing together with `timeout_count`/`error_count` to track performance regressions across model or OCR changes.

## Quick Start

Run small/sample download:

```powershell
.\.venv\Scripts\python.exe .\scripts\prepare_benchmark_datasets.py --profile small --stage all
```

Run full download for baseline only:

```powershell
.\.venv\Scripts\python.exe .\scripts\prepare_benchmark_datasets.py --profile full --stage baseline
```

## Notes

- `profile=small` downloads dataset cards and selected sample-like files to validate pipeline wiring quickly.
- `profile=full` tries to download entire dataset snapshots and may require large disk/network.
- Some datasets are listed as `manual` when they require challenge-portal download or extra terms acceptance.
- Always verify per-dataset license before redistribution or packaging.
- Size numbers above are local snapshots and will change after additional downloads/extractions.
