# OCR Rollout Plan (Minimal-Risk)

This plan is designed to add OCR capability without breaking the current ingestion pipeline.

## Goal

Enable OCR as an optional stage for document ingestion, then compare before/after metrics with the existing benchmark flow.

## Phase 1: Feature-Flagged OCR Hook

Add these environment variables:

- `OCR_ENABLED=0|1` (default `0`)
- `OCR_PROVIDER=` (e.g. `tesseract`, `paddleocr`, `azure_docint`, `gcp_vision`)
- `OCR_TIMEOUT_SECONDS=60`
- `OCR_LANGS=eng,chi_tra,chi_sim`

Behavior:

- If `OCR_ENABLED=0`: keep current behavior unchanged.
- If `OCR_ENABLED=1`: for image-only pages / low-text pages, call OCR provider and merge OCR text into extracted text.

## Phase 2: Provider Interface

Introduce an OCR adapter interface:

- `extract_text_from_image(image_bytes, metadata) -> OCRResult`

`OCRResult` fields:

- `text` (string)
- `confidence` (float, optional)
- `blocks` (optional structured spans/boxes)
- `provider` (string)
- `latency_ms` (int)

## Phase 3: Ingestion Integration Points

At ingestion time:

1. Parse file text layer first (existing flow).
2. For each page/chunk, if text is insufficient, call OCR adapter.
3. Merge OCR output into chunk content.
4. Store metadata:
   - `source_type` (`text_layer`, `ocr`, `hybrid`)
   - `ocr_provider`
   - `ocr_confidence` (if available)
5. Continue chunk embedding as usual.

## Phase 4: Evaluation Protocol

Before OCR:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile dev --with-judge --judge-max-samples 20
```

After OCR:

```powershell
$env:OCR_ENABLED="1"
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile dev --with-judge --judge-max-samples 20
```

Compare:

- `nonempty_retrieval_rate`
- `exact_match_rate`
- `avg_token_f1`
- `abstention_rate`
- `grounded_rate_heuristic`
- judge summary (`avg_correctness_score`, `hallucination_rate_judge`)

## Phase 5: Acceptance Gates

Recommended short-term gate:

- No regression on `timeout_count` / `error_count`
- `exact_match_rate` non-decreasing
- `avg_token_f1` improves on OCR-heavy samples
- `abstention_rate` does not spike unexpectedly

## Notes

- Keep OCR optional until performance/cost is understood.
- Add OCR-only sample set for noisy scans/rotated docs to measure real benefit.
- Keep current baseline/advanced/optional tier semantics unchanged during rollout.

