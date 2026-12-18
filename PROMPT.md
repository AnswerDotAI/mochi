# Mochi Setup Prompt

NB: this file is designed for an LLM reader, not a human. Add it to your LLM's context and ask it to explain.

Goal: deploy Mochi (`solveit_bot`) on the user's SolveIt instance, locked to their SolveIt email, with connected AI plans, headless Chromium, and `/setup` green.

## Prerequisites (human)

- SolveIt instance: `https://solve.it.com`
- AI subscriptions: connect Claude, ChatGPT, or Antigravity at `https://solve.it.com/billing#subscriptions` /routes turns via container CLIs (`claude_code/...`, `agy/...`, `codex/...`) instead of per-token API rates
- Owner email: ask once for `<OWNER_EMAIL>`; never write into repo files or commit

## Install and launch (authenticated SolveIt terminal)

- Verify env: `test -n "$AAI_USER_KEY"` (never print value) /dialog and `AUTORUN` kernels strip `AAI_USER_KEY`, making public `solve_auth` fail closed (`503`)
- Clone and install: `git clone https://github.com/AnswerDotAI/mochi.git /app/data/mochi`; `uv pip install --system -e "/app/data/mochi[browser]"` (omit `--system` in a venv)
- Rootless Chromium: `PLAYWRIGHT_BROWSERS_PATH=/app/data/.cache/ms-playwright playwright install chromium`
- Missing Debian Bookworm libs: `mkdir -p /tmp/deb && cd /tmp/deb && apt-get download libatk1.0-0 libatk-bridge2.0-0 libatspi2.0-0 libxcomposite1 libxdamage1 && for f in *.deb; do dpkg-deb -x "$f" /app/data/.local/chrome-libs; done && cd /app/data && rm -rf /tmp/deb` /`browser.py` prepends `/app/data/.local/chrome-libs/usr/lib/x86_64-linux-gnu` and resolves `executable_path`
- Single-owner auth: `mkdir -p /app/data/mochi_data`; write `<OWNER_EMAIL>` to `/app/data/mochi_data/.auth_email`; `chmod 600 /app/data/mochi_data/.auth_email`; delete any `/app/data/AUTORUN/*solvebot*` or `*mochi*` binding port `8000`
- Launcher (`/app/data/mochi_data/run_mochi.sh`, `chmod 755`; `--timeout-graceful-shutdown 2` keeps open `/events` or `/ws/computer` streams from hanging `restart_mochi`):

```bash
#!/usr/bin/env bash
export PYTHONPATH=/app/data/mochi PORT=8000 JUPYGATE_URL=http://127.0.0.1:8787 SOLVEIT_BOT_DATA=/app/data/mochi_data
while true; do
  uvicorn solveit_bot.app:app --app-dir /app/data/mochi --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 2
  sleep 1
done
```

- Start detached: `tmux new-session -d -s mochi /app/data/mochi_data/run_mochi.sh`

## Seed and verify

- Starter flavors: create `Ricy`, `Green Tea`, `Taro`, `Yuzu` via `BotHub.create_bot` or `+ New Mochi`; keep starter routines paused (`enabled=0`) until user opts in
- Public host: `python3 -c "import json,os; print(json.loads(os.environ['PUBLIC_DOMAINS'])['8000'])"`
- Live checks on `https://<PUB_HOST>`: `/`→`303 /login`; `/login`→`200` (`Mochi`); `/solve_signin`→`307` Google OAuth; `/manifest.json`→`200` (`"name": "Mochi"`); `/events`→`401`; unauth `wss://<PUB_HOST>/ws/computer`→`403`; `GET /bots/create`→`405`
- Finish with user: sign in at `https://<PUB_HOST>/setup`, confirm all 5 checks `Ready`, select Fast/Deep plan models in `Models & Plans`, install as mobile or desktop PWA

## Extending Mochi

- Self-editing: `Ricy` has `MOCHI_SRC_DIR=/app/data/mochi/solveit_bot` and approval-gated `restart_mochi`; fork repo or ask `Ricy` to add features or flavors
- Per-bot tools: toggle 7 built-in capability groups and auto-detected custom `&` tools in Bot Settings; author and test custom Python `&` tools in the bot's SolveIt dialog (`Edit tools in SolveIt`)
- Computer UI: `/ws/computer` streams live CDP Chromium with direct mouse/keyboard/scroll, Vault autofill, and `Record` → `Save as Skill` or `Teach <Bot>` (redacts password inputs and Vault values)
- Secrets hygiene: keep `AAI_USER_KEY`, `.auth_email`, `.internal_key`, `.sesskey`, `vault.json`, and `mochi.db` inside `SOLVEIT_BOT_DATA`, never inside `/app/data/mochi`
