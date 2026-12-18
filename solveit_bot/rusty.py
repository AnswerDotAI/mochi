import base64, json, os, httpx
from urllib.parse import quote, urlparse
from fastcore.net import split_uds_url
from fastcore.utils import *

def _default_token(url, token):
    if token: return token
    if env := os.environ.get('SOLVEIT_TOKEN', ''): return env
    if url.startswith(('http://localhost', 'http://127.0.0.1')): return ''
    p = Path(os.environ.get('XDG_CONFIG_HOME', '~/.config')).expanduser() / 'solveit' / 'session'
    return p.read_text().strip() if p.exists() else ''

def _link_base(url):
    if env := os.environ.get('SOLVEIT_LINK_BASE', '').strip(): return env.rstrip('/')
    if dom := os.environ.get('PRIVATE_DOMAIN', '').strip():
        if '://' in dom: return dom.rstrip('/')
        base = urlparse(os.environ.get('BASE_URL', 'https://solve.it.com'))
        host = dom if '.' in dom else f'{dom}.{base.netloc}'
        return f'{base.scheme or "https"}://{host}'.rstrip('/')
    return url

def _detect_jupygate():
    if env := os.environ.get('JUPYGATE_URL', '').strip(): return env
    if hasattr(os, 'getuid') and (sock := Path(f'/run/rustygate/{os.getuid()}/rg.sock')).exists(): return f'unix:{sock}'
    return ''

class RustyClient:
    "Thin async HTTP client for SolveIt's rustygate API endpoints."
    def __init__(self, url=None, token=None):
        is_uds = bool(url and str(url).startswith(('unix:', 'http+unix://')))
        jg = str(url).rstrip('/') if is_uds else ('' if (url or os.environ.get('SOLVEIT_URL')) else _detect_jupygate().rstrip('/'))
        self.url = (os.environ.get('SOLVEIT_URL', 'http://localhost:5001') if is_uds else (url or os.environ.get('SOLVEIT_URL', 'http://localhost:5001'))).rstrip('/')
        self.token = _default_token(self.url, token)
        self.link_base = _link_base(self.url)
        base, uds = split_uds_url(jg or f'{self.url}/rusty')
        transport = httpx.AsyncHTTPTransport(uds=uds) if uds else None
        cookies = None if jg else ({'_solveit': self.token} if self.token else None)
        self.http = httpx.AsyncClient(base_url=f'{base.rstrip("/")}/api', cookies=cookies, transport=transport, timeout=httpx.Timeout(60, read=None))

    async def aclose(self): await self.http.aclose()

    async def req(self, method, path, **kw):
        r = await self.http.request(method, path, **kw)
        r.raise_for_status()
        return r.json() if r.content else {}

    async def mkdir(self, path):
        r = await self.http.put(f'/contents/{quote(path, safe="/")}', params={'parents': 'true'}, json={'type': 'directory'})
        if r.status_code not in (200, 201, 409): r.raise_for_status()

    async def upload_file(self, path, data: bytes):
        parent = str(Path(path).parent)
        if parent and parent != '.': await self.mkdir(parent)
        return await self.req('PUT', f'/contents/{quote(path, safe="/")}', json={'type': 'file', 'format': 'base64', 'content': base64.b64encode(data).decode()})

    async def list_dialogs(self, path='', depth=1):
        r = await self.http.get('/dialogs', params={'path': path, 'depth': depth})
        if r.status_code in (403, 404) or (r.status_code == 400 and 'No such file' in r.text): return []
        r.raise_for_status()
        return r.json().get('items', [])

    async def kernels(self, path=None):
        return await self.req('GET', '/kernels', params={'path': path} if path else None)

    async def ensure_kernel(self, path, dialog=None, env=None, appendenv=None):
        for k in await self.kernels(path=path):
            if k.get('execution_state') != 'dead': return k
        body = {'path': path}
        if dialog: body['dialog'] = dialog
        if env: body['env'] = env
        if appendenv: body['appendenv'] = appendenv
        return await self.req('POST', '/kernels', json=body)

    async def messages(self, path, include_skipped=True):
        return await self.req('GET', '/messages', params={'path': path, 'include_skipped': str(include_skipped).lower(), 'raw_prompt_reply': 'true'})

    async def add_msgs(self, path, msgs, position='end', msgid=None):
        body = {'op': 'add', 'msgs': msgs, 'position': position}
        if msgid: body['msgid'] = msgid
        return await self.req('POST', '/messages', params={'path': path}, json=body)

    async def toggle_msgs(self, path, ids, key='skipped', value=True):
        if not ids: return {}
        return await self.req('POST', '/messages', params={'path': path}, json={'op': 'toggle', 'ids': list(ids), 'key': key, 'value': value})

    async def update_msg(self, path, msg_id, **fields):
        return await self.req('POST', '/messages', params={'path': path}, json={'op': 'update', 'msgs': [{'id': msg_id, 'msg': fields}]})

    async def delete_msgs(self, path, ids):
        if not ids: return {}
        return await self.req('POST', '/messages', params={'path': path}, json={'op': 'delete', 'ids': list(ids)})

    async def set_meta(self, path, solveit):
        return await self.req('POST', f'/cells/{quote(path, safe="/")}', json={'ops': [{'op': 'meta', 'metadata': {'solveit': solveit}}]})

    async def get_notebook(self, path):
        c = (await self.req('GET', f'/contents/{quote(path, safe="/")}', params={'fields': 'content'})).get('content')
        return json.loads(c) if isinstance(c, str) else (c or {})

    async def put_notebook(self, path, nb):
        parent = str(Path(path).parent)
        if parent and parent != '.': await self.mkdir(parent)
        return await self.req('PUT', f'/contents/{quote(path, safe="/")}', json={'type': 'file', 'format': 'text', 'content': json.dumps(nb, indent=1)})

    async def get_models(self):
        try: return (await self.req('GET', '/models')).get('data', [])
        except Exception: return []

    async def get_settings(self):
        try: return await self.req('GET', '/settings')
        except Exception: return {}

    async def patch_settings(self, patch):
        return await self.req('PATCH', '/settings', json=patch)

    async def run_cells(self, kid, ids):
        return await self.req('POST', f'/kernels/{kid}/run', json={'ids': list(ids)})

    async def interrupt(self, kid):
        return await self.req('POST', f'/kernels/{kid}/interrupt')

    async def delete_dialog(self, path):
        for k in await self.kernels(path=path): await self.http.delete(f"/kernels/{k['id']}")
        r = await self.http.delete(f'/contents/{quote(path, safe="/")}')
        if r.status_code not in (200, 204, 404): r.raise_for_status()

    async def stream_prompt(self, kid, cell_id, use_thinking=False, mode=None, *, text=None):
        body = {'cell': cell_id} if text is None else {'text': text, 'msgid': cell_id}
        body['use_thinking'] = bool(use_thinking)
        if mode: body['mode'] = mode
        async with self.http.stream('POST', f'/kernels/{kid}/prompt', json=body) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if line.strip(): yield json.loads(line)

    def link(self, path, msg_id=None):
        base = f"{self.link_base}/dialog_?name={quote(path, safe='/')}"
        return f'{base}#_{msg_id}' if msg_id else base
