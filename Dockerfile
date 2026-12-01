# CPU-only deployment image for RAG-Eval-Loop.
#
# Why CPU: reproducible, no nvidia-container-toolkit needed, ~700 MB image.
# Trade-off: ~30s/query instead of 0.1s. Documented in docs/deployment.md.
# GPU deployment belongs to Project 5 (High-Performance Inference Gateway).

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HUB_DISABLE_PROGRESS_BARS=1

WORKDIR /app
ENV OMP_NUM_THREADS=16
ENV MKL_NUM_THREADS=16
ENV OPENBLAS_NUM_THREADS=16
ENV TOKENIZERS_PARALLELISM=false

# System deps: curl for healthcheck, git for potential pip VCS deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# CPU-only torch first (200 MB, no CUDA sub-wheels)
RUN pip install --upgrade pip && \
    pip install torch --index-url https://download.pytorch.org/whl/cpu

# Rest of the deps
RUN pip install \
    FlagEmbedding \
    qdrant-client \
    rank_bm25 \
    sentence-transformers \
    tiktoken \
    pyyaml \
    fastapi \
    uvicorn[standard] \
    python-dotenv

# Copy source (chunks.jsonl is generated in entrypoint — not copied from host)
COPY src/ ./src/
COPY golden_set/ ./golden_set/
COPY eval/ci_thresholds.yaml ./eval/ci_thresholds.yaml

# Copy the chunker + embedder run at first boot
COPY corpus/discussions.jsonl ./corpus/discussions.jsonl
COPY corpus/fastapi-docs-0.115.0/ ./corpus/fastapi-docs-0.115.0/
COPY corpus/fastapi-docs-0.165.0/ ./corpus/fastapi-docs-0.165.0/

# Copy entrypoint
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

ENTRYPOINT ["/entrypoint.sh"]