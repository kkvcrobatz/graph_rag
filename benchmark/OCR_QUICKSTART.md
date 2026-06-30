# OCR Quickstart

This is the minimal Tesseract OCR path for before/after evaluation.

## 1. Snapshot Current Scores

```powershell
.\.venv\Scripts\python.exe .\scripts\snapshot_eval_results.py --tag pre_ocr_20260524_01
```

## 2. Install Minimal Python Dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install pytesseract pillow pymupdf
```

You also need the Tesseract executable installed on Windows. If it is not on `PATH`, set:

```powershell
$env:TESSERACT_CMD="C:\Program Files\Tesseract-OCR\tesseract.exe"
```

Optional language setting:

```powershell
$env:OCR_LANGS="eng"
```

For Traditional Chinese, install the Tesseract language data first, then use:

```powershell
$env:OCR_LANGS="eng+chi_tra"
```

## 3. OCR Smoke Test

```powershell
.\.venv\Scripts\python.exe .\scripts\ocr_smoke_test.py path\to\sample.pdf --max-pages 2 --out benchmark\_tier_eval\ocr_smoke_report.json
```

## 4. Run Post-OCR Evaluation

Once OCR is wired into ingestion, run the same eval and snapshot:

```powershell
$env:OCR_ENABLED="1"
.\.venv\Scripts\python.exe .\scripts\run_all_tier_eval.py --profile dev --with-judge --judge-max-samples 20
.\.venv\Scripts\python.exe .\scripts\snapshot_eval_results.py --tag post_ocr_20260524_01
```

## 5. Compare Snapshots

```powershell
.\.venv\Scripts\python.exe .\scripts\compare_eval_snapshots.py --before pre_ocr_20260524_01 --after post_ocr_20260524_01 --out benchmark\_tier_eval\snapshots\ocr_compare_20260524_01.json
```

