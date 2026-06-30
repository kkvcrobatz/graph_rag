# Hybrid Multimodal GraphRAG Technical Specification

## 1. Goal
Build a production-oriented Hybrid Multimodal GraphRAG system that:
- supports text and image knowledge retrieval,
- controls recurring LLM cost at query-time,
- preserves high answer quality with hybrid retrieval and graph context.

Primary design principle:
- do heavy understanding during ingestion,
- keep query-time lightweight,
- allow only final answer generation LLM call by default.

## 2. Scope
In scope:
- Document ingestion: PDF/Word/Markdown/Image.
- OCR, image captioning, chunking, embedding, indexing.
- Hybrid retrieval: BM25 + vector + graph traversal.
- Final answer generation with retrieved context.

Out of scope (for MVP):
- full agentic autonomous workflows,
- query-time graph community re-summarization by LLM,
- online model fine-tuning.

## 3. High-level Architecture
- Backend/API: Django.
- Orchestration: LangChain.
- Metadata store: PostgreSQL.
- Object storage: MinIO/S3-compatible.
- Vector store: Qdrant or pgvector.
- Keyword index: OpenSearch/Elasticsearch or LangChain BM25.
- Graph DB: Neo4j.
- Async jobs: Celery + Redis.

## 4. Data Flow
### 4.1 Ingestion flow
1. Upload source document.
2. Parse text layer.
3. Extract images/figures.
4. OCR on pages/images when needed.
5. Generate VLM captions for figures/diagrams.
6. Build chunks (text/table/figure/mixed).
7. Generate embeddings:
- text embedding for chunk/caption/OCR text,
- image embedding for image crops.
8. Build indexes:
- BM25 index,
- vector index,
- graph nodes/edges.
9. Persist metadata + references + caches.

### 4.2 Query flow
1. User query.
2. Query embedding.
3. Parallel retrieval:
- BM25 search,
- vector search,
- graph retrieval,
- image-caption retrieval (optional).
4. Score fusion (RRF or normalized weighted fusion).
5. Rerank (optional, budget-dependent).
6. Context builder assembles top evidence.
7. Final LLM generates answer.

## 5. Cost-control Rules (Critical)
- Enable ingestion-time VLM/image understanding with caching.
- Enable ingestion-time graph summary/precompute when useful.
- Disable query-time Graphify LLM summarization by default.
- Keep final answer LLM as the main query-time generation cost.

Suggested flags:
- `GRAPHIFY_QUERY_LLM_SUMMARY=false`
- `GRAPHIFY_USE_PRECOMPUTED_SUMMARY=true`
- `GRAPHIFY_BUILD_TIME_VLM=true`
- `GRAPHIFY_BUILD_TIME_LLM_GRAPH=true` (optional for high-value docs)

## 6. Core Data Model
### 6.1 ImageAsset
- `id`
- `document_id`
- `image_path`
- `page_number`
- `ocr_text`
- `vlm_caption`
- `embedding_text_id`
- `embedding_image_id`
- `created_at`

### 6.2 Chunk
- `id`
- `document_id`
- `page_number`
- `chunk_type` (text/ocr/table/figure/mixed)
- `content`
- `source_type` (text_layer/page_ocr/image_ocr/vlm_caption/table_extract)
- `bbox` (nullable)
- `created_at`

### 6.3 Graph (Neo4j)
Recommended initial schema:
- `Document -CONTAINS-> Chunk`
- `Chunk -MENTIONS-> Entity`
- `Image -BELONGS_TO-> Document`
- `Chunk -SIMILAR_TO-> Chunk`
- `Entity -RELATED_TO-> Entity`

## 7. Retriever Interface
Pluggable retrievers:
- `BM25Retriever`
- `VectorRetriever`
- `GraphRetriever`
- `ImageRetriever`
- `HybridRetriever`

Fusion strategy:
- baseline: RRF,
- advanced: score normalization + weighted fusion + reranker.

## 8. Model Strategy
- Text embedding model must be identical for indexing and query encoding.
- Image embedding model separated from text embedding model.
- Final answer LLM can differ from embedding provider.
- Embedding service can be deployed independently from answer LLM.

Recommended baseline:
- Text embedding: `bge-m3` or `Qwen3-Embedding`.
- Image embedding: `CLIP` or `SigLIP`.
- Final LLM: Codex/GPT/Qwen class model.

Optional deployment mode:
- Run `llama.cpp` on Ubuntu/WSL as a dedicated embedding server.
- Use Django `EmbeddingProvider` over HTTP/API to call that service for:
  - ingestion embedding generation,
  - query-time vectorization.
- Keep final answer generation on a stronger remote LLM API.

### 8.1 OpenAI-compatible contract
This system integrates model vendors through an OpenAI-compatible API contract.

Contract expectations:
1. Endpoint availability:
- `POST /v1/embeddings`
- `POST /v1/chat/completions`
2. Request schema compatibility (JSON fields such as `model`, `input`, `messages`).
3. Response schema compatibility (embedding from `data[0].embedding`, answer from `choices[0].message.content`).
4. Authorization compatibility (`Authorization: Bearer <API_KEY>` when key is configured).

Notes:
- OpenAI-compatible is an interface standard, not a specific model implementation.
- If a provider differs in payload/response shape, add/adjust a provider adapter layer instead of changing business logic.

### 8.2 Provider adapter pattern
Use provider adapters to isolate vendor differences:
- `EmbeddingProvider` adapter for vectorization.
- `ChatProvider` adapter for final answer generation.

Benefits:
1. Keep retrieval and orchestration code vendor-agnostic.
2. Switch providers by environment variables.
3. Reduce migration risk when changing model vendors.

Optional future path (Windows native GPU hardening):
- Keep as non-blocking fallback path, not current default.
- Goal: build `llama-cpp-python` with CUDA on Windows.
- Typical checks:
  - Visual Studio C++ workload + MSBuild availability,
  - CUDA Toolkit + VS integration/toolset binding,
  - Windows long-path + permission hygiene,
  - UTF-8/source encoding issues in transitive build targets.
- Recommendation: use only when Windows-native deployment is mandatory.

## 9. Non-functional Requirements
- Performance: parallel retrieval and async ingestion.
- Reliability: job retries, idempotent ingestion steps.
- Observability: per-stage latency + retrieval hit metrics.
- Security: document access control + API key isolation.
- Scalability: decouple ingestion workers from API runtime.

### 9.1 Local transport security policy
- Same-host local development path (Django -> localhost llama.cpp) may use HTTP.
- Any cross-host, shared-network, or production traffic must use HTTPS/TLS.
- Recommended production pattern: terminate TLS at reverse proxy and route internally to model services.

### 9.2 Container base image policy
- Runtime OS family is determined by Dockerfile `FROM` declaration.
- `docker compose build` follows Dockerfile base image; no separate compose build flag selects Ubuntu.
- Changing base OS requires Dockerfile update and image rebuild.

## 10. MVP Acceptance Criteria
- Upload and parse PDF/Markdown successfully.
- Build chunk + text embeddings + BM25 index.
- Return hybrid retrieval results with source citations.
- Final LLM answer references retrieved evidence.
- No query-time Graphify LLM summarization call in default path.

## 11. Risks and Mitigations
- OCR quality variance: keep text-layer priority + OCR fallback.
- Image-text mismatch: store OCR + caption + nearby text jointly.
- Cost spikes: enforce cache and disable runtime summarization.
- Retrieval drift: add reranker and retrieval QA set.

## 12. Progressive Ingestion Upgrade Path
Phase-based rollout for increasingly complex documents:

1. Phase A (MVP, low complexity docs):
- Input focus: plain text, markdown, simple HTML, text-layer PDFs.
- Pipeline: parser + rule-based chunking + text embedding.
- No OCR, no VLM, no LLM chunking.

2. Phase B (medium complexity docs):
- Input focus: scanned PDFs, mixed text-image pages.
- Add: OCR for page/image text extraction.
- Keep chunking mostly rule-based with source tracking.

### PDF extractor module options
Baseline (MVP-friendly):
- `pypdf`: lightweight text-layer extraction for selectable-text PDFs.

Richer extraction:
- `pdfplumber`: better table/layout access and debugging ergonomics.
- `PyMuPDF (fitz)`: fast extraction plus image/block coordinate utilities.

Scanned PDF / OCR path:
- `PaddleOCR` (recommended open-source quality path),
- `pytesseract`/`tesseract` (basic fallback),
- cloud OCR services for highest stability/ops overhead tradeoff.

3. Phase C (high complexity docs):
- Input focus: diagram-heavy PDFs, table-heavy docs, mixed layouts.
- Add: VLM captioning for figures/diagrams and richer image metadata.
- Add image embedding path and multimodal retrieval weighting.

4. Phase D (expert mode / expensive path):
- Input focus: hardest PDFs and knowledge-dense technical manuals.
- Add selective LLM-assisted chunk refinement:
  - semantic boundary correction,
  - section-aware merge/split,
  - optional summary chunks.
- Apply only to high-value docs or failed-quality cases.

## 13. PDF Difficulty Tiers
Use document difficulty to route ingestion strategy:

1. Tier 1 (easy):
- mostly selectable text, stable layout.
- strategy: text-layer extraction + standard chunking.

2. Tier 2 (moderate):
- partial scans, noisy layout, mixed figure/text.
- strategy: Tier 1 + OCR fallback + layout-aware chunk boundaries.

3. Tier 3 (hard):
- full scans, dense formulas/tables/figures, weak structure.
- strategy: Tier 2 + VLM caption + optional LLM chunk refinement.
