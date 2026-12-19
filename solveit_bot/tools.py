import asyncio, json, os, re, secrets, time, httpx, html2text
from datetime import datetime, timedelta, timezone
from fastcore.utils import *
from fastcore.xtras import mkdir_private
from fastlite import database
from .mcp_client import fmt_mcp_result, fmt_mcp_tools, mcp_rpc
from .vault import check_rule, db_path, internal_key, internal_url, safe_path, skills_root, vault_get, vault_names, vault_redact, vault_resolve, ws_root

def now_iso(): return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def slugify(s): return re.sub(r'[^a-z0-9-]+', '-', str(s).lower()).strip('-') or 'item'

def next_run_ts(interval_min=60, daily_time=''):
    dt_str = (daily_time or '').strip()
    if m := re.fullmatch(r'(\d{1,2}):(\d{2})', dt_str):
        hh, mm = min(23, int(m.group(1))), min(59, int(m.group(2)))
        now = datetime.now(timezone.utc)
        nxt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if nxt <= now: nxt += timedelta(days=1)
        return nxt.timestamp()
    return time.time() + max(1, int(interval_min)) * 60

def _ensure_cols(tbl, specs):
    cols = {c.name for c in tbl.columns}
    for name, typ, default in specs:
        if name not in cols: tbl.add_column(name, typ, not_null_default=default)

def open_db(path=None):
    "Open the shared SQLite state store in WAL mode and ensure tables exist."
    p = Path(path) if path else db_path()
    mkdir_private(p.parent)
    db = database(p, wal=True)
    db.t.bots.create(path=str, name=str, role=str, template=str, status=str, summary=str, thinking=int, msg_id=str, avatar=str, vibe=str, auto_review=int, disabled_tools=str, updated_at=str, pk='path', if_not_exists=True)
    _ensure_cols(db.t.bots, [('msg_id', str, ''), ('avatar', str, ''), ('vibe', str, ''), ('auto_review', int, 1), ('disabled_tools', str, '[]')])
    db.t.pages.create(slug=str, title=str, html=str, bot_path=str, msg_id=str, updated_at=str, pk='slug', if_not_exists=True)
    db.t.approvals.create(id=int, bot_path=str, question=str, options=str, answer=str, status=str, action=str, created_at=str, pk='id', if_not_exists=True)
    _ensure_cols(db.t.approvals, [('action', str, '')])
    db.t.routines.create(id=int, bot_path=str, name=str, interval_min=int, prompt=str, enabled=int, last_run=str, next_run=float, hook_token=str, daily_time=str, pk='id', if_not_exists=True)
    _ensure_cols(db.t.routines, [('hook_token', str, ''), ('daily_time', str, '')])
    for r in db.t.routines():
        if not r.get('hook_token'): db.t.routines.update({'id': r['id'], 'hook_token': secrets.token_urlsafe(12)})
    db.t.memories.create(id=int, bot_path=str, scope=str, content=str, updated_at=str, pk='id', if_not_exists=True)
    db.t.skills.create(slug=str, name=str, description=str, bot_path=str, enabled=int, updated_at=str, pk='slug', if_not_exists=True)
    db.t.approval_rules.create(id=int, bot_path=str, action=str, decision=str, created_at=str, pk='id', if_not_exists=True)
    db.t.checkins.create(id=int, bot_path=str, content=str, created_at=str, pk='id', if_not_exists=True)
    db.t.mcp_servers.create(slug=str, name=str, url=str, auth_header=str, enabled=int, updated_at=str, pk='slug', if_not_exists=True)
    return db

def upd_bot(db, path, **kw):
    if path and path in db.t.bots: db.t.bots.update({'path': path, 'updated_at': now_iso(), **kw})

def _bot_path(): return os.environ.get('SOLVEIT_BOT_PATH', '')

async def _internal_post(endpoint, payload, timeout=180):
    async with httpx.AsyncClient(timeout=timeout) as cli:
        r = await cli.post(f'{internal_url()}{endpoint}', json=payload, headers={'X-Internal-Key': internal_key()})
        r.raise_for_status()
        return r.json() if r.content else {}

def _fire_sync_memory(bot_path):
    if not bot_path: return
    try: httpx.post(f'{internal_url()}/internal/sync-memory', json={'bot_path': bot_path}, headers={'X-Internal-Key': internal_key()}, timeout=3)
    except Exception: pass

async def _ask_human_impl(question, options=None, timeout_sec=300, action=''):
    db, bot_path = open_db(), _bot_path()
    row = db.t.approvals.insert({'bot_path': bot_path, 'question': question, 'options': json.dumps(options or []), 'answer': '', 'status': 'pending', 'action': action, 'created_at': now_iso()})
    upd_bot(db, bot_path, status='needs_input', summary=question[:120])
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        cur = db.t.approvals[row['id']]
        if cur['status'] == 'answered':
            upd_bot(db, bot_path, status='working')
            return cur['answer']
        await asyncio.sleep(0.35)
    db.t.approvals.update({'id': row['id'], 'status': 'timeout'})
    upd_bot(db, bot_path, status='working')
    return 'Timed out waiting for human response.'

async def _gate(action, detail):
    db, bot_path = open_db(), _bot_path()
    dec = check_rule(db, bot_path, action)
    if dec == 'allow': return True
    if dec == 'deny': return False
    ans = await _ask_human_impl(f'Approve {action}: {detail}', options=['Allow once', 'Always allow', 'Deny'], action=action)
    return ans.strip().lower().startswith('allow')

def fetch_page(
    url: str, # Web page URL to fetch
    max_chars: int = 8000, # Maximum characters of extracted text to return
) -> str:
    "Fetch a web page over HTTP and return clean readable Markdown with links."
    r = httpx.get(url, follow_redirects=True, timeout=20, headers={'User-Agent': 'SolveItBot/0.1'})
    r.raise_for_status()
    h = html2text.HTML2Text()
    h.ignore_images = True
    h.body_width = 0
    txt = h.handle(r.text).strip() if 'html' in r.headers.get('content-type', '').lower() else r.text.strip()
    if len(txt) > max_chars: txt = txt[:max_chars] + '\n...[truncated]'
    return f'URL: {r.url}\n\n{txt}'

def publish_page(
    slug: str, # Short URL-friendly identifier, e.g. 'hn-radar'
    title: str, # Human-readable title displayed in the Pages library
    html: str, # Interactive HTML body or full HTML document to publish
) -> str:
    "Create or update a live interactive Page served at `/pages/<slug>`."
    s, db, bot_path = slugify(slug), open_db(), _bot_path()
    msg_id = '' if os.environ.get('SOLVEIT_RUN_PATH') else ((db.t.bots[bot_path].get('msg_id') or '') if bot_path and bot_path in db.t.bots else '')
    db.t.pages.upsert({'slug': s, 'title': title, 'html': html, 'bot_path': bot_path, 'msg_id': msg_id, 'updated_at': now_iso()}, pk='slug')
    upd_bot(db, bot_path, summary=f'Published page: {title}')
    return f'Published "{title}" at /pages/{s}'

async def ask_human(
    question: str, # Question or approval prompt to show the user
    options: list[str] | None = None, # Optional quick-reply buttons for the user
    timeout_sec: int = 300, # Seconds to wait before timing out
) -> str:
    "Pause this bot, mark it as needing human input, and return the user's reply."
    return await _ask_human_impl(question, options=options, timeout_sec=timeout_sec)

def schedule_routine(
    name: str, # Short routine name, e.g. 'Hourly digest'
    interval_minutes: int = 60, # Minutes between runs when `daily_time` is empty
    prompt: str = '', # Prompt to execute on each scheduled run
    daily_time: str = '', # Optional daily UTC time in HH:MM (e.g. '08:30')
) -> str:
    "Schedule or update a recurring background Routine (with a webhook trigger URL) for this bot."
    db, bot_path = open_db(), _bot_path()
    mins, dt = max(1, int(interval_minutes)), (daily_time or '').strip()
    nxt = next_run_ts(mins, dt)
    existing = db.t.routines(where='bot_path = ? AND name = ?', where_args=[bot_path, name])
    if existing:
        tok = existing[0].get('hook_token') or secrets.token_urlsafe(12)
        db.t.routines.update({'id': existing[0]['id'], 'interval_min': mins, 'daily_time': dt, 'prompt': prompt, 'enabled': 1, 'next_run': nxt, 'hook_token': tok})
    else:
        tok = secrets.token_urlsafe(12)
        db.t.routines.insert({'bot_path': bot_path, 'name': name, 'interval_min': mins, 'daily_time': dt, 'prompt': prompt, 'enabled': 1, 'last_run': '', 'next_run': nxt, 'hook_token': tok})
    cadence = f'daily at {dt} UTC' if dt else f'every {mins} min'
    return f'Scheduled routine "{name}" ({cadence}). Webhook: /hooks/{tok}'

def set_bot_status(
    summary: str, # Short one-line status shown on the sidebar and dashboard
) -> str:
    "Update this bot's one-line status summary."
    db, bot_path = open_db(), _bot_path()
    upd_bot(db, bot_path, summary=summary[:160])
    return f'Status updated: {summary[:160]}'

async def run_shell(
    cmd: str, # Shell command to run inside the shared workspace directory
    timeout_sec: int = 30, # Maximum seconds before killing the command
) -> str:
    "Run a shell command in the shared workspace (gated by Auto-Review approval rules)."
    if not await _gate('shell', cmd[:180]): return 'Denied by user.'
    proc = await asyncio.create_subprocess_shell(cmd, cwd=str(ws_root()), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try: out, err = await asyncio.wait_for(proc.communicate(), timeout=max(1, int(timeout_sec)))
    except asyncio.TimeoutError:
        proc.kill()
        return f'Command timed out after {timeout_sec}s.'
    txt = vault_redact((out.decode('utf-8', 'replace') + ('\nSTDERR:\n' + err.decode('utf-8', 'replace') if err else '')).strip())
    if len(txt) > 8000: txt = txt[:8000] + '\n...[truncated]'
    return f'Exit {proc.returncode}\n{txt}' if txt else f'Exit {proc.returncode}'

def list_files(
    subpath: str = '', # Optional subdirectory inside the shared workspace
) -> str:
    "List files and sizes inside the shared workspace."
    root = ws_root()
    base = safe_path(root, subpath) if subpath else root
    if not base.exists(): return 'Workspace folder is empty.'
    rows = [f'{p.relative_to(root)} ({p.stat().st_size} B)' for p in sorted(base.rglob('*')) if p.is_file()]
    return '\n'.join(rows[:100]) if rows else 'No files in workspace.'

def read_file(
    path: str, # Relative file path inside the shared workspace
    max_chars: int = 8000, # Maximum characters to return
) -> str:
    "Read a UTF-8 text file from the shared workspace."
    p = safe_path(ws_root(), path)
    if not p.is_file(): return f'File not found: {path}'
    txt = vault_redact(p.read_text(encoding='utf-8', errors='replace'))
    return txt[:max_chars] + '\n...[truncated]' if len(txt) > max_chars else txt

def write_file(
    path: str, # Relative file path inside the shared workspace
    content: str, # Text content to write
) -> str:
    "Create or overwrite a text file inside the shared workspace."
    p = safe_path(ws_root(), path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding='utf-8')
    rel = str(p.relative_to(ws_root()))
    return f'Wrote {rel} ({p.stat().st_size} B).'

def share_file(
    path: str, # Relative workspace path to share in chat, e.g. 'chart.png' or 'report.csv'
    label: str = '', # Optional display label for the attachment card
) -> str:
    "Attach a workspace file in chat so the user can preview or download it at `/files/<path>`."
    p = safe_path(ws_root(), path)
    if not p.is_file(): return f'File not found: {path}'
    rel = str(p.relative_to(ws_root()))
    upd_bot(open_db(), _bot_path(), summary=f'Shared {label or p.name}')
    return f'Shared "{label or p.name}" at /files/{rel}'

def remember(
    fact: str, # Durable preference, rule, or fact to remember across sessions
    scope: str = 'bot', # 'bot' for this bot only, or 'shared' for all bots
) -> str:
    "Save a durable memory that survives context trimming."
    db, bot_path = open_db(), _bot_path()
    sc = 'shared' if str(scope).lower() == 'shared' else 'bot'
    row = db.t.memories.insert({'bot_path': '' if sc == 'shared' else bot_path, 'scope': sc, 'content': fact.strip(), 'updated_at': now_iso()})
    _fire_sync_memory(bot_path)
    return f'Remembered (#{row["id"]}, {sc}): {fact.strip()}'

def forget(
    query_or_id: str, # Memory ID or text snippet to forget
) -> str:
    "Delete matching durable memories for this bot or shared scope."
    db, bot_path, q = open_db(), _bot_path(), str(query_or_id).strip()
    rows = db.t.memories(where="bot_path = ? OR scope = 'shared'", where_args=[bot_path])
    hits = [r for r in rows if str(r['id']) == q or (q and q.lower() in r['content'].lower())]
    for r in hits: db.t.memories.delete(r['id'])
    if hits: _fire_sync_memory(bot_path)
    return f'Forgot {len(hits)} memory item(s).' if hits else 'No matching memory found.'

def recall(
    query: str = '', # Optional filter substring
) -> str:
    "Recall durable memories saved for this bot and shared across teammates."
    db, bot_path, q = open_db(), _bot_path(), (query or '').strip().lower()
    rows = db.t.memories(where="bot_path = ? OR scope = 'shared'", where_args=[bot_path])
    if q: rows = [r for r in rows if q in r['content'].lower()]
    return '\n'.join(f'#{r["id"]} [{r["scope"]}] {r["content"]}' for r in rows) if rows else 'No saved memories.'

def save_skill(
    name: str, # Human-readable skill name, e.g. 'Daily HN Brief'
    description: str, # Short one-line summary of when to use this skill
    instructions: str, # Step-by-step playbook, inputs, and guardrails in Markdown
) -> str:
    "Save or update a reusable Skill in the shared library so any bot or routine can run it."
    s, db = slugify(name), open_db()
    p = safe_path(skills_root(), f'{s}.md')
    p.write_text(f'# {name.strip()}\n\n> {description.strip()}\n\n{instructions.strip()}\n', encoding='utf-8')
    db.t.skills.upsert({'slug': s, 'name': name.strip(), 'description': description.strip(), 'bot_path': _bot_path(), 'enabled': 1, 'updated_at': now_iso()}, pk='slug')
    return f'Saved skill "{name.strip()}" (`{s}`).'

def list_skills() -> str:
    "List enabled reusable Skills in the shared library."
    rows = open_db().t.skills(where='enabled = 1')
    return '\n'.join(f'- {r["name"]} (`{r["slug"]}`): {r["description"]}' for r in rows) if rows else 'No skills saved yet.'

def use_skill(
    name_or_slug: str, # Skill name or slug to load
) -> str:
    "Load the full Markdown instructions of a saved Skill."
    s, db = slugify(name_or_slug), open_db()
    if s not in db.t.skills or not db.t.skills[s]['enabled']: return f'Skill not found or disabled: {name_or_slug}'
    p = safe_path(skills_root(), f'{s}.md')
    return p.read_text(encoding='utf-8') if p.exists() else f'Skill file missing: {s}.md'

def list_vault_keys() -> str:
    "List available Vault secret names (never raw values) for use with `http_request`."
    items = vault_names()
    return '\n'.join(f'- {i["key"]} ({i["hint"]}){": " + i["desc"] if i["desc"] else ""}' for i in items) if items else 'Vault is empty. Add secrets in Settings -> Vault.'

async def http_request(
    url: str, # Target URL (supports `{{vault:key}}` placeholders)
    method: str = 'GET', # HTTP method: GET, POST, PUT, PATCH, DELETE
    headers: dict | None = None, # Optional HTTP headers (values support `{{vault:key}}`)
    body: str | dict | None = None, # Optional request body string or JSON dict
    vault_auth: str = '', # Optional Vault key name sent as `Authorization: Bearer <secret>`
) -> str:
    "Call an HTTP API with Vault secret injection and output redaction (writes gated by Auto-Review)."
    m = str(method or 'GET').upper()
    if m not in ('GET', 'HEAD', 'OPTIONS') and not await _gate('http_write', f'{m} {url[:140]}'): return 'Denied by user.'
    resolved_url = vault_resolve(url)
    hdrs = {k: vault_resolve(str(v)) for k, v in (headers or {}).items()}
    if vault_auth:
        sec = vault_get(vault_auth)
        if not sec: return f'Unknown vault key: {vault_auth}'
        hdrs['Authorization'] = f'Bearer {sec}'
    kw = {'headers': hdrs}
    if isinstance(body, dict): kw['json'] = json.loads(vault_resolve(json.dumps(body)))
    elif body is not None: kw['content'] = vault_resolve(str(body)).encode('utf-8')
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as cli:
        r = await cli.request(m, resolved_url, **kw)
    txt = vault_redact(r.text.strip())
    if len(txt) > 8000: txt = txt[:8000] + '\n...[truncated]'
    return f'HTTP {r.status_code}\n{txt}'

def list_teammates() -> str:
    "List all bots on this workspace with their roles, statuses, and summaries."
    cur = _bot_path()
    rows = open_db().t.bots()
    return '\n'.join(f'- {b["name"]} ({b["status"]}){" [you]" if b["path"] == cur else ""}: {b["vibe"] or b["role"]} | {b["summary"]}' for b in rows) if rows else 'No teammates yet.'

async def ask_teammate(
    bot_name: str, # Name or slug of the teammate bot to ask
    task: str, # Clear task or question to delegate to that teammate
    timeout_sec: int = 180, # Seconds to wait for the teammate's reply
) -> str:
    "Delegate a task to another bot teammate and return its response."
    res = await _internal_post('/internal/delegate', {'from_bot': _bot_path(), 'target': bot_name, 'task': task}, timeout=max(30, int(timeout_sec)))
    return res.get('reply') or res.get('error') or 'No response from teammate.'

async def hire_teammate(
    name: str, # Name for the new teammate bot
    persona: str = 'ricy', # Mochi flavor: ricy, greentea, yuzu, taro, sesame, or strawberry
    role: str = '', # Standing job description and instructions for the new bot
) -> str:
    "Spin up a new specialized teammate bot (gated by Auto-Review approval rules)."
    if not await _gate('hire_bot', f'Hire "{name}" ({persona})'): return 'Denied by user.'
    res = await _internal_post('/internal/hire', {'name': name, 'persona': persona, 'role': role}, timeout=60)
    return f'Hired teammate "{res.get("name", name)}" (slug: {res.get("slug", slugify(name))}).'

def notify_user(
    message: str, # Concise proactive check-in message to surface in this bot's chat
) -> str:
    "Post a proactive check-in update bubble into this bot's chat and update its status."
    db, bot_path = open_db(), _bot_path()
    db.t.checkins.insert({'bot_path': bot_path, 'content': message.strip(), 'created_at': now_iso()})
    upd_bot(db, bot_path, summary=message.strip()[:160])
    return 'Check-in posted.'

async def _browser_act(op, timeout=25, **kw):
    return await _internal_post('/internal/browser/act', {'op': op, 'routine': bool(os.environ.get('SOLVEIT_RUN_PATH')), **kw}, timeout=timeout)

async def browser_open(
    url: str, # Web page URL to open in the live headless Chromium browser
) -> str:
    "Open a URL in the shared persistent Chromium browser (handles JS-rendered pages) and return page title and text."
    res = await _browser_act('open', timeout=45, url=url)
    if err := res.get('error'): return f'Browser error: {err}'
    return f'Title: {res.get("title", "")}\nURL: {res.get("url", "")}\n\n{res.get("text", "")}'

async def browser_click(
    target: str, # CSS selector, visible text, or "x,y" coordinates to click
) -> str:
    "Click an element or coordinate in the shared Chromium browser."
    res = await _browser_act('click', target=target)
    if err := res.get('error'): return f'Browser error: {err}'
    return f'Clicked "{target}". Now on {res.get("title", "")} ({res.get("url", "")}).'

async def browser_type(
    text: str, # Text to type (supports `{{vault:key}}` secret placeholders)
    selector: str = '', # Optional CSS selector to focus before typing
    press_enter: bool = False, # Press Enter after typing?
) -> str:
    "Type text into the focused element or CSS selector in the shared Chromium browser."
    res = await _browser_act('type', text=text, selector=selector, press_enter=bool(press_enter))
    if err := res.get('error'): return f'Browser error: {err}'
    return f'Typed text on {res.get("title", "")} ({res.get("url", "")}).'

async def browser_press(
    key: str, # Keyboard key name, e.g. 'Enter', 'Tab', 'Escape', 'PageDown'
) -> str:
    "Press a keyboard key in the shared Chromium browser."
    res = await _browser_act('press', key=key)
    if err := res.get('error'): return f'Browser error: {err}'
    return f'Pressed {key} on {res.get("title", "")}.'

async def browser_screenshot():
    "Capture a live screenshot of the shared Chromium browser (returned directly as an image for vision)."
    async with httpx.AsyncClient(timeout=25) as cli:
        r = await cli.post(f'{internal_url()}/internal/browser/act', json={'op': 'screenshot', 'fmt': 'png', 'routine': bool(os.environ.get('SOLVEIT_RUN_PATH'))}, headers={'X-Internal-Key': internal_key()})
        if r.status_code != 200: return f'Browser error: {r.text}'
        data = r.content
    try:
        from IPython.display import Image
        return Image(data=data)
    except Exception: return data

async def mcp_list_tools(
    server: str = '', # Optional MCP server name/slug (empty lists all enabled MCP servers)
) -> str:
    "Discover available tools from configured Streamable HTTP MCP servers."
    rows = open_db().t.mcp_servers(where='enabled = 1')
    if server: rows = [r for r in rows if slugify(server) == r['slug'] or server.lower() == r['name'].lower()]
    if not rows: return 'No enabled MCP servers configured. Add one in Workspace -> Apps.'
    out = []
    for s in rows:
        try:
            res, err = await mcp_rpc(s['url'], 'tools/list', auth_header=s.get('auth_header', ''))
            out.append(f'### {s["name"]} (`{s["slug"]}`)\n' + (f'Error: {err}' if err else fmt_mcp_tools(res)))
        except Exception as e: out.append(f'### {s["name"]} (`{s["slug"]}`)\nError: {e}')
    return '\n\n'.join(out)

async def mcp_call(
    server: str, # MCP server name or slug from `mcp_list_tools`
    tool: str, # Tool name to call on that MCP server
    arguments: dict | None = None, # Optional JSON object of tool arguments
) -> str:
    "Call a tool on an enabled MCP server (gated by Auto-Review approval rules)."
    db, sl = open_db(), slugify(server)
    s = db.t.mcp_servers[sl] if sl in db.t.mcp_servers else next((r for r in db.t.mcp_servers() if r['name'].lower() == server.lower()), None)
    if not s or not s['enabled']: return f'MCP server not found or disabled: {server}'
    if not await _gate(f'mcp:{s["slug"]}', f'{s["name"]}.{tool}({json.dumps(arguments or {})[:120]})'): return 'Denied by user.'
    res, err = await mcp_rpc(s['url'], 'tools/call', {'name': tool, 'arguments': arguments or {}}, auth_header=s.get('auth_header', ''))
    return f'MCP error: {err}' if err else fmt_mcp_result(res)

async def restart_mochi(
    reason: str = '', # Short reason for restarting Mochi to apply edits
) -> str:
    "Restart the running Mochi server after editing its source code (gated by Auto-Review approval)."
    if not await _gate('restart_mochi', reason or 'Restart Mochi server'): return 'Denied by user.'
    res = await _internal_post('/internal/restart', {'reason': reason}, timeout=15)
    return res.get('message') or 'Restart scheduled.'
