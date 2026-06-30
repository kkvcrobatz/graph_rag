# llama.cpp Setup Notes

Last updated: 2026-05-28

This document records the llama.cpp-related decisions, setup steps, issues, and current role in this project.

## Current Role In This Project

llama.cpp is currently used as the **local GPU embedding server**.

It is not currently used as the final answer generation model.

Current split:

```text
Embedding model:
  local llama.cpp server
  Qwen3-Embedding GGUF model
  OpenAI-compatible /v1/embeddings endpoint

Answer model:
  remote LLM provider
  MiniMax API
  OpenAI-compatible chat endpoint or provider adapter
```

The Django app connects to llama.cpp through an OpenAI-compatible HTTP API.

In practice:

```text
Django embedding provider
  -> http://127.0.0.1:18080/v1/embeddings
  -> llama.cpp server in Docker
  -> Qwen3 embedding GGUF model
  -> returns 4096-dimensional embedding vector
```

## Why llama.cpp Was Added

The project needs embeddings for RAG retrieval.

The goals were:

1. Avoid paying for every embedding request during local development.
2. Use the RTX 5070 Ti GPU locally.
3. Keep the embedding service OpenAI-compatible.
4. Allow switching between local and remote embedding providers.
5. Keep the answer model separate from the embedding model.

llama.cpp is a good fit because:

- it can run GGUF models locally
- it supports CUDA acceleration
- it provides an HTTP server
- it supports an OpenAI-compatible embeddings endpoint
- it is easy to run inside Docker/Ubuntu compared with native Windows CUDA builds

## Initial Windows Attempt

The first attempt was to install `llama-cpp-python` directly in the Windows virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install --no-cache-dir llama-cpp-python
```

This failed.

### Failure Mode 1: MSVC Build Failure

The initial build attempted to compile from source using Visual Studio 2022 and CMake.

Observed issues:

- long compile time
- MSVC warnings
- codepage/Unicode warnings
- build eventually failed inside llama.cpp vendor code

This made native Windows compilation unreliable and slow.

### Failure Mode 2: CUDA Toolset Issue

A later attempt detected CUDA Toolkit 12.1:

```text
Found CUDAToolkit: C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v12.1/include
```

But failed with:

```text
No CUDA toolset found.
```

Important point:

CUDA 12.1 itself was not necessarily too old for the embedding model. The issue was Windows build/toolchain integration.

Native Windows CUDA builds require the correct combination of:

- CUDA Toolkit
- Visual Studio CUDA integration
- compatible MSVC version
- CMake generator/toolset
- Python build environment

Because this path was slow and fragile, we intentionally moved GPU llama.cpp work to Docker/Ubuntu.

## Decision: Use Docker/Ubuntu For llama.cpp

The project moved to a Docker-based llama.cpp setup.

Reason:

```text
Windows native build:
  fragile
  slow
  compiler/toolset issues

Docker/Ubuntu build:
  cleaner CUDA environment
  easier to reproduce
  avoids Windows llama-cpp-python build pain
```

This also keeps the Python/Django app separate from the native C++/CUDA build.

## Docker Startup Issue

The first Docker Compose build failed with:

```text
error during connect:
Head "http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/_ping":
open //./pipe/dockerDesktopLinuxEngine:
The system cannot find the file specified.
```

Meaning:

Docker Desktop's Linux engine was not running.

Fix:

1. Start Docker Desktop.
2. Make sure Linux containers are enabled.
3. Re-run Docker Compose.

## Docker Compose Setup

The project uses:

```powershell
docker compose -f docker-compose.llamacpp.yml up -d
```

The container name used during the setup:

```text
llamacpp-dev
```

To enter the container:

```powershell
docker exec -it llamacpp-dev bash
```

Inside the container, the llama.cpp source directory is:

```text
/workspace/llama.cpp
```

The host model directory is mounted into the container as:

```text
/models
```

On Windows, the model directory is:

```text
E:\Kyle\Workspace\graph_rag\models
```

Inside Docker, model files should appear under:

```bash
find /models -maxdepth 2 -type f -name "*.gguf"
```

Confirmed model files:

```text
/models/Qwen3-Embedding-8B-Q6_K.gguf
/models/Qwen3-Embedding-8B-Q8_0.gguf
```

## Docker Image Base OS

Docker uses Ubuntu because the Docker image/base image specifies it.

The operating system is not chosen by `docker compose` alone. It comes from the `FROM ...` line in the Dockerfile.

Typical pattern:

```dockerfile
FROM nvidia/cuda:12.4.1-devel-ubuntu22.04
```

Meaning:

- CUDA development image
- Ubuntu 22.04 base
- includes CUDA toolchain for compiling CUDA code

Docker Compose usually controls:

- build context
- ports
- volumes
- container name
- GPU access
- command

The Dockerfile controls:

- base OS
- installed packages
- build environment
- source checkout/build steps

## llama.cpp CUDA Build

Inside the container:

```bash
cd /workspace/llama.cpp
cmake -S . -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
```

The successful CMake configure detected:

```text
Found CUDAToolkit: /usr/local/cuda/include
CUDA compiler identification is NVIDIA 12.4.131
Including CUDA backend
```

The successful build produced:

```text
[100%] Built target test-chat
```

The server binary was found at:

```text
/workspace/llama.cpp/build/bin/llama-server
```

Later, to avoid losing build outputs between container recreations, the build output was moved/mounted to:

```text
/workspace/build-out/bin/llama-server
```

Current preferred server binary path:

```text
/workspace/build-out/bin/llama-server
```

## OpenSSL Warning

During CMake configure, this warning appeared:

```text
Could NOT find OpenSSL
OpenSSL not found, HTTPS support disabled
```

Meaning:

- llama.cpp server can still run over HTTP.
- HTTPS support inside the llama.cpp server is disabled.

This is acceptable for the current setup because the service is local-only:

```text
Windows app -> localhost -> Docker port -> llama.cpp
```

Current local connection does not need HTTPS.

If exposing llama.cpp outside localhost, use one of:

1. reverse proxy with HTTPS
2. VPN/tunnel with TLS
3. provider-hosted HTTPS API
4. secure internal network controls

Do not expose the raw local llama.cpp HTTP server publicly.

## Starting llama.cpp Server

Inside the container:

```bash
/workspace/build-out/bin/llama-server \
  -m /models/Qwen3-Embedding-8B-Q8_0.gguf \
  --embeddings \
  --host 0.0.0.0 \
  --port 8080 \
  -ngl 999 \
  -c 4096
```

Important flags:

```text
-m
  model path

--embeddings
  enable embedding endpoint

--host 0.0.0.0
  listen inside container on all interfaces

--port 8080
  container-side port

-ngl 999
  offload as many layers as possible to GPU

-c 4096
  context size
```

Docker maps the container's `8080` to Windows host port `18080`.

So from Windows:

```text
http://127.0.0.1:18080
```

Inside Docker:

```text
http://127.0.0.1:8080
```

## Health Check

From Windows PowerShell:

```powershell
curl.exe http://127.0.0.1:18080/health
```

While loading:

```json
{
  "error": {
    "message": "Loading model",
    "type": "unavailable_error",
    "code": 503
  }
}
```

After loaded:

```json
{
  "status": "ok"
}
```

The model can take time to load. A 503 during load is normal.

## Embedding Test

PowerShell quoting with `curl.exe --data-raw` caused JSON escaping problems.

The safer test method is to write JSON to a file first:

```powershell
Set-Content -Path .\embed_test.json -Encoding UTF8 -Value '{"input":"hello world"}'

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:18080/v1/embeddings" `
  -ContentType "application/json" `
  -InFile ".\embed_test.json"
```

To check vector dimension:

```powershell
$r = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:18080/v1/embeddings" `
  -ContentType "application/json" `
  -InFile ".\embed_test.json"

$r.data[0].embedding.Count
```

Expected result:

```text
4096
```

This confirmed Qwen3 embedding output dimension.

## Django Connection

The Django app connects to llama.cpp through the embedding provider.

Relevant environment variables:

```env
EMBEDDING_MODEL=
EMBEDDING_API_KEY=
EMBEDDING_TIMEOUT_SECONDS=30
EMBEDDING_BASE_URL_WINDOWS=http://127.0.0.1:8080
EMBEDDING_BASE_URL_DOCKER=http://127.0.0.1:18080
```

The names are slightly historical:

- `EMBEDDING_BASE_URL_DOCKER=http://127.0.0.1:18080` is the Windows host URL for the Docker-mapped llama.cpp server.
- `EMBEDDING_BASE_URL_WINDOWS=http://127.0.0.1:8080` would be useful if a Windows-native server were running directly on 8080.

The provider sends:

```text
POST {base_url}/v1/embeddings
```

The request body is OpenAI-compatible:

```json
{
  "input": "hello world",
  "model": "..."
}
```

If no API key is needed for local llama.cpp, `EMBEDDING_API_KEY` can be empty.

If using a remote provider, `EMBEDDING_API_KEY` is sent as an authorization header.

## Django Embed Debug Test

The project added a debug endpoint:

```text
POST /api/search/embed-debug
```

PowerShell test:

```powershell
Set-Content -Path .\embed_test.json -Encoding UTF8 -Value '{"text":"hello world"}'

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/search/embed-debug" `
  -ContentType "application/json" `
  -InFile ".\embed_test.json"
```

Expected output:

```text
text: hello world
embedding_dim: 4096
embedding_preview: [...]
```

This confirmed:

```text
Django -> embedding provider -> llama.cpp -> Qwen3 embedding -> Django
```

## Ingestion With Embeddings

After llama.cpp was running, ingestion jobs produced embedded chunks:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/jobs/ingestion/4/run
```

Expected job result:

```json
{
  "status": "done",
  "error_message": "chunk_count=3; embedded_count=3"
}
```

Chunk response includes:

```json
{
  "embedding_dim": 4096,
  "has_embedding": true
}
```

Meaning:

- chunk text was extracted
- chunk was sent to llama.cpp
- embedding was saved
- vector retrieval can use the chunk

## Model Files

The model used for embeddings came from Qwen3 Embedding GGUF files.

Available files discussed:

```text
Qwen3-Embedding-8B-Q4_K_M.gguf
Qwen3-Embedding-8B-Q5_0.gguf
Qwen3-Embedding-8B-Q5_K_M.gguf
Qwen3-Embedding-8B-Q6_K.gguf
Qwen3-Embedding-8B-Q8_0.gguf
Qwen3-Embedding-8B-f16.gguf
```

For RTX 5070 Ti with about 16 GB VRAM, the practical choices were:

```text
Q8_0:
  larger
  better quality
  about 8 GB model file

Q6_K:
  smaller
  likely faster/lower VRAM
  good quality compromise
```

Currently confirmed present:

```text
Qwen3-Embedding-8B-Q6_K.gguf
Qwen3-Embedding-8B-Q8_0.gguf
```

## Switching Models

A PowerShell helper script was added:

```powershell
.\scripts\switch-embed-model.ps1 -ModelFile "Qwen3-Embedding-8B-Q6_K.gguf"
```

Purpose:

1. Check container status.
2. Check model file exists in `/models`.
3. Stop existing llama-server process.
4. Start llama-server with the selected model.
5. Wait for `/health`.

An issue occurred because the model load could take longer than the script's health timeout.

A later improvement added/needed a configurable timeout such as:

```powershell
.\scripts\switch-embed-model.ps1 `
  -ModelFile "Qwen3-Embedding-8B-Q6_K.gguf" `
  -HealthTimeoutSec 420
```

If this parameter is unavailable, the script version may need to be updated or reloaded from disk.

## HTTPS vs HTTP

Current local setup uses HTTP:

```text
http://127.0.0.1:18080
```

This is acceptable because:

- traffic stays on localhost
- llama.cpp runs locally
- no public network exposure
- no API key is needed for the local server

Using HTTPS locally would add complexity:

- certificates
- reverse proxy
- trust configuration
- more failure modes

For local development, HTTP is fine.

For public or LAN exposure, use HTTPS through a reverse proxy instead of exposing llama.cpp directly.

## VPN Notes

Surfshark VPN does not normally matter for local llama.cpp calls because:

```text
127.0.0.1 traffic stays on the local machine
```

VPN can matter for:

- downloading model files
- downloading Docker images
- accessing Hugging Face
- accessing remote APIs

It should not affect:

- Django -> localhost llama.cpp embedding calls
- Windows -> Docker mapped localhost port

If a VPN changes routing aggressively, localhost should still work, but remote downloads may become faster or slower depending on region.

## Common Problems And Fixes

### Problem: `find /models` Shows No Model

Cause:

- Docker volume mount missing or wrong.
- Model was downloaded to the wrong host folder.
- Container was created before compose file was updated.

Fix:

1. Confirm files exist on Windows:

```text
E:\Kyle\Workspace\graph_rag\models
```

2. Recreate container:

```powershell
docker compose -f docker-compose.llamacpp.yml down
docker compose -f docker-compose.llamacpp.yml up -d
```

3. Check inside container:

```bash
find /models -maxdepth 2 -type f -name "*.gguf"
```

### Problem: `llama-server` Not Found

Possible paths:

```text
/workspace/llama.cpp/build/bin/llama-server
/workspace/build-out/bin/llama-server
```

If the container was recreated and build output was not mounted, the binary may need to be rebuilt.

Preferred long-term fix:

- keep build output in a mounted path
- or bake compiled llama.cpp into a Docker image

### Problem: Health Check Returns 503

This is normal while the model is loading.

Wait until:

```json
{"status":"ok"}
```

### Problem: PowerShell curl JSON Fails

PowerShell + `curl.exe` quoting can corrupt JSON.

Use `Set-Content` + `Invoke-RestMethod -InFile` instead.

### Problem: Local llama.cpp Embedding Works But Django Fails

Check:

1. Django `.env` base URL.
2. llama.cpp `/health`.
3. `/v1/embeddings` direct call.
4. Django server restart after changing env vars.
5. `EMBEDDING_TARGET` if configured.

## Current Architecture

```mermaid
flowchart LR
    A["Django ingestion/search"] --> B["Embedding Provider"]
    B --> C["OpenAI-compatible HTTP"]
    C --> D["localhost:18080"]
    D --> E["Docker port mapping"]
    E --> F["llama.cpp server :8080"]
    F --> G["Qwen3 Embedding GGUF"]
    G --> F
    F --> B
    B --> H["Chunk.embedding in SQLite"]
```

## Relationship To Provider Adapters

The project uses a provider adapter pattern.

For embeddings:

```text
EmbeddingProvider
  -> OpenAI-compatible embedding API
  -> llama.cpp or remote provider
```

For LLM answers:

```text
LLMProvider
  -> OpenAI-compatible chat API or provider-specific adapter
  -> MiniMax currently
```

llama.cpp can participate because it exposes an OpenAI-compatible endpoint.

This means the Django app does not need to know that the embedding model is a GGUF file. It only knows:

```text
POST /v1/embeddings
```

## Current Limitations

The llama.cpp setup is working, but still development-oriented.

Limitations:

1. Server startup is manual or script-based.
2. Model switching requires restarting llama-server.
3. Build output can disappear if not mounted or baked into image.
4. Health timeout needs to be long enough for large models.
5. No automatic service supervision.
6. No production auth/security around llama.cpp.
7. No embedding batch optimization yet.
8. No vector index yet, so embeddings are generated but search is still brute-force.

## Recommended Next Improvements

### 1. Make llama.cpp Startup Repeatable

Add a reliable script or compose service command that starts:

```text
llama-server with selected model
```

Avoid requiring manual `docker exec` for normal use.

### 2. Bake Or Mount Build Output

Choose one:

```text
Option A:
  bake compiled llama.cpp into Docker image

Option B:
  keep /workspace/build-out mounted persistently
```

Option A is cleaner for repeatability.
Option B is easier during active development.

### 3. Add Model Switching To UI Or Admin Tools

Useful for local testing:

- Q8_0 for quality
- Q6_K for speed
- maybe Q4_K_M for stress testing

This does not need to be a production feature.

### 4. Record Embedding Model Version

Add metadata so chunks know which model generated their embedding:

```text
embedding_model
embedding_provider
embedding_created_at
embedding_dim
```

This matters because if the model changes from Q8_0 to Q6_K, old vectors and new vectors may not be directly comparable in quality, even if dimensions match.

### 5. Add Vector Index

llama.cpp solves embedding generation, but not vector search scalability.

The next retrieval improvement should be:

- FAISS
- Qdrant
- pgvector
- another vector index

## Practical Commands

### Start Container

```powershell
docker compose -f docker-compose.llamacpp.yml up -d
```

### Enter Container

```powershell
docker exec -it llamacpp-dev bash
```

### Check Models

```bash
find /models -maxdepth 2 -type f -name "*.gguf"
```

### Start Server With Q8

```bash
/workspace/build-out/bin/llama-server \
  -m /models/Qwen3-Embedding-8B-Q8_0.gguf \
  --embeddings \
  --host 0.0.0.0 \
  --port 8080 \
  -ngl 999 \
  -c 4096
```

### Start Server With Q6

```bash
/workspace/build-out/bin/llama-server \
  -m /models/Qwen3-Embedding-8B-Q6_K.gguf \
  --embeddings \
  --host 0.0.0.0 \
  --port 8080 \
  -ngl 999 \
  -c 4096
```

### Windows Health Check

```powershell
curl.exe http://127.0.0.1:18080/health
```

### Windows Embedding Test

```powershell
Set-Content -Path .\embed_test.json -Encoding UTF8 -Value '{"input":"hello world"}'

$r = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:18080/v1/embeddings" `
  -ContentType "application/json" `
  -InFile ".\embed_test.json"

$r.data[0].embedding.Count
```

Expected:

```text
4096
```

### Django Embedding Debug

```powershell
Set-Content -Path .\embed_test.json -Encoding UTF8 -Value '{"text":"hello world"}'

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/search/embed-debug" `
  -ContentType "application/json" `
  -InFile ".\embed_test.json"
```

## Bottom Line

llama.cpp is now part of the project as the local embedding runtime.

Current state:

```text
Working:
  Docker/Ubuntu CUDA llama.cpp build
  Qwen3 GGUF embedding model
  local /v1/embeddings endpoint
  Django embedding provider integration
  4096-dimensional chunk embeddings

Not yet production-ready:
  service management
  model switching UX
  vector indexing
  embedding model metadata/versioning
```

The next best llama.cpp-related improvement is to make server startup and model switching fully repeatable, then pair the generated embeddings with a real vector index.

