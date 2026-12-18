# Mochi Rooms: fresh Solveit instance handoff

NB: this file is designed for an LLM reader, not a human. Add it to your LLM's context and ask it to explain.

Temporary branch note, 2026-12-18. Repo `AnswerDotAI/mochi`, branch `mochi-rooms`. Trial implementation `fdd7610` on `13c2015`. Start with `git show --stat fdd7610`. The source is in this checkout. No prior chat, old home directory, private URLs or other repositories needed. Remove this file before merging if Rens no longer needs it.

**Next task:** get the existing trial running on the new Solveit instance. Show Rens a working `/rooms` URL. Test one real DM, a quiet group post, an explicit ping, and cross-chat retrieval before adding features. Report what actually ran. Do not assume the old 404 was a routing bug. Do not change Rustygate, overwrite an existing installation, expose a new public port, or merge the branch.

Suggested first message on the new instance:

> Read `~/git/mochi-rooms/WIP.md` and inspect the checkout. Help me run this branch on my fresh Solveit instance. First verify dependencies, access mode and whether 8000 is free. Diagnose any failure from the logs. Give me the URL and walk me through the three-chat test. Keep the original Mochi checkout and Rustygate unchanged.

## What Rens wants

A Mochi is a teammate with a name, personality, capabilities and continuity across conversations. A conversation belongs to its participants. A notebook is the programmable workplace of one Mochi, not a copy of a group chat.

- Many conversations. Humans and Mochis can participate in several at the same time. DMs and named group chats, multiple humans and multiple Mochis. The same Ricy in a DM and in a group, not two copies with separate memories.
- Every human message in a DM with a Mochi requests a reply, including messages sent while busy. In a group, only explicit `@handle` mentions wake Mochis. Reply is an affordance: quote the parent and fill in the handle. Removing the handle leaves a quote, not a trigger. A bare name is not a mention. Ordinary group talk is worth remembering without paying for a model turn.
- Each Mochi gets a personal, progressively compressed history of what it witnessed across conversations. Wake it with a fresh context. Let it open earlier messages using tools before answering. Keep original posts available even after compaction.
- Treat people on this instance as mutually trusted. Information from a DM can surface in another conversation. Do not design confidential compartments for this trial. This does NOT mean anonymous internet access. Keep Solveit and Mochi authentication intact and avoid sharing any keys, credentials or private data.
- Run on a normal Solveit instance with its existing model plans, notebooks, Python kernels and tool setup. The earlier Elixir/Living exploration is not a dependency or a request to rewrite the stack. No extra database service. Keep the old bot view available while evaluating Rooms.

## Original memory reference

Victor Taelin's [OptChat gist, headed UniiChat](https://gist.github.com/VictorTaelin/91837951a5ce5b38f341ec1ba1df6449) · [raw optchat.md](https://gist.githubusercontent.com/VictorTaelin/91837951a5ce5b38f341ec1ba1df6449/raw/optchat.md). Read the Markdown itself, especially sections 1–4 and 6–7, not the comments. This is a reference design, not a package or a prompt to install. The gist can change. If the raw host fails, open the gist or ask Rens for the Markdown.

Optional: fetch the original Markdown to a temporary file. It is external reference material; don't run its examples as setup instructions.

```bash
gistfile=$(mktemp)
curl -fsSL 'https://gist.githubusercontent.com/VictorTaelin/91837951a5ce5b38f341ec1ba1df6449/raw/optchat.md' -o "$gistfile" && printf 'Read %s\n' "$gistfile"
```

Design as read on Dec 18: append original events, build summaries in a binary hierarchy, keep the visible selection separate from the tree. For a new turn, send a stable prefix, the saved selection and the new request. Expand a node into two children or fetch an original. Short nodes require no model. The reference targets 512 UTF-8 bytes per node. When the view exceeds 128,000 bytes, shrink toward 64,000 in a batch. Rank eligible sibling pairs by age measured from the pair's **last** message relative to span size. Persist the selection across restarts to preserve prompt prefixes. Build summaries asynchronously with a cheaper model. Keep tool results distinct from public answers.

Our adaptation: one logical timeline per Mochi, not one per conversation. A global post ID is not an actor-local sequence number. If building the reference algorithm, use dense per-actor positions mapped to global post IDs. Preserve room, author, date and reply provenance. Don't assume `first + size - 1` is the last post. Keep search as well as zoom: one long mixed-topic timeline can hide a small important thread.

## Fresh install

Run commands in a terminal on the new instance, or put `%%bash` above each shell block in a Solveit code message. The working directory and shell exports do not carry over between code messages. Run the clone block only once. If the repo already exists, inspect `git status -sb` rather than cloning over it. Use this branch, not the default clone in `PROMPT.md`.

```bash
set -eu
mkdir -p "$HOME/git"
git clone --branch mochi-rooms --single-branch https://github.com/AnswerDotAI/mochi.git "$HOME/git/mochi-rooms"
cd "$HOME/git/mochi-rooms"
git status -sb
git log -2 --oneline
```

If GitHub asks for access, use the instance's authorised Git credentials. Never paste tokens into a clone URL or the transcript.

Use the Solveit Python environment, Python 3.11+ per `pyproject.toml`. Check the app and notebook interpreters separately if they differ. Use the active, writable environment. On a multi-user instance, coordinate changes to a shared environment with its owner. Do not use sudo, `--system`, or a production environment as a shortcut.

```bash
set -eu
cd "$HOME/git/mochi-rooms"
python -V
command -v python
command -v tmux
python - <<'PY'
import os, json, sys
print('Python:',sys.executable)
print('Configured, not values:', {k: bool(os.getenv(k)) for k in ('JUPYGATE_URL', 'JUPYGATE_ROOT', 'AAI_USER_EMAIL', 'AAI_USER_KEY', 'SOLVEIT_AUTH_EMAIL', 'SOLVEIT_FORCE_AUTH')})
print('Public ports:', list(json.loads(os.getenv('PUBLIC_DOMAINS') or '{}')))
PY
if command -v uv >/dev/null; then uv pip install --python "$(command -v python)" -e .
else python -m pip install -e .; fi
python - <<'PY'
from importlib.metadata import version
from fastcore.xtras import mkdir_private, atomic_save
from fastcore.net import split_uds_url
from fastcdp import CDP, chrome_bin
from aihist.reply import strip_tools
import solveit_bot, fastcore
print('Mochi:', solveit_bot.__file__)
print('fastcore:', version('fastcore'), fastcore.__file__, 'fastcdp:',version('fastcdp'))
PY
python -m unittest discover -s tests -v
```

Original failure: the branch was launched straight from source with `fastcore 2.3.20`. Uvicorn crashed importing `mkdir_private` from `fastcore.xtras` in `solveit_bot/vault.py`. Nothing listened on 8000. Solveit returned `404 rooms not found`. The declared requirements include `fastcore>=2.3.24` and `fastcdp>=0.0.40`. We had **not** verified a successful boot after an upgrade. Installing the checkout with dependencies is preferable to patching private-directory handling. `try-rooms.sh` also prepends a sibling `../fastcdp` checkout if present. Check it if imports differ between the shell and the server. For browser tools also check `python -c "from fastcdp import chrome_bin; print(chrome_bin())"`. A real reply needs a working model in Solveit. Try an ordinary Solveit prompt first.

## Choose the correct access path

`try-rooms.sh` starts one Uvicorn process on `127.0.0.1:8000`. Check that port is unused, that there is no `mochi-rooms` tmux session and that **8000 is not listed as a public port** before using the private trial recipe. The old instance's hostname and port mappings are not the new instance's. A loopback bind alone does not prevent a configured public proxy from forwarding traffic.

- **Private trial:** on the original Solveit build the wildcard route in `solveit/api.py` checks instance access before proxying `/rooms`, `/rooms/data` and `/rooms/do` to localhost:8000. In the browser, keep the scheme and host from the signed-in Solveit dialog, replace the entire path with `/rooms`, and remove any query and fragment. Do not use the dashboard host, a port suffix or the previous hostname. The proxy strips incoming cookies. Rooms falls back to a random browser-local profile via `X-Mochi-Profile` if Mochi has no signed-in user. This is attribution, not authentication. A different browser profile will be a different participant in fallback mode. Losing local storage loses the association.
- **Check for a 503 before promising access.** `solveit_bot/auth_pwa.py` treats a public mapping, configured email or force flag as requiring Mochi sign-in. `vault.auth_email_re()` checks `SOLVEIT_AUTH_EMAIL`, an `.auth_email` file in the data directory or package, then `AAI_USER_EMAIL`. A non-public 8000 with an email configured can require auth without having the public callback available. `SOLVEIT_FORCE_AUTH` alone does not register an OAuth callback. A stripped cookie also breaks a separate cookie-based login. If this happens, stop and diagnose the deployment mode, not the mention logic. Do not simply disable auth or tell Rens the private path is verified.
- **Public Mochi deployment:** only if intended and approved. Follow the existing hosted auth checks in `PROMPT.md` and `README.md` with the checkout on this branch. A configured public port, matching owner allowlist and working key/sign-in callback are required. Verify a signed-out `/rooms` does not disclose the app, `/rooms/data` does not return chat data, and an anonymous POST is rejected. Test the authorised flow too. Do not start the default Mochi service in parallel on the same port.

## Run and stop the private trial

Use a terminal for a foreground boot if the instance inherits different variables in tmux. Run **either** `cd ~/git/mochi-rooms && bash try-rooms.sh` in a terminal **or** the detached version below. Never run two workers against the same database. A pre-existing tmux server may have a stale environment. Prefer foreground launch if unsure. Don't dump it: it may include credentials.

```bash
set -eu
cd "$HOME/git/mochi-rooms"
python - <<'PY'
import json, os, socket
if '8000' in json.loads(os.environ.get('PUBLIC_DOMAINS') or '{}'):
    raise SystemExit('Port 8000 is public here. Review hosted authentication before starting.')
with socket.socket() as s:
    s.bind(('127.0.0.1',8000))
PY
if tmux has-session -t '=mochi-rooms' 2>/dev/null; then echo 'Trial session exists; inspect it first'; exit 1; fi
if curl -sS -o /dev/null --max-time 2 http://127.0.0.1:8000/ 2>/dev/null; then echo 'Port 8000 already serves HTTP; inspect it first'; exit 1; fi
tmux new-session -d -s mochi-rooms -c "$PWD" 'umask 077; exec bash try-rooms.sh > "$HOME/mochi-rooms-trial.log" 2>&1'
sleep 5
tail -n 25 "$HOME/mochi-rooms-trial.log"
curl -sS -o /dev/null -w 'Local /rooms HTTP %{http_code}\n' http://127.0.0.1:8000/rooms
```

Startup can take longer while seeding four notebooks. Wait for startup completion before diagnosing a refused connection. Review the log locally and redact sensitive data before sharing. This launcher does not install an AUTORUN job. To stop just this trial, `tmux send-keys -t '=mochi-rooms' C-c`. This stops the app, not necessarily the kernels. Do not kill unrelated servers or remove notebooks to restart.

- No listener: check the first exception in `~/mochi-rooms-trial.log`, then interpreter paths, dependency versions and gateway access. The old trial used `/tmp/mochi-rooms.log`.
- Local 200 but instance 404: check the URL, wildcard proxy, login and actual branch. Local 200 only proves an HTML response. Verify the page says Mochi Rooms. A local 303 can be the intended sign-in redirect. For 401/403/503 or login loops see the auth section.
- Empty picker: verify `SOLVEIT_SEED_BOTS=1`, `hub.sync_bots()` and startup logs. Other people appear only after setting a name. If tool names are missing, check the bot kernel's imports and `SOLVEIT_BOT_DB` path, and whether an older kernel is running old code. Ask before restarting kernels with unsaved state.
- Stalled reply: check queued/running/interrupted, the bot's approval cards, the model slots and the server log. The browser polls every two seconds when visible. Replies appear on completion, not token by token. `Review approval` links to the existing bot UI. A text-only prompt's HTTP stream must remain open on the server.

## Code map at fdd7610

Start with `solveit_bot/rooms.py`, then `room_runner.py`, `room_web.py`, `rooms.html` and `tests/test_rooms.py`. The whole path is Python/SQLite, existing FastHTML, a plain HTML/JS page, and the existing Rustygate HTTP client. The branch has no Agentlife installation or Elixir dependency.

| File | Responsibility |
|---|---|
| `try-rooms.sh` | Single loopback server. Sets `SOLVEIT_BOT_DIR=mochi-rooms-trial`, `SOLVEIT_BOT_DATA=~/mochi-rooms-trial-data` with the home expanded, `SOLVEIT_BOT_DB` under it, `SOLVEIT_SEED_BOTS=1` and `PORT=8000`. |
| `solveit_bot/app.py` | Mounts Rooms under the existing auth middleware, adds the Rooms link to the rail, starts the runner alongside `hub.watch_loop()`, stops active turns on shutdown. Existing `/bot/{slug}` remains separate. |
| `room_web.py` | `GET /rooms` returns packaged HTML. `GET /rooms/data?chat=ID&before=ID` returns actors, current user's chats and up to 60 posts. `POST /rooms/do` accepts `name`, `create`, `send`, `memory` operations. Registers bots from `BotHub`; `sess['auth']` takes precedence over a 32-hex-character browser ID. |
| `rooms.html` | Desktop/mobile UI, per-chat drafts in the tab, people picker, handle chips, quote/reply, older messages, job status, approval links, memory inspector. Text content, not full legacy Markdown, uploads or tool cards. Polls while visible. Packaged by `pyproject.toml`. |
| `rooms.py` | `Rooms`: schema, actors, DMs, membership, append posts, inbox state, binary excerpt spans, history lookup and assembly of model context. |
| `room_runner.py` | `Runner`: claim a job, coordinate with `hub.tasks` and delegated calls, bootstrap the existing bot, assemble context, stream the model response, strip tool/usage fences from the final reply and post it to the source room. |
| `state.py`, `rusty.py` | Avoid collisions with active delegations and extend `RustyClient.stream_prompt` to accept text with a context anchor. Legacy notebook prompts still use `cell`. |
| `room_tools.py`, `tools.py` | Export five lookups in the bot kernel via the existing setup import. Resolve the actor from `SOLVEIT_BOT_PATH`, not from a model-provided identity. Open the same Rooms database as the server. |

### Identity and storage

- Under the launcher's defaults, `~/mochi-rooms-trial-data/mochi.db` holds the normal Mochi state. `~/mochi-rooms-trial-data/mochi.rooms.sqlite` is the adjacent Rooms database. `mochi-rooms-trial/` is relative to the gateway root. Do not commit any of this data. The launcher separates storage and bot paths, not credentials, gateway, inherited CRAFTs or OS permissions.
- Tables: `actors` (human subject/browser ID or bot path, display name, unique handle), `chats` (named group or unique sorted DM pair), `members`, `posts` (global ID, chat, author, parent, body, UTC time), `inbox` (post, recipient, root, state, error, response), `spans` (actor, first/last global post IDs, count, sample). SQLite creates missing tables. No migration of old `.ipynb` chat history. No membership editing yet. A title makes a group, even if only two people participate. Empty title plus two participants reopens the same DM. Existing handles stay stable when a display name changes.
- Everyone in the trusted workspace can inspect Mochi memory. Chat membership limits normal reads. No confidentiality guarantee. Do not rely on browser profiles as a security boundary. Bot identity still depends on its notebook path. Renaming/deleting/recreating a bot needs design work before production.

### One turn, end to end

1. `Rooms.post` validates membership, body (1–32,000 characters after trimming) and same-chat parent. It stores one post, updates spans for every Mochi member and enqueues recipients in one transaction. A quote is only a parent ID. The mention pattern is `(?<![\w@.-])@([\w-]+)(?![\w-])`. Matching is case-insensitive against room handles. Use the handle chip for names with spaces. Repeated mentions deduplicate. Mention-looking text inside prose or code can trigger a turn. No natural-language intent classification.
2. A human post starts a chain. A bot post can wake another bot in that group. `unique(root,actor)` permits each bot one delivery in that chain, preventing ping-pong. A new human message starts a new chain, even as a reply. This is not exactly-once delivery of HTTP submissions: if the human POST is sent twice, there can be two roots.
3. `Runner.dispatch()` runs on send and roughly every 0.6s. It claims queued jobs in post order and skips busy paths. Different Mochis can work concurrently. A bot handles one Rooms turn at a time across its conversations. A waiting job gets its context **when picked up**, not when posted. Newer posts can already be visible when replying to an older target.
4. `BotHub._bootstrap` ensures the bot's kernel, system prompt, tool setup and memory note. The runner chooses the last unskipped setup cell before the first prompt. It calls `POST /api/kernels/{kid}/prompt` with `text`, `msgid` and `use_thinking`. Rustygate supplies the prefix through `msgid` and inherited context. Rooms chat is not appended as notebook prompts. Setup added after a legacy prompt can fall outside the prefix. The kernel is persistent even though each turn gets newly assembled text.
5. The server consumes NDJSON through the final `reply`. It does not post transient chunks. It strips tool transcripts, posts the final response with its parent and commits delivery completion with the post. A browser disconnect should leave the server task running. A lost upstream HTTP stream is different: it can cancel the Rustygate turn. Verify real model error responses before assuming the final text proves success.
6. A restart changes `running` to `interrupted`; `queued` stays eligible. No automatic resubmission of uncertain work. Inspect actual effects before sending a fresh request. One server per database: another server could mark the first one's live requests interrupted. No background continuation through a full instance reboot unless the app is relaunched.

### Memory as built, not as proposed

Every bot in the chat gets a leaf for every post, even its own posts and ones that do not address it. A leaf stores a label plus a clipped 120-character excerpt. Matching equal-size spans merge on append by keeping a short beginning and end. Children and original posts remain. The timeline walks backwards over the largest available spans and displays them oldest first. This can collapse 64 posts into one excerpt. No model, embeddings or byte-budgeted view. For recall tests, use details in the middle of an old span, not just its first or last post.

`Rooms.context` includes self, room name/ID, current handles, timeline, up to 12 latest in-room rows excluding the target, at most six other-chat rows from the latest 16 visible posts, the quoted post if any, and the full target. Brief rows use 600-character clips. The target may also occur in a timeline excerpt. History data escapes backticks separately from the intentional tool references. No separate tool/event/thought log in Rooms. Normal Mochi `remember`/`recall` and shared memory notes still exist. Tool access and the exact prefix need a live test.

| Tool | Use |
|---|---|
| `chat_list()` | List chats for the current bot. A blank title means DM. |
| `chat_read(chat, before=0, limit=20)` | Page backward using the earliest returned post ID. Max 30, chronological order. |
| `chat_search(query, chat=0, limit=10)` | Literal substring search, all joined chats by default. Max 30. SQLite `lower`, not semantic search. |
| `chat_message(message)` | Retrieve a full original by global post ID. |
| `chat_zoom(first, size)` | Expand an actual timeline span into children. At size 1 return the original. Use the returned IDs, not guessed contiguous ones. |

The agent cannot use a general `send`, `dm` or `remind` Rooms tool yet. It answers in the current chat. The legacy `ask_teammate` delegates through the bot workspace and is not a visible group reply. To exercise the new path explicitly ask for a literal handle in the public response.

### Why not wire in Agentlife yet?

Rens's separate `agentlife` project inspired the durable inbox. Its `Runtime.step()` targets a registered notebook, appends a tagged saved prompt and uses the shell channel. It watches for completion and reconciles saved output after disruption. It provides schedules, SDK events and attention marks. It is not in this repo or used in the trial. Rooms chose text-only turns and a small local inbox to test the interaction model without appending every social exchange to a bot dialog. If integrating later, use one delivery owner. Preserve chat/post/recipient IDs, separate private execution details from visible replies and do not replay ambiguous effects. Never start two independent dispatchers for the same message.

## Verification checklist for the new instance

Already checked in the original notebook: Python parsing, JS parsing, three storage/routing tests, and the asynchronous fake-gateway test run directly. A separate temporary handler exercise simulated two people and two bot replies. It did not exercise real HTTP middleware, providers, the real browser or the Solveit proxy. FastHTML imports were restricted inside the AI tool sandbox. The later **user-launched** process failed for the separate dependency reason above. Nothing went live there. Rerun the standard test command here.

Use trial accounts and harmless facts. Model-backed tests spend inference. Establish the following in order:

1. Start the server, verify local status and open the actual URL as a signed-in user. Try a signed-out browser without a valid session. Confirm the instance or Mochi blocks access before sharing any link. Check browser console and network errors. Do not mistake the initial HTML for successful API requests.
2. Set a name. Verify Ricy, Green Tea, Taro and Yuzu exist on fresh seed. In a second authorised account or a second trusted local browser profile, set a different name. Refresh and confirm identity persists. Create a DM, reopen it and verify the same history. Named groups should not be confused with DMs.
3. DM Ricy twice while it is busy. Expect two ordered jobs and two replies in the DM. No `@` needed. Check the underlying notebook did not acquire these chat turns.
4. Create a group with Ricy, Green Tea and one or two people. Send `What should we work on?` and a plain `Ricy` without `@`. Expect zero jobs, but both messages appear in both bots' timelines. Use `@ricy hello`; expect only Ricy unless it deliberately pings another member. Reply to Ricy, verify the handle auto-fills. Delete just that handle and send: quote remains, no job. Test Cancel separately. Mention both bots and test duplicate handles.
5. Ask Ricy to put `@green-tea` in its answer to ask Green Tea a question. Green Tea should respond once. A return mention should not send Ricy into a loop. Only the actual unique handles shown in the UI count. Check all authors/parents in both browsers.
6. Retrieval test: put a harmless invented project fact in the middle of a long DM or group post, beyond 600 characters and away from the end. Add other activity. In another chat ask Ricy to use `chat_search` and `chat_message` to find that fact, report the original ID and quote the relevant fragment. Check against the source. Use **Memory** to expand the associated span to the leaf. A correct answer from the immediate context alone does not demonstrate tool use. Check whether all five tools resolve in the actual bot kernel. Do not expose tool credentials in chat.
7. Close the tab after sending and reopen it. Check that the answer persisted. With only harmless work and Rens's agreement, stop the trial mid-turn, restart, and check interrupted vs queued state. Never use irreversible tools in a crash test. Verify the old bot UI and approval path still work.

Read-only diagnostics from the checkout, after startup. Omit message text and secrets from shared logs:

```bash
python - <<'PY'
from pathlib import Path
import sqlite3
p = Path.home()/'mochi-rooms-trial-data/mochi.rooms.sqlite'
with sqlite3.connect(p.as_uri()+'?mode=ro', uri=True) as db:
    print('recent deliveries:', db.execute('select post,actor,root,state,response from inbox order by post desc limit 12').fetchall())
    print('recent posts:', db.execute('select id,chat,author,parent from posts order by id desc limit 12').fetchall())
PY
```

## What to do next

First fix reproducible launch, auth, routing or tool failures in the branch, with a failing test where possible. Work in small steps and let Rens try the result. Don't spend time on a new UI framework, migration or a background compactor before the three-chat experiment. Record the verified URL pattern, test results, failures, branch and commit for the next handoff. Don't write real chat data into Git.

After that trial, the main design question is recall quality: do simple excerpts plus search suffice? If not, implement the saved byte-budgeted UniiChat view incrementally and compare on the same cross-room retrieval tasks. Other known limitations: no unread badges, live token stream, room membership changes, conversation export or signed cross-device profile fallback. The picker can retain stale actors after deleting a bot. UI polls and assembles whole room snapshots. The memory inspector is workspace-wide for trusted users. No notebook data migration or production multi-tenant security has been attempted.
