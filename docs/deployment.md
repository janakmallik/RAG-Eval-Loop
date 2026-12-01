# Deployment

Frozen as `deployment_v1` on 2026-12-01.

---

## What this is

`docker compose up` starts two services:

- **`qdrant`** — official Qdrant container, holds the vector index
- **`api`** — FastAPI service exposing `POST /query` and `GET /health`

The `api` service is **self-bootstrapping**: on first boot it chunks the corpus, embeds 1,423 chunks (CPU), indexes them into Qdrant, then starts serving. Subsequent boots skip chunking + embedding if artifacts exist.

## Quick start

```bash
# 1. Put the DeepSeek key in .env (see docs/setup.md)
test -f .env || echo "DEEPSEEK_API_KEY=sk-..." > .env

# 2. Start
docker compose up

# 3. Wait ~2–3 minutes for first-boot embed (look for "[entrypoint] starting API...")

# 4. Test
curl -s http://localhost:8000/health
curl -s -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"q":"How do you declare a dependency using Depends?"}' | python3 -m json.tool
```

## Endpoints

### `GET /health`

```json
{
  "status": "ok",
  "qdrant": "ok",
  "qdrant_points": 1423,
  "generator": "loaded"
}
```

Returns `degraded` if Qdrant is unreachable. `qdrant_points` should be 1,423 after first boot.

### `POST /query`

Request:
```json
{"q": "How do you declare a dependency using Depends?", "k_final": 5, "rerank": true}
```

Response:
```json
{
  "answer": "To declare a dependency, use `Depends` with a new parameter...",
  "citations": ["fastapi_01150_tutorial_dependencies_index__a2c6107d_0001", "..."],
  "retrieved_chunk_ids": ["..."],
  "abstained": false,
  "timings_ms": {"retrieve": 28000, "generate": 4500, "total": 32500}
}
```

## CPU-only trade-off

The Docker image is **CPU-only**. On a modern CPU:
- BGE-M3 embedding of a query: ~200 ms
- Reranker on 20 candidates: ~500 ms
- Generation (DeepSeek API): ~3–5 s
- **Total per query: ~25–35 s**

On the developer's RTX 4050 (local, not Docker), the same query is ~0.5 s. **The deployed version is ~50× slower.**

**Why CPU for Docker:**

1. **Reproducibility** — works on any machine with Docker, no nvidia-container-toolkit needed
2. **Image size** — ~700 MB vs ~8 GB for CUDA
3. **Build reliability** — no SSL-failure risk on multi-GB CUDA wheel downloads

**Why not GPU Docker:**

- Requires `nvidia-container-toolkit` on the host (extra setup)
- CUDA base image is 4–5 GB (slow build, big registry footprint)
- Same SSL failures we hit installing torch locally

**GPU deployment is Project 5's job** (High-Performance Inference Gateway). That project will serve a proper vLLM instance — proper GPU serving belongs there, not here. Project 1 is the "does the RAG pipeline work" project; Project 5 is the "serve it fast" project.

## Why not docker-compose Phoenix

Tracing is **off by default** (`TRACING_ENABLED` not set in `docker-compose.yml`). If you want tracing in the deployed service:

```yaml
# Add to docker-compose.yml
  phoenix:
    image: arizephoenix/phoenix:latest
    ports:
      - "6006:6006"
      - "4317:4317"
    environment:
      - PHOENIX_ENABLE_AUTH=false

# In api service:
    environment:
      - TRACING_ENABLED=1
      - PHOENIX_COLLECTOR_ENDPOINT=http://phoenix:6006
```

Kept out of the default compose file so `docker compose up` doesn't burn resources on a feature that isn't needed to serve requests.

## Not in scope for this deployment

- **HTTPS/TLS** — no reverse proxy (nginx, traefik). Out of scope for Project 1.
- **Authentication** — no auth on `/query`. Anyone who can reach port 8000 can spend your DeepSeek credits.
- **Rate limiting** — Project 3's job (Guardrail + Routing Gateway).
- **Streaming responses** — `/query` returns the full answer, no SSE.
- **Horizontal scaling** — single `api` container. The retrieval pipeline is not stateless (Qdrant is), but generation calls to DeepSeek are. Would work behind a load balancer but not stress-tested.
- **Persistence for embeddings** — `corpus/embeddings.npy` lives in the container's ephemeral filesystem. Container restart re-embeds (~2 min). Would persist via volume mount in production.

## First-boot timing

| Step | Time (CPU) |
|---|---|
| Qdrant container startup | ~5 s |
| `python3 src/chunk.py` | ~10 s |
| `python3 src/embed.py` (1,423 chunks) | ~2 min |
| Uvicorn start | ~2 s |
| **First request served** | **~2.5 min after `docker compose up`** |

Health check has `start_period: 240s` (4 min) — Docker waits that long before declaring the container unhealthy. If first boot is slower on your machine, increase this.

## Known issues

1. **Container restart re-embeds** — no persistent volume for `corpus/embeddings.npy`. Fix: add `- app_cache:/app/corpus` in volumes, but that copies the full corpus into the container every boot. Trade-off.
2. **`corpus/discussions.jsonl` must exist** — the Dockerfile `COPY`s it. If you don't have it, the build fails. It's committed to the repo, so this should be fine.
3. **`.env` must exist** — `env_file: .env` in compose. If missing, container fails with `DEEPSEEK_API_KEY not found`. Documented in quick start.

## Reproduce

```bash
# From clean repo
git clone https://github.com/janakmallik/RAG-Eval-Loop.git
cd RAG-Eval-Loop
echo "DEEPSEEK_API_KEY=sk-your-key-here" > .env
docker compose up
# → wait ~2.5 min
curl -s -X POST localhost:8000/query -H "Content-Type: application/json" \
  -d '{"q":"How do you declare a dependency using Depends?"}'
```

## See also

- `Dockerfile` — build recipe
- `docker-compose.yml` — service composition
- `docker/entrypoint.sh` — bootstrap sequence
- `src/api.py` — FastAPI wrapper
- ADR-014 (planned) — CPU-only deployment decision