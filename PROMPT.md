# Mochi Setup Prompt

NB: this file is designed for an LLM reader, not a human. Add it to your LLM's context and ask it to explain.

Goal: deploy Mochi (`solveit_bot`) on the user's SolveIt instance, locked to their SolveIt email (`AAI_USER_EMAIL`), with connected AI plans, headless Chromium via `fastcdp`, and `/setup` green.

## Prerequisites (human)

- SolveIt instance: `https://solve.it.com`
- AI subscriptions: connect Claude, ChatGPT, or Antigravity at `https://solve.it.com/billing#subscriptions` /routes turns via container CLIs (`claude_code/...`, `agy/...`, `codex/...`) instead of per-token API rates
- Email allowlist: SolveIt injects `AAI_USER_EMAIL` automatically; ask for extra addresses only if the user wants multiple accounts allowed (`SOLVEIT_AUTH_EMAIL=a@example.com,b@example.com`)

## Install and launch (SolveIt dialog, `AUTORUN`, or terminal)

- Verify env: `test -n "$AAI_USER_KEY" && test -n "$AAI_USER_EMAIL"` (never print `AAI_USER_KEY`) /SolveIt injects `AAI_USER_KEY`, `AAI_USER_EMAIL`, `JUPYGATE_URL`, `JUPYGATE_ROOT`, and `FASTCDP_TESTING_DIR` into kernels and terminals
- Install into active env (no `--system`): `uv pip install git+https://github.com/AnswerDotAI/mochi.git` (or for self-editing with `Ricy`: `git clone https://github.com/AnswerDotAI/mochi.git ~/mochi && uv pip install -e ~/mochi`; on multi-user instances the owner installs into shared `.rustygate-env` once)
- Browser check: `python -c "from fastcdp import chrome_bin; print(chrome_bin())"` /SolveIt images pre-install Chrome for Testing at `FASTCDP_TESTING_DIR`; on older or custom images run `fastcdp-setup --install stable`
- Free port `8000`: stop any existing Mochi process or `AUTORUN` binding port `8000`
- Start detached with auto-restart (`--seed` creates `Ricy`, `Green Tea`, `Taro`, `Yuzu` only when no bots exist; defaults `--host 0.0.0.0`, `--port ${PORT:-8000}`, `--timeout-graceful-shutdown 2`, data in `~/mochi_data`, UDS `JUPYGATE_URL` auto-detected):

```bash
tmux new-session -d -s mochi 'while true; do mochi --seed; sleep 1; done'
```

## Verify

- Public host: `python -c "import json, os; print(json.loads(os.environ['PUBLIC_DOMAINS'])['8000'])"`
- Live checks on `https://<PUB_HOST>`: `/` -> `303 /login`; `/login` -> `200` (`Mochi`); `/solve_signin` -> `307` Google OAuth; `/manifest.json` -> `200` (`"name": "Mochi"`); `/events` -> `401`; unauth `wss://<PUB_HOST>/ws/computer` -> `403`; `GET /bots/create` -> `405`
- Finish with user: sign in at `https://<PUB_HOST>/setup`, confirm all 5 checks `Ready`, select Fast/Deep plan models in `Models & Plans`, install as mobile or desktop PWA

## Extending Mochi

- Self-editing: `Ricy` has `MOCHI_SRC_DIR` pointing at the installed `solveit_bot` directory and approval-gated `restart_mochi`; install editable from a clone (`~/mochi`) or fork to let `Ricy` add features or flavors
- Per-bot tools: toggle 7 built-in capability groups and auto-detected custom `&` tools in Bot Settings; author and test custom Python `&` tools in the bot's SolveIt dialog (`Edit tools in SolveIt`)
- Computer UI: `/ws/computer` streams live `fastcdp` Chromium (`Container` headless default, `My Chrome` via `solvelink` + `solveit-chrome` on `/api/wsx?chan=cdp` with an open `*.solve.it.com` tab, or custom `CDP.connect` URL) with direct input, Vault autofill, and `Record` -> `Save as Skill` or `Teach <Bot>` (redacts passwords and Vault values); external Chrome modes open one background tab, never quit the user's browser, and routines (`SOLVEIT_RUN_PATH`) fall back to `Container` when offline
- Secrets hygiene: keep `AAI_USER_KEY`, `.auth_email`, `.internal_key`, `.sesskey`, `vault.json`, `browser.json`, and `mochi.db` inside `SOLVEIT_BOT_DATA` (default `~/mochi_data`, private `0700`/`0600` or `02750`/`0640` in setgid employee homes), never inside the `mochi` repository
