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

