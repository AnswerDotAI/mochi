import json, os, re, secrets
from fastcore.utils import *
from fastcore.xtras import atomic_save, mkdir_private

PKG_DIR = Path(__file__).resolve().parent
VAULT_RE = re.compile(r'\{\{vault:([a-zA-Z0-9_.-]+)\}\}')

def data_dir():
    env = os.environ.get('SOLVEIT_BOT_DATA', '').strip()
    p = (Path(env).expanduser() if env else Path.home() / 'mochi_data').resolve()
    return mkdir_private(p)

def db_path():
    if env := os.environ.get('SOLVEIT_BOT_DB', '').strip(): return Path(env).expanduser().resolve()
    return data_dir() / 'mochi.db'

def ws_root(): return mkdir_private(Path(os.environ.get('SOLVEIT_BOT_WORKSPACE', data_dir() / 'workspace')).expanduser().resolve())

def skills_root(): return mkdir_private(Path(os.environ.get('SOLVEIT_BOT_SKILLS', data_dir() / 'skills')).expanduser().resolve())

def vault_path(): return Path(os.environ.get('SOLVEIT_BOT_VAULT', data_dir() / 'vault.json')).expanduser().resolve()

def sesskey_path():
    p = data_dir() / '.sesskey'
    if not p.exists():
        with atomic_save(p, 'w', private=True) as f: f.write(secrets.token_urlsafe(32))
    return p

def safe_path(root, rel):
    r = Path(root).resolve()
    target = (r / str(rel or '').lstrip('/')).resolve()
    if not target.is_relative_to(r): raise ValueError(f'Path escapes workspace: {rel}')
    return target

def vault_load():
    p = vault_path()
    if not p.exists(): return {}
    return json.loads(p.read_text())

def vault_save(data):
    with atomic_save(vault_path(), 'w', private=True) as f: f.write(json.dumps(data, indent=2))

def vault_set(key, value, desc=''):
    k = re.sub(r'[^a-zA-Z0-9_.-]+', '_', str(key).strip())
    if not k: raise ValueError('Secret key is required')
    data = vault_load()
    data[k] = {'value': str(value), 'desc': str(desc).strip()}
    vault_save(data)
    return k

def vault_del(key):
    data = vault_load()
    if key in data:
        del data[key]
        vault_save(data)
        return True
    return False

def vault_names():
    out = []
    for k, v in sorted(vault_load().items()):
        raw = str(v.get('value', ''))
        hint = f'••••{raw[-4:]}' if len(raw) >= 6 else '••••'
        out.append({'key': k, 'desc': v.get('desc', ''), 'hint': hint})
    return out

def vault_get(key): return (vault_load().get(key) or {}).get('value', '')

def vault_resolve(text):
    if not text: return text
    data = vault_load()
    def _sub(m):
        k = m.group(1)
        if k not in data: raise KeyError(f'Unknown vault key: {k}')
        return str(data[k].get('value', ''))
    return VAULT_RE.sub(_sub, str(text))

def vault_redact(text):
    s = str(text or '')
    for k, v in vault_load().items():
        val = str(v.get('value', ''))
        if len(val) >= 4 and val in s: s = s.replace(val, f'[REDACTED:{k}]')
    return s

def check_rule(db, bot_path, action):
    if bot_path and bot_path in db.t.bots and not db.t.bots[bot_path].get('auto_review', 1): return 'allow'
    rows = db.t.approval_rules(where="action = ? AND (bot_path = ? OR bot_path = '')", where_args=[action, bot_path or ''])
    if not rows: return ''
    exact = [r for r in rows if r['bot_path'] == (bot_path or '')]
    return (exact[-1] if exact else rows[-1])['decision']

def internal_key():
    if env := os.environ.get('SOLVEIT_BOT_INTERNAL_KEY', '').strip(): return env
    for p in (data_dir() / '.internal_key', PKG_DIR / '.internal_key'):
        if p.exists(): return p.read_text().strip()
    p, k = data_dir() / '.internal_key', secrets.token_hex(16)
    with atomic_save(p, 'w', private=True) as f: f.write(k)
    return k

def internal_url():
    return (os.environ.get('SOLVEIT_BOT_INTERNAL_URL') or f'http://127.0.0.1:{os.environ.get("PORT", 8000)}').rstrip('/')

def auth_email_re():
    raw = os.environ.get('SOLVEIT_AUTH_EMAIL', '').strip()
    if not raw:
        for p in (data_dir() / '.auth_email', PKG_DIR / '.auth_email'):
            if p.exists():
                raw = p.read_text().strip()
                break
    if not raw: raw = os.environ.get('AAI_USER_EMAIL', '').strip()
    emails = [e.strip() for e in raw.split(',') if e.strip()]
    return '(?i:' + '|'.join(re.escape(e) for e in emails) + ')' if emails else ''
