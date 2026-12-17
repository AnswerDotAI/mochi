import asyncio, base64, os, shutil
from contextlib import suppress
from fastcore.utils import *
from .vault import data_dir, vault_redact, vault_resolve

VIEWPORT = (1280, 800)
CHROME_LIBS = Path('/app/data/.local/chrome-libs/usr/lib/x86_64-linux-gnu')
PW_CACHE = Path('/app/data/.cache/ms-playwright')

def _find_chromium():
    for root in (PW_CACHE, Path('~/.cache/ms-playwright').expanduser()):
        if not root.is_dir(): continue
        for pat in ('chromium-*/chrome-linux*/chrome', 'chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell'):
            if hit := next(iter(sorted(root.glob(pat))), None): return str(hit)
    return shutil.which('chromium') or shutil.which('google-chrome') or ''

def _pw_env():
    env = dict(os.environ)
    if PW_CACHE.exists() and not env.get('PLAYWRIGHT_BROWSERS_PATH'): env['PLAYWRIGHT_BROWSERS_PATH'] = str(PW_CACHE)
    if CHROME_LIBS.exists():
        cur = env.get('LD_LIBRARY_PATH', '')
        env['LD_LIBRARY_PATH'] = f'{CHROME_LIBS}:{cur}' if cur else str(CHROME_LIBS)
    return env

def _parse_xy(target):
    parts = [p.strip() for p in str(target or '').split(',')]
    if len(parts) != 2: return None
    try: return float(parts[0]), float(parts[1])
    except ValueError: return None

EL_INFO_JS = r"""([x, y]) => {
  let el = x == null ? document.activeElement : document.elementFromPoint(x, y);
  if (!el) return {};
  if (x != null) el = el.closest('a,button,input,textarea,select,label,[role="button"],[role="link"],[role="textbox"],[contenteditable="true"]') || el;
  const tag = (el.tagName || '').toLowerCase(), role = el.getAttribute?.('role') || tag;
  const t = (el.type || '').toLowerCase(), ac = (el.autocomplete || el.name || el.id || '').toLowerCase();
  const secret = t === 'password' || /password|passcode|otp|cc-/.test(ac);
  const raw = el.getAttribute?.('aria-label') || el.placeholder || el.innerText || el.title || el.name || el.id || '';
  const label = raw.replace(/\s+/g, ' ').trim().slice(0, 48);
  let sel = tag;
  if (el.id && /^[A-Za-z_][\w-]*$/.test(el.id)) sel = '#' + el.id;
  else if (el.name) sel = `${tag}[name=${JSON.stringify(el.name)}]`;
  else if (el.getAttribute?.('aria-label')) sel = `${tag}[aria-label=${JSON.stringify(el.getAttribute('aria-label').slice(0, 40))}]`;
  else if (t && tag === 'input') sel = `input[type=${JSON.stringify(t)}]`;
  return {label, selector: sel, role, secret};
}"""

def _fmt_target(info, fallback='page'):
    if not info: return fallback
    role, lbl, sel = info.get('role') or '', info.get('label') or '', info.get('selector') or ''
    name = f'{role} "{lbl}"'.strip() if lbl else (role or fallback)
    return f'{name} ({sel})' if sel and sel != role else name

class BrowserSession:
    "Shared persistent headless Chromium session for bot tools and the Computer Screen drawer."
    def __init__(self, profile_dir=None):
        self.profile_dir = Path(profile_dir) if profile_dir else data_dir() / 'browser_profile'
        self._pw = self._ctx = self._page = self._cdp = None
        self._lock, self._init_lock, self._viewers, self._streaming, self._last_frame = asyncio.Lock(), asyncio.Lock(), set(), False, b''
        self.recording, self.steps, self._focus = False, [], None

    async def _ensure(self):
        if self._page and not self._page.is_closed(): return self._page, self._cdp
        async with self._init_lock:
            if self._page and not self._page.is_closed(): return self._page, self._cdp
            try: from playwright.async_api import async_playwright
            except ImportError as e: raise RuntimeError('Playwright is not installed on this host.') from e
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            if PW_CACHE.exists(): os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(PW_CACHE))
            self._pw = await async_playwright().start()
            self._ctx = await self._pw.chromium.launch_persistent_context(
                str(self.profile_dir), headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'],
                env=_pw_env(), viewport={'width': VIEWPORT[0], 'height': VIEWPORT[1]}, **({'executable_path': exe} if (exe := _find_chromium()) else {}),
            )
            self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
            self._cdp = await self._ctx.new_cdp_session(self._page)
            self._streaming, self._last_frame = False, b''
            self._cdp.on('Page.screencastFrame', self._on_frame)
            self._page.on('framenavigated', lambda f: asyncio.create_task(self._emit_state(True)) if self._page and f == self._page.main_frame else None)
            return self._page, self._cdp

    def _broadcast(self, kind, payload):
        for q in list(self._viewers):
            if q.full():
                with suppress(asyncio.QueueEmpty): q.get_nowait()
            with suppress(asyncio.QueueFull): q.put_nowait((kind, payload))

    def _on_frame(self, ev):
        async def _ack():
            with suppress(Exception):
                if self._cdp: await self._cdp.send('Page.screencastFrameAck', {'sessionId': ev['sessionId']})
        asyncio.create_task(_ack())
        self._last_frame = base64.b64decode(ev['data'])
        self._broadcast('frame', self._last_frame)

    async def _state(self):
        active = bool(self._page and not self._page.is_closed())
        title = ''
        if active:
            with suppress(Exception): title = await self._page.title()
        return {'type': 'state', 'active': active, 'url': self._page.url if active else '', 'title': title, 'recording': self.recording, 'steps': self.steps}

    async def _emit_state(self, record_nav=False):
        st = await self._state()
        if not st['active']: return
        if record_nav and self.recording and st['url'].startswith(('http://', 'https://')): self._record('open', f'Open {st["url"]}', emit=False, url=st['url'])
        self._broadcast('json', st)

    async def subscribe(self):
        async with self._lock:
            p, cdp = await self._ensure()
            q = asyncio.Queue(maxsize=6)
            self._viewers.add(q)
            if not self._streaming:
                self._streaming = True
                await cdp.send('Page.startScreencast', {'format': 'jpeg', 'quality': 76, 'maxWidth': VIEWPORT[0], 'maxHeight': VIEWPORT[1], 'everyNthFrame': 1})
            if not self._last_frame:
                with suppress(Exception): self._last_frame = await p.screenshot(type='jpeg', quality=76)
            st, init_frame = await self._state(), self._last_frame
        yield ('json', st)
        if init_frame: yield ('frame', init_frame)
        try:
            while True: yield await q.get()
        finally:
            self._viewers.discard(q)
            if not self._viewers and self._streaming and self._cdp:
                self._streaming = False
                with suppress(Exception): await self._cdp.send('Page.stopScreencast')

    async def _el_info(self, x=None, y=None):
        with suppress(Exception): return await self._page.evaluate(EL_INFO_JS, [x, y]) or {}
        return {}

    def _record(self, kind, label, emit=True, **detail):
        last = self.steps[-1] if self.steps else None
        if kind == 'open' and last and last['kind'] == 'open' and last.get('url') == detail.get('url'): return
        if kind == 'scroll' and last and last['kind'] == 'scroll' and last.get('dir') == detail.get('dir'): last['dy'] += detail.get('dy', 0)
        elif kind == 'type' and last and last['kind'] == 'type' and last.get('sel') == detail.get('sel') and last.get('secret') == detail.get('secret'):
            if not last.get('secret'):
                ch = detail.get('text', '')
                last['text'] = last['text'][:-1] if ch == '\b' else last['text'] + ch
                if not last['text']: self.steps.pop()
                else: last['label'] = f'Type "{last["text"]}" into {last["target"]}'
        elif not (kind == 'type' and detail.get('text') == '\b'):
            self.steps.append({'kind': kind, 'label': label, **detail})
        if emit: self._broadcast('json', {'type': 'record', 'recording': self.recording, 'steps': self.steps})

    async def _rec_type(self, txt):
        if not self.recording: return
        info = self._focus = self._focus or await self._el_info()
        tgt, sec = _fmt_target(info, 'field'), bool(info.get('secret'))
        lbl = f'Type [redacted secret] into {tgt}' if sec else f'Type "{txt}" into {tgt}'
        self._record('type', lbl, text='' if sec else txt, target=tgt, sel=info.get('selector', ''), secret=sec)

    def set_record(self, active, clear=False):
        if clear: self.steps = []
        self.recording, self._focus = bool(active), None
        if self.recording and self._page and not self._page.is_closed() and (self._page.url or '').startswith(('http://', 'https://')):
            self._record('open', f'Open {self._page.url}', emit=False, url=self._page.url)
        self._broadcast('json', {'type': 'record', 'recording': self.recording, 'steps': self.steps})

    def format_skill(self):
        if not self.steps: return ''
        return vault_redact('Follow these recorded browser steps in order:\n\n' + '\n'.join(f'{i}. {s["label"]}' for i, s in enumerate(self.steps, 1)))

    async def status(self): return {**(await self._state()), 'executable': _find_chromium()}

    async def dispatch_input(self, msg):
        op = msg.get('op', '')
        if op in ('rec_start', 'rec_stop', 'rec_clear'): return self.set_record(op == 'rec_start', clear=op != 'rec_stop')
        if op == 'open':
            await self.act('open', url=msg.get('url', ''))
            return await self._emit_state(True)
        p, _ = await self._ensure()
        if op in ('back', 'forward', 'reload'):
            with suppress(Exception): await {'back': p.go_back, 'forward': p.go_forward, 'reload': p.reload}[op](wait_until='domcontentloaded', timeout=12000)
            return await self._emit_state(True)
        if op == 'mouse':
            kind, x, y, btn = msg.get('kind', 'mouseMoved'), float(msg.get('x', 0)), float(msg.get('y', 0)), msg.get('button', 'left')
            info = await self._el_info(x, y) if (self.recording and kind == 'mousePressed' and btn == 'left') else None
            await p.mouse.move(x, y)
            if kind == 'mousePressed':
                self._focus = None
                await p.mouse.down(button=btn, click_count=int(msg.get('clickCount', 1)))
            elif kind == 'mouseReleased': await p.mouse.up(button=btn, click_count=int(msg.get('clickCount', 1)))
            if info is not None: self._record('click', f'Click {_fmt_target(info, f"({int(x)}, {int(y)})")}', x=int(x), y=int(y), sel=info.get('selector', ''))
        elif op == 'wheel':
            dx, dy = float(msg.get('dx', 0)), float(msg.get('dy', 0))
            await p.mouse.move(float(msg.get('x', 640)), float(msg.get('y', 400)))
            await p.mouse.wheel(dx, dy)
            if self.recording and abs(dy) >= 20: self._record('scroll', f'Scroll {"down" if dy > 0 else "up"}', dir='down' if dy > 0 else 'up', dy=int(dy))
        elif op == 'key':
            k, mods = str(msg.get('key') or ''), int(msg.get('modifiers', 0))
            if mods & 4 and k.lower() in 'acvxzy': mods = (mods & ~4) | 2
            if len(k) == 1 and not (mods & 7):
                await p.keyboard.type(k)
                await self._rec_type(k)
            else:
                chord = '+'.join([m for bit, m in ((2, 'Control'), (1, 'Alt'), (8, 'Shift'), (4, 'Meta')) if mods & bit] + [k])
                await p.keyboard.press(chord)
                if k == 'Backspace': await self._rec_type('\b')
                elif k in ('Enter', 'Tab', 'Escape'):
                    self._focus = None
                    if self.recording: self._record('key', f'Press {k}', key=k)
        elif op == 'text' and (txt := str(msg.get('text') or '')):
            await p.keyboard.insert_text(txt)
            await self._rec_type(txt)
        elif op == 'vault' and (key := str(msg.get('key') or '').strip()):
            ref = f'{{{{vault:{key}}}}}'
            if (val := vault_resolve(ref)) != ref:
                await p.keyboard.insert_text(val)
                if self.recording: self._record('vault', f'Enter {ref} into {_fmt_target(await self._el_info(), "field")}', key=key)

    async def act(self, op, **kw):
        async with self._lock:
            p, _ = await self._ensure()
            if op == 'open':
                u = str(kw.get('url') or '').strip()
                if u and '://' not in u: u = 'https://' + u
                await p.goto(u, wait_until='domcontentloaded', timeout=25000)
                txt = await p.evaluate("() => (document.body?.innerText || '').slice(0, 4500)")
                return {'url': p.url, 'title': await p.title(), 'text': vault_redact(txt.strip())}
            if op == 'click':
                xy = (float(kw['x']), float(kw['y'])) if kw.get('x') is not None and kw.get('y') is not None else _parse_xy(kw.get('target'))
                if xy: await p.mouse.click(xy[0], xy[1])
                else:
                    t = str(kw.get('target') or '')
                    try: await p.locator(t).first.click(timeout=5000)
                    except Exception: await p.get_by_text(t, exact=False).first.click(timeout=5000)
            elif op == 'type':
                if sel := kw.get('selector'): await p.locator(sel).first.click(timeout=5000)
                await p.keyboard.type(vault_resolve(str(kw.get('text') or '')))
                if kw.get('press_enter'): await p.keyboard.press('Enter')
            elif op == 'press': await p.keyboard.press(str(kw.get('key') or 'Enter'))
            elif op == 'scroll': await p.mouse.wheel(0, int(kw.get('dy') or 500))
            elif op == 'screenshot':
                fmt = kw.get('fmt', 'png')
                return await p.screenshot(type=fmt, **({'quality': int(kw.get('quality', 72))} if fmt == 'jpeg' else {}))
            else: raise ValueError(f'Unknown browser op: {op}')
            await asyncio.sleep(0.2)
            return {'url': p.url, 'title': await p.title()}

    async def aclose(self):
        async with self._lock:
            self._streaming, self._last_frame = False, b''
            for obj in (self._ctx, self._pw):
                if obj:
                    with suppress(Exception): await (obj.close() if obj is self._ctx else obj.stop())
            self._pw = self._ctx = self._page = self._cdp = None
