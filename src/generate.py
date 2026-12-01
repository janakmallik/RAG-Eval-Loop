"""LLM generation layer with citation grounding and abstention.

Calls DeepSeek (deepseek-chat) with retrieved chunks as context. Instructs
the model to:
  1. Answer using ONLY the provided chunks
  2. Cite every claim with [chunk_id]
  3. Abstain with INSUFFICIENT_CONTEXT if the chunks don't answer

Parses the response into {answer, citations, abstained, raw}.
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

from retrieve import Retriever
from tracing import init_tracing, span

# ---- API config ----

API_URL = "https://api.deepseek.com/v1/chat/completions"
MODEL = "deepseek-chat"
TEMPERATURE = 0.0  # deterministic; important for eval stability
MAX_TOKENS = 800

ABSTAIN_MARKER = "INSUFFICIENT_CONTEXT:"


# ---- Prompt ----

SYSTEM_PROMPT = """You answer questions about FastAPI using ONLY the provided documentation chunks.

RULES (strict):
1. Base every factual claim on the provided chunks. Do NOT use prior knowledge.
2. Cite each claim with the chunk_id in square brackets immediately after the claim.
   Example: "FastAPI returns HTTP 422 for validation errors [fastapi_01150_tutorial_handling_errors__...0003]."
3. If the chunks do not contain enough information to answer, respond with EXACTLY:
   INSUFFICIENT_CONTEXT: <one sentence explaining what's missing>
   Do not attempt a partial answer.
4. If chunks conflict (different FastAPI versions), prefer the version in the question;
   if unspecified, prefer 0.165.0 and note the version in the answer.
5. Keep answers under 150 words."""


def _load_env_key() -> str:
    """Load DEEPSEEK_API_KEY from environment, or from .env as fallback."""
    # Env var first (Docker: passed via env_file in docker-compose.yml)
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key

    # Fallback: read .env (local development)
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        raise RuntimeError(
            "DEEPSEEK_API_KEY not set in environment and .env not found. "
            "Set DEEPSEEK_API_KEY or create .env with DEEPSEEK_API_KEY=sk-..."
        )
    for line in env_path.read_text().splitlines():
        if line.startswith("DEEPSEEK_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"').strip("'")
            if not key:
                raise RuntimeError("DEEPSEEK_API_KEY is empty in .env")
            return key
    raise RuntimeError("DEEPSEEK_API_KEY not found in .env")


def _format_chunks(chunks: list[dict]) -> str:
    """Format retrieved chunks as context for the LLM."""
    parts = []
    for c in chunks:
        parts.append(
            f"[chunk_id: {c['chunk_id']}]\n"
            f"<heading>{c.get('heading', '')}</heading>\n"
            f"<source>{c.get('source_path', '')} [{c.get('version', '')}]</source>\n"
            f"{c.get('text', '')}\n"
        )
    return "\n".join(parts)


def _call_deepseek(api_key: str, messages: list[dict], max_retries: int = 3) -> str:
    """Call DeepSeek chat completions. Returns assistant message content."""
    body = json.dumps(
        {
            "model": MODEL,
            "messages": messages,
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
        }
    ).encode()

    last_err = None
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(
            API_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code}: {e.read().decode()[:200]}"
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
        print(f"[generate] attempt {attempt} failed: {last_err}", file=sys.stderr)
    raise RuntimeError(f"DeepSeek call failed after {max_retries}: {last_err}")


# ---- Response parsing ----

_CITATION_RE = re.compile(r"\[([a-z0-9_]+)\]")


def _parse_response(raw: str) -> dict:
    """Split into {answer, citations, abstained}."""
    stripped = raw.strip()
    if stripped.startswith(ABSTAIN_MARKER):
        return {
            "answer": stripped[len(ABSTAIN_MARKER) :].strip(),
            "citations": [],
            "abstained": True,
            "raw": raw,
        }
    citations = list(set(_CITATION_RE.findall(raw)))
    return {
        "answer": stripped,
        "citations": citations,
        "abstained": False,
        "raw": raw,
    }


# ---- Generator ----


class Generator:
    def __init__(
        self,
        retriever: Retriever | None = None,
        k_chunks: int = 5,
    ):
        init_tracing()
        self.api_key = _load_env_key()
        self.retriever = (
            retriever if retriever is not None else Retriever(use_reranker=True)
        )
        self.k_chunks = k_chunks
        print(f"[generator] ready, k_chunks={k_chunks}", file=sys.stderr)

    def generate(self, query: str) -> dict:
        with span("generate", query=query[:200], k_chunks=self.k_chunks) as s:
            # Retrieve (nested span created by Retriever.retrieve)
            chunks = self.retriever.retrieve(query, k_final=self.k_chunks, rerank=True)

            user_prompt = (
                f"QUESTION: {query}\n\n"
                f"RETRIEVED CHUNKS:\n{_format_chunks(chunks)}\n\n"
                f"Answer according to the rules."
            )
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            raw = _call_deepseek(self.api_key, messages)
            parsed = _parse_response(raw)

            out = {
                "query": query,
                "retrieved_chunk_ids": [c["chunk_id"] for c in chunks],
                "retrieved_chunks": chunks,
                "answer": parsed["answer"],
                "citations": parsed["citations"],
                "abstained": parsed["abstained"],
                "raw": parsed["raw"],
            }

            if s is not None:
                s.set_attribute("chunks.count", len(chunks))
                s.set_attribute("citations.count", len(parsed["citations"]))
                s.set_attribute("abstained", parsed["abstained"])
                s.set_attribute("answer.len", len(parsed["answer"]))
            return out

    def close(self):
        if self.retriever:
            self.retriever.close()
        try:
            import torch

            torch.cuda.empty_cache()
            torch.cuda.synchronize()
        except Exception:
            pass


# ---- CLI for one-off testing ----

if __name__ == "__main__":
    q = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "How do you declare a dependency using Depends?"
    )
    g = Generator()
    try:
        out = g.generate(q)
        print(f"\nQUERY: {out['query']}\n")
        print(f"RETRIEVED: {out['retrieved_chunk_ids']}\n")
        print(f"ABSTAINED: {out['abstained']}\n")
        print(f"CITATIONS: {out['citations']}\n")
        print(f"ANSWER:\n{out['answer']}\n")
    finally:
        g.close()
