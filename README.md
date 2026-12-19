# Mochi

Mochi is an open-source multi-bot web workspace and installable progressive web app (PWA) backed by [SolveIt](https://solve.it.com). Every bot flavor (`Ricy`, `Green Tea`, `Yuzu`, `Taro`, `Black Sesame`, `Strawberry`) runs as a live SolveIt `.ipynb` dialog notebook behind a dark desktop and mobile interface. Click `</>` in the top bar at any time to open the live SolveIt notebook underneath to inspect, edit, rewind, fork, export, or write custom Python tools.

## Quick start with an agent

Give [PROMPT.md](PROMPT.md) to a coding agent or paste it into a fresh SolveIt dialog. It walks through connecting your AI subscriptions, installing Mochi, launching `mochi --seed`, and verifying `/setup`.

## What Mochi includes

- **Six mochi flavors and teamwork.** Start with `Ricy` (builder and self-customizer), `Green Tea` (research and feeds), `Yuzu` (ops and approvals), `Taro` (interactive Pages), `Black Sesame` (code and debugging), and `Strawberry` (routines and watchdogs). Bots hand off tasks to each other with avatar bubbles and can add new teammates.
- **Live Computer screen, My Chrome bridge, and walkthrough recording.** Open the Computer drawer (docked side by side with chat on desktop, full-screen on phones) to watch or control Chromium over an authenticated WebSocket (`/ws/computer`). Use the built-in headless `Container` browser by default, or switch to `My Chrome` (via `solvelink` and [solveit-chrome](https://github.com/AnswerDotAI/solveit-chrome)) or a direct Chrome DevTools Protocol URL to use your own Chrome, IP, and logged-in sessions on a dedicated background tab. Click, drag, scroll with a trackpad or touch gesture, type directly on the page, or insert saved Vault secrets without typing raw passwords. Click `Record` to capture plain-English steps with password inputs and Vault values automatically redacted, then click `Save as Skill` or `Teach <Bot>` to replay or schedule the workflow. Scheduled routines fall back to `Container` automatically when `My Chrome` is offline.
- **Tool switches in Mochi, tool creation in SolveIt.** Open any bot's settings to turn seven capability groups (`Web & Browser`, `Interactive Pages`, `Files & Shell`, `Memory & Skills`, `Teammates`, `Routines`, `Vault & Apps`) on or off, along with any custom `&` tools detected in that bot's SolveIt dialog. Click `Edit tools in SolveIt` to write and test new Python tools directly in the notebook.
- **Interactive Pages, Routines, Skills, and Memory.** Bots publish shareable dark HTML Pages at `/pages/{slug}`, run recurring or webhook-triggered Routines (`/hooks/{token}`), save reusable Skills, and keep per-bot or shared memory. Risky actions such as shell commands, file writes, and app restarts pause behind `Allow once`, `Always allow`, and `Deny` approval cards.
- **Use your own AI subscriptions.** Connect existing Claude, ChatGPT, or Antigravity plans at https://solve.it.com/billing#subscriptions. Connected plans appear under `Your AI Plans` in Mochi's model picker and route turns through your container's signed-in subscription CLI (`claude_code/...`, `agy/...`, `codex/...`) rather than full per-token API pricing. Switch workspace `Fast` (`standard_model`) and `Deep` (`reasoning_model`) slots from the top bar, and toggle each bot between Fast and Deep independently.
- **User-owned and self-editable.** Fork this repository, edit the Python code directly, or ask `Ricy` (configured with `MOCHI_SRC_DIR`) to modify Mochi and reload through the approval-gated `restart_mochi` tool.
- **Portable bot recipes.** Export any bot as a secret-free `.ipynb` file or import one from an `http(s)` URL in `+ New Mochi`.

## Manual installation

Install directly from GitHub or clone for editable development and self-editing with `Ricy`:

```bash
git clone https://github.com/AnswerDotAI/mochi.git
cd mochi
uv pip install -e .
```

Mochi drives headless Chromium through `fastcdp` by default. Hosted SolveIt images pre-install Chrome for Testing at `FASTCDP_TESTING_DIR`. Locally, `fastcdp` uses installed Chrome/Chromium or a build from `fastcdp-setup --install stable`. To drive your everyday desktop Chrome from the Computer drawer instead, install [solveit-chrome](https://github.com/AnswerDotAI/solveit-chrome), keep one tab open to your SolveIt instance, and switch the Computer drawer from `Container` to `My Chrome` (or enter a direct Chrome DevTools Protocol URL under `Direct Chrome URL`).

## Running Mochi

### Local development

Run against a local SolveIt gateway (default `http://127.0.0.1:5001`):

```bash
SOLVEIT_URL=http://127.0.0.1:5001 mochi --host 127.0.0.1 --port 8000
```

### Hosted SolveIt (`*.solveit.pub`)

1. SolveIt injects `AAI_USER_KEY`, `AAI_USER_EMAIL`, `JUPYGATE_URL`, `JUPYGATE_ROOT`, and `FASTCDP_TESTING_DIR` into kernels, `AUTORUN`, and terminals automatically. Set `SOLVEIT_AUTH_EMAIL` (comma-separated) only if you want additional accounts to sign in.
2. Start an auto-restarting loop (in `tmux`, a SolveIt dialog, or a terminal; `--seed` creates starter bots when none exist):

```bash
tmux new-session -d -s mochi 'while true; do mochi --seed; sleep 1; done'
```

3. Sign in at `https://<your-public-host>/setup` to verify owner authentication, persistent session secrets, headless Chromium, model catalog access, and connected AI plans. Install Mochi from your mobile or desktop browser menu as a PWA.

## Security and state layout

- **Out-of-package state.** SQLite state (`mochi.db`), `vault.json`, `browser.json`, `.auth_email`, `.internal_key`, `.sesskey`, workspace files, skills, and `browser_profile/` live in `SOLVEIT_BOT_DATA` (default `~/mochi_data`), created with private permissions (`0700`/`0600` in owner or standalone homes; `02750`/`0640` in setgid employee homes). No runtime state or secret lives inside the repository.
- **Fail-closed public access.** On public hosts (`PUBLIC_DOMAINS`), all app pages, SSE streams (`/events`), and live browser WebSockets (`/ws/computer`) require Solve Auth sign-in matching your email allowlist. Unauthenticated `/ws/computer` handshakes return HTTP `403`. All mutating endpoints require `POST`.
- **Sandboxed public Pages.** Published bot Pages at `/pages/{slug}` remain shareable without login and serve `Content-Security-Policy: sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox`. Anonymous visitors never see private SolveIt links.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SOLVEIT_BOT_DATA` | `~/mochi_data` | Private directory outside the repo for DB, secrets, workspace, skills, and browser profile |
| `AAI_USER_EMAIL` | injected by SolveIt | Default SolveIt login email allowlist when `SOLVEIT_AUTH_EMAIL` and `.auth_email` are unset |
| `SOLVEIT_AUTH_EMAIL` | `.auth_email`, else `AAI_USER_EMAIL` | Optional comma-separated SolveIt email allowlist override for public hosts |
| `SOLVEIT_BOT_DIR` | `grokbot` (or `home/<user>/grokbot`) | SolveIt folder holding bot `.ipynb` dialogs |
| `JUPYGATE_URL` | inherited or `/run/rustygate/<uid>/rg.sock` | Internal `rustygate` API base URL (Unix socket or HTTP) inside hosted SolveIt containers |
| `SOLVEIT_URL` | `http://127.0.0.1:5001` | SolveIt base URL for local development |
| `PORT` | `8000` | HTTP listen port matching `PUBLIC_DOMAINS` |

## Project layout

| File | Responsibility |
| --- | --- |
| `solveit_bot/app.py` | FastHTML UI, HTMX 4 partials, SSE stream, `/ws/computer` WebSocket, routes |
| `solveit_bot/cli.py` | `mochi` CLI entry point (`--host`, `--port`, `--seed`) |
| `solveit_bot/state.py` | `BotHub` orchestration, personas, prompt sync, tool toggles, routines, forks |
| `solveit_bot/browser.py` | Persistent `fastcdp` Chromium session (`Container`, `My Chrome` via `solvelink`, or direct CDP URL), screencast, input, walkthrough recorder |
| `solveit_bot/tools.py` | Tools imported into bot SolveIt dialogs and SQLite schema setup |
| `solveit_bot/rusty.py` | Async HTTP/UDS client for SolveIt's `rustygate` API |
| `solveit_bot/auth_pwa.py` | Solve Auth gating, PWA manifest, icons, service worker |
| `solveit_bot/vault.py` | Private out-of-package data paths, secret vault, `{{vault:key}}` redaction |
| `solveit_bot/mcp_client.py` | JSON-RPC client for external MCP tool servers |
