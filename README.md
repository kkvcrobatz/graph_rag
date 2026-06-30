# Document GraphRAG Lab

An experimental Django-based document RAG system for learning and demonstrating
document ingestion, OCR-aware parsing, hybrid retrieval, local model
integration, and evaluation workflows.

> Personal learning project under active development. It is not a
> production-ready service.

## Why this repository exists

The project focuses on the engineering work around RAG rather than presenting a
single benchmark score:

- asynchronous-style ingestion jobs with observable status;
- adaptive chunking for PDF, HTML, Markdown, and plain text;
- OpenAI-compatible embedding and chat provider adapters;
- BM25, vector, graph, image, and RRF-based hybrid retrieval experiments;
- OCR and multimodal document failure analysis;
- reproducible benchmark profiles, snapshots, and regression comparisons.

Third-party datasets are not committed. See [SOURCES.md](SOURCES.md) for
official sources, licenses, citations, and redistribution notes.

## Architecture

```text
Upload/API
   |
   v
Document -> Ingestion Job -> Parse/OCR -> Chunks -> Embeddings
                                                |
                                                v
Query -> BM25 / Vector / Graph / Image retrievers -> RRF -> Answer
                                                |
                                                v
                         Evaluation reports and snapshot comparison
```

## Current status
- Django project skeleton created.
- Core apps created: `documents`, `ingestion`, `search`, `chat`, `jobs`.
- Base data models created: `Document`, `Chunk`, `ImageAsset`.
- Pluggable retriever interfaces created:
  - `BM25Retriever`
  - `VectorRetriever`
  - `GraphRetriever`
  - `ImageRetriever`
  - `HybridRetriever` (RRF fusion)
- Search endpoint created: `POST /api/search/query`.
- Embedding debug endpoint created: `POST /api/search/embed-debug`.
- Cost-control flags added to settings and `.env.example`.
- LangChain QA orchestrator scaffold added (retrieval + prompt + stub LLM).
- Document APIs added:
  - `POST /api/documents/upload`
  - `GET /api/documents/<id>`
- Ingestion job status API added:
  - `GET /api/jobs/ingestion/<job_id>`
- Chunking is auto-adaptive by detected file type:
  - HTML: structure-aware boundaries (headings/paragraph/list/code blocks)
  - Markdown: heading/code-fence-aware splitting
  - Plain text: paragraph/window strategy
- Chunk preview includes `section_title` metadata for retrieval/rerank features.

The repository also contains benchmark preparation and evaluation tooling for
DocVQA-family tasks, ChartQA, ParseBench, BEIR, and Vectara Open RAG Benchmark.
Dataset files must be downloaded separately.

## Evaluation snapshot

One small OCR smoke run used six documents and six queries (`top_k=5`):

- non-empty retrieval: 100%;
- answers containing a ground-truth string: 83.3%;
- timeout/error count: 0/0.

This is a pipeline smoke result, not a claim of general model accuracy. Exact
match and token-level F1 remain weak on this sample, and improving retrieval,
OCR, and answer evaluation is ongoing work.

## API quick test
1. Upload document:
   - `curl -X POST -F "file=@/abs/path/file.pdf" http://127.0.0.1:8000/api/documents/upload`
2. Run ingestion job now:
   - `curl -X POST http://127.0.0.1:8000/api/jobs/ingestion/1/run`
3. Read document:
   - `curl http://127.0.0.1:8000/api/documents/1`
4. Read ingestion job:
   - `curl http://127.0.0.1:8000/api/jobs/ingestion/1`
5. Preview chunks:
   - `curl http://127.0.0.1:8000/api/documents/1/chunks`
6. Verify Django -> local embedding server wiring:
   - `curl -X POST http://127.0.0.1:8000/api/search/embed-debug -H "Content-Type: application/json" -d "{\"text\":\"hello world\"}"`

Validation checklist:
- see `validation_checklist.md` for API flow, chunk quality, and tier-based acceptance gates.

Test-only controls:
- `POST /api/jobs/test/reset`: clears test data and uploaded source files.
- `POST /api/jobs/test/hard-reset`: clears test data and resets SQLite ID sequences.
- `hard-reset` is strictly for local test reproducibility and must be removed or disabled before pre-release/production.

## Run locally
1. Create and activate virtual environment.
2. Install dependencies:
   - `pip install -r requirements.txt`
3. Set env file:
   - copy `.env.example` to `.env`
4. Run migrations:
   - `python manage.py makemigrations`
   - `python manage.py migrate`
5. Start server:
   - `python manage.py runserver`

## Prepare benchmark data

Review [SOURCES.md](SOURCES.md) before downloading any dataset. Preparation
scripts write downloaded and generated artifacts only to ignored paths:

```powershell
python scripts/prepare_benchmark_datasets.py
python scripts/generate_cuda_test_pdfs.py
python scripts/run_all_tier_eval.py --help
```

Do not force-add dataset payloads to Git. Commit configuration, preparation
code, and aggregate sample reports instead.

## Security and publication notes

- Never commit `.env`, API keys, local database files, uploaded documents, or
  model weights.
- `.env.example` contains placeholders only.
- Test reset endpoints are local-development controls and must remain disabled
  in any shared deployment.
- The MIT license covers original code in this repository, not third-party
  datasets or copied upstream assets.

## Notes
- Retriever implementations are placeholders; backend integrations are TODO.
- Embedding endpoint can be switched via env only (no code changes):
  - `EMBEDDING_TARGET=windows_local`
  - `EMBEDDING_TARGET=docker_ubuntu`

Embedding config keys:
- `EMBEDDING_MODEL`
- `EMBEDDING_API_KEY`
- `EMBEDDING_TIMEOUT_SECONDS`
- `EMBEDDING_BASE_URL_WINDOWS` (default `http://127.0.0.1:8080`)
- `EMBEDDING_BASE_URL_DOCKER` (default `http://127.0.0.1:18080`)

Notes:
- `EMBEDDING_MODEL` is optional for llama.cpp deployments where server already binds one model.

Hybrid retrieval tuning keys:
- `HYBRID_RRF_K` (default `60`)
- `HYBRID_SECTION_TITLE_BOOST` (default `0.15`)

Provider implementation:
- `src/apps/common/providers/embedding.py`
- `src/apps/common/providers/chat.py`

## API compatibility and provider adapter
- This project uses an OpenAI-compatible HTTP interface for both embedding and chat.
- OpenAI-compatible here means API contract compatibility (endpoint path + JSON schema + auth header), not model-family identity.
- Our code wraps providers behind adapter classes:
  - Embedding adapter: `OpenAICompatibleEmbeddingProvider`
  - Chat adapter: `OpenAICompatibleChatProvider`
- As long as a vendor supports compatible endpoints, you can switch by env only.

Expected endpoints:
- Embedding: `POST {BASE_URL}/v1/embeddings`
- Chat: `POST {BASE_URL}/v1/chat/completions`

Auth behavior:
- If `EMBEDDING_API_KEY` is set, request header includes `Authorization: Bearer <key>`.
- If `LLM_API_KEY` is set, request header includes `Authorization: Bearer <key>`.
- If key is empty (typical for localhost llama.cpp), auth header is omitted.

## Optional: Docker workspace for llama.cpp (Ubuntu)
Prepared files:
- `Dockerfile.llamacpp`
- `docker-compose.llamacpp.yml`

Docker OS selection notes:
- Container OS/base image is defined in `Dockerfile.llamacpp` via `FROM ...`.
- `docker compose build` does not choose Ubuntu by a runtime flag; it builds whatever base image Dockerfile declares.
- To change OS family, modify `FROM` in Dockerfile, then rebuild image.

Build and start container when you are ready:
- `docker compose -f docker-compose.llamacpp.yml build`
- `docker compose -f docker-compose.llamacpp.yml up -d`
- `docker exec -it llamacpp-dev bash`

Inside container, compile later (example):
- `cmake -S . -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release`
- `cmake --build build -j`

Run embedding-focused llama-server (OpenAI-compatible endpoint):
1. Put GGUF model under `docker_data/models` (example: `docker_data/models/bge-m3.gguf`)
2. Enter container:
   - `docker exec -it llamacpp-dev bash`
3. Start server:
   - `chmod +x /workspace/scripts/run_llama_server_embedding.sh`
   - `MODEL_PATH=/models/bge-m3.gguf /workspace/scripts/run_llama_server_embedding.sh`

Host access:
- `http://localhost:18080`

HTTP/HTTPS notes:
- Local same-host development (`127.0.0.1`) can use HTTP safely enough for MVP.
- Production or cross-host traffic should use HTTPS/TLS (typically via reverse proxy).

## Recommended now: Ubuntu/WSL + Docker path
1. Build and start container:
   - `docker compose -f docker-compose.llamacpp.yml build`
   - `docker compose -f docker-compose.llamacpp.yml up -d`
2. Enter container:
   - `docker exec -it llamacpp-dev bash`
3. Build llama.cpp (inside container):
   - `cmake -S . -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release`
   - `cmake --build build -j`
4. Put embedding GGUF under `docker_data/models` on host.
5. Start embedding server in container:
   - `chmod +x /workspace/scripts/run_llama_server_embedding.sh`
   - `MODEL_PATH=/models/<your-embedding-model>.gguf /workspace/scripts/run_llama_server_embedding.sh`
6. In Django `.env`, switch to Docker endpoint:
   - `EMBEDDING_TARGET=docker_ubuntu`
   - `EMBEDDING_BASE_URL_DOCKER=http://127.0.0.1:18080`
