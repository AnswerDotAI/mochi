import io, json, os
from functools import lru_cache
from urllib.parse import quote
from fasthtml.common import *
from dialoghelper.solve_auth import SolveSigninError, setup_solve_signin, solve_signin_rt, sub_from_signin
from .vault import auth_email_re

PWA_HDRS = (
    Link(rel='manifest', href='/manifest.json'),
    Meta(name='theme-color', content='#0d0d0e'),
    Meta(name='apple-mobile-web-app-capable', content='yes'),
    Meta(name='apple-mobile-web-app-status-bar-style', content='black-translucent'),
    Meta(name='apple-mobile-web-app-title', content='Mochi'),
    Link(rel='apple-touch-icon', href='/icon-192.png'),
    Link(rel='icon', type='image/svg+xml', href='/icon.svg'),
)

ICON_SVG = r'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" fill="none">
<rect width="128" height="128" rx="30" fill="#0d0d0e"/>
<path d="M64 25c5-7 13-8 16-2-6 5-11 6-16 2z" fill="#86efac"/>
<path d="M24 76c0-25 14-40 40-40s40 15 40 40c0 16-13 24-40 24S24 92 24 76z" fill="#f5f0e6"/>
<ellipse cx="42" cy="76" rx="8" ry="4.5" fill="#fda4af" opacity=".65"/>
<ellipse cx="86" cy="76" rx="8" ry="4.5" fill="#fda4af" opacity=".65"/>
<circle cx="51" cy="65" r="5.5" fill="#121213"/>
<circle cx="77" cy="65" r="5.5" fill="#121213"/>
<path d="M57 78c3 4 11 4 14 0" stroke="#121213" stroke-width="4.5" stroke-linecap="round"/>
</svg>'''

SW_JS = r"""self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
"""

AUTH_SKIP = [
    r'/login', r'/solve_signin', r'/signin_completed', r'/logout',
    r'/manifest\.json', r'/sw\.js', r'/icon\.svg', r'/icon-(?:192|512)\.png',
    r'/pages/[^/]+', r'/hooks/[^/]+', r'/internal/.+',
]

def _port(): return int(os.environ.get('PORT', 8000))

def is_public_host(port=None):
    p = str(port or _port())
    try: pubs = json.loads(os.environ.get('PUBLIC_DOMAINS') or '{}')
    except Exception: pubs = {}
    return p in pubs

def _pub_configured(port=None):
    return bool(os.environ.get('AAI_USER_KEY') and is_public_host(port))

def auth_required(port=None):
    return bool(is_public_host(port) or auth_email_re() or os.environ.get('SOLVEIT_FORCE_AUTH') == '1')

def auth_enabled(port=None):
    return bool(auth_email_re() and (_pub_configured(port) or os.environ.get('SOLVEIT_FORCE_AUTH') == '1'))

@lru_cache(maxsize=4)
def _icon_png(size: int) -> bytes:
    from PIL import Image, ImageDraw
    s = size * 2
    im = Image.new('RGBA', (s, s), (13, 13, 14, 255))
    dr = ImageDraw.Draw(im)
    dr.ellipse((int(s * 0.48), int(s * 0.16), int(s * 0.64), int(s * 0.25)), fill=(134, 239, 172, 255))
    dr.rounded_rectangle((int(s * 0.18), int(s * 0.28), int(s * 0.82), int(s * 0.78)), radius=int(s * 0.24), fill=(245, 240, 230, 255))
    for bx in (int(s * 0.33), int(s * 0.67)):
        dr.ellipse((bx - int(s * 0.06), int(s * 0.56), bx + int(s * 0.06), int(s * 0.63)), fill=(253, 164, 175, 165))
    er = int(s * 0.044)
    for ex in (int(s * 0.40), int(s * 0.60)):
        ey = int(s * 0.51)
        dr.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(18, 18, 19, 255))
    dr.arc((int(s * 0.42), int(s * 0.53), int(s * 0.58), int(s * 0.66)), 20, 160, fill=(18, 18, 19, 255), width=max(4, s // 28))
    buf = io.BytesIO()
    im.resize((size, size), Image.Resampling.LANCZOS).save(buf, format='PNG')
    return buf.getvalue()

def auth_before(req, sess):
    if not auth_required(): return None
    if not auth_enabled():
        return Response('Mochi auth is required on public hosts. Configure AAI_USER_EMAIL (or SOLVEIT_AUTH_EMAIL / .auth_email) and run with AAI_USER_KEY.', status_code=503)
    if sess.get('auth'): return None
    if 'hx-request' in req.headers: return Redirect('/login')
    p = req.url.path
    if req.method != 'GET' or 'text/event-stream' in req.headers.get('accept', '') or p.startswith(('/browser/', '/files/', '/events')):
        return Response('Unauthorized', status_code=401)
    if p.startswith('/') and not p.startswith('//'): sess['next'] = p
    return Redirect('/login')

def login_page(err=''):
    err_el = Div(err, style='color:#fca5a5;background:rgba(239,68,68,.12);border:1px solid rgba(239,68,68,.3);border-radius:12px;padding:10px 14px;font-size:13px;width:100%') if err else ''
    return Main(Div(
        Img(src='/icon.svg', alt='Mochi', style='width:68px;height:68px;border-radius:18px;border:1px solid var(--line2)'),
        H1('Mochi', style='margin:0;font-size:24px;font-weight:650;letter-spacing:-.025em'),
        P('Sign in with your authorized SolveIt account to access your mochi bots.', style='margin:0;color:var(--muted);font-size:13.5px;text-align:center'),
        err_el,
        A('Continue with SolveIt', href=solve_signin_rt, cls='gb-btn pri', style='width:100%;padding:11px 18px;font-size:14px'),
        style='width:min(360px,92vw);background:#161619;border:1px solid var(--line2);border-radius:22px;padding:28px 24px;display:flex;flex-direction:column;align-items:center;gap:14px;box-shadow:0 24px 80px rgba(0,0,0,.6)'
    ), style='min-height:100dvh;display:flex;align-items:center;justify-content:center;background:#0d0d0e;padding:20px')

MANIFEST = {
    'name': 'Mochi', 'short_name': 'Mochi', 'start_url': '/', 'scope': '/', 'display': 'standalone',
    'background_color': '#0d0d0e', 'theme_color': '#0d0d0e',
    'icons': [
        {'src': '/icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any maskable'},
        {'src': '/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any maskable'},
        {'src': '/icon.svg', 'sizes': 'any', 'type': 'image/svg+xml'},
    ],
}

def setup_pwa_and_auth(app, port=None):
    p = port or _port()
    @app.route('/manifest.json')
    def pwa_manifest(): return Response(json.dumps(MANIFEST), media_type='application/manifest+json')
    @app.route('/sw.js')
    def pwa_sw(): return Response(SW_JS, media_type='application/javascript', headers={'Cache-Control': 'no-cache'})
    @app.route('/icon.svg')
    def pwa_icon_svg(): return Response(ICON_SVG, media_type='image/svg+xml')
    @app.route('/icon-{size:int}.png')
    def pwa_icon_png(size: int):
        return Response(_icon_png(size), media_type='image/png') if size in (192, 512) else Response(status_code=404)

    @app.get('/login')
    def login_view(sess, err: str = ''):
        if not auth_required(p) or sess.get('auth'): return Redirect('/')
        if not auth_enabled(p): return login_page('Authentication is misconfigured: set AAI_USER_EMAIL (or SOLVEIT_AUTH_EMAIL) and launch with AAI_USER_KEY.')
        return login_page(err)

    @app.get('/signin_completed')
    def signin_completed(sess, signin_reply: str = ''):
        if not signin_reply: return Redirect('/login?err=Missing+sign-in+reply')
        try:
            sess['auth'] = sub_from_signin(sess, signin_reply)
            nxt = sess.pop('next', '/') or '/'
            return Redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else '/')
        except SolveSigninError as e: return Redirect(f'/login?err={quote(str(e))}')

    @app.post('/logout')
    def logout_view(sess):
        sess.pop('auth', None)
        return Redirect('/login')

    if auth_email_re() and _pub_configured(p):
        setup_solve_signin(app, port=p, callback_rt='/signin_completed', email_re=auth_email_re())
