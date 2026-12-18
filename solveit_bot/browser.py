import asyncio, json, platform, re
from contextlib import suppress
from fastcore.utils import *
from fastcore.xtras import mkdir_private
from fastcdp import CDP, chrome_bin
from .vault import data_dir, vault_redact, vault_resolve

VIEWPORT = (1280, 800)
_BTN_BITS = dict(left=1, right=2, middle=4)
_MOD_NAMES = dict(alt=1, control=2, ctrl=2, meta=4, cmd=4, shift=8)
_CLICK_ROLES = frozenset({'button', 'link', 'menuitem', 'tab', 'checkbox', 'radio', 'switch', 'option', 'textbox', 'combobox', 'searchbox'})

def _chrome_exe():
    try: return chrome_bin()
    except FileNotFoundError: return ''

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

async def _press_key(page, key, mods=0):
    k = str(key or '')
    if not k: return
    if len(k) > 1 and '+' in k:
        *parts, k = k.split('+')
        for part in parts: mods |= _MOD_NAMES.get(part.strip().lower(), 0)
    if mods & 4 and k.lower() in 'acvxzy' and platform.system() != 'Darwin': mods = (mods & ~4) | 2
    try: await page.press(k, alt=bool(mods & 1), ctrl=bool(mods & 2), meta=bool(mods & 4), shift=bool(mods & 8))
    except ValueError:
        for typ in ('keyDown', 'keyUp'): await page.input.dispatchKeyEvent(type=typ, key=k, modifiers=mods)

async def _click_target(page, target):
    t = str(target or '').strip()
    if not t: raise ValueError('Click target is required')
    try: return await page.click(t, timeout=5)
    except (ValueError, RuntimeError): pass
    ax = await page.ax_tree()
    hits = ax.grep(re.escape(t)) if ax else []
    node = next((h for h in hits if h.role in _CLICK_ROLES and h.backend_id is not None), None)
    if node is None: node = next((h for h in hits if h.backend_id is not None), None)
    if node is None: raise ValueError(f'No element matches {t!r}')
    await page.click(node, timeout=5)

class BrowserSession:
    "Shared persistent headless Chromium session via `fastcdp` for bot tools and the Computer Screen drawer."
    def __init__(self, profile_dir=None):
        self.profile_dir = Path(profile_dir) if profile_dir else data_dir() / 'browser_profile'
        self._cdp = self._page = self._stream_task = self._nav_task = None
        self._lock, self._init_lock, self._viewers = asyncio.Lock(), asyncio.Lock(), set()
        self._last_frame, self._url, self._buttons = b'', '', 0
        self.recording, self.steps, self._focus = False, [], None

    def _is_live(self): return bool(self._page and self._page.is_open and (self._cdp.proc is None or self._cdp.proc.returncode is None))

    async def _reset_conn(self, quit_browser=False):
        for attr in ('_stream_task', '_nav_task'):
            if t := getattr(self, attr):
                setattr(self, attr, None)
                t.cancel()
                with suppress(asyncio.CancelledError, Exception): await t
        self._last_frame, self._url, self._buttons = b'', '', 0
        if cdp := self._cdp:
            self._cdp = self._page = None
            with suppress(Exception):
                if quit_browser and cdp.proc is not None: await cdp.quit()
                else: await cdp.close()

    async def _ensure(self):
        if self._is_live(): return self._page
        async with self._init_lock:
            if self._is_live(): return self._page
            await self._reset_conn()
            mkdir_private(self.profile_dir)
            self._cdp = await CDP.launch(user_data_dir=self.profile_dir, headless=True, reuse=True, window_size=VIEWPORT)
            ps = [t for t in await self._cdp.pages if not t.url.startswith(('chrome://', 'devtools://'))]
            self._page = await (self._cdp.attach_page(ps[0].targetId) if ps else self._cdp.new_page())
            await self._page.emulation.setDeviceMetricsOverride(width=VIEWPORT[0], height=VIEWPORT[1], deviceScaleFactor=1, mobile=False)
            await self._page.page.enable()
            self._url = await self._page.url()
            fid = (await self._page.page.getFrameTree())['frame']['id']
            self._nav_task = asyncio.create_task(self._nav_loop(self._page, fid))
            return self._page

    async def _nav_loop(self, page, fid):
        try:
            async with page.cdp.on('Page.frameNavigated', 'Page.navigatedWithinDocument') as q:
                while page.is_open:
                    m = await q.get()
                    if m.get('sessionId') != page.sid: continue
                    p = m['params']
                    if m['method'] == 'Page.frameNavigated':
                        if p['frame']['id'] != fid: continue
                        self._url = p['frame']['url']
                    else:
                        if p['frameId'] != fid: continue
                        self._url = p['url']
                    await self._emit_state(True)
        except (asyncio.CancelledError, Exception): pass

    async def _stream_loop(self, page):
        try:
            async with page.screencast(format='jpeg', quality=76, max_width=VIEWPORT[0], max_height=VIEWPORT[1], every_nth_frame=1) as frames:
                async for frame in frames:
                    self._last_frame = frame
                    self._broadcast('frame', frame)
        except (asyncio.CancelledError, Exception): pass

    def _broadcast(self, kind, payload):
        for q in list(self._viewers):
            if q.full():
                with suppress(asyncio.QueueEmpty): q.get_nowait()
            with suppress(asyncio.QueueFull): q.put_nowait((kind, payload))

    async def _state(self):
        active = self._is_live()
        url, title = self._url if active else '', ''
        if active:
            with suppress(Exception): url = self._url = await self._page.url()
            with suppress(Exception): title = await self._page.title()
        return dict(type='state', active=active, url=url, title=title, recording=self.recording, steps=self.steps)

    async def _emit_state(self, record_nav=False):
        st = await self._state()
        if not st['active']: return
        if record_nav and self.recording and st['url'].startswith(('http://', 'https://')): self._record('open', f'Open {st["url"]}', emit=False, url=st['url'])
        self._broadcast('json', st)

    async def subscribe(self):
        async with self._lock:
            p = await self._ensure()
            q = asyncio.Queue(maxsize=6)
            self._viewers.add(q)
            if not self._stream_task or self._stream_task.done(): self._stream_task = asyncio.create_task(self._stream_loop(p))
            if not self._last_frame:
                with suppress(Exception): self._last_frame = await p.screenshot(format='jpeg', quality=76, raw=True)
            st, init_frame = await self._state(), self._last_frame
        try:
            yield ('json', st)
            if init_frame: yield ('frame', init_frame)
            while True: yield await q.get()
        finally:
            self._viewers.discard(q)
            if not self._viewers and self._stream_task:
                t, self._stream_task = self._stream_task, None
                t.cancel()
                with suppress(asyncio.CancelledError, Exception): await t

    async def _el_info(self, x=None, y=None):
        with suppress(Exception): return await self._page.eval(f'({EL_INFO_JS})({json.dumps([x, y])})') or {}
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
        elif not (kind == 'type' and detail.get('text') == '\b'): self.steps.append({'kind': kind, 'label': label, **detail})
        if emit: self._broadcast('json', dict(type='record', recording=self.recording, steps=self.steps))

    async def _rec_type(self, txt):
        if not self.recording: return
        info = self._focus = self._focus or await self._el_info()
        tgt, sec = _fmt_target(info, 'field'), bool(info.get('secret'))
        lbl = f'Type [redacted secret] into {tgt}' if sec else f'Type "{txt}" into {tgt}'
        self._record('type', lbl, text='' if sec else txt, target=tgt, sel=info.get('selector', ''), secret=sec)

    def set_record(self, active, clear=False):
        if clear: self.steps = []
        self.recording, self._focus = bool(active), None
        if self.recording and self._is_live() and self._url.startswith(('http://', 'https://')):
            self._record('open', f'Open {self._url}', emit=False, url=self._url)
        self._broadcast('json', dict(type='record', recording=self.recording, steps=self.steps))

    def format_skill(self):
        if not self.steps: return ''
        return vault_redact('Follow these recorded browser steps in order:\n\n' + '\n'.join(f'{i}. {s["label"]}' for i, s in enumerate(self.steps, 1)))

    async def status(self): return {**(await self._state()), 'executable': _chrome_exe()}

    async def _mouse_input(self, p, msg):
        kind, x, y, btn = msg.get('kind', 'mouseMoved'), float(msg.get('x', 0)), float(msg.get('y', 0)), msg.get('button', 'left')
        info = await self._el_info(x, y) if (self.recording and kind == 'mousePressed' and btn == 'left') else None
        if kind == 'mousePressed': self._focus, self._buttons = None, self._buttons | _BTN_BITS.get(btn, 0)
        elif kind == 'mouseReleased': self._buttons &= ~_BTN_BITS.get(btn, 0)
        kw = dict(type=kind, x=x, y=y, modifiers=int(msg.get('modifiers', 0)), buttons=self._buttons)
        if kind != 'mouseMoved': kw.update(button=btn, clickCount=int(msg.get('clickCount', 1)))
        await p.input.dispatchMouseEvent(**kw)
        if info is not None: self._record('click', f'Click {_fmt_target(info, f"({int(x)}, {int(y)})")}', x=int(x), y=int(y), sel=info.get('selector', ''))

    async def _key_input(self, p, msg):
        k, mods = str(msg.get('key') or ''), int(msg.get('modifiers', 0))
        await _press_key(p, k, mods)
        if len(k) == 1 and not (mods & 7): await self._rec_type(k)
        elif k == 'Backspace': await self._rec_type('\b')
        elif k in ('Enter', 'Tab', 'Escape'):
            self._focus = None
            if self.recording: self._record('key', f'Press {k}', key=k)

    async def dispatch_input(self, msg):
        op = msg.get('op', '')
        if op in ('rec_start', 'rec_stop', 'rec_clear'): return self.set_record(op == 'rec_start', clear=op != 'rec_stop')
        if op == 'open':
            await self.act('open', url=msg.get('url', ''))
            return await self._emit_state(True)
        p = await self._ensure()
        if op in ('back', 'forward', 'reload'):
            with suppress(Exception): await dict(back=p.go_back, forward=p.go_forward, reload=p.reload)[op](wait='domcontentloaded', timeout=12)
            return await self._emit_state(True)
        if op == 'mouse': await self._mouse_input(p, msg)
        elif op == 'wheel':
            dx, dy = float(msg.get('dx', 0)), float(msg.get('dy', 0))
            await p.input.dispatchMouseEvent(type='mouseWheel', x=float(msg.get('x', 640)), y=float(msg.get('y', 400)),
                deltaX=dx, deltaY=dy, modifiers=int(msg.get('modifiers', 0)))
            if self.recording and abs(dy) >= 20: self._record('scroll', f'Scroll {"down" if dy > 0 else "up"}', dir='down' if dy > 0 else 'up', dy=int(dy))
        elif op == 'key': await self._key_input(p, msg)
        elif op == 'text' and (txt := str(msg.get('text') or '')):
            await p.input.insertText(text=txt)
            await self._rec_type(txt)
        elif op == 'vault' and (key := str(msg.get('key') or '').strip()):
            ref = f'{{{{vault:{key}}}}}'
            if (val := vault_resolve(ref)) != ref:
                await p.input.insertText(text=val)
                if self.recording: self._record('vault', f'Enter {ref} into {_fmt_target(await self._el_info(), "field")}', key=key)

    async def _click(self, p, kw):
        xy = (float(kw['x']), float(kw['y'])) if kw.get('x') is not None and kw.get('y') is not None else _parse_xy(kw.get('target'))
        if not xy: return await _click_target(p, kw.get('target'))
        await p.input.dispatchMouseEvent(type='mouseMoved', x=xy[0], y=xy[1])
        for typ in ('mousePressed', 'mouseReleased'):
            await p.input.dispatchMouseEvent(type=typ, x=xy[0], y=xy[1], button='left', clickCount=1)

    async def act(self, op, **kw):
        async with self._lock:
            p = await self._ensure()
            if op == 'open':
                u = str(kw.get('url') or '').strip()
                if u and '://' not in u: u = 'https://' + u
                await p.goto(u, wait='domcontentloaded', timeout=25)
                ax = await p.ax_tree()
                txt = (str(ax) if ax else '').strip() or (await p.eval('document.body?.innerText || ""') or '').strip()
                self._url = await p.url()
                return dict(url=self._url, title=await p.title(), text=vault_redact(txt[:4500]))
            if op == 'click': await self._click(p, kw)
            elif op == 'type':
                if sel := kw.get('selector'): await _click_target(p, sel)
                await p.input.insertText(text=vault_resolve(str(kw.get('text') or '')))
                if kw.get('press_enter'): await p.press('Enter')
            elif op == 'press': await _press_key(p, kw.get('key') or 'Enter')
            elif op == 'scroll':
                await p.input.dispatchMouseEvent(type='mouseWheel', x=VIEWPORT[0] / 2, y=VIEWPORT[1] / 2, deltaX=0, deltaY=int(kw.get('dy') or 500))
            elif op == 'screenshot':
                fmt = kw.get('fmt', 'png')
                return await p.screenshot(format=fmt, quality=int(kw.get('quality', 72)) if fmt == 'jpeg' else None, raw=True)
            else: raise ValueError(f'Unknown browser op: {op}')
            await asyncio.sleep(0.2)
            self._url = await p.url()
            return {'url': self._url, 'title': await p.title()}

    async def aclose(self):
        async with self._lock: await self._reset_conn(quit_browser=True)
