# Mochi

Mochi is an open-source multi-bot web workspace and installable progressive web app (PWA) backed by [SolveIt](https://solve.it.com). Every bot flavor (`Ricy`, `Green Tea`, `Yuzu`, `Taro`, `Black Sesame`, `Strawberry`) runs as a live SolveIt `.ipynb` dialog notebook behind a dark desktop and mobile interface. Click `</>` in the top bar at any time to open the live SolveIt notebook underneath to inspect, edit, rewind, fork, export, or write custom Python tools.

## Quick start with an agent

Give [PROMPT.md](PROMPT.md) to a coding agent or paste it into a fresh SolveIt dialog. It walks through SolveIt setup, connecting your existing AI subscriptions, installing Mochi and rootless Chromium, locking public sign-in to your email, and verifying `/setup`.

## What Mochi includes

- **Six mochi flavors and teamwork.** Start with `Ricy` (builder and self-customizer), `Green Tea` (research and feeds), `Yuzu` (ops and approvals), `Taro` (interactive Pages), `Black Sesame` (code and debugging), and `Strawberry` (routines and watchdogs). Bots hand off tasks to each other with avatar bubbles and can add new teammates.
- **Live Computer screen and walkthrough recording.** Open the Computer drawer (docked side by side with chat on desktop, full-screen on phones) to watch or control the shared headless Chromium browser over an authenticated WebSocket (`/ws/computer`). Click, drag, scroll with a trackpad or touch gesture, type directly on the page, or insert saved Vault secrets without typing raw passwords. Click `Record` to capture plain-English steps with password inputs and Vault values automatically redacted, then click `Save as Skill` or `Teach <Bot>` to replay or schedule the workflow.
- **Tool switches in Mochi, tool creation in SolveIt.** Open any bot's settings to turn seven capability groups (`Web & Browser`, `Interactive Pages`, `Files & Shell`, `Memory & Skills`, `Teammates`, `Routines`, `Vault & Apps`) on or off, along with any custom `&` tools detected in that bot's SolveIt dialog. Click `Edit tools in SolveIt` to write and test new Python tools directly in the notebook.
- **Interactive Pages, Routines, Skills, and Memory.** Bots publish shareable dark HTML Pages at `/pages/{slug}`, run recurring or webhook-triggered Routines (`/hooks/{token}`), save reusable Skills, and keep per-bot or shared memory. Risky actions such as shell commands, file writes, and app restarts pause behind `Allow once`, `Always allow`, and `Deny` approval cards.
- **Use your own AI subscriptions.** Connect existing Claude, ChatGPT, or Antigravity plans at https://solve.it.com/billing#subscriptions. Connected plans appear under `Your AI Plans` in Mochi's model picker and route turns through your container's signed-in subscription CLI (`claude_code/...`, `agy/...`, `codex/...`) rather than full per-token API pricing. Switch workspace `Fast` (`standard_model`) and `Deep` (`reasoning_model`) slots from the top bar, and toggle each bot between Fast and Deep independently.
- **User-owned and self-editable.** Fork this repository, edit the Python code directly, or ask `Ricy` (configured with `MOCHI_SRC_DIR`) to modify Mochi and reload through the approval-gated `restart_mochi` tool.
- **Portable bot recipes.** Export any bot as a secret-free `.ipynb` file or import one from an `http(s)` URL in `+ New Mochi`.

## Manual installation

Clone the repository and install Mochi with optional Playwright browser support:

```bash
git clone https://github.com/AnswerDotAI/mochi.git
cd mochi
uv pip install -e ".[browser]"
```

On a hosted SolveIt container without `sudo`, install Chromium into `/app/data/.cache/ms-playwright` and unpack the five missing Debian Bookworm shared libraries into `/app/data/.local/chrome-libs` (exact commands are in [PROMPT.md](PROMPT.md)).

## Running Mochi

### Local development

Run against a local SolveIt gateway (default `http://127.0.0.1:5001`):

```bash
SOLVEIT_URL=http://127.0.0.1:5001 uvicorn solveit_bot.app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 2
```

### Hosted SolveIt (`*.solveit.pub`)

1. Write your SolveIt login email to `/app/data/mochi_data/.auth_email` with mode `0600` (or set `SOLVEIT_AUTH_EMAIL`).
2. Do not launch Mochi from `AUTORUN/` on a public host. `rustygate` strips `AAI_USER_KEY` from dialog kernels, and Mochi fails closed with HTTP `503` whenever public authentication cannot initialize.
3. Start an auto-restarting loop inside an authenticated SolveIt terminal session (where `AAI_USER_KEY` is present):

```bash
export PYTHONPATH=/app/data/mochi PORT=8000 JUPYGATE_URL=http://127.0.0.1:8787 SOLVEIT_BOT_DATA=/app/data/mochi_data
tmux new-session -d -s mochi 'while true; do uvicorn solveit_bot.app:app --app-dir /app/data/mochi --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 2; sleep 1; done'
```

4. Sign in at `https://<your-public-host>/setup` to verify owner authentication, persistent session secrets, headless Chromium, model catalog access, and connected AI plans. Install Mochi from your mobile or desktop browser menu as a PWA.

## Security and state layout

- **Out-of-package state.** SQLite state (`mochi.db`), `vault.json`, `.auth_email`, `.internal_key`, `0600` `.sesskey`, workspace files, skills, and `browser_profile/` live in `SOLVEIT_BOT_DATA` (default `/app/data/mochi_data` on SolveIt, `~/.mochi_data` locally). No runtime state or secret lives inside the repository.
- **Fail-closed public access.** On public hosts (`PUBLIC_DOMAINS`), all app pages, SSE streams (`/events`), and live browser WebSockets (`/ws/computer`) require Solve Auth sign-in matching your email allowlist. Unauthenticated `/ws/computer` handshakes return HTTP `403`. All mutating endpoints require `POST`.
- **Sandboxed public Pages.** Published bot Pages at `/pages/{slug}` remain shareable without login and serve `Content-Security-Policy: sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox`. Anonymous visitors never see private SolveIt links.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SOLVEIT_BOT_DATA` | `/app/data/mochi_data` or `~/.mochi_data` | Directory outside the repo for DB, secrets, workspace, skills, and browser profile |
| `SOLVEIT_AUTH_EMAIL` | reads `.auth_email` | Comma-separated SolveIt email allowlist for public hosts |
| `SOLVEIT_BOT_DIR` | `grokbot` | SolveIt folder holding bot `.ipynb` dialogs |
| `JUPYGATE_URL` | auto-detected | Internal `rustygate` API base URL inside hosted SolveIt containers |
| `SOLVEIT_URL` | `http://127.0.0.1:5001` | SolveIt base URL for local development |
| `PORT` | `8000` | HTTP listen port matching `PUBLIC_DOMAINS` |

## Project layout

| File | Responsibility |
| --- | --- |
| `solveit_bot/app.py` | FastHTML UI, HTMX 4 partials, SSE stream, `/ws/computer` WebSocket, routes |
| `solveit_bot/state.py` | `BotHub` orchestration, personas, prompt sync, tool toggles, routines, forks |
| `solveit_bot/browser.py` | Persistent Playwright Chromium session, CDP screencast, direct input, walkthrough recorder |
| `solveit_bot/tools.py` | Tools imported into bot SolveIt dialogs and SQLite schema setup |
| `solveit_bot/rusty.py` | Async client for SolveIt's `rustygate` HTTP API |
| `solveit_bot/auth_pwa.py` | Solve Auth gating, PWA manifest, icons, service worker |
| `solveit_bot/vault.py` | Out-of-package data paths, `0600` secret vault, `{{vault:key}}` redaction |
| `solveit_bot/mcp_client.py` | JSON-RPC client for external MCP tool servers |
