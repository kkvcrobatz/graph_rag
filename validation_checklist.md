# Ingestion Validation Checklist

## 0. Test Preconditions
1. Run migrations:
- `.\.venv\Scripts\python.exe manage.py makemigrations`
- `.\.venv\Scripts\python.exe manage.py migrate`
2. Start Django:
- `.\.venv\Scripts\python.exe manage.py runserver`
3. Confirm health:
- `GET http://127.0.0.1:8000/healthz`

## 1. API Flow Validation (Upload -> Job -> Chunks)
1. Upload one document (`POST /api/documents/upload`) and confirm:
- HTTP 201
- response has `document.id` and `ingestion_job.id`
2. Run job (`POST /api/jobs/ingestion/<job_id>/run`) and confirm:
- job status transitions to `done` (or explicit `failed` with reason)
3. Query chunks (`GET /api/documents/<id>/chunks`) and confirm:
- `chunk_count > 0`
- each chunk has `source_type`, `content`, `content_length`

## 2. Chunk Quality Metrics
1. Length distribution:
- target avg chunk length: `600-1400` chars
- too-short chunk ratio (`<150` chars): `<20%`
- too-long chunk ratio (`>2200` chars): `<5%`
2. Overlap continuity:
- adjacent chunks should share topic continuity (manual spot check of first 10 pairs)
3. Structural preservation:
- HTML: headings/list/code boundaries mostly preserved
- Markdown: heading/code-fence boundaries mostly preserved
4. Noise control:
- duplicated boilerplate/header/footer ratio should be low (manual check top 20 chunks)

## 3. Retrieval Readiness (Before Embedding)
1. Source traceability:
- each chunk maps to one `document_id`
- chunk text is reproducible from source file
2. Deterministic rerun:
- rerunning ingestion on same file keeps similar chunk count and boundaries
3. Failure handling:
- failed job records `error_message`
- job can be re-run after fix

## 4. Difficulty-tier Validation (Tier 1/2/3)
1. Tier 1 PDF (text-layer):
- no OCR required, chunk quality acceptable
2. Tier 2 PDF (mixed/partial scan):
- OCR path activated and non-empty extracted text
3. Tier 3 PDF (scan-heavy/diagram-heavy):
- OCR + VLM path planned/available
- optional LLM chunk refinement only for this tier

## 5. Acceptance Gate
Pass release candidate only when:
1. API flow pass rate = 100% on sample set
2. chunk length metrics within thresholds
3. no blocking errors in job execution
4. at least one sample per difficulty tier validated

