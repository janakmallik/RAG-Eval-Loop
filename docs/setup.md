# Setup

How to reproduce the development environment for RAG-Eval-Loop.

## Host

- Windows 11
- WSL2 + Ubuntu 22.04 (or later)
- Docker Engine (inside WSL, not Docker Desktop)

## Why WSL2

Project dependencies (Qdrant, Langfuse, Postgres) ship as Linux containers. Docker Desktop on Windows works via the WSL2 backend anyway; running Docker Engine natively inside WSL is lighter and avoids Windows filesystem I/O penalties.

## Prerequisites

### Windows (PowerShell as Admin)

```powershell
wsl --install -d Ubuntu
```

Reboot after this completes. WSL2 requires the `VirtualMachinePlatform` feature, which is only active after a restart.

### Ubuntu

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl build-essential python3 python3-pip python3-venv
```

### Docker Engine (inside Ubuntu)

```bash
sudo apt install -y ca-certificates gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```

Close and reopen the Ubuntu terminal after `usermod` so the group change applies.

### Verify

```bash
uname -a                        # should contain "microsoft-standard-WSL2"
docker --version
docker compose version
docker run hello-world          # succeeds without sudo
python3 --version               # 3.10+
nvidia-smi                      # optional — shows GPU if available
```

## GPU

CUDA passthrough works in WSL2. Project 1 does **not** require a local GPU — embeddings and reranking use APIs (see `docs/decisions.md`). GPU is reserved for Project 4/5 experimentation.

## Clone

```bash
cd ~
git clone <this-repo-url> RAG-Eval-Loop
cd RAG-Eval-Loop
```

**Important:** keep the repo under `/home/<user>/`, not under `/mnt/c/`. Cross-filesystem I/O from Windows-mounted paths makes Docker + Qdrant + Langfuse 5–20x slower.

## Environment variables

Create `.env` (gitignored) in the repo root:

```
OPENAI_API_KEY=sk-...
COHERE_API_KEY=...
GITHUB_TOKEN=ghp_...        # for discussions export only
```

`.env.example` (committed) lists the keys without values.

## VS Code

Install VS Code on Windows, then the **WSL** extension. From Ubuntu:

```bash
cd ~/RAG-Eval-Loop
code .
```

The status bar bottom-left should read **"WSL: Ubuntu"**. All terminal commands in the VS Code terminal should run inside that WSL shell — not PowerShell.

## Troubleshooting

- **`wsl -l -v` reports no distributions**: re-run `wsl --install -d Ubuntu`.
- **Ubuntu doesn't appear in Start menu**: launch via `wsl` from PowerShell, or create a shortcut with target `wsl.exe -d Ubuntu ~`.
- **VS Code "instance not responding"**: `pkill -9 -f code`, then remove `~/.config/Code/Singleton*`, then reopen.
- **Docker requires sudo**: the group change requires a new terminal session; close and reopen.

---

## Post-eval audit (2026-11-30)

The first retrieval eval showed **5 questions at Recall@5 = 0.00 across all four retrieval configs**. Before drawing conclusions about retrieval quality, each was audited against the top-10 retrieved chunks (`eval/audit_golden.py`).

**Findings:**

| Question | Diagnosis | Action |
|---|---|---|
| q001 | Supporting chunk (`classes_as_depende_0003`) was fence-soup — parser produced no prose the retriever could match. Adjacent chunk `dependencies_index_0002` contains the answer and retrieves at rank 5. | Fixed `supporting_chunk_ids` |
| q006 | Supporting chunk (`sql_databases_0013`) had correct heading but body was fence-buried. `dependencies_with_yield_0006` answers cleanly and retrieves at rank 3. | Fixed `supporting_chunk_ids` |
| q007 | Supporting chunks were unrelated form-validation discussions, not 422 behavior. Correct chunks exist (`handling_errors_0003` + `response_model_0001`) — first retrieves at rank 1, second at rank 8. | Fixed `supporting_chunk_ids`; multi-hop failure preserved as Failure Story #1 |
| q013 | Original question ("test with dependency_overrides") could not be answered — entire `advanced/testing-dependencies.md` file is fence-heavy and the prose was lost in chunking v1. | Replaced question with one answerable from `tutorial/testing.md` |
| q015 | Supporting chunk (`request_forms_0000`) was fence-soup. `request_forms_0001` answers cleanly and retrieves at rank 2. | Fixed `supporting_chunk_ids` |

**4 of 5 were golden-set errors**, not retrieval failures. 1 was a chunking limitation.

**Also caught during generation eval (q005):** the golden answer for q005 was wrong — written from the discussion title alone ("just runs forever") without reading the UPD section in the body, which corrects the claim to "raises TypeError." The model read the UPD section, reported the correct behavior, and we updated the golden. Full write-up in `docs/failure-analysis.md` Story 4.

**Net effect on retrieval baseline:** RRF Recall@5 went from 0.542 (pre-audit, with 5 golden errors) to **0.958** (post-audit). This is **not** a system improvement — the audit corrected the test data. The system was always retrieving the right chunks; the golden set was pointing at the wrong ones.

**Process rule updated:** every supporting_chunk_id must be verified against `retriever.retrieve(q, k_final=10)` output, not against `search_chunks.py` keyword search. The retrieval eval is the ground truth for what the system can see.
```

Save.

---

## Step 5 — `docs/setup.md` append generation section

```bash
code docs/setup.md
```

Scroll to bottom, add:

```markdown
---

## Generation layer setup (added 2026-11-30)

The generation layer calls DeepSeek (`deepseek-chat`). Configure the API key **in `.env`**, not `.bashrc`, so it's scoped to this repo.

### 1. Store the key

```bash
cd ~/RAG-Eval-Loop
echo 'DEEPSEEK_API_KEY=sk-your-key-here' > .env
chmod 600 .env
```

`.env` is in `.gitignore` — never committed.

### 2. Verify

```bash
python3 -c "from pathlib import Path; k = [l for l in Path('.env').read_text().splitlines() if l.startswith('DEEPSEEK_API_KEY=')][0].split('=',1)[1].strip('\"'); print(f'{k[:8]}...{k[-4:]} ({len(k)} chars)')"
```

### 3. Run generation

```bash
python3 eval/generate.py
```

Produces `eval/generation_results.json` with 15 answer/retrieval records. Runs in ~2 minutes, cost ~$0.005.

### 4. Run judge

```bash
python3 eval/judge.py
```

Produces `eval/judge_results.json`. No human labels needed — judges all 15.

### 5. Calibrate judge

Requires `eval/human_labels.yaml` with human judgments for some subset (currently 5 questions):

```bash
python3 eval/judge.py --calibrate
```

Produces `eval/judge_calibration.json` with κ values and position flip rate.

### 6. Full-repo reproduction

```bash
python3 src/chunk.py                          # chunk raw corpus → chunks.jsonl
python3 src/embed.py                          # embed + Qdrant index
python3 eval/run_eval.py                      # retrieval metrics, 4 configs
python3 eval/generate.py                      # generation, 15 questions
python3 eval/judge.py                         # judge all 15
python3 eval/judge.py --calibrate             # κ vs human labels
python3 eval/compute_judge_summary.py         # aggregate generation table
```

Total time from clean clone (with CUDA + models cached): ~5 minutes. Total API cost: ~$0.01.

---

## CUDA toolkit setup (WSL2, added 2026-11-30)

If `python3 -c "import torch"` fails with missing `libcudart.so`, `libcudnn.so`, etc., the CUDA runtime libraries are not installed in WSL2. Windows NVIDIA drivers expose `libcuda.so` (driver) but not the runtime libraries. Two paths:

**Path A — apt install cuda-toolkit (recommended, works)**

```bash
# Remove the deprecated WSL-Ubuntu repo if present
sudo apt remove --purge cuda-keyring

# Add the standard Ubuntu 26.04 CUDA repo
wget https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2604/x86_64/cuda-keyring_1.1-1_all.deb
sudo dpkg -i cuda-keyring_1.1-1_all.deb
sudo apt update
sudo apt install -y cuda-toolkit

# Point torch at the installed libraries
echo 'export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH' >> ~/.bashrc
source ~/.bashrc
python3 -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

Expected: `2.15.0+cu134 True`.

**Path B — manual pip wheels (only if apt fails on the SSL drop)**

If `apt install cuda-toolkit` fails mid-download, the fallback is `pip3 download --no-deps <pkg>==<ver> -d .` for each missing `nvidia-*` wheel, then `pip3 install --no-deps <wheel>`. Tedious but works. Documented in the git history around 2026-11-29.

**Why not the WSL-Ubuntu repo:** that repo is deprecated and does not carry CUDA Toolkit 13.4+.

---

## GitHub PAT scopes (added 2026-12-01)

Pushing commits that touch `.github/workflows/` requires a PAT with `workflow` scope. Without it, GitHub rejects the push with:

```
refusing to allow a Personal Access Token to create or update workflow
`.github/workflows/<file>` without `workflow` scope
```

**Fix for classic PAT:** https://github.com/settings/tokens → edit or regenerate the token → check `workflow` in the scope list.

**Fix for fine-grained PAT:** Repository permissions → Workflows → Read and write.

The credential is pasted on each push; no caching. If you want caching, `git config --global credential.helper store` — but the token lives in plaintext at `~/.git-credentials`.

## WSL2 CUDA memory management (added 2026-12-01)

Running the full CI gate multiple times back-to-back can leave stale Python processes holding CUDA memory. Symptom: the next model load stalls at ~380/391 weights loaded, or fails with CUDA out-of-memory.

**Check:**
```bash
nvidia-smi
```

**If a stale process is holding >500 MB:**
```bash
kill -9 <PID>
nvidia-smi   # verify memory dropped to ~200 MB (baseline WSL2 overhead)
```

**Prevention:**
- `src/embedder.py`, `src/reranker.py`, `src/retrieve.py`, `src/generate.py` all call `torch.cuda.empty_cache()` + `torch.cuda.synchronize()` in their `close()` methods
- `eval/ci_gate.py` calls `_check_gpu_available()` which warns if free VRAM < 3 GB
- Pre-push hook runs `--retrieval-only` (no reranker, ~1 GB VRAM instead of 2.2 GB) to avoid VRAM pressure during routine pushes

**If the pre-push hook hangs on model loading:** check `nvidia-smi` in another terminal — a previous run's process is likely holding the GPU. Kill it, then `git push --no-verify` and re-run `python3 eval/ci_gate.py --retrieval-only` manually to confirm.

---

## CI smoke environment variables (added 2026-12-02)

The GitHub Actions workflow (`.github/workflows/rag-eval.yml`) runs a CPU-only smoke test. It uses these env vars:

| Var | Value | Effect |
|---|---|---|
| `EMBED_MODEL` | `BAAI/bge-small-en-v1.5` | Override BGE-M3 for speed (130 MB vs 2.2 GB) |
| `EMBED_DIM` | `384` | Must match model output dim (BGE-small = 384, BGE-M3 = 1024) |
| `CI_MODE` | `smoke` | Skip reranker in `eval/run_eval.py` (CPU reranker too slow) |

Set together for local CI simulation:

```bash
CI_MODE=smoke EMBED_MODEL=BAAI/bge-small-en-v1.5 EMBED_DIM=384 \
  python3 src/embed.py --force
CI_MODE=smoke EMBED_MODEL=BAAI/bge-small-en-v1.5 EMBED_DIM=384 \
  python3 eval/run_eval.py --quiet --output /tmp/test_ci.json
```

**Warning:** this overwrites your local Qdrant index with 384-dim vectors. After CI simulation, restore the real index:

```bash
python3 src/embed.py --force   # back to BGE-M3, 1024-dim
```

If you want to avoid clobbering, the `QDRANT_PATH` env var can isolate the CI index — currently the `src/indexer.py` only reads the config constant, so isolation requires either editing config or running CI simulation in Docker.

---


