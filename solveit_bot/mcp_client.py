import json, httpx
from .vault import vault_redact, vault_resolve

MCP_HDRS = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
INIT_PARAMS = {'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'solvebot', 'version': '0.1'}}

def _parse_mcp(r):
    ct = r.headers.get('content-type', '').lower()
    if 'text/event-stream' in ct:
        last = {}
        for ln in r.text.splitlines():
            if not ln.startswith('data:'): continue
            raw = ln[5:].strip()
            if not raw or raw == '[DONE]': continue
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict) and ('result' in obj or 'error' in obj): last = obj
            except json.JSONDecodeError: pass
        return last
    return r.json() if r.content else {}

def _build_hdrs(auth_header=''):
    hdrs = dict(MCP_HDRS)
    raw = (auth_header or '').strip()
    if raw:
        resolved = vault_resolve(raw)
        if ':' in resolved:
            k, v = resolved.split(':', 1)
            hdrs[k.strip()] = v.strip()
        else: hdrs['Authorization'] = resolved if resolved.lower().startswith('bearer ') else f'Bearer {resolved}'
    return hdrs

async def mcp_rpc(url, method, params=None, auth_header='', timeout=25):
    "Run a single Streamable HTTP MCP JSON-RPC call with Vault header injection."
    u, hdrs = vault_resolve(url), _build_hdrs(auth_header)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as cli:
        r0 = await cli.post(u, headers=hdrs, json={'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': INIT_PARAMS})
        r0.raise_for_status()
        if sid := r0.headers.get('mcp-session-id'): hdrs['Mcp-Session-Id'] = sid
        try: await cli.post(u, headers=hdrs, json={'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        except Exception: pass
        r = await cli.post(u, headers=hdrs, json={'jsonrpc': '2.0', 'id': 2, 'method': method, 'params': params or {}})
        r.raise_for_status()
        msg = _parse_mcp(r)
    if 'error' in msg: return None, vault_redact(str(msg['error']))
    return msg.get('result', {}), ''

def fmt_mcp_tools(res):
    tools = (res or {}).get('tools') or []
    lines = []
    for t in tools:
        props = list(((t.get('inputSchema') or {}).get('properties') or {}).keys())
        desc = (t.get('description') or '').splitlines()[0][:120]
        lines.append(f'- {t.get("name")}({", ".join(props)}): {desc}')
    return '\n'.join(lines) if lines else '(no tools returned)'

def fmt_mcp_result(res):
    parts = []
    for blk in (res or {}).get('content') or []:
        t = blk.get('type')
        if t == 'text': parts.append(str(blk.get('text', '')))
        elif t == 'resource': parts.append(str((blk.get('resource') or {}).get('text') or blk))
        elif t == 'image': parts.append(f'[image {blk.get("mimeType", "")}]')
        else: parts.append(json.dumps(blk))
    txt = vault_redact('\n'.join(parts).strip() if parts else json.dumps(res, indent=2))
    return txt[:8000] + '\n...[truncated]' if len(txt) > 8000 else txt
