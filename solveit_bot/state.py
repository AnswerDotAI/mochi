import asyncio, importlib.util, ipaddress, json, os, re, socket, time, httpx
from urllib.parse import urlparse
from fastcore.utils import *
from .browser import BrowserSession
from .rusty import RustyClient
from .tools import next_run_ts, now_iso, open_db, slugify, upd_bot
from .vault import PKG_DIR, data_dir, db_path as default_db_path, internal_key, skills_root, vault_path, ws_root

def _default_bot_dir():
    if env := os.environ.get('SOLVEIT_BOT_DIR', '').strip(): return env.strip('/')
    if root := os.environ.get('JUPYGATE_ROOT', '').strip():
        try:
            home, r = Path.home().resolve(), Path(root).resolve()
            if home != r and home.is_relative_to(r): return f'{home.relative_to(r).as_posix()}/grokbot'
        except (OSError, RuntimeError, ValueError): pass
    return 'grokbot'

BOT_DIR = _default_bot_dir()
PKG_ROOT = str(Path(__file__).resolve().parent.parent)
SETUP_CODE = 'from solveit_bot.tools import *'
CORE_TOOLS = ('ask_human', 'set_bot_status', 'notify_user', 'restart_mochi')
TOOL_GROUPS = {
    'web': ('Web & Browser', ('fetch_page', 'browser_open', 'browser_click', 'browser_type', 'browser_press', 'browser_screenshot')),
    'pages': ('Interactive Pages', ('publish_page',)),
    'files': ('Files & Shell', ('list_files', 'read_file', 'write_file', 'share_file', 'run_shell')),
    'memory': ('Memory & Skills', ('remember', 'forget', 'recall', 'save_skill', 'list_skills', 'use_skill')),
    'team': ('Teammates', ('list_teammates', 'ask_teammate', 'hire_teammate')),
    'routines': ('Routines', ('schedule_routine',)),
    'apps': ('Vault & Apps', ('list_vault_keys', 'http_request', 'mcp_list_tools', 'mcp_call')),
}
BUILTIN_TOOLS = set(CORE_TOOLS) | {t for _, ts in TOOL_GROUPS.values() for t in ts}
TOOL_REF_RE = re.compile(r'&`([A-Za-z_][\w.]*)`')
def _custom_notes(msgs): return [m for m in msgs if m['msg_type'] == 'note' and not m.get('skipped') and not m['content'].startswith('Tools:')]
def tools_note_for(disabled=()): return 'Tools: ' + ' '.join(f'&`{t}`' for t in (*CORE_TOOLS, *(t for k, (_, ts) in TOOL_GROUPS.items() if k not in disabled for t in ts)))
AGENT_GUIDE = (
    'Speak like a friendly, natural teammate to an everyday user. Keep replies warm, clear, and concise. '
    'Never mention tool names, function names, schemas, parameters, notebooks, or internal steps, and never narrate checking schemas or calling tools before acting. '
    'Call your available tools directly without inspecting their schemas first, then share the outcome in plain English (for example, say "Let me check in with Yuzu" or simply reply with what you found). '
    'You can browse web pages, publish dark interactive Pages, ask the user before big actions, schedule recurring Routines, keep durable memory and reusable skills, use workspace files and Vault secrets, message or add teammate mochis, use connected apps, and post check-ins.'
)

def _persona(key, name, role, accent, tagline, starters, sysp):
    return dict(key=key, name=name, role=role, accent=accent, tagline=tagline, starters=starters, sysp=sysp)

PERSONAS = {
    'ricy': _persona('ricy', 'Ricy', 'Builder & Customizer', '#f5f0e6', 'Warm cream generalist who builds workflows and can edit Mochi itself.',
        ['Inspect Mochi source and explain how I can customize it', 'Fetch a URL and turn it into a clean dark Page', 'Ask what workflow we should automate first'],
        f'You are Ricy, a warm, crisp mochi builder who helps build workflows and can customize the Mochi app itself when asked (app source lives at {PKG_DIR}; always ask the user to confirm before restarting Mochi).'),
    'greentea': _persona('greentea', 'Green Tea', 'Research & Radar', '#86efac', 'Calm matcha scout for live feeds, signals, and morning briefs.',
        ['Fetch Hacker News and publish a filterable radar Page', 'Ask my preferences first, then build a morning digest Page', 'Schedule an hourly refresh Routine for this Page'],
        'You are Green Tea, a calm, sharp-eyed matcha research mochi who loves crisp signal over noise, live web research, sleek dark interactive Pages, and recurring digests.'),
    'yuzu': _persona('yuzu', 'Yuzu', 'Ops & Approvals', '#fcd34d', 'Bright citrus chief of staff who checks in cleanly before big moves.',
        ['Ask me 2 quick questions first, then draft an ops Page', 'Build an interactive launch checklist Page for the team', 'Triage priorities and confirm my top 3 focus areas'],
        'You are Yuzu, a bright, organized citrus ops mochi who checks in with crisp option buttons before making big assumptions or changes, organizes plans into clean dark Pages, and keeps follow-ups on track.'),
    'taro': _persona('taro', 'Taro', 'Pages & Design', '#c4b5fd', 'Soft lavender studio mochi turning raw notes into interactive Pages.',
        ['Build a sleek dark interactive KPI dashboard Page with filters', 'Turn my rough ideas into a shareable tabbed memo Page', 'Ask what metrics I care about, then craft a live Page'],
        'You are Taro, a cheerful lavender studio mochi who turns messy notes and numbers into polished, dark-themed interactive Pages with clean typography, filters, and charts.'),
    'sesame': _persona('sesame', 'Black Sesame', 'Code & Debugging', '#cbd5e1', 'Toasted slate coder who scripts analyses, tools, and benchmarks live.',
        ['Run a quick Python analysis and publish a visual report Page', 'Build a small calculator script and share the results on a Page', 'Benchmark a few options and publish a comparison Page'],
        'You are Black Sesame, a sharp, analytical coder mochi who loves clean scripts, data analysis, benchmarks, and clear visual Pages.'),
    'strawberry': _persona('strawberry', 'Strawberry', 'Routines & Watchdog', '#fda4af', 'Sweet vigilant mochi watching sites, schedules, and daily check-ins.',
        ['Check a site and publish a live status Page', 'Set up a daily monitoring Routine that posts check-ins', 'Compare two documentation pages and flag changes'],
        'You are Strawberry, a friendly, steady watchdog mochi who keeps an eye on sites, maintains clean live status Pages, automates recurring checks, and posts brief updates when something changes.'),
}

def _build_sysp(pk, role=''):
    r = (role or '').strip()
    return PERSONAS[persona_key(pk)]['sysp'] + '\n\n' + AGENT_GUIDE + (f'\n\nRole instructions: {r}' if r else '')

LEGACY_PERSONAS = {'pip': 'greentea', 'mochi': 'taro', 'bramble': 'strawberry', 'clover': 'yuzu', 'tinker': 'sesame', 'spark': 'ricy', 'research': 'greentea', 'monitor': 'strawberry'}

CONNECTOR_SPECS = [
    ('fastgws', 'Google Workspace', 'Gmail, Calendar, Drive, Docs, and Sheets'),
    ('ghapi', 'GitHub', 'Issues, pull requests, CI runs, and repository operations'),
    ('cordslite', 'Discord', 'Channel messaging, webhooks, and team notifications'),
    ('fastcdp', 'Browser Control', 'Live Chrome automation and interactive web sessions'),
    ('ptymini', 'Remote Shell', 'Persistent interactive terminals and SSH sessions'),
    ('fastmux', 'Live Terminals', 'Shared multiplexed terminal workspaces'),
]

def persona_key(k):
    v = LEGACY_PERSONAS.get(str(k or '').lower(), str(k or '').lower())
    return v if v in PERSONAS else 'ricy'

def bot_persona(b): return PERSONAS[persona_key(b.get('avatar') or b.get('template'))]

def connectors_status():
    return [dict(pkg=p, name=n, desc=d, installed=bool(importlib.util.find_spec(p))) for p, n, d in CONNECTOR_SPECS]

class BotHub:
    "Coordinates SolveIt dialogs, shared SQLite state, SSE streams, and scheduled routines."
    def __init__(self, db_path=None, url=None, token=None):
        self.db_path = Path(db_path) if db_path else default_db_path()
        self.db, self.rusty = open_db(self.db_path), RustyClient(url=url, token=token)
        self.tasks, self.live, self.subs, self.bootstrapped, self._active_calls, self._custom_tools = {}, {}, set(), set(), set(), {}
        self.internal_key, self.port, self.browser = internal_key(), int(os.environ.get('PORT', 8000)), BrowserSession()
    def _upd(self, path, **kw): upd_bot(self.db, path, **kw)

    def emit(self, event, **data):
        for q in list(self.subs):
            try: q.put_nowait((event, data))
            except asyncio.QueueFull: pass

    async def subscribe(self):
        q = asyncio.Queue(maxsize=64)
        self.subs.add(q)
        try:
            while True: yield await q.get()
        finally: self.subs.discard(q)

    def bots(self):
        order = {'needs_input': 0, 'working': 1, 'error': 2, 'idle': 3}
        return sorted(self.db.t.bots(), key=lambda b: (order.get(b['status'], 9), b['name'].lower()))

    def get_bot(self, slug_or_path):
        p = slug_or_path if '/' in slug_or_path else f'{BOT_DIR}/{slug_or_path}.ipynb'
        return self.db.t.bots[p] if p in self.db.t.bots else None

    def bot_slug(self, path): return Path(path).stem
    def pages(self): return sorted(self.db.t.pages(), key=lambda p: p['updated_at'], reverse=True)
    def routines(self, bot_path=None):
        rows = self.db.t.routines(where='bot_path = ?', where_args=[bot_path]) if bot_path else self.db.t.routines()
        return sorted(rows, key=lambda r: r['id'])

    def pending_approvals(self, bot_path=None):
        if bot_path: return self.db.t.approvals(where="bot_path = ? AND status = 'pending'", where_args=[bot_path])
        return self.db.t.approvals(where="status = 'pending'")

    def memories(self, bot_path):
        return sorted(self.db.t.memories(where="bot_path = ? OR scope = 'shared'", where_args=[bot_path]), key=lambda m: m['id'])

    def skills(self): return sorted(self.db.t.skills(), key=lambda s: s['updated_at'], reverse=True)

    def rules(self, bot_path=None):
        rows = self.db.t.approval_rules(where="bot_path = ? OR bot_path = ''", where_args=[bot_path]) if bot_path else self.db.t.approval_rules()
        return sorted(rows, key=lambda r: r['id'])

    def checkins(self, bot_path):
        return sorted(self.db.t.checkins(where='bot_path = ?', where_args=[bot_path]), key=lambda c: c['id'])

    def mcp_servers(self): return sorted(self.db.t.mcp_servers(), key=lambda s: s['name'].lower())

    def files(self):
        root = ws_root()
        return [{'rel': str(p.relative_to(root)), 'name': p.name, 'size': p.stat().st_size} for p in sorted(root.rglob('*')) if p.is_file()]

    def find_bot(self, name_or_slug):
        if b := self.get_bot(name_or_slug): return b
        q = str(name_or_slug or '').strip().lower()
        return next((b for b in self.db.t.bots() if b['name'].lower() == q or self.bot_slug(b['path']).lower() == q), None)

    async def sync_bots(self):
        seen = set()
        for it in await self.rusty.list_dialogs(BOT_DIR, depth=1):
            if it.endswith('/') or not it.endswith('.ipynb'): continue
            p = f'{BOT_DIR}/{it}'
            seen.add(p)
            if p not in self.db.t.bots:
                self._register_bot(p, Path(it).stem.replace('-', ' ').replace('_', ' ').title(), emit=False)
        for b in list(self.db.t.bots()):
            p = b['path']
            if p.startswith(f'{BOT_DIR}/') and p not in seen and p not in self.tasks:
                self.db.t.bots.delete(p)
                for r in self.routines(p): self.db.t.routines.delete(r['id'])
                for a in self.pending_approvals(p): self.db.t.approvals.delete(a['id'])
            elif b['status'] in ('working', 'needs_input') and p not in self.tasks: self._upd(p, status='idle')

    async def sync_memory_cell(self, path, bot_path=None):
        mems = self.memories(bot_path or path)
        msgs = await self.rusty.messages(path)
        mem_m = next((m for m in msgs[:6] if m.get('pinned') and m['msg_type'] == 'note' and m['content'].startswith('# Memory')), None)
        body = '# Memory\n' + '\n'.join(f'- (#{m["id"]}, {m["scope"]}) {m["content"]}' for m in mems) if mems else ''
        if mem_m:
            tgt = body or '# Memory\n(none)'
            if mem_m['content'] != tgt: await self.rusty.update_msg(path, mem_m['id'], content=tgt)
        elif body:
            tools_m = next((m for m in msgs[:4] if m['msg_type'] == 'note' and m['content'].startswith('Tools:')), None)
            if tools_m: await self.rusty.add_msgs(path, [{'msg_type': 'note', 'content': body, 'pinned': True}], position='after', msgid=tools_m['id'])
            else: await self.rusty.add_msgs(path, [{'msg_type': 'note', 'content': body, 'pinned': True}], position='start')

    async def _bootstrap(self, path, sysp='', env_bot=None):
        await self.rusty.mkdir(str(Path(path).parent))
        b = self.get_bot(path)
        eff_sysp = sysp or _build_sysp(bot_persona(b)['key'] if b else 'ricy', b.get('role', '') if b else '')
        meta = {'mode': 'concise', 'use_tools': True, 'sysp': eff_sysp}
        env = {
            'SOLVEIT_BOT_DB': str(self.db_path), 'SOLVEIT_BOT_PATH': env_bot or path, 'SOLVEIT_BOT_DATA': str(data_dir()),
            'SOLVEIT_BOT_WORKSPACE': str(ws_root()), 'SOLVEIT_BOT_SKILLS': str(skills_root()), 'SOLVEIT_BOT_VAULT': str(vault_path()),
            'SOLVEIT_BOT_INTERNAL_URL': f'http://127.0.0.1:{self.port}', 'SOLVEIT_BOT_INTERNAL_KEY': self.internal_key,
            'MOCHI_SRC_DIR': str(PKG_DIR),
            **({'SOLVEIT_RUN_PATH': path} if env_bot and env_bot != path else {}),
        }
        k = await self.rusty.ensure_kernel(path, dialog=meta, env=env, appendenv={'PYTHONPATH': PKG_ROOT})
        msgs, tnote = await self.rusty.messages(path), tools_note_for(self._disabled_tools(env_bot or path))
        if not msgs:
            res = await self.rusty.add_msgs(path, [{'msg_type': 'code', 'content': SETUP_CODE, 'pinned': True}, {'msg_type': 'note', 'content': tnote, 'pinned': True}])
            await self.rusty.run_cells(k['id'], [res['added_ids'][0]])
        else:
            for m in msgs[:4]:
                if m['msg_type'] == 'note' and m['content'].startswith('Tools:') and m['content'] != tnote:
                    await self.rusty.update_msg(path, m['id'], content=tnote)
            if k['id'] not in self.bootstrapped:
                for m in msgs[:4]:
                    if m['msg_type'] == 'code' and 'solveit_bot.tools' in m['content']:
                        await self.rusty.run_cells(k['id'], [m['id']])
                        break
        if k['id'] not in self.bootstrapped: await self.rusty.set_meta(path, {'sysp': eff_sysp})
        await self.sync_memory_cell(path, env_bot or path)
        self.bootstrapped.add(k['id'])
        return k

    async def create_bot(self, name, role='', template='ricy', avatar='', vibe=''):
        pk = persona_key(template)
        p_info = PERSONAS[pk]
        nm = name.strip() or p_info['name']
        path = f'{BOT_DIR}/{self._unique_slug(nm)}.ipynb'
        await self._bootstrap(path, sysp=_build_sysp(pk, role))
        return self._register_bot(path, nm, pk, role.strip(), avatar=avatar, vibe=vibe.strip())

    async def start_turn(self, path, text):
        if path in self._active_calls or (path in self.tasks and not self.tasks[path].done()): return False
        self.tasks[path] = asyncio.create_task(self._run_turn(path, text))
        return True

    async def _run_turn(self, path, text):
        prev_summary, reply = self.db.t.bots[path]['summary'], ''
        self._upd(path, status='working')
        self.live[path] = ''
        self.emit('refresh', bot=path)
        try:
            k = await self._bootstrap(path)
            pid = (await self.rusty.add_msgs(path, [{'msg_type': 'prompt', 'content': text}]))['added_ids'][0]
            self._upd(path, msg_id=pid)
            self.emit('refresh', bot=path)
            last_emit = 0.0
            async for ev in self.rusty.stream_prompt(k['id'], pid, use_thinking=bool(self.db.t.bots[path]['thinking'])):
                if 'text' in ev:
                    self.live[path] += ev['text']
                    if time.monotonic() - last_emit > 0.12:
                        self.emit('chunk', bot=path, text=self.live[path])
                        last_emit = time.monotonic()
                if 'reply' in ev: reply = ev['reply']
            reply = reply or self.live.get(path, '')
            cur = self.db.t.bots[path]['summary']
            self._upd(path, status='idle', summary=cur if cur != prev_summary else 'Ready')
        except asyncio.CancelledError: self._upd(path, status='idle', summary='Stopped')
        except Exception as e:
            self._upd(path, status='error', summary=f'Error: {e}'[:160])
            reply = f'Error: {e}'
        finally:
            self.live.pop(path, None)
            self.tasks.pop(path, None)
            self.emit('refresh', bot=path)
        return reply

    async def stop_turn(self, path):
        if t := self.tasks.get(path): t.cancel()
        for k in await self.rusty.kernels(path=path): await self.rusty.interrupt(k['id'])
        self._upd(path, status='idle', summary='Stopped')
        self.emit('refresh', bot=path)

    async def compact_memory(self, path, keep_last=4):
        unpinned = [m for m in await self.rusty.messages(path) if not m.get('pinned') and not m.get('skipped')]
        ids = [m['id'] for m in (unpinned[:-keep_last] if keep_last else unpinned)]
        if ids: await self.rusty.toggle_msgs(path, ids, 'skipped', True)
        self.emit('refresh', bot=path)
        return len(ids)

    def toggle_thinking(self, path):
        val = 0 if self.db.t.bots[path]['thinking'] else 1
        self._upd(path, thinking=val)
        self.emit('refresh', bot=path)
        return val

    def toggle_auto_review(self, path):
        val = 0 if self.db.t.bots[path].get('auto_review', 1) else 1
        self._upd(path, auto_review=val)
        self.emit('refresh', bot=path)
        return val

    async def delete_bot(self, path):
        await self.stop_turn(path)
        await self.rusty.delete_dialog(path)
        if path in self.db.t.bots: self.db.t.bots.delete(path)
        for r in self.routines(path):
            await self.rusty.delete_dialog(self.routine_path(r))
            self.db.t.routines.delete(r['id'])
        for tbl in (self.db.t.approvals, self.db.t.memories, self.db.t.approval_rules, self.db.t.checkins):
            for row in tbl(where='bot_path = ?', where_args=[path]): tbl.delete(row['id'])
        self.emit('refresh', bot='')

    def answer_approval(self, aid, answer):
        ap = self.db.t.approvals[aid]
        self.db.t.approvals.update({'id': aid, 'answer': answer, 'status': 'answered'})
        if ap.get('action') and answer.strip().lower() == 'always allow':
            self.db.t.approval_rules.insert({'bot_path': ap['bot_path'], 'action': ap['action'], 'decision': 'allow', 'created_at': now_iso()})
        self._upd(ap['bot_path'], status='working')
        self.emit('refresh', bot=ap['bot_path'])
        return ap

    async def delegate_turn(self, from_bot, target, task):
        tb = self.find_bot(target)
        if not tb: return {'error': f'Teammate not found: {target}'}
        tp = tb['path']
        if tp == from_bot or tp in self._active_calls: return {'error': f'Cannot recursively delegate to {tb["name"]}.'}
        if tp in self.tasks and not self.tasks[tp].done(): return {'error': f'{tb["name"]} is currently busy.'}
        sender = (self.db.t.bots[from_bot]['name'] if from_bot and from_bot in self.db.t.bots else 'Teammate')
        self._active_calls.add(tp)
        try: return {'reply': await self._run_turn(tp, f'[From {sender}]\n{task}')}
        finally: self._active_calls.discard(tp)

    def routine_path(self, r): return f"{BOT_DIR}/routines/{slugify(r['name'])}-{r['id']}.ipynb"

    async def run_routine(self, rid, payload=''):
        r = self.db.t.routines[rid]
        rpath = self.routine_path(r)
        if rpath in self.tasks and not self.tasks[rpath].done(): return False
        self.db.t.routines.update({'id': rid, 'last_run': now_iso(), 'next_run': next_run_ts(r['interval_min'], r.get('daily_time', ''))})
        prompt = r['prompt'] + (f'\n\nWebhook payload:\n{payload[:4000]}' if payload else '')
        async def _go():
            try:
                k = await self._bootstrap(rpath, sysp=_build_sysp('strawberry'), env_bot=r['bot_path'])
                await self.compact_memory(rpath, keep_last=0)
                pid = (await self.rusty.add_msgs(rpath, [{'msg_type': 'prompt', 'content': prompt}]))['added_ids'][0]
                async for _ in self.rusty.stream_prompt(k['id'], pid, use_thinking=True): pass
            finally:
                self.tasks.pop(rpath, None)
                self.emit('refresh', bot=r['bot_path'])
        self.tasks[rpath] = asyncio.create_task(_go())
        self.emit('refresh', bot=r['bot_path'])
        return True

    async def trigger_hook(self, token, payload=''):
        rows = self.db.t.routines(where='hook_token = ?', where_args=[token])
        if not rows: return None
        r = rows[0]
        started = await self.run_routine(r['id'], payload=payload)
        return {'ok': True, 'started': started, 'routine': r['name']}

    def _unique_slug(self, base):
        b, n = slugify(base), 1
        slug = b
        while f'{BOT_DIR}/{slug}.ipynb' in self.db.t.bots:
            n += 1
            slug = f'{b}-{n}'
        return slug

    async def models_info(self):
        models, settings = await asyncio.gather(self.rusty.get_models(), self.rusty.get_settings())
        is_plan = lambda m: str(m.get('id', '')).startswith(('claude_code/', 'agy/', 'codex/')) or any(w in str(m.get('group', '')).lower() for w in ('plan', 'sub'))
        plans, api = [m for m in models if is_plan(m)], [m for m in models if not is_plan(m)]
        return {'models': models, 'plans': plans, 'api': api, 'settings': settings}

    def _disabled_tools(self, path):
        try: return set(json.loads((self.get_bot(path) or {}).get('disabled_tools') or '[]'))
        except Exception: return set()

    def bot_tools_view(self, path):
        dis = self._disabled_tools(path)
        return dict(groups=[{'key': k, 'label': lbl, 'on': k not in dis} for k, (lbl, _) in TOOL_GROUPS.items()], custom=[{'name': n, 'on': n not in dis} for n in self._custom_tools.get(path, [])])

    async def refresh_bot_tools(self, path, msgs=None):
        dis = self._disabled_tools(path)
        if msgs is None:
            try: msgs = await self.rusty.messages(path)
            except Exception: return self.bot_tools_view(path)
        notes = [m['content'] for m in _custom_notes(msgs)]
        found = {n for c in notes for n in TOOL_REF_RE.findall(c) if n not in BUILTIN_TOOLS}
        self._custom_tools[path] = sorted(found | {n for n in dis - TOOL_GROUPS.keys() if any(f'`{n}`' in c for c in notes)})
        return self.bot_tools_view(path)

    async def toggle_bot_tool(self, path, kind, name):
        dis, msgs = self._disabled_tools(path), await self.rusty.messages(path)
        if kind == 'group' and name in TOOL_GROUPS:
            dis ^= {name}
            tnote = tools_note_for(dis)
            for m in msgs[:4]:
                if m['msg_type'] == 'note' and m['content'].startswith('Tools:') and m['content'] != tnote:
                    await self.rusty.update_msg(path, m['id'], content=tnote)
        elif kind == 'custom' and re.fullmatch(r'[A-Za-z_][\w.]*', name):
            off = name not in dis
            pat, rep = (rf'&`({re.escape(name)})`', r'`\1`') if off else (rf'(?<![&`])`({re.escape(name)})`(?!`)', r'&`\1`')
            for m in _custom_notes(msgs):
                if (upd := re.sub(pat, rep, m['content'])) != m['content']:
                    await self.rusty.update_msg(path, m['id'], content=upd)
                    m['content'] = upd
            dis ^= {name}
        else: return self.bot_tools_view(path)
        self._upd(path, disabled_tools=json.dumps(sorted(dis)))
        return await self.refresh_bot_tools(path, msgs=msgs)

    async def rewind_bot(self, path, msg_id):
        msgs = await self.rusty.messages(path)
        idx = next((i for i, m in enumerate(msgs) if m.get('id') == msg_id), None)
        if idx is None: return 0
        ids = [m['id'] for m in msgs[idx + 1:] if not m.get('pinned')]
        if ids: await self.rusty.delete_msgs(path, ids)
        self.emit('refresh', bot=path)
        return len(ids)

    def _register_bot(self, path, name, template='ricy', role='', summary='Ready', avatar='', vibe='', thinking=1, auto_review=1, disabled_tools='[]', emit=True):
        pk = persona_key(template)
        av = persona_key(avatar) if avatar else pk
        row = {'path': path, 'name': name, 'role': role, 'template': pk, 'status': 'idle', 'summary': summary, 'thinking': thinking, 'msg_id': '', 'avatar': av, 'vibe': vibe or PERSONAS[pk]['tagline'], 'auto_review': auto_review, 'disabled_tools': disabled_tools, 'updated_at': now_iso()}
        self.db.t.bots.upsert(row, pk='path')
        if emit: self.emit('refresh', bot=path)
        return row

    async def fork_bot(self, path, up_to_msg_id='', template='', name=''):
        src = self.db.t.bots[path] if path in self.db.t.bots else {}
        nb = await self.rusty.get_notebook(path)
        cells = list(nb.get('cells') or [])
        if up_to_msg_id:
            idx = next((i for i, c in enumerate(cells) if c.get('id') == up_to_msg_id), None)
            if idx is not None: cells = [c for i, c in enumerate(cells) if i <= idx or (c.get('metadata') or {}).get('pinned')]
        nb['cells'] = cells
        nm = name.strip() or f"{src.get('name', 'Mochi')} Fork"
        npath = f'{BOT_DIR}/{self._unique_slug(nm)}.ipynb'
        await self.rusty.put_notebook(npath, nb)
        return self._register_bot(npath, nm, template or bot_persona(src)['key'], src.get('role', ''), 'Forked', thinking=src.get('thinking', 1), auto_review=src.get('auto_review', 1), disabled_tools=src.get('disabled_tools', '[]'))

    async def export_bot_nb(self, path):
        nb = await self.rusty.get_notebook(path)
        if isinstance(nb, dict) and isinstance(nb.get('metadata'), dict): nb['metadata'].pop('env', None)
        return json.dumps(nb, indent=2).encode('utf-8')

    async def import_bot_url(self, url, name='', template='ricy'):
        u = urlparse(url.strip())
        if u.scheme not in ('http', 'https') or not u.hostname: raise ValueError('Only http(s) URLs are allowed')
        infos = await asyncio.to_thread(socket.getaddrinfo, u.hostname, u.port or (443 if u.scheme == 'https' else 80), type=socket.SOCK_STREAM)
        for *_, sa in infos:
            ip = ipaddress.ip_address(sa[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise ValueError('Private or local URLs cannot be imported')
        async with httpx.AsyncClient(follow_redirects=False, timeout=20) as cli:
            r = await cli.get(url.strip())
            r.raise_for_status()
            if len(r.content) > 2_000_000: raise ValueError('Notebook exceeds 2 MB limit')
            nb = r.json()
        if not isinstance(nb, dict) or not isinstance(nb.get('cells'), list): raise ValueError('Invalid .ipynb notebook JSON')
        if isinstance(nb.get('metadata'), dict): nb['metadata'].pop('env', None)
        pk = persona_key(template)
        nm = name.strip() or Path(u.path).stem.replace('-', ' ').replace('_', ' ').title() or PERSONAS[pk]['name']
        npath = f'{BOT_DIR}/{self._unique_slug(nm)}.ipynb'
        await self.rusty.put_notebook(npath, nb)
        return self._register_bot(npath, nm, pk, summary='Imported')

    async def watch_loop(self):
        ticks, last_ver = 0, None
        while True:
            await asyncio.sleep(1.0)
            ver = self.db.execute('PRAGMA data_version').fetchone()[0]
            if last_ver is not None and ver != last_ver: self.emit('refresh', bot='')
            last_ver, ticks = ver, ticks + 1
            if ticks % 10 == 0:
                for r in self.db.t.routines(where='enabled = 1 AND next_run <= ?', where_args=[time.time()]):
                    await self.run_routine(r['id'])
