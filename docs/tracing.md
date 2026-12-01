# Tracing — Design Reference

Frozen as `tracing_v1` on 2026-12-01.

---

## Goal

Every retrieval and generation call emits an OpenTelemetry span. Spans are captured by **Arize Phoenix** (self-hosted, single container). Tracing is **off by default** — enabled only when explicitly requested. The CI gate does not require a running Phoenix instance.

---

## Why Phoenix over Langfuse

| Aspect | Phoenix | Langfuse (self-hosted v3) |
|---|---|---|
| Docker services | 1 container | 7 services (web, worker, ClickHouse, MinIO, Redis, Postgres, AI Gateway) |
| Disk footprint | ~500 MB | ~980 MB |
| Setup time | 1 `docker run` | Compose file + env wiring + init |
| Auth | None needed locally | User accounts required |
| OTel support | Native | Via OTLP ingestion |

For a portfolio project where **tracing is a means to an end** (trace evidence for failure stories), a single-container Phoenix is the right choice. Langfuse's feature advantage (session tracking, cost analytics, score management) is not needed here.

**Trade-off:** Phoenix's UI is simpler than Langfuse's. If the project later needs dashboards, cost-per-session analytics, or multi-user access, migrate to Langfuse. Migration cost is low — the OTel instrumentation is vendor-neutral.

---

## Env-gated design

`src/tracing.py`:

```python
def init_tracing():
    if os.environ.get("TRACING_ENABLED", "0") != "1":
        return None
    _load_env_endpoint()  # reads PHOENIX_COLLECTOR_ENDPOINT from .env
    from phoenix.otel import register

    register(project_name="rag-eval-loop", set_global_tracer_provider=True)
    ...
```

**Why off by default:**

1. **CI gate doesn't need it.** The pre-push hook runs `--retrieval-only`; if tracing were on, every push would need Phoenix running locally. Gate becomes unusable when Phoenix is down.
2. **No accidental tracing during batch eval.** `python3 eval/generate.py` runs 15 generation calls — that's fine for eval, but flooding Phoenix with 15 traces during an unrelated debug session is noise. Opt-in is cleaner.
3. **No prompt/completion leakage risk.** If the tracing ever captures full prompts (deferred — see "Known limitations"), off-by-default means they're only captured when you're actively inspecting them.

---

## What gets traced

Two spans currently. Parent-child relationship:

```
generate (root)
├── attributes: query, k_chunks, chunks.count, citations.count, abstained, answer.len
└── retrieve (child)
    ├── attributes: query, k_final, rerank, chunks.dense, chunks.sparse, chunks.fused, chunks.final
    └── attributes: chunk_ids.final (comma-separated chunk_id list)
```

**`generate`** captures: how many chunks were retrieved, how many citations the LLM produced, whether it abstained, answer length. This is enough to debug "the answer was wrong" — you can see whether retrieval returned enough chunks, whether the LLM cited anything, whether it abstained.

**`retrieve`** captures: dense/sparse/fused/final counts + the final chunk_id list. This is enough to debug "the wrong chunks were returned" — compare `chunk_ids.final` against the golden set's `supporting_chunk_ids`.

**Missing:** the actual answer text, the actual prompt, the actual LLM response body. Capturing those requires an LLM-specific span (OpenInference `OpenAI` instrumentation or a custom span around the DeepSeek call). Deferred — see "Known limitations".

---

## How to use it

**Off (default):**
```bash
python3 src/generate.py "How do you declare a dependency?"
```

**On:**
```bash
TRACING_ENABLED=1 python3 src/generate.py "How do you declare a dependency?"
```

Then open `http://localhost:6006` → project `rag-eval-loop` → click the trace.

**Fetch traces as JSON (for offline analysis or committing as evidence):**
```bash
curl -s "http://localhost:6006/v1/projects/UHJvamVjdDoy/spans" | python3 -m json.tool > docs/traces/trace-example.json
```

`UHJvamVjdDoy` is the base64-encoded project ID for `rag-eval-loop`. Retrieve dynamically via:
```bash
curl -s "http://localhost:6006/v1/projects" | python3 -c "import json,sys; d=json.load(sys.stdin); [print(p['id'], p['name']) for p in d['data']]"
```

---

## Phoenix setup (local)

```bash
docker run -d --name phoenix -p 6006:6006 -p 4317:4317 \
  -e PHOENIX_ENABLE_AUTH=false \
  arizephoenix/phoenix:latest
```

- **6006** — Phoenix UI + REST API
- **4317** — OTLP gRPC endpoint (the collector sends spans here)

Verify:
```bash
curl -s http://localhost:6006/healthz
# → OK
```

Add to `.env`:
```bash
PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006
```

`src/tracing.py` reads this from `.env` when `TRACING_ENABLED=1`. No manual env export needed.

---

## Known limitations

1. **No prompt/completion capture.** The current spans record metadata (chunk IDs, counts, boolean flags) but **not** the actual text sent to or received from DeepSeek. To capture those, wrap the DeepSeek call in an `openinference.instrumentation` LLM span. Deferred to Project 2 (Agent Workflow), where multi-step traces make prompt capture more important.

2. **`SimpleSpanProcessor`, not `BatchSpanProcessor`.** Phoenix's `register()` uses `SimpleSpanProcessor` by default — every span is sent synchronously over gRPC. Fine for one-off CLI runs; for a deployed API, switch to batch. Documented in the Phoenix SDK output on every tracing-enabled run (the `⚠️ WARNING` line).

3. **No sampling.** Every call emits a trace when enabled. For high-throughput deploys, add sampling (`TraceIdRatioBased` sampler). Not relevant for the current 1-15 call eval workload.

4. **Phoenix is local-only.** No remote exporter configured. For multi-machine debugging, configure Phoenix to receive from a remote OTLP endpoint (out of scope for Project 1).

5. **Trace retention.** Phoenix by default keeps traces in memory / SQLite. Restart loses them. For durable trace history, add a Phoenix container with a persistent volume mount (`-v phoenix_data:/data`). Not implemented — the `docs/traces/*.json` files committed to the repo serve as durable snapshots.

---

## What's next

- **Project 2:** capture prompt/completion pairs in the trace (LLM-specific span)
- **Project 3:** add guardrail spans (PII redaction, injection detection) to the trace
- **Project 5:** add serving spans (TTFT, inter-token latency) — the "trace" becomes a full request lifecycle

---

## See also

- `src/tracing.py` — the implementation
- `src/retrieve.py` — `retrieve` span
- `src/generate.py` — `generate` span
- `docs/traces/trace-example.json` — a real captured trace
- `docs/failure-analysis.md` — Stories 1 and 3 reference the trace as evidence
- ADR-013 (planned) — decision to use Phoenix over Langfuse