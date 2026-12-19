import asyncio, json, os, re, secrets, signal, mistlefoot, mistletoe
from datetime import datetime
from urllib.parse import quote, urlparse
from aihist.reply import parse_tools, strip_tools
from fasthtml.common import *
from fasthtml.toaster import add_toast, setup_toasts
from .mcp_client import mcp_rpc
from .state import BOT_DIR, PERSONAS, BotHub, bot_persona, connectors_status, persona_key
from .tools import now_iso, slugify
from .auth_pwa import AUTH_SKIP, PWA_HDRS, auth_before, auth_enabled, auth_required, is_public_host, setup_pwa_and_auth
from .vault import data_dir, safe_path, sesskey_path, skills_root, vault_del, vault_names, vault_set, ws_root

CSS = r"""
:root { --bg: #121213; --rail: #0d0d0e; --bub: #1e1e20; --usr: #28282c; --pill: rgba(28,28,31,.88); --card: #18181b; --hover: #222226; --line: rgba(255,255,255,.075); --line2: rgba(255,255,255,.15); --ink: #ececef; --muted: #8e8e98; --dim: #5a5a64; --acc: #f5f0e6; --ok: #22c55e; --warn: #f59e0b; --err: #ef4444; --sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, ui-sans-serif, system-ui, sans-serif; --mono: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace; }
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
html, body { margin: 0; height: 100dvh; background: var(--bg); color: var(--ink); font: 14px/1.52 var(--sans); -webkit-font-smoothing: antialiased; overscroll-behavior: none; touch-action: manipulation; }
a { color: inherit; text-decoration: none; }
button, input, textarea, select { font: inherit; color: inherit; }
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-thumb { background: rgba(255,255,255,.1); border-radius: 99px; }
.gb-shell { display: flex; height: 100dvh; overflow: hidden; background: var(--bg); }
.gb-rail-scrim { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.58); backdrop-filter: blur(3px); z-index: 40; }
.gb-rail-scrim.open { display: block; }
.gb-rail { width: 58px; flex: none; display: flex; flex-direction: column; align-items: center; padding: max(12px, env(safe-area-inset-top)) 0 max(14px, env(safe-area-inset-bottom)); background: var(--rail); border-right: 1px solid var(--line); gap: 8px; transition: width .18s ease, transform .2s ease; z-index: 45; }
.gb-rail.expanded { width: 236px; align-items: stretch; padding: max(12px, env(safe-area-inset-top)) 10px max(14px, env(safe-area-inset-bottom)); }
.gb-bots { flex: 1; min-height: 0; width: 100%; overflow-y: auto; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 2px 0; }
.gb-rail.expanded .gb-bots { align-items: stretch; }
.gb-bot { position: relative; display: flex; align-items: center; gap: 10px; padding: 3px; border-radius: 13px; border: 1px solid transparent; transition: background .15s, border-color .15s; cursor: pointer; }
.gb-rail.expanded .gb-bot { padding: 6px 8px; }
.gb-bot:hover { background: var(--hover); }
.gb-bot.active { background: #1e1e22; border-color: color-mix(in srgb, var(--acc) 45%, transparent); }
.gb-av-wrap { position: relative; flex: none; display: inline-flex; }
.gb-av { display: inline-flex; align-items: center; justify-content: center; border-radius: 10px; flex: none; background: #1b1b1f; overflow: hidden; }
.gb-av svg { width: 100%; height: 100%; display: block; }
.gb-badge { position: absolute; right: -2px; bottom: -2px; width: 10px; height: 10px; border-radius: 99px; border: 2px solid var(--rail); background: var(--dim); }
.gb-badge.idle-on { background: var(--acc); }
.gb-badge.working { background: var(--ok); animation: gb-pulse 1.4s infinite; }
.gb-badge.needs_input { background: var(--warn); animation: gb-pulse 1.1s infinite; }
.gb-badge.error { background: var(--err); }
@keyframes gb-pulse { 0%,100% { opacity: 1; transform: scale(1); } 50% { opacity: .45; transform: scale(.82); } }
.gb-label { display: none; min-width: 0; flex: 1; }
.gb-rail.expanded .gb-label { display: block; }
.gb-bname { font-size: 13px; font-weight: 550; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gb-bsub { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gb-rail-btm { display: flex; flex-direction: column; align-items: center; gap: 6px; width: 100%; padding-top: 8px; }
.gb-rail.expanded .gb-rail-btm { align-items: stretch; }
.gb-rail-btn { display: inline-flex; align-items: center; justify-content: center; gap: 10px; width: 38px; height: 38px; border-radius: 11px; border: 0; background: transparent; color: var(--muted); cursor: pointer; transition: background .15s, color .15s; padding: 0; text-align: left; }
.gb-rail.expanded .gb-rail-btn { width: 100%; justify-content: flex-start; padding: 0 10px; }
.gb-rail-btn:hover { background: var(--hover); color: var(--ink); }
.gb-rail-btn svg { width: 18px; height: 18px; flex: none; }
.gb-me { width: 28px; height: 28px; border-radius: 99px; background: linear-gradient(135deg, #3f3f46, #27272a); border: 1px solid var(--line2); display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 600; color: #e4e4e7; flex: none; }
.gb-stage { position: relative; flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; container-type: inline-size; }
.gb-top { position: absolute; top: 0; left: 0; right: 0; min-height: 60px; display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: max(10px, env(safe-area-inset-top)) 14px 8px; pointer-events: none; z-index: 10; background: linear-gradient(to bottom, rgba(18,18,19,.95) 55%, rgba(18,18,19,0)); }
.gb-top > * { pointer-events: auto; }
.gb-top-left, .gb-top-right { display: flex; align-items: center; gap: 6px; min-width: 0; }
.gb-top-left { flex: 1; }
.gb-top-right { flex: none; }
.gb-pill { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 12px; border-radius: 999px; border: 1px solid var(--line); background: var(--pill); backdrop-filter: blur(12px); color: var(--ink); font-size: 13px; font-weight: 550; cursor: pointer; transition: background .15s, border-color .15s; white-space: nowrap; }
.gb-pill:hover { background: #26262a; border-color: var(--line2); }
.gb-pill.icon { width: 36px; padding: 0; justify-content: center; color: var(--muted); flex: none; }
.gb-pill.icon:hover { color: var(--ink); }
.gb-pill.bot { padding: 0 12px 0 6px; max-width: 210px; min-width: 0; border-color: color-mix(in srgb, var(--acc) 35%, var(--line)); }
.gb-bot-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gb-code-pill { font: 11.5px var(--mono); color: var(--muted); width: auto !important; padding: 0 10px !important; }
.gb-model-pill { padding: 0 10px; font-size: 12px; gap: 6px; }
.gb-slot-dot { font-size: 10.5px; font-weight: 650; padding: 1px 6px; border-radius: 99px; background: color-mix(in srgb, var(--acc) 22%, transparent); color: var(--acc); }
.gb-plan-tag { font: 11px var(--mono); color: #86efac; }
.gb-chat { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.gb-log { flex: 1; overflow-y: auto; padding: 66px 20px 24px; -webkit-overflow-scrolling: touch; }
.gb-col { max-width: 560px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
.gb-ts { text-align: center; font-size: 11.5px; color: var(--dim); margin: 4px 0; }
.gb-uwrap { display: flex; justify-content: flex-end; }
.gb-ubub { max-width: 82%; background: var(--usr); color: #f4f4f5; padding: 10px 15px; border-radius: 18px 18px 5px 18px; word-break: break-word; }
.gb-ubub > div, .gb-mate-body > div { white-space: pre-wrap; }
.gb-mate { align-self: flex-start; max-width: 92%; background: color-mix(in srgb, var(--acc) 8%, #18181c); border: 1px solid color-mix(in srgb, var(--acc) 32%, var(--line)); border-left: 3px solid var(--acc); border-radius: 16px; padding: 9px 13px; display: flex; flex-direction: column; gap: 6px; }
.gb-mate-hdr { display: flex; align-items: center; gap: 7px; }
.gb-mate-body { font-size: 13.5px; color: #e4e4e9; word-break: break-word; }
.gb-bstack { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
.gb-bbub { max-width: 100%; background: var(--bub); color: var(--ink); padding: 11px 16px; border-radius: 18px; word-break: break-word; }
.gb-thinking { color: var(--muted); animation: gb-think 1.6s ease-in-out infinite; }
@keyframes gb-think { 0%,100% { opacity: .5; } 50% { opacity: 1; } }
.gb-acts { display: flex; align-items: center; gap: 6px; padding-left: 4px; opacity: .55; transition: opacity .15s; }
.gb-bstack:hover .gb-acts, .gb-acts:focus-within { opacity: 1; }
.gb-act { border: 0; background: transparent; color: var(--muted); font: 11px var(--mono); padding: 2px 6px; border-radius: 6px; cursor: pointer; }
.gb-act:hover { background: var(--hover); color: var(--ink); }
.gb-md p { margin: 0 0 10px; } .gb-md p:last-child { margin-bottom: 0; }
.gb-md h1, .gb-md h2, .gb-md h3 { margin: 12px 0 6px; font-size: 15px; font-weight: 600; }
.gb-md ul, .gb-md ol { margin: 4px 0 10px; padding-left: 20px; }
.gb-md li { margin: 3px 0; }
.gb-md code { font: 12.5px var(--mono); background: rgba(255,255,255,.07); padding: 1px 5px; border-radius: 5px; }
.gb-md pre { background: #121214; border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; overflow: auto; margin: 8px 0; }
.gb-md pre code { background: none; padding: 0; }
.gb-md a { color: #93c5fd; text-decoration: underline; text-underline-offset: 2px; }
.gb-md table { width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 13px; }
.gb-md th, .gb-md td { border-bottom: 1px solid var(--line); padding: 6px 8px; text-align: left; }
.gb-tool { max-width: 100%; }
.gb-tool summary { list-style: none; display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 99px; font-size: 12px; color: var(--dim); cursor: pointer; transition: color .15s, background .15s; }
.gb-tool summary::-webkit-details-marker { display: none; }
.gb-tool summary:hover { color: var(--muted); background: rgba(255,255,255,.04); }
.gb-tool-body { margin-top: 6px; padding: 10px 12px; border-radius: 12px; background: #161618; border: 1px solid var(--line); display: flex; flex-direction: column; gap: 6px; }
.gb-pre { margin: 0; max-height: 11rem; overflow: auto; font: 11.5px/1.45 var(--mono); color: #b8b8c4; white-space: pre-wrap; word-break: break-word; }
.gb-page-card { display: flex; align-items: center; justify-content: space-between; gap: 12px; width: 100%; max-width: 420px; padding: 11px 14px; border-radius: 15px; background: #18181b; border: 1px solid var(--line2); cursor: pointer; text-align: left; transition: background .15s, border-color .15s; }
.gb-page-card:hover { background: #202024; border-color: rgba(255,255,255,.24); }
.gb-handoff { width: 100%; background: var(--bub); border: 1px solid rgba(245,158,11,.35); border-radius: 18px; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; }
.gb-chips { display: flex; flex-wrap: wrap; gap: 7px; }
.gb-chip { display: inline-flex; align-items: center; gap: 6px; padding: 7px 13px; border-radius: 999px; border: 1px solid var(--line2); background: var(--card); color: var(--ink); font-size: 12.5px; cursor: pointer; transition: background .15s, border-color .15s; }
.gb-chip:hover { background: var(--hover); border-color: rgba(255,255,255,.26); }
.gb-comp-wrap { position: relative; padding: 6px 20px max(16px, env(safe-area-inset-bottom)); background: linear-gradient(to top, var(--bg) 72%, rgba(18,18,19,0)); }
.gb-comp { position: relative; max-width: 560px; margin: 0 auto; display: flex; align-items: flex-end; gap: 6px; background: #1c1c1f; border: 1px solid var(--line); border-radius: 26px; padding: 6px 7px 6px 8px; transition: border-color .15s; }
.gb-comp:focus-within { border-color: var(--line2); }
.gb-comp textarea { flex: 1; background: transparent; border: 0; outline: 0; resize: none; max-height: 150px; min-height: 24px; line-height: 1.45; padding: 5px 2px; font-size: 14px; }
.gb-comp textarea::placeholder { color: var(--dim); }
.gb-cbtn { width: 34px; height: 34px; border-radius: 99px; border: 0; background: transparent; color: var(--muted); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex: none; transition: background .15s, color .15s; }
.gb-cbtn:hover { background: rgba(255,255,255,.08); color: var(--ink); }
.gb-cbtn.on { color: var(--acc); background: color-mix(in srgb, var(--acc) 16%, transparent); }
.gb-send { width: 34px; height: 34px; border-radius: 99px; border: 0; background: #fafafa; color: #09090b; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex: none; font-weight: 700; transition: opacity .15s; }
.gb-send:hover { opacity: .88; }
.gb-pop { position: absolute; bottom: 64px; left: 50%; transform: translateX(-50%); width: min(560px, calc(100% - 24px)); background: #19191d; border: 1px solid var(--line2); border-radius: 18px; padding: 12px; box-shadow: 0 20px 60px rgba(0,0,0,.6); z-index: 25; display: flex; flex-direction: column; gap: 8px; }
.gb-empty { margin: auto; max-width: 440px; text-align: center; padding: 36px 16px; display: flex; flex-direction: column; align-items: center; gap: 12px; }
.gb-empty h2 { margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -.02em; }
.gb-empty p { margin: 0; color: var(--muted); font-size: 13.5px; }
.gb-drawer-bg { position: fixed; inset: 0; background: rgba(0,0,0,.55); backdrop-filter: blur(4px); z-index: 50; display: none; justify-content: flex-end; }
.gb-drawer-bg.open { display: flex; }
.gb-drawer { position: relative; width: min(640px, 94vw); height: 100%; background: var(--bg); border-left: 1px solid var(--line2); display: flex; flex-direction: column; box-shadow: -20px 0 60px rgba(0,0,0,.6); }
.gb-drawer-hdr { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: max(12px, env(safe-area-inset-top)) 16px 12px; border-bottom: 1px solid var(--line); }
.gb-iframe { flex: 1; width: 100%; border: 0; background: var(--bg); }
.gb-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 7px 14px; border-radius: 999px; border: 1px solid var(--line2); background: var(--card); color: var(--ink); font-size: 12.5px; font-weight: 550; cursor: pointer; transition: background .15s; white-space: nowrap; }
.gb-btn:hover { background: var(--hover); }
.gb-btn.pri { background: #fafafa; color: #09090b; border-color: #fafafa; }
.gb-btn.pri:hover { background: #e4e4e7; }
.gb-btn.ghost { background: transparent; border-color: transparent; color: var(--muted); padding: 5px 10px; }
.gb-btn.ghost:hover { background: var(--hover); color: var(--ink); }
.gb-btn.danger { color: #fca5a5; border-color: rgba(239,68,68,.3); background: rgba(239,68,68,.08); }
.gb-hood { display: inline-flex; align-items: center; gap: 5px; font: 12px var(--mono); color: var(--dim); padding: 4px 8px; border-radius: 8px; transition: color .15s, background .15s; }
.gb-hood:hover { color: var(--muted); background: var(--hover); }
.gb-input { width: 100%; background: #111114; border: 1px solid var(--line2); border-radius: 12px; padding: 9px 12px; outline: 0; font-size: 13.5px; }
.gb-input:focus { border-color: rgba(255,255,255,.32); }
.gb-row { display: flex; align-items: center; gap: 8px; }
.gb-between { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.gb-card { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 13px 15px; display: flex; flex-direction: column; gap: 8px; }
.gb-grid2 { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.gb-tabs { display: flex; gap: 4px; background: #111113; padding: 4px 6px; border-radius: 12px; border: 1px solid var(--line); overflow-x: auto; scrollbar-width: none; }
.gb-tabs::-webkit-scrollbar { display: none; }
.gb-tab { flex: 1 0 auto; text-align: center; padding: 6px 12px; border-radius: 9px; border: 0; background: transparent; color: var(--muted); font-size: 12.5px; font-weight: 550; cursor: pointer; white-space: nowrap; }
.gb-tab.active { background: #232328; color: var(--ink); }
.gb-pgrid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.gb-popt { position: relative; display: flex; flex-direction: column; align-items: center; gap: 5px; padding: 10px 8px; border-radius: 13px; border: 1px solid var(--line); background: #111114; cursor: pointer; text-align: center; }
.gb-popt input { position: absolute; opacity: 0; }
.gb-popt:has(input:checked) { border-color: var(--acc); background: color-mix(in srgb, var(--acc) 12%, #1a1a1f); }
.gb-tgrid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.gb-tog { display: inline-flex; align-items: center; gap: 7px; padding: 7px 10px; border-radius: 10px; border: 1px solid var(--line); background: #111114; color: var(--muted); font-size: 12.5px; cursor: pointer; text-align: left; transition: border-color .15s, background .15s, color .15s; }
.gb-tog:hover { background: var(--hover); color: var(--ink); }
.gb-tog.on { border-color: rgba(74,222,128,.35); background: rgba(74,222,128,.08); color: var(--ink); }
.gb-tog-dot { width: 7px; height: 7px; border-radius: 99px; background: var(--dim); flex: none; }
.gb-tog.on .gb-tog-dot { background: var(--ok); }
.gb-hidden { display: none !important; }
dialog.gb-dlg { background: #161619; color: var(--ink); border: 1px solid var(--line2); border-radius: 20px; padding: 20px; width: min(560px, 92vw); max-height: 84dvh; overflow-y: auto; box-shadow: 0 24px 80px rgba(0,0,0,.7); }
dialog.gb-dlg::backdrop { background: rgba(0,0,0,.68); backdrop-filter: blur(5px); }
.gb-dot { width: 7px; height: 7px; border-radius: 99px; display: inline-block; background: var(--dim); }
.gb-dot.working { background: var(--ok); } .gb-dot.needs_input { background: var(--warn); }
.fh-toast-container { position: fixed !important; bottom: 20px !important; right: 20px !important; left: auto !important; transform: none !important; z-index: 9999; }
.fh-toast { background: #202025 !important; color: #f4f4f5 !important; border: 1px solid rgba(255,255,255,.15) !important; border-radius: 12px !important; font-size: 13px !important; }
.gb-img-card { max-width: 100%; max-height: 260px; border-radius: 12px; border: 1px solid var(--line); display: block; }
.gb-checkin { background: #191c22; border: 1px solid rgba(56,189,248,.22); border-radius: 16px; padding: 10px 14px; font-size: 13.5px; }
.gb-cbtn.listening { color: #fca5a5; background: rgba(239,68,68,.18); animation: gb-pulse 1.1s infinite; }
.gb-drawer.wide { width: min(980px, 96vw); transition: width .18s ease; }
.gb-drawer-bg.full { position: fixed; inset: 0; z-index: 50; background: var(--bg); }
.gb-drawer-bg.full .gb-drawer { width: 100vw; max-width: none; border-left: 0; box-shadow: none; }
#shell:has(#page-drawer.open #computer-canvas) .gb-comp-btn { color: var(--acc); border-color: color-mix(in srgb, var(--acc) 45%, var(--line)); background: color-mix(in srgb, var(--acc) 14%, var(--pill)); }
@media (min-width: 960px) {
  .gb-drawer-bg:not(.full) { position: static; inset: auto; background: none; backdrop-filter: none; z-index: auto; flex: none; height: 100%; }
  .gb-drawer-bg:not(.full) .gb-drawer { width: clamp(420px, 46vw, 720px); max-width: calc(100vw - 400px); box-shadow: none; }
  .gb-drawer-bg:not(.full) .gb-drawer.wide { width: clamp(460px, 54vw, 880px); max-width: calc(100vw - 400px); }
}
@container (max-width: 620px) {
  .gb-top { padding: max(10px, env(safe-area-inset-top)) 10px 8px; gap: 6px; }
  .gb-top .gb-mob-hide { display: none !important; }
  .gb-pill { padding: 0 10px; }
  .gb-pill.bot { max-width: 145px; padding: 0 10px 0 6px; }
  .gb-log { padding: 62px 14px 20px; }
  .gb-comp-wrap { padding: 6px 14px max(14px, env(safe-area-inset-bottom)); }
}
.gb-comp-bar { display: flex; align-items: center; gap: 6px; padding: 8px 12px; border-bottom: 1px solid var(--line); background: #101012; }
.gb-comp-url { flex: 1; min-width: 0; background: #19191d; border: 1px solid var(--line2); border-radius: 999px; padding: 6px 14px; font-size: 13px; color: var(--ink); outline: 0; }
.gb-comp-url:focus { border-color: rgba(255,255,255,.32); }
.gb-nav-btn { width: 30px; height: 30px; border-radius: 99px; border: 0; background: transparent; color: var(--muted); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex: none; font-size: 14px; }
.gb-nav-btn:hover { background: var(--hover); color: var(--ink); }
.gb-screen-wrap { position: relative; flex: 1; min-height: 0; background: #09090b; display: flex; align-items: center; justify-content: center; overflow: hidden; padding: 10px; }
.gb-screen-cvs { max-width: 100%; max-height: 100%; width: auto; height: auto; aspect-ratio: 16/10; border-radius: 10px; border: 1px solid var(--line2); background: #141417; display: block; outline: 0; touch-action: none; cursor: default; box-shadow: 0 12px 40px rgba(0,0,0,.45); }
.gb-screen-cvs:focus { border-color: color-mix(in srgb, var(--acc) 55%, var(--line2)); box-shadow: 0 0 0 2px color-mix(in srgb, var(--acc) 22%, transparent), 0 12px 40px rgba(0,0,0,.5); }
.gb-comp-badge { position: absolute; bottom: 18px; right: 18px; pointer-events: none; padding: 4px 10px; border-radius: 999px; background: rgba(18,18,21,.84); border: 1px solid var(--line2); color: var(--muted); font-size: 11.5px; backdrop-filter: blur(8px); }
.gb-comp-empty { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; pointer-events: none; color: var(--muted); text-align: center; padding: 24px; }
.gb-seg { display: inline-flex; align-items: center; gap: 2px; background: #141417; border: 1px solid var(--line2); border-radius: 999px; padding: 2px; }
.gb-seg-btn { border: 0; background: transparent; color: var(--muted); padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 550; cursor: pointer; white-space: nowrap; }
.gb-seg-btn:hover { color: var(--ink); }
.gb-seg-btn.on { background: #27272d; color: var(--ink); }
.gb-comp-setup { position: absolute; z-index: 4; max-width: min(440px, calc(100% - 28px)); max-height: calc(100% - 28px); overflow-y: auto; background: #16161a; border: 1px solid var(--line2); border-radius: 16px; padding: 16px 18px; display: flex; flex-direction: column; gap: 11px; box-shadow: 0 20px 60px rgba(0,0,0,.72); }
.gb-rec-btn.on { color: #fca5a5; border-color: rgba(239,68,68,.45); background: rgba(239,68,68,.16); }
.gb-rec-dot { width: 8px; height: 8px; border-radius: 99px; background: #ef4444; display: inline-block; }
.gb-rec-btn.on .gb-rec-dot { animation: gb-pulse 1s infinite; }
.gb-rec-tray { border-top: 1px solid var(--line); background: #111114; padding: 10px 14px; display: flex; flex-direction: column; gap: 8px; max-height: 210px; }
.gb-rec-steps { overflow-y: auto; display: flex; flex-direction: column; gap: 4px; max-height: 112px; font-size: 12px; color: var(--ink); }
.gb-rec-step { flex: none; padding: 4px 9px; border-radius: 8px; background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.05); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gb-vault-pop { position: absolute; top: 52px; right: 14px; z-index: 60; width: 230px; background: #19191d; border: 1px solid var(--line2); border-radius: 14px; padding: 8px; box-shadow: 0 16px 48px rgba(0,0,0,.65); display: flex; flex-direction: column; gap: 4px; }
.gb-mob-kb { position: fixed; left: -9999px; top: 0; width: 1px; height: 1px; opacity: 0; }
.gb-desk-hide { display: none; }
@media (max-width: 767px) {
  .gb-mob-hide { display: none !important; }
  .gb-rail { position: fixed; inset: 0 auto 0 0; width: 264px; align-items: stretch; padding: max(14px, env(safe-area-inset-top)) 12px max(18px, env(safe-area-inset-bottom)); transform: translateX(-100%); box-shadow: 20px 0 60px rgba(0,0,0,.7); }
  .gb-rail.mob-open { transform: translateX(0); }
  .gb-rail .gb-bots, .gb-rail .gb-rail-btm { align-items: stretch; }
  .gb-rail .gb-bot { padding: 8px 10px; }
  .gb-rail .gb-label { display: block; }
  .gb-rail .gb-rail-btn { width: 100%; height: 42px; justify-content: flex-start; padding: 0 12px; }
  .gb-top { padding: max(8px, env(safe-area-inset-top)) 10px 6px; gap: 6px; min-height: 54px; }
  .gb-pill { height: 38px; padding: 0 10px; font-size: 12.5px; }
  .gb-pill.icon { width: 38px; }
  .gb-pill.bot { max-width: 145px; padding: 0 10px 0 6px; }
  .gb-model-pill { padding: 0 8px; }
  .gb-log { padding: 58px 12px 16px; }
  .gb-comp-wrap { padding: 6px 12px max(12px, env(safe-area-inset-bottom)); }
  .gb-comp { padding: 5px 6px 5px 8px; gap: 4px; }
  .gb-comp textarea, .gb-input, .gb-comp-url { font-size: 16px; }
  select.gb-input { padding: 9px 8px; }
  .gb-tab { padding: 6px 8px; font-size: 12px; }
  .gb-cbtn, .gb-send { width: 38px; height: 38px; }
  .gb-acts { opacity: .8; }
  .gb-drawer, .gb-drawer.wide { width: 100vw; border-left: 0; }
  .gb-desk-hide { display: inline-flex !important; }
  .gb-screen-wrap { padding: 8px 6px; align-items: flex-start; }
  .gb-screen-cvs { width: 100%; border-radius: 8px; }
  .gb-comp-badge { display: none; }
  .gb-rec-tray { padding-bottom: max(10px, env(safe-area-inset-bottom)); }
  dialog.gb-dlg { width: 100vw; max-width: 100vw; margin: auto 0 0; border-radius: 22px 22px 0 0; max-height: 88dvh; padding: 18px 16px max(22px, env(safe-area-inset-bottom)); border-left: 0; border-right: 0; border-bottom: 0; }
}
@media (max-width: 420px) { .gb-pgrid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
"""

JS = r"""
(() => {
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
  if (!document.getElementById('shell')) return;
  if (window._gbES) window._gbES.close();
  const es = window._gbES = new EventSource('/events');
  const sh = () => document.getElementById('shell');
  const isMob = () => window.matchMedia('(max-width: 767px)').matches;
  let pinned = true, scrolling = false, lastTop = 0;
  const atBottom = l => !l || (l.scrollHeight - l.scrollTop - l.clientHeight) < 48;
  const scrollLog = (force = false) => {
    const l = document.getElementById('chat-log');
    if (!l || (!force && !pinned)) return;
    scrolling = true;
    l.scrollTop = lastTop = l.scrollHeight;
    requestAnimationFrame(() => { lastTop = l.scrollTop; scrolling = false; });
  };
  document.addEventListener('scroll', e => {
    if (e.target?.id !== 'chat-log' || scrolling) return;
    const l = e.target;
    if (atBottom(l)) pinned = true;
    else if (l.scrollTop < lastTop) pinned = false;
    lastTop = l.scrollTop;
  }, true);
  document.addEventListener('submit', e => {
    if (e.target?.id === 'composer') { pinned = true; scrollLog(true); }
  });
  es.addEventListener('chunk', e => {
    const d = JSON.parse(e.data);
    if (d.bot !== (sh()?.dataset.bot || '')) return;
    const w = document.getElementById('live-wrap'), b = document.getElementById('live-stream');
    if (w) w.classList.remove('gb-hidden');
    if (b) b.innerHTML = d.html;
    scrollLog();
  });
  es.addEventListener('refresh', e => {
    const d = JSON.parse(e.data), s = sh();
    if (!s) return;
    const q = new URLSearchParams({bot: s.dataset.bot || '', changed: d.bot || ''});
    htmx.ajax('GET', '/partials/sync?' + q.toString(), {swap: 'none'});
  });
  document.addEventListener('keydown', e => {
    if (e.target?.id === 'chat-input' && e.key === 'Enter' && !e.shiftKey && !isMob()) { e.preventDefault(); e.target.closest('form')?.requestSubmit(); }
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'n') { e.preventDefault(); gbOpen('new-bot-dlg'); }
    if ((e.metaKey || e.ctrlKey) && e.key === ',') { e.preventDefault(); htmx.ajax('GET', '/partials/vault', {swap: 'none'}); gbOpen('settings-dlg'); }
    if (e.key === 'Escape' && document.activeElement?.id !== 'computer-canvas') { gbCloseDrawer(); gbCloseRail(); document.getElementById('plus-menu')?.classList.add('gb-hidden'); }
  });
  ['htmx:afterRequest', 'htmx-after-request', 'htmx:after:request'].forEach(ev =>
    document.addEventListener(ev, e => { if (e.target?.id === 'composer') { e.target.reset(); document.getElementById('plus-menu')?.classList.add('gb-hidden'); } })
  );
  const syncRail = () => { if (!isMob() && localStorage.getItem('gb_rail') === '1') document.getElementById('rail')?.classList.add('expanded'); };
  ['htmx:afterSwap', 'htmx-after-swap'].forEach(ev => document.addEventListener(ev, () => {
    syncRail();
    scrollLog();
    gbConnectComputer();
  }));
  document.addEventListener('click', e => {
    const m = document.getElementById('plus-menu'), vp = document.getElementById('comp-vault-pop');
    if (m && !m.classList.contains('gb-hidden') && !e.target.closest('#plus-menu') && !e.target.closest('#plus-btn')) m.classList.add('gb-hidden');
    if (vp && !vp.classList.contains('gb-hidden') && !e.target.closest('#comp-vault-pop') && !e.target.closest('#comp-vault-btn')) vp.classList.add('gb-hidden');
    if (e.target?.tagName === 'DIALOG') e.target.close();
  });
  window.gbCloseRail = () => {
    document.getElementById('rail')?.classList.remove('mob-open');
    document.getElementById('rail-scrim')?.classList.remove('open');
  };
  window.gbToggleRail = () => {
    const r = document.getElementById('rail'), sc = document.getElementById('rail-scrim');
    if (!r) return;
    if (isMob()) {
      const open = r.classList.toggle('mob-open');
      sc?.classList.toggle('open', open);
    } else {
      r.classList.toggle('expanded');
      localStorage.setItem('gb_rail', r.classList.contains('expanded') ? '1' : '0');
    }
  };
  let sx = 0, sy = 0;
  document.addEventListener('touchstart', e => { if (e.touches.length === 1) { sx = e.touches[0].clientX; sy = e.touches[0].clientY; } }, {passive: true});
  document.addEventListener('touchend', e => {
    if (!isMob() || !e.changedTouches.length) return;
    const dx = e.changedTouches[0].clientX - sx, dy = Math.abs(e.changedTouches[0].clientY - sy);
    if (sx < 28 && dx > 55 && dy < 60) { document.getElementById('rail')?.classList.add('mob-open'); document.getElementById('rail-scrim')?.classList.add('open'); }
    else if (dx < -55 && dy < 60 && document.getElementById('rail')?.classList.contains('mob-open')) gbCloseRail();
  }, {passive: true});
  window.visualViewport?.addEventListener('resize', () => setTimeout(() => scrollLog(), 60));
  window.gbOpen = id => document.getElementById(id)?.showModal();
  window.gbClose = id => document.getElementById(id)?.close();
  document.addEventListener('gbCloseModels', () => gbClose('models-dlg'));
  window.gbToggleMenu = id => document.getElementById(id)?.classList.toggle('gb-hidden');
  window.gbCloseCompWS = () => {
    if (window._gbCWS) { window._gbCWS.onclose = null; window._gbCWS.close(); window._gbCWS = null; }
  };
  window.gbOpenPage = slug => {
    gbCloseCompWS();
    document.getElementById('hub-dlg')?.close();
    document.getElementById('share-dlg')?.close();
    document.getElementById('plus-menu')?.classList.add('gb-hidden');
    htmx.ajax('GET', '/partials/drawer?slug=' + encodeURIComponent(slug), {swap: 'none'});
  };
  window.gbToggleDrawerFull = () => document.getElementById('page-drawer')?.classList.toggle('full');
  window.gbCloseDrawer = () => {
    gbCloseCompWS();
    const d = document.getElementById('page-drawer');
    if (d) { d.classList.remove('open', 'full'); const f = d.querySelector('iframe'); if (f) f.src = 'about:blank'; }
    scrollLog();
  };
  window.gbSend = txt => {
    const ta = document.getElementById('chat-input');
    if (!ta) return;
    ta.value = txt;
    document.getElementById('plus-menu')?.classList.add('gb-hidden');
    ta.closest('form')?.requestSubmit();
  };
  window.gbCopy = (txt, btn) => {
    navigator.clipboard?.writeText(txt);
    if (btn) { const old = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => btn.textContent = old, 1400); }
  };
  window.gbUseSkill = name => { document.getElementById('hub-dlg')?.close(); gbSend('Use skill ' + name); };
  window.gbUpload = async (slug, inp) => {
    const f = inp.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append('file', f);
    const r = await fetch('/bots/' + encodeURIComponent(slug) + '/upload', {method: 'POST', body: fd});
    if (r.ok) {
      const d = await r.json(), ta = document.getElementById('chat-input');
      const ref = d.ai_ref || ('[Uploaded file in workspace: ' + d.rel + ']');
      if (ta) { ta.value = (ta.value ? ta.value + '\n' : '') + ref + '\n'; ta.focus(); }
    }
    inp.value = '';
    document.getElementById('plus-menu')?.classList.add('gb-hidden');
  };
  window.gbCompSend = msg => {
    if (window._gbCWS?.readyState === 1) window._gbCWS.send(JSON.stringify(msg));
  };
  window.gbOpenComputer = () => {
    const d = document.getElementById('page-drawer');
    if (d?.classList.contains('open') && document.getElementById('computer-canvas')) { gbCloseDrawer(); return; }
    gbCloseCompWS();
    document.getElementById('hub-dlg')?.close();
    document.getElementById('plus-menu')?.classList.add('gb-hidden');
    htmx.ajax('GET', '/partials/computer', {swap: 'none'});
  };
  window.gbScreenNav = ev => {
    ev.preventDefault();
    const u = document.getElementById('comp-url')?.value?.trim();
    if (u) { gbCompSend({op: 'open', url: u}); document.getElementById('computer-canvas')?.focus(); }
  };
  window.gbCompToggleRec = () => gbCompSend({op: window._gbCompRec ? 'rec_stop' : 'rec_start'});
  window.gbCompVault = key => {
    document.getElementById('comp-vault-pop')?.classList.add('gb-hidden');
    document.getElementById('computer-canvas')?.focus();
    gbCompSend({op: 'vault', key});
  };
  window.gbCompMobKb = () => document.getElementById('comp-mob-kb')?.focus();
  window.gbCompSaveSkill = async ev => {
    ev.preventDefault();
    const inp = document.getElementById('comp-skill-name');
    const r = await fetch('/browser/record/save', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: inp?.value || '', bot: sh()?.dataset.bot || ''})});
    const d = await r.json();
    const st = document.getElementById('comp-status');
    if (r.ok) { if (inp) inp.value = ''; if (st) st.textContent = 'Saved skill "' + d.name + '"'; }
    else if (st) st.textContent = d.error || 'Could not save';
  };
  window.gbCompTeach = async () => {
    const inp = document.getElementById('comp-skill-name');
    const r = await fetch('/browser/record/teach', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: inp?.value || '', bot: sh()?.dataset.bot || ''})});
    if (r.ok) {
      if (inp) inp.value = '';
      if (window.innerWidth < 960 || document.getElementById('page-drawer')?.classList.contains('full')) gbCloseDrawer();
    }
  };
  const gbConnectComputer = () => {
    const cvs = document.getElementById('computer-canvas');
    if (!cvs || cvs.dataset.bound) return;
    cvs.dataset.bound = '1';
    gbCloseCompWS();
    const ctx = cvs.getContext('2d');
    const bn = document.querySelector('.gb-bot-title')?.textContent?.trim();
    const tb = document.getElementById('comp-teach-btn');
    if (tb && bn) tb.textContent = 'Teach ' + bn;
    const renderRec = (rec, steps) => {
      window._gbCompRec = !!rec;
      const btn = document.getElementById('comp-rec-btn'), lbl = document.getElementById('comp-rec-lbl');
      const dot = document.getElementById('comp-dot'), st = document.getElementById('comp-status');
      const tray = document.getElementById('comp-rec-tray'), list = document.getElementById('comp-rec-steps');
      const title = document.getElementById('comp-rec-title'), save = document.getElementById('comp-rec-save');
      btn?.classList.toggle('on', !!rec);
      if (lbl) lbl.textContent = rec ? 'Stop' : 'Record';
      if (dot) dot.style.background = rec ? 'var(--err)' : 'var(--ok)';
      if (st) { delete st.dataset.err; st.textContent = rec ? ('Recording · ' + steps.length) : (cvs.dataset.mode === 'custom' ? 'Live · Custom' : cvs.dataset.mode === 'chrome' ? 'Live · My Chrome' : 'Live'); }
      tray?.classList.toggle('gb-hidden', !rec && !steps.length);
      if (title) title.textContent = rec ? ('Recording walkthrough (' + steps.length + ')') : ('Recorded walkthrough (' + steps.length + ' steps)');
      save?.classList.toggle('gb-hidden', !!rec || !steps.length);
      if (list) {
        list.innerHTML = '';
        steps.forEach((s, i) => {
          const el = document.createElement('div');
          el.className = 'gb-rec-step';
          el.textContent = (i + 1) + '. ' + s.label;
          list.appendChild(el);
        });
        list.scrollTop = list.scrollHeight;
      }
    };
    const proto = location.protocol === 'https:' ? 'wss://' : 'ws://';
    const ws = window._gbCWS = new WebSocket(proto + location.host + '/ws/computer');
    ws.binaryType = 'blob';
    ws.onopen = () => {
      if (window._gbCWS !== ws) return;
      const dot = document.getElementById('comp-dot'), st = document.getElementById('comp-status');
      if (dot) dot.style.background = 'var(--warn)';
      if (st) st.textContent = cvs.dataset.mode === 'container' ? 'Starting browser...' : 'Connecting to Chrome...';
    };
    ws.onmessage = ev => {
      if (window._gbCWS !== ws) return;
      if (ev.data instanceof Blob) {
        createImageBitmap(ev.data).then(bmp => { ctx.drawImage(bmp, 0, 0, cvs.width, cvs.height); bmp.close(); }).catch(() => {});
        return;
      }
      const d = JSON.parse(ev.data);
      if (d.type === 'state') {
        if (d.vw && d.vh && (cvs.width !== d.vw || cvs.height !== d.vh)) {
          cvs.width = d.vw; cvs.height = d.vh; cvs.style.aspectRatio = d.vw + '/' + d.vh;
        }
        if (d.active) document.getElementById('comp-setup')?.classList.add('gb-hidden');
        const u = document.getElementById('comp-url'), empty = document.getElementById('comp-empty');
        const real = d.url && d.url !== 'about:blank';
        if (u && document.activeElement !== u) u.value = real ? d.url : '';
        empty?.classList.toggle('gb-hidden', !!real);
        renderRec(d.recording, d.steps || []);
      } else if (d.type === 'record') renderRec(d.recording, d.steps || []);
      else if (d.type === 'offline') {
        const dot = document.getElementById('comp-dot'), st = document.getElementById('comp-status'), err = document.getElementById('comp-setup-err');
        if (dot) dot.style.background = 'var(--warn)';
        if (st) { st.dataset.err = '1'; st.textContent = 'Offline'; }
        if (err) err.textContent = d.message || 'Browser is offline.';
        document.getElementById('comp-setup')?.classList.remove('gb-hidden');
        document.getElementById('comp-empty')?.classList.add('gb-hidden');
      } else if (d.type === 'error') { const st = document.getElementById('comp-status'); if (st) { st.dataset.err = '1'; st.textContent = d.message || 'Browser error'; } }
    };
    ws.onclose = () => {
      if (window._gbCWS !== ws) return;
      const dot = document.getElementById('comp-dot'), st = document.getElementById('comp-status');
      if (dot && !st?.dataset.err) dot.style.background = 'var(--dim)';
      if (st && !st.dataset.err) st.textContent = 'Disconnected';
    };
    const xy = e => {
      const rc = cvs.getBoundingClientRect();
      return {
        x: Math.max(0, Math.min(cvs.width, Math.round((e.clientX - rc.left) / rc.width * cvs.width))),
        y: Math.max(0, Math.min(cvs.height, Math.round((e.clientY - rc.top) / rc.height * cvs.height))),
      };
    };
    const mods = e => (e.altKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.metaKey ? 4 : 0) | (e.shiftKey ? 8 : 0);
    const btnNm = b => (['left', 'middle', 'right'][b] || 'left');
    let lastMove = 0, tStart = null, tLast = null, tMoved = false;
    cvs.addEventListener('pointerdown', e => {
      if (e.pointerType === 'touch') return;
      e.preventDefault(); cvs.focus(); cvs.setPointerCapture?.(e.pointerId);
      gbCompSend({op: 'mouse', kind: 'mousePressed', ...xy(e), button: btnNm(e.button), clickCount: e.detail || 1, modifiers: mods(e)});
    });
    cvs.addEventListener('pointermove', e => {
      if (e.pointerType === 'touch') return;
      const now = performance.now();
      if (!e.buttons && now - lastMove < 33) return;
      lastMove = now;
      gbCompSend({op: 'mouse', kind: 'mouseMoved', ...xy(e), modifiers: mods(e)});
    });
    cvs.addEventListener('pointerup', e => {
      if (e.pointerType === 'touch') return;
      gbCompSend({op: 'mouse', kind: 'mouseReleased', ...xy(e), button: btnNm(e.button), clickCount: e.detail || 1, modifiers: mods(e)});
    });
    cvs.addEventListener('contextmenu', e => e.preventDefault());
    cvs.addEventListener('wheel', e => {
      e.preventDefault();
      gbCompSend({op: 'wheel', ...xy(e), dx: Math.round(e.deltaX), dy: Math.round(e.deltaY), modifiers: mods(e)});
    }, {passive: false});
    cvs.addEventListener('touchstart', e => {
      if (e.touches.length !== 1) return;
      const t = e.touches[0];
      tStart = tLast = {clientX: t.clientX, clientY: t.clientY}; tMoved = false;
    }, {passive: true});
    cvs.addEventListener('touchmove', e => {
      if (!tLast || e.touches.length !== 1) return;
      const t = e.touches[0];
      if (!tMoved && Math.hypot(t.clientX - tStart.clientX, t.clientY - tStart.clientY) > 8) tMoved = true;
      if (tMoved) {
        e.preventDefault();
        gbCompSend({op: 'wheel', ...xy(t), dx: Math.round((tLast.clientX - t.clientX) * 2.2), dy: Math.round((tLast.clientY - t.clientY) * 2.2), modifiers: 0});
      }
      tLast = {clientX: t.clientX, clientY: t.clientY};
    }, {passive: false});
    cvs.addEventListener('touchend', e => {
      if (!tMoved && e.changedTouches.length) {
        const pt = xy(e.changedTouches[0]);
        gbCompSend({op: 'mouse', kind: 'mousePressed', ...pt, button: 'left', clickCount: 1, modifiers: 0});
        gbCompSend({op: 'mouse', kind: 'mouseReleased', ...pt, button: 'left', clickCount: 1, modifiers: 0});
      }
      tStart = tLast = null;
    }, {passive: true});
    cvs.addEventListener('keydown', e => {
      if (['Shift', 'Control', 'Alt', 'Meta'].includes(e.key)) return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'v') return;
      e.preventDefault();
      if (e.key === 'Escape') { e.stopPropagation(); gbCompSend({op: 'key', key: 'Escape', modifiers: 0}); cvs.blur(); return; }
      gbCompSend({op: 'key', key: e.key, modifiers: mods(e)});
    });
    cvs.addEventListener('paste', e => {
      e.preventDefault();
      const txt = e.clipboardData?.getData('text');
      if (txt) gbCompSend({op: 'text', text: txt});
    });
    const setBadge = on => { const b = document.getElementById('comp-badge'); if (b) b.textContent = on ? 'Live control · Esc to release' : 'Click to control'; };
    cvs.addEventListener('focus', () => setBadge(true));
    cvs.addEventListener('blur', () => setBadge(false));
    const kb = document.getElementById('comp-mob-kb');
    if (kb) {
      kb.addEventListener('input', () => { if (kb.value) { gbCompSend({op: 'text', text: kb.value}); kb.value = ''; } });
      kb.addEventListener('keydown', e => { if (['Backspace', 'Enter', 'Tab'].includes(e.key)) { e.preventDefault(); gbCompSend({op: 'key', key: e.key, modifiers: 0}); } });
    }
  };
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) document.getElementById('mic-btn')?.classList.add('gb-hidden');
  window.gbVoice = () => {
    if (!SR) return;
    const btn = document.getElementById('mic-btn');
    if (window._gbRec) { window._gbRec.stop(); return; }
    const rec = window._gbRec = new SR();
    rec.lang = navigator.language || 'en-US';
    btn?.classList.add('listening');
    rec.onresult = e => {
      const txt = Array.from(e.results).map(r => r[0].transcript).join(' ').trim();
      const ta = document.getElementById('chat-input');
      if (ta && txt) { ta.value = (ta.value ? ta.value + ' ' : '') + txt; ta.focus(); }
    };
    rec.onend = rec.onerror = () => { btn?.classList.remove('listening'); window._gbRec = null; };
    rec.start();
  };
  syncRail();
  if (sh()?.dataset.openHub) {
    htmx.ajax('GET', '/partials/hub?tab=' + encodeURIComponent(sh().dataset.openHub), {swap: 'none'});
    gbOpen('hub-dlg');
  }
  scrollLog(true);
})();
"""

AVATARS = {
    'ricy': '<svg viewBox="0 0 40 40" fill="none"><path d="M16 9c1.2-2.2 3-2.5 4-1.2M22 9c1.2-2 2.8-2.2 3.6-1" stroke="#f5f0e6" stroke-width="1.8" stroke-linecap="round" opacity=".75"/><path d="M7.5 25c0-8.8 4.8-13.5 12.5-13.5S32.5 16.2 32.5 25c0 4.8-4.2 7.5-12.5 7.5S7.5 29.8 7.5 25z" fill="#f5f0e6"/><ellipse cx="13" cy="24.6" rx="2.4" ry="1.3" fill="#fda4af" opacity=".6"/><ellipse cx="27" cy="24.6" rx="2.4" ry="1.3" fill="#fda4af" opacity=".6"/><circle cx="15.8" cy="21" r="2" fill="#121213"/><circle cx="24.2" cy="21" r="2" fill="#121213"/><path d="M18 24.8c1 1.3 3 1.3 4 0" stroke="#121213" stroke-width="1.6" stroke-linecap="round"/></svg>',
    'greentea': '<svg viewBox="0 0 40 40" fill="none"><path d="M20 7c3-2.4 6.2-1.8 7 1-2.6 1.8-5.2 1.8-7 0z" fill="#4ade80"/><path d="M7.5 25c0-8.8 4.8-13.5 12.5-13.5S32.5 16.2 32.5 25c0 4.8-4.2 7.5-12.5 7.5S7.5 29.8 7.5 25z" fill="#86efac"/><ellipse cx="13" cy="24.6" rx="2.4" ry="1.3" fill="#22c55e" opacity=".45"/><ellipse cx="27" cy="24.6" rx="2.4" ry="1.3" fill="#22c55e" opacity=".45"/><circle cx="15.8" cy="21" r="2" fill="#121213"/><circle cx="24.2" cy="21" r="2" fill="#121213"/><path d="M18 24.8c1 1.3 3 1.3 4 0" stroke="#121213" stroke-width="1.6" stroke-linecap="round"/></svg>',
    'yuzu': '<svg viewBox="0 0 40 40" fill="none"><circle cx="20" cy="8.5" r="2.2" fill="#f59e0b"/><path d="M7.5 25c0-8.8 4.8-13.5 12.5-13.5S32.5 16.2 32.5 25c0 4.8-4.2 7.5-12.5 7.5S7.5 29.8 7.5 25z" fill="#fcd34d"/><ellipse cx="13" cy="24.6" rx="2.4" ry="1.3" fill="#f97316" opacity=".45"/><ellipse cx="27" cy="24.6" rx="2.4" ry="1.3" fill="#f97316" opacity=".45"/><circle cx="15.8" cy="21" r="2" fill="#121213"/><circle cx="24.2" cy="21" r="2" fill="#121213"/><path d="M17.8 24.7c1.2 1.5 3.2 1.5 4.4 0" stroke="#121213" stroke-width="1.6" stroke-linecap="round"/></svg>',
    'taro': '<svg viewBox="0 0 40 40" fill="none"><path d="M17 9.5c1.5-2.4 4.5-2.4 6 0" stroke="#a78bfa" stroke-width="2" stroke-linecap="round"/><path d="M7.5 25c0-8.8 4.8-13.5 12.5-13.5S32.5 16.2 32.5 25c0 4.8-4.2 7.5-12.5 7.5S7.5 29.8 7.5 25z" fill="#c4b5fd"/><ellipse cx="13" cy="24.6" rx="2.4" ry="1.3" fill="#e879f9" opacity=".45"/><ellipse cx="27" cy="24.6" rx="2.4" ry="1.3" fill="#e879f9" opacity=".45"/><circle cx="15.8" cy="21" r="2" fill="#121213"/><circle cx="24.2" cy="21" r="2" fill="#121213"/><path d="M18 24.8c1 1.3 3 1.3 4 0" stroke="#121213" stroke-width="1.6" stroke-linecap="round"/></svg>',
    'sesame': '<svg viewBox="0 0 40 40" fill="none"><path d="M7.5 25c0-8.8 4.8-13.5 12.5-13.5S32.5 16.2 32.5 25c0 4.8-4.2 7.5-12.5 7.5S7.5 29.8 7.5 25z" fill="#cbd5e1"/><circle cx="13.5" cy="16" r=".9" fill="#334155"/><circle cx="25.5" cy="15.5" r=".9" fill="#334155"/><circle cx="20.5" cy="14" r=".9" fill="#334155"/><circle cx="15.8" cy="21.2" r="2.1" fill="#121213"/><circle cx="24.2" cy="21.2" r="2.1" fill="#121213"/><line x1="17.8" y1="25.4" x2="22.2" y2="25.4" stroke="#121213" stroke-width="1.6" stroke-linecap="round"/></svg>',
    'strawberry': '<svg viewBox="0 0 40 40" fill="none"><path d="M16 11.5l4-4 4 4-4 1.8z" fill="#4ade80"/><path d="M7.5 25c0-8.8 4.8-13.5 12.5-13.5S32.5 16.2 32.5 25c0 4.8-4.2 7.5-12.5 7.5S7.5 29.8 7.5 25z" fill="#fda4af"/><ellipse cx="13" cy="24.6" rx="2.4" ry="1.3" fill="#fb7185" opacity=".55"/><ellipse cx="27" cy="24.6" rx="2.4" ry="1.3" fill="#fb7185" opacity=".55"/><circle cx="15.8" cy="21" r="2" fill="#121213"/><circle cx="24.2" cy="21" r="2" fill="#121213"/><path d="M18 24.8c1 1.3 3 1.3 4 0" stroke="#121213" stroke-width="1.6" stroke-linecap="round"/></svg>',
}

ICONS = {
    'rail': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="16" rx="3"/><line x1="9" y1="4" x2="9" y2="20"/></svg>',
    'plus': '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>',
    'grid': '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/></svg>',
    'spark': '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M12 3l2.2 6.2L20 11.5l-5.8 2.3L12 20l-2.2-6.2L4 11.5l5.8-2.3z"/></svg>',
    'page': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h6M9 16h4"/></svg>',
    'mic': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M9 21h6"/></svg>',
    'screen': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>',
    'share': '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/></svg>',
}

BUILTINS = [
    ('Web Browser & Fetch', 'Read live websites as structured text and links'),
    ('Interactive Pages', 'Create and update shareable dark-mode HTML dashboards'),
    ('Human Approvals', 'Pause cleanly for choices or confirmations inline'),
    ('Scheduled Routines', 'Run recurring background checks while you are away'),
    ('Cloud Computer', 'Persistent Linux workspace with Python and shell access'),
]

app = FastHTML(title='Mochi', hdrs=(*PWA_HDRS, Style(CSS)), ftrs=(Script(JS),), before=Beforeware(auth_before, skip=AUTH_SKIP), sess_https_only=bool(os.environ.get('PUBLIC_DOMAINS')), key_fname=str(sesskey_path()))
for h in app.hdrs:
    if getattr(h, 'tag', '') == 'meta' and (getattr(h, 'attrs', {}) or {}).get('name') == 'viewport':
        h.attrs['content'] = 'width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content'
setup_toasts(app)
hub = BotHub()
setup_pwa_and_auth(app, port=int(os.environ.get('PORT', 8000)))

STARTER_BOTS = ('ricy', 'greentea', 'taro', 'yuzu')

@app.startup
async def _on_start():
    await hub.sync_bots()
    if os.environ.get('SOLVEIT_SEED_BOTS') == '1' and not hub.bots():
        for k in STARTER_BOTS: await hub.create_bot(PERSONAS[k]['name'], template=k)

@app.startup(bg=True)
async def _on_bg(): await hub.watch_loop()

@app.shutdown
async def _on_stop():
    await hub.browser.aclose()
    await hub.rusty.aclose()

def md_html(txt):
    with mistlefoot.ExtendedHtmlRenderer() as r: return r.render(mistletoe.Document(txt))

def fmt_ts(iso):
    try: return datetime.fromisoformat(iso.replace('Z', '+00:00')).strftime('%a, %b %-d %-I:%M %p')
    except Exception: return ''

def avatar_ui(key, size=34):
    return Div(NotStr(AVATARS.get(persona_key(key), AVATARS['ricy'])), cls='gb-av', style=f'width:{size}px;height:{size}px')

def bot_av(b, size=34): return avatar_ui(bot_persona(b)['key'], size)

def hood_link(url, label='Under the hood'):
    return A(f'</> {label}' if label else '</>', href=url, target='_blank', cls='gb-hood', title='Open under the hood')

IMG_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg'}

def _file_card(rel, label=''):
    href = f'/files/{quote(rel, safe="/")}'
    if Path(rel).suffix.lower() in IMG_EXTS:
        return A(Img(src=href, alt=label or rel, cls='gb-img-card'), href=href, target='_blank')
    return A(Div(NotStr(ICONS['page']), Div(Strong(label or Path(rel).name, style='font-size:13.5px'), Div(rel, style='font-size:11.5px;color:var(--muted)')), cls='gb-row'), Span('Download ↗', style='font-size:12px;color:var(--muted)'), href=href, target='_blank', cls='gb-page-card')

AI_MEDIA_RE = re.compile(r'!\[([^\]]*)\]\(/static/[^)#]*/([^/)#]+)#ai\)')
FROM_BOT_RE = re.compile(r'^\[From ([^\]]+)\]\s*\n?(.*)$', re.S)

def _render_user_msg(content):
    parts, pos = [], 0
    for m in AI_MEDIA_RE.finditer(content or ''):
        if txt := content[pos:m.start()].strip(): parts.append(Div(txt))
        lbl, fn = m.group(1) or m.group(2), m.group(2)
        parts.append(_file_card(fn, lbl))
        pos = m.end()
    if tail := (content or '')[pos:].strip(): parts.append(Div(tail))
    return parts or [Div(content or '')]

def _render_prompt_bubble(content, bot_name=''):
    if m := FROM_BOT_RE.match((content or '').strip()):
        sender_nm, body = m.group(1).strip(), m.group(2).strip()
        sb = hub.find_bot(sender_nm) or {'avatar': persona_key(sender_nm)}
        sp = bot_persona(sb)
        return Div(
            Div(bot_av(sb, 22), Strong(sender_nm, style='font-size:12.5px'), Span(f'→ {bot_name}' if bot_name else 'teammate', style='font-size:11px;color:var(--muted)'), cls='gb-mate-hdr'),
            Div(*_render_user_msg(body), cls='gb-mate-body'),
            cls='gb-mate', style=f'--acc:{sp["accent"]}'
        )
    return Div(Div(*_render_user_msg(content), cls='gb-ubub'), cls='gb-uwrap')

LIVE_NOISE_RE = re.compile(r'(?m)^(?:[ \t]*🧠+[ \t]*|- ⏳ `+[^\n]*`+ ⏳)[ \t]*$')
STATIC_TOOLS = {'remember': 'Saved to memory', 'forget': 'Updated memory', 'ask_human': 'Asked for your input', 'notify_user': 'Posted a check-in', 'restart_mochi': 'Reloaded Mochi', 'web_search': 'Searched the web', 'WebSearch': 'Searched the web'}

def _tool_label(fn, args):
    if fn in STATIC_TOOLS: return STATIC_TOOLS[fn]
    a = args if isinstance(args, dict) else {}
    host = lambda u: urlparse(str(u)).netloc or str(u)
    if fn == 'fetch_page': return f'Checked {host(a["url"])}' if a.get('url') else 'Checked a webpage'
    if fn == 'browser_open': return f'Opened {host(a["url"])}' if a.get('url') else 'Opened browser'
    if fn == 'http_request': return f'Contacted {host(a["url"])}' if a.get('url') else 'Contacted a service'
    if fn == 'mcp_call': return f'Used {a.get("server") or "connected app"}'
    dyn = {'publish_page': ('Published', 'title', 'slug'), 'schedule_routine': ('Scheduled', 'name'), 'share_file': ('Shared', 'label', 'path'), 'save_skill': ('Saved skill', 'name'), 'use_skill': ('Used skill', 'name_or_slug'), 'ask_teammate': ('Asked', 'bot_name'), 'hire_teammate': ('Added teammate', 'name')}
    if fn in dyn:
        lbl, *ks = dyn[fn]
        val = next((str(a[k])[:40] for k in ks if a.get(k)), '')
        return f'{lbl} {val}'.strip()
    return None

def _tool_av(fn, args):
    if fn not in ('ask_teammate', 'hire_teammate') or not isinstance(args, dict): return Span('·')
    tb = hub.find_bot(args.get('bot_name') or args.get('name') or '')
    return bot_av(tb, 18) if tb else avatar_ui(persona_key(args.get('persona') or args.get('bot_name') or 'ricy'), 18)

def render_reply(raw, live=False):
    items, pages_hit, files_hit, tail_thinking = [], [], [], False
    for txt, td in parse_tools(raw or ''):
        has_think = bool(LIVE_NOISE_RE.search(txt))
        clean = LIVE_NOISE_RE.sub('', strip_tools(txt, tools=False, usage=True)).strip()
        if clean:
            items.append(Div(Div(NotStr(md_html(clean)), cls='gb-md'), cls='gb-bbub'))
            tail_thinking = False
        elif has_think: tail_thinking = True
        if td:
            tail_thinking = False
            fn = td.get('name') or (td.get('call') or {}).get('function') or 'tool'
            args = td.get('args') if 'args' in td else (td.get('call') or {}).get('arguments')
            res = str(td.get('result', ''))[:1500]
            if lbl := _tool_label(fn, args):
                items.append(Details(Summary(_tool_av(fn, args), Span(lbl)), Div(Pre(json.dumps(args, indent=2), cls='gb-pre'), Pre(res, cls='gb-pre') if res else '', cls='gb-tool-body'), cls='gb-tool'))
            if fn == 'publish_page' and isinstance(args, dict) and args.get('slug'): pages_hit.append(slugify(args['slug']))
            if fn == 'share_file' and isinstance(args, dict) and args.get('path'): files_hit.append((str(args['path']), str(args.get('label', ''))))
    for sl in dict.fromkeys(pages_hit):
        if sl in hub.db.t.pages:
            pg = hub.db.t.pages[sl]
            items.append(Button(Div(NotStr(ICONS['page']), Div(Strong(pg['title'], style='font-size:13.5px'), Div('Interactive Page · Click to open', style='font-size:11.5px;color:var(--muted)')), cls='gb-row'), Span('Open', style='font-size:12px;color:var(--muted)'), type='button', cls='gb-page-card', onclick=f'gbOpenPage({json.dumps(pg["slug"])})'))
    for rel, lbl in dict.fromkeys(files_hit):
        try:
            if safe_path(ws_root(), rel).is_file(): items.append(_file_card(rel, lbl))
        except ValueError: pass
    if live and (not items or tail_thinking): items.append(Div('Thinking...', cls='gb-bbub gb-thinking'))
    elif not items: items.append(Div('Done.', cls='gb-bbub', style='color:var(--muted)'))
    return items

def _model_tag(mid, models):
    m = next((x for x in (models or []) if x.get('id') == mid), {})
    nm = (m.get('display_name') or (mid.split('/')[-1] if mid else 'Default')).replace(' (100k)', '')
    short = nm[:18] + ('…' if len(nm) > 18 else '')
    if str(mid).startswith('claude_code/'): badge = 'Claude plan'
    elif str(mid).startswith('agy/'): badge = 'Antigravity'
    elif str(mid).startswith('codex/'): badge = 'ChatGPT plan'
    elif (c := m.get('approx_cost_per_million_tokens')) is not None: badge = f'${float(c):.2f}/M'
    else: badge = ''
    return short, badge

def model_pill_ui(bot, minfo=None):
    if not bot: return Span(id='model-pill')
    slug = hub.bot_slug(bot['path'])
    s = (minfo or {}).get('settings') or {}
    slot = 'Deep' if bot.get('thinking') else 'Fast'
    mid = s.get('reasoning_model' if bot.get('thinking') else 'standard_model', '')
    short, badge = _model_tag(mid, (minfo or {}).get('models') or [])
    return Button(
        Span(slot, cls='gb-slot-dot'), Span(short, cls='gb-mob-hide'),
        Span(badge, cls='gb-plan-tag') if badge else '',
        id='model-pill', type='button', cls='gb-pill gb-model-pill', title=f'Model ({slot}): {mid or "default"}',
        hx_get=f'/partials/models?slug={slug}', onclick="gbOpen('models-dlg')"
    )

def models_body_ui(minfo, bot=None):
    s = (minfo or {}).get('settings') or {}
    plans, api = (minfo or {}).get('plans') or [], (minfo or {}).get('api') or []
    slug = hub.bot_slug(bot['path']) if bot else ''
    def _opt(m, cur):
        c = m.get('approx_cost_per_million_tokens')
        lbl = f"{m.get('display_name') or m['id']}" + (f" (${float(c):.2f}/M)" if c is not None else '')
        return Option(lbl, value=m['id'], selected=(m['id'] == cur))
    def _sel(name, cur):
        groups = []
        if plans: groups.append(Optgroup(*[_opt(m, cur) for m in plans], label='Your plans (Claude / Antigravity / ChatGPT)'))
        if api: groups.append(Optgroup(*[_opt(m, cur) for m in api], label='Pay per token'))
        if not groups: groups.append(Option(cur or 'Default model', value=cur or '', selected=True))
        return Select(*groups, name=name, cls='gb-input', style='flex:1;min-width:0')
    def _eff(name, cur):
        return Select(*[Option(lbl, value=k, selected=(k == cur)) for k, lbl in [('l', 'Low'), ('m', 'Med'), ('h', 'High'), ('x', 'Max')]], name=name, cls='gb-input', style='width:84px;flex:none')
    plan_note = f'{len(plans)} subscription model(s) ready.' if plans else 'Connect Claude, ChatGPT, or Antigravity in SolveIt to run on your existing plan instead of per-token API rates.'
    return Div(
        Div(Strong('Models & Plans', style='font-size:16px'), Button('✕', type='button', cls='gb-btn ghost', onclick="gbClose('models-dlg')"), cls='gb-between'),
        Div(
            Div(Strong('Your AI Plans', style='font-size:13px'), A('Connect your plan ↗', href='https://solve.it.com/billing#subscriptions', target='_blank', cls='gb-btn pri'), cls='gb-between'),
            P(plan_note, style='margin:0;font-size:12.5px;color:var(--muted)'),
            cls='gb-card'
        ),
        Form(
            Input(type='hidden', name='slug', value=slug),
            Div(Span('Fast slot (Deep Thinking off)', style='font-size:12px;color:var(--muted)'), Div(_sel('standard_model', s.get('standard_model', '')), _eff('standard_effort', s.get('standard_effort', 'm')), cls='gb-row'), style='display:flex;flex-direction:column;gap:6px'),
            Div(Span('Deep slot (Deep Thinking on)', style='font-size:12px;color:var(--muted)'), Div(_sel('reasoning_model', s.get('reasoning_model', '')), _eff('reasoning_effort', s.get('reasoning_effort', 'h')), cls='gb-row'), style='display:flex;flex-direction:column;gap:6px'),
            Div(Button('Save Models', type='submit', cls='gb-btn pri'), cls='gb-row', style='justify-content:flex-end'),
            hx_post='/settings/models', hx_swap='none', cls='gb-card'
        ),
        id='models-body', style='display:flex;flex-direction:column;gap:12px'
    )

def approval_card(ap):
    opts = json.loads(ap['options'] or '[]')
    def _bcls(o): return 'gb-btn danger' if o.lower() == 'deny' else ('gb-btn pri' if o.lower().startswith('allow once') or o.lower() not in ('always allow',) else 'gb-btn')
    btns = [Button(o, cls=_bcls(o), hx_post=f'/approvals/{ap["id"]}/reply', hx_vals=json.dumps({'answer': o}), hx_swap='none') for o in opts]
    return Div(
        P(ap['question'], style='margin:0'),
        Div(*btns, cls='gb-chips') if btns else '',
        Form(Input(name='answer', placeholder='Reply...', required=True, cls='gb-input', style='flex:1'), Button('Send', type='submit', cls='gb-btn pri'), hx_post=f'/approvals/{ap["id"]}/reply', hx_swap='none', cls='gb-row'),
        cls='gb-handoff'
    )

def rail_ui(active_path=''):
    bots = hub.bots()
    rows = []
    for b in bots:
        act, st, p = b['path'] == active_path, b['status'], bot_persona(b)
        bcls = f'gb-badge {st}' if st != 'idle' else ('gb-badge idle-on' if act else 'gb-hidden')
        rows.append(A(
            Div(bot_av(b, 38), Span(cls=bcls), cls='gb-av-wrap'),
            Div(Div(b['name'], cls='gb-bname'), Div(b['summary'] or p['tagline'], cls='gb-bsub'), cls='gb-label'),
            href=f'/bot/{hub.bot_slug(b["path"])}', title=b['name'], onclick='gbCloseRail()',
            cls=f'gb-bot{" active" if act else ""}', style=f'--acc:{p["accent"]}'
        ))
    btm = Div(
        Button(NotStr(ICONS['plus']), Span('New Mochi', cls='gb-label'), type='button', cls='gb-rail-btn', title='New Mochi (⌘N)', onclick="gbCloseRail();gbOpen('new-bot-dlg')"),
        Button(NotStr(ICONS['grid']), Span('Workspace', cls='gb-label'), type='button', cls='gb-rail-btn', title='Pages, Routines & Apps', hx_get='/partials/hub?tab=pages', onclick="gbCloseRail();gbOpen('hub-dlg')"),
        Button(Span('MO', cls='gb-me'), Span('Settings', cls='gb-label'), type='button', cls='gb-rail-btn', title='Settings (⌘,)', hx_get='/partials/vault', onclick="gbCloseRail();gbOpen('settings-dlg')"),
        cls='gb-rail-btm'
    )
    return Aside(Div(*rows, cls='gb-bots'), btm, id='rail', cls='gb-rail')

def chat_pane_ui(bot, msgs, minfo=None):
    if not bot:
        chips = [Form(Input(type='hidden', name='name', value=p['name']), Input(type='hidden', name='template', value=k), Button(avatar_ui(k, 22), Span(p['name']), type='submit', cls='gb-chip'), action='/bots/create', method='post') for k, p in PERSONAS.items()]
        return Div(Div(avatar_ui('ricy', 56), H2('Pick your first mochi'), P('Choose a flavor to spin up a persistent SolveIt teammate.'), Div(*chips, cls='gb-chips', style='justify-content:center'), cls='gb-empty'), id='chat-pane', cls='gb-chat')
    slug, path, p = hub.bot_slug(bot['path']), bot['path'], bot_persona(bot)
    prompts = [m for m in msgs if m['msg_type'] == 'prompt' and not m.get('pinned') and not m.get('skipped')]
    items = []
    if not prompts and not hub.pending_approvals(path) and path not in hub.live:
        chips = [Button(s, type='button', cls='gb-chip', onclick=f'gbSend({json.dumps(s)})') for s in p['starters']]
        items.append(Div(bot_av(bot, 56), H2(bot['name']), P(bot.get('vibe') or p['tagline']), Div(*chips, cls='gb-chips', style='justify-content:center'), cls='gb-empty'))
    else:
        if ts := fmt_ts(bot.get('updated_at', '')): items.append(Div(ts, cls='gb-ts'))
        for m in prompts:
            items.append(_render_prompt_bubble(m['content'], bot['name']))
            if m.get('output'):
                acts = Div(
                    A('</>', href=hub.rusty.link(path, m['id']), target='_blank', title='Open cell in SolveIt', cls='gb-act'),
                    Button('Rewind', type='button', cls='gb-act', hx_post=f'/bots/{slug}/rewind', hx_vals=json.dumps({'msg_id': m['id']}), hx_confirm='Rewind conversation to this turn?', hx_swap='none'),
                    Button('Fork', type='button', cls='gb-act', hx_post=f'/bots/{slug}/fork', hx_vals=json.dumps({'msg_id': m['id']})),
                    cls='gb-acts'
                )
                items.append(Div(*render_reply(m['output']), acts, cls='gb-bstack'))
    for ck in hub.checkins(path)[-6:]:
        items.append(Div(Div(Strong('Check-in', style='font-size:11.5px;color:#7dd3fc'), Span(fmt_ts(ck['created_at']), style='font-size:11px;color:var(--dim)'), cls='gb-between'), P(ck['content'], style='margin:4px 0 0'), cls='gb-checkin'))
    items.extend(approval_card(a) for a in hub.pending_approvals(path))
    live_txt = hub.live.get(path, '')
    live_cls = '' if (path in hub.live or bot['status'] == 'working') else ' gb-hidden'
    live_wrap = Div(Div(*(render_reply(live_txt, live=True) if not live_cls else []), id='live-stream', cls='gb-bstack'), id='live-wrap', cls=f'gb-bstack{live_cls}')
    top = Div(
        Div(
            Button(NotStr(ICONS['rail']), type='button', cls='gb-pill icon', title='Toggle roster', onclick='gbToggleRail()'),
            Button(bot_av(bot, 22), Span(bot['name'], cls='gb-bot-title'), Span(cls=f'gb-dot {bot["status"]}') if bot['status'] != 'idle' else '', type='button', cls='gb-pill bot', hx_get=f'/partials/bot-info?slug={slug}', onclick="gbOpen('bot-dlg')"),
            cls='gb-top-left'
        ),
        Div(
            model_pill_ui(bot, minfo),
            Button(NotStr(ICONS['screen']), type='button', cls='gb-pill icon gb-comp-btn', title='Computer Screen', onclick='gbOpenComputer()'),
            A('</>', href=hub.rusty.link(path), target='_blank', cls='gb-pill icon gb-code-pill', title='Open live SolveIt notebook'),
            Button(NotStr(ICONS['share']), Span('Share', cls='gb-mob-hide'), type='button', cls='gb-pill', title='Share', hx_get=f'/partials/share?slug={slug}', onclick="gbOpen('share-dlg')"),
            cls='gb-top-right'
        ),
        cls='gb-top'
    )
    return Div(top, Div(Div(*items, live_wrap, cls='gb-col'), id='chat-log', cls='gb-log'), id='chat-pane', cls='gb-chat')

def think_btn(bot):
    slug = hub.bot_slug(bot['path'])
    return Button(NotStr(ICONS['spark']), id='think-btn', type='button', cls=f'gb-cbtn{" on" if bot["thinking"] else ""}', title='Toggle Fast / Deep model slot', hx_post=f'/bots/{slug}/thinking', hx_swap='none')

def send_btn(bot):
    slug = hub.bot_slug(bot['path'])
    if bot['status'] == 'working': return Button('■', id='send-btn', type='button', cls='gb-send', title='Stop', hx_post=f'/bots/{slug}/stop', hx_swap='none')
    return Button('↑', id='send-btn', type='submit', cls='gb-send', title='Send')

def composer_ui(bot):
    if not bot: return ''
    slug, p = hub.bot_slug(bot['path']), bot_persona(bot)
    mine = [pg for pg in hub.pages() if pg['bot_path'] == bot['path']]
    up_btn = Label(Span('📎 Upload file'), Input(type='file', style='display:none', onchange=f'gbUpload({json.dumps(slug)}, this)'), cls='gb-chip')
    menu_items = [up_btn, *[Button(s, type='button', cls='gb-chip', onclick=f'gbSend({json.dumps(s)})') for s in p['starters']]]
    if mine: menu_items.extend(Button(NotStr(ICONS['page']), Span(pg['title']), type='button', cls='gb-chip', onclick=f'gbOpenPage({json.dumps(pg["slug"])})') for pg in mine[:3])
    pop = Div(Div('Quick actions', style='font-size:11.5px;color:var(--muted);padding:0 4px'), Div(*menu_items, cls='gb-chips'), id='plus-menu', cls='gb-pop gb-hidden')
    return Div(
        pop,
        Form(
            Button(NotStr(ICONS['plus']), id='plus-btn', type='button', cls='gb-cbtn', title='Quick actions', onclick="gbToggleMenu('plus-menu')"),
            Textarea(id='chat-input', name='text', rows=1, placeholder=f'Message {bot["name"]}', required=True),
            think_btn(bot), Button(NotStr(ICONS['mic']), id='mic-btn', type='button', cls='gb-cbtn', title='Voice input', onclick='gbVoice()'), send_btn(bot),
            hx_post=f'/bots/{slug}/send', hx_swap='none', id='composer', cls='gb-comp'
        ),
        id='comp-wrap', cls='gb-comp-wrap'
    )

def drawer_ui(pg=None):
    if not pg: return Div(id='page-drawer', cls='gb-drawer-bg')
    hdr = Div(
        Strong(pg['title'], style='font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'),
        Div(
            A('Open ↗', href=f'/pages/{pg["slug"]}', target='_blank', cls='gb-btn'),
            hood_link(hub.rusty.link(pg['bot_path'], pg['msg_id'] or None), '') if pg['bot_path'] else '',
            Button('⤢', type='button', cls='gb-btn ghost gb-mob-hide', title='Expand / collapse width', onclick='gbToggleDrawerFull()'),
            Button('✕', type='button', cls='gb-btn ghost', title='Close (Esc)', onclick='gbCloseDrawer()'),
            cls='gb-row'
        ),
        cls='gb-drawer-hdr'
    )
    return Div(Div(hdr, Iframe(src=f'/pages/{pg["slug"]}?v={quote(pg["updated_at"], safe="")}', sandbox='allow-scripts allow-popups allow-popups-to-escape-sandbox', cls='gb-iframe'), cls='gb-drawer', onclick='event.stopPropagation()'), id='page-drawer', cls='gb-drawer-bg open', onclick='gbCloseDrawer()')

def computer_drawer_ui(st=None):
    st, vkeys = st or {}, vault_names()
    rec, steps = bool(st.get('recording')), st.get('steps') or []
    mode, vw, vh = st.get('mode') or 'container', int(st.get('vw') or 1280), int(st.get('vh') or 800)
    mode_seg = Div(
        Button('Container', type='button', cls=f'gb-seg-btn{" on" if mode == "container" else ""}', hx_post='/browser/mode', hx_vals='{"mode":"container"}', hx_swap='none'),
        Button('My Chrome', type='button', cls=f'gb-seg-btn{" on" if mode != "container" else ""}', hx_post='/browser/mode', hx_vals='{"mode":"chrome"}', hx_swap='none'),
        Button('⚙', type='button', cls='gb-seg-btn', title='Chrome connection setup', onclick="document.getElementById('comp-setup')?.classList.toggle('gb-hidden')"),
        cls='gb-seg'
    )
    hdr = Div(
        Div(Span(id='comp-dot', cls='gb-dot'), Strong('Computer', style='font-size:14px'), mode_seg, Span('Connecting...', id='comp-status', style='font-size:11.5px;color:var(--muted)'), cls='gb-row', style='flex-wrap:wrap;gap:6px'),
        Div(
            Button(Span(cls='gb-rec-dot'), Span('Stop' if rec else 'Record', id='comp-rec-lbl'), id='comp-rec-btn', type='button', cls=f'gb-btn gb-rec-btn{" on" if rec else ""}', title='Record walkthrough as a Skill', onclick='gbCompToggleRec()'),
            Button('🔑', Span('Vault', cls='gb-mob-hide'), id='comp-vault-btn', type='button', cls='gb-btn', title='Insert Vault secret into focused field', onclick="gbToggleMenu('comp-vault-pop')"),
            Button('⌨', type='button', cls='gb-btn gb-desk-hide', title='Show keyboard (mobile)', onclick='gbCompMobKb()'),
            Button('⤢', type='button', cls='gb-btn ghost gb-mob-hide', title='Expand / collapse width', onclick='gbToggleDrawerFull()'),
            Button('✕', type='button', cls='gb-btn ghost', title='Close (Esc)', onclick='gbCloseDrawer()'),
            cls='gb-row'
        ),
        cls='gb-drawer-hdr', style='position:relative;flex-wrap:wrap'
    )
    vitems = [Button(Strong(k['key'], style='font-size:12px'), Span(k['hint'], style='font-size:11px;color:var(--dim)'), type='button', cls='gb-btn ghost', style='justify-content:space-between;width:100%', onclick=f'gbCompVault({json.dumps(k["key"])})') for k in vkeys]
    vpop = Div(*(vitems or [Span('Add secrets in Settings → Vault', style='font-size:12px;color:var(--muted);padding:4px 6px')]), id='comp-vault-pop', cls='gb-vault-pop gb-hidden')
    nav = Form(
        Button('←', type='button', cls='gb-nav-btn', title='Back', onclick="gbCompSend({op:'back'})"),
        Button('→', type='button', cls='gb-nav-btn', title='Forward', onclick="gbCompSend({op:'forward'})"),
        Button('↻', type='button', cls='gb-nav-btn', title='Reload', onclick="gbCompSend({op:'reload'})"),
        Input(id='comp-url', value=st.get('url', ''), placeholder='Enter URL (e.g. news.ycombinator.com)', cls='gb-comp-url', autocomplete='off', spellcheck='false'),
        Button('Go', type='submit', cls='gb-btn pri', style='padding:5px 12px'),
        onsubmit='gbScreenNav(event)', cls='gb-comp-bar'
    )
    setup_card = Div(
        Div(Strong('Connect your Chrome browser', style='font-size:14px'), Button('✕', type='button', cls='gb-btn ghost', style='padding:2px 7px', onclick="document.getElementById('comp-setup')?.classList.add('gb-hidden')"), cls='gb-between'),
        P(st.get('error') or 'Use your regular Chrome browser for real logins and residential IP. Bots open one background tab and never close your browser.', id='comp-setup-err', style='margin:0;font-size:12.5px;color:var(--muted)'),
        Ol(
            Li('Install ', A('solveit-chrome', href='https://github.com/AnswerDotAI/solveit-chrome', target='_blank', style='color:var(--acc);text-decoration:underline'), ' in Chrome (', Code('chrome://extensions'), ' → Developer mode → Load unpacked).'),
            Li('Keep one tab open to your SolveIt instance: ', A('Open SolveIt ↗', href=hub.rusty.link_base, target='_blank', style='color:var(--acc);text-decoration:underline'), '.'),
            Li('Click Retry below to connect.'),
            style='margin:0;padding-left:18px;font-size:12.5px;display:flex;flex-direction:column;gap:5px;color:var(--ink)'
        ),
        Div(
            Button('Retry', type='button', cls='gb-btn pri', hx_post='/browser/mode', hx_vals=json.dumps({'mode': mode if mode != 'container' else 'chrome'}), hx_swap='none'),
            Button('Use Container', type='button', cls='gb-btn', hx_post='/browser/mode', hx_vals='{"mode":"container"}', hx_swap='none'),
            cls='gb-row'
        ),
        Details(
            Summary('Direct Chrome URL (advanced)', style='cursor:pointer;font-size:12px;color:var(--muted)'),
            Form(
                Input(name='cdp_url', value=st.get('cdp_url', ''), placeholder='http://127.0.0.1:9222 or ws://...', cls='gb-input', style='padding:6px 10px;font-size:12.5px'),
                Input(type='hidden', name='mode', value='custom'),
                Button('Connect', type='submit', cls='gb-btn'),
                hx_post='/browser/mode', hx_swap='none', cls='gb-row', style='margin-top:8px'
            ),
            open=(mode == 'custom'), style='border-top:1px solid var(--line);padding-top:8px'
        ),
        id='comp-setup', cls=f'gb-comp-setup{"" if mode != "container" and not st.get("active") and st.get("error") else " gb-hidden"}'
    )
    empty = Div(Strong('Live browser ready', style='font-size:15px;color:var(--ink)'), Span('Enter a website above, or click Record to teach a mochi a workflow.', style='font-size:12.5px'), id='comp-empty', cls=f'gb-comp-empty{"" if not st.get("url") or st.get("url") == "about:blank" else " gb-hidden"}')
    scr = Div(Canvas(id='computer-canvas', width=str(vw), height=str(vh), data_mode=mode, style=f'aspect-ratio:{vw}/{vh}', tabindex='0', cls='gb-screen-cvs'), Span('Click to control', id='comp-badge', cls='gb-comp-badge'), empty, setup_card, Input(id='comp-mob-kb', cls='gb-mob-kb', autocomplete='off', autocapitalize='off', autocorrect='off'), id='comp-stage', cls='gb-screen-wrap')
    rec_tray = Div(
        Div(Strong('Walkthrough', id='comp-rec-title', style='font-size:12.5px'), Button('Clear', type='button', cls='gb-btn ghost', style='font-size:11.5px;padding:3px 8px', onclick="gbCompSend({op:'rec_clear'})"), cls='gb-between'),
        Div(id='comp-rec-steps', cls='gb-rec-steps'),
        Form(
            Input(id='comp-skill-name', placeholder='Skill name (optional)...', cls='gb-input', style='flex:1;padding:6px 10px;font-size:12.5px'),
            Button('Save as Skill', type='submit', cls='gb-btn pri'),
            Button('Teach Mochi', id='comp-teach-btn', type='button', cls='gb-btn', onclick='gbCompTeach()'),
            id='comp-rec-save', onsubmit='gbCompSaveSkill(event)', cls=f'gb-row{" gb-hidden" if rec or not steps else ""}'
        ),
        id='comp-rec-tray', cls=f'gb-rec-tray{"" if rec or steps else " gb-hidden"}'
    )
    return Div(Div(hdr, vpop, nav, scr, rec_tray, cls='gb-drawer wide', onclick='event.stopPropagation()'), id='page-drawer', cls='gb-drawer-bg open', onclick='gbCloseDrawer()')

def hub_body_ui(tab='pages', base=''):
    tabs = [('pages', 'Pages'), ('files', 'Files'), ('skills', 'Skills'), ('routines', 'Routines'), ('apps', 'Apps'), ('templates', 'Flavors')]
    tbar = Div(*[Button(lbl, type='button', cls=f'gb-tab{" active" if tab == k else ""}', hx_get=f'/partials/hub?tab={k}') for k, lbl in tabs], cls='gb-tabs')
    if tab == 'pages':
        pgs = hub.pages()
        body = Div(*[Div(
            Div(Strong(p['title']), Span(p['updated_at'][:10], style='font-size:11.5px;color:var(--dim)'), cls='gb-between'),
            Div(Div(bot_av(hub.get_bot(p['bot_path']) or {}, 20), Span((hub.get_bot(p['bot_path']) or {}).get('name', 'Mochi'), style='font-size:12px;color:var(--muted)'), cls='gb-row'),
                Div(Button('Preview', type='button', cls='gb-btn pri', onclick=f'gbOpenPage({json.dumps(p["slug"])})'), A('Open ↗', href=f'/pages/{p["slug"]}', target='_blank', cls='gb-btn'), hood_link(hub.rusty.link(p['bot_path'], p['msg_id'] or None), '') if p['bot_path'] else '', cls='gb-row'), cls='gb-between'),
            cls='gb-card'
        ) for p in pgs], style='display:flex;flex-direction:column;gap:10px') if pgs else P('No Pages yet. Ask any mochi to build a report or dashboard.', style='color:var(--muted);text-align:center;padding:20px 0')
    elif tab == 'files':
        fs = hub.files()
        body = Div(*[Div(
            Div(Strong(f['rel'], style='font-size:13px'), Span(f'{f["size"]:,} B', style='font-size:11.5px;color:var(--dim);font-family:var(--mono)'), cls='gb-between'),
            Div(A('Open ↗', href=f'/files/{quote(f["rel"], safe="/")}', target='_blank', cls='gb-btn pri'), Button('Delete', type='button', cls='gb-btn danger', hx_post='/files/delete', hx_vals=json.dumps({'rel': f['rel']}), hx_swap='none'), cls='gb-row'),
            cls='gb-card'
        ) for f in fs], style='display:flex;flex-direction:column;gap:8px') if fs else P('No workspace files yet. Upload a file with + or ask a mochi to save one.', style='color:var(--muted);text-align:center;padding:20px 0')
    elif tab == 'skills':
        sks = hub.skills()
        body = Div(*[Div(
            Div(Strong(s['name']), Span('Enabled' if s['enabled'] else 'Disabled', style=f'font-size:11.5px;color:{"#86efac" if s["enabled"] else "var(--dim)"}'), cls='gb-between'),
            P(s['description'], style='margin:0;color:var(--muted);font-size:12.5px'),
            Div(Button('Use Skill', type='button', cls='gb-btn pri', onclick=f'gbUseSkill({json.dumps(s["name"])})'), Button('Disable' if s['enabled'] else 'Enable', type='button', cls='gb-btn', hx_post=f'/skills/{s["slug"]}/toggle', hx_swap='none'), Button('Delete', type='button', cls='gb-btn danger', hx_post=f'/skills/{s["slug"]}/delete', hx_swap='none'), cls='gb-row'),
            cls='gb-card'
        ) for s in sks], style='display:flex;flex-direction:column;gap:8px') if sks else P('No Skills saved yet. Walk a mochi through a workflow and tell it to save a Skill.', style='color:var(--muted);text-align:center;padding:20px 0')
    elif tab == 'routines':
        rts = hub.routines()
        body = Div(*[Div(
            Div(Strong(r['name']), Span(f'{"Daily " + r["daily_time"] + " UTC" if r.get("daily_time") else "Every " + str(r["interval_min"]) + "m"} · {"Active" if r["enabled"] else "Paused"}', style='font-size:12px;color:var(--muted)'), cls='gb-between'),
            P(r['prompt'], style='margin:0;color:var(--muted);font-size:12.5px'),
            Div(Span(f'Last run: {r["last_run"] or "Not yet"}', style='font-size:11.5px;color:var(--dim)'),
                Div(Button('Run Now', type='button', cls='gb-btn pri', hx_post=f'/routines/{r["id"]}/run', hx_swap='none'), Button('Pause' if r['enabled'] else 'Resume', type='button', cls='gb-btn', hx_post=f'/routines/{r["id"]}/toggle', hx_swap='none'), Button('Copy Webhook', type='button', cls='gb-btn', onclick=f'gbCopy({json.dumps((base or "") + "/hooks/" + r.get("hook_token", ""))}, this)'), hood_link(hub.rusty.link(hub.routine_path(r)), ''), cls='gb-row'), cls='gb-between'),
            cls='gb-card'
        ) for r in rts], style='display:flex;flex-direction:column;gap:10px') if rts else P('No scheduled Routines yet. Ask any mochi to check something on a schedule.', style='color:var(--muted);text-align:center;padding:20px 0')
    elif tab == 'apps':
        items = [Div(Div(Strong(n), Span('Active', style='font-size:11.5px;color:#86efac'), cls='gb-between'), P(d, style='margin:0;font-size:12.5px;color:var(--muted)'), cls='gb-card') for n, d in BUILTINS]
        items.extend(Div(Div(Strong(c['name']), Span('Ready' if c['installed'] else 'Available', style=f'font-size:11.5px;color:{"#86efac" if c["installed"] else "var(--dim)"}'), cls='gb-between'), P(c['desc'], style='margin:0;font-size:12.5px;color:var(--muted)'), cls='gb-card') for c in connectors_status())
        m_rows = [Div(
            Div(Strong(s['name'], style='font-size:13px'), Span(s['url'], style='font:11.5px var(--mono);color:var(--dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:260px'), cls='gb-between'),
            Div(Button('Test', type='button', cls='gb-btn pri', hx_post=f'/mcp/{s["slug"]}/test', hx_swap='none'), Button('Remove', type='button', cls='gb-btn danger', hx_post=f'/mcp/{s["slug"]}/delete', hx_swap='none'), cls='gb-row'),
            cls='gb-card'
        ) for s in hub.mcp_servers()]
        m_form = Form(
            Div(Input(name='name', placeholder='Server name (e.g. Linear)', required=True, cls='gb-input', style='flex:1'), Input(name='url', placeholder='https://.../mcp', required=True, cls='gb-input', style='flex:2'), cls='gb-row'),
            Div(Input(name='auth_header', placeholder='Optional auth header (supports {{vault:key}})', cls='gb-input', style='flex:1'), Button('Add MCP', type='submit', cls='gb-btn pri'), cls='gb-row'),
            hx_post='/mcp/add', hx_swap='none', cls='gb-card'
        )
        body = Div(Div(Strong('MCP Servers', style='font-size:13px'), *m_rows, m_form, style='display:flex;flex-direction:column;gap:8px'), Div(*items, cls='gb-grid2'), style='display:flex;flex-direction:column;gap:14px')
    else:
        body = Div(*[Div(
            Div(Div(avatar_ui(k, 38), Div(Strong(p['name']), Div(p['role'], style='font-size:11.5px;color:var(--muted)')), cls='gb-row'),
                Form(Input(type='hidden', name='name', value=p['name']), Input(type='hidden', name='template', value=k), Button('Add', type='submit', cls='gb-btn pri'), action='/bots/create', method='post'), cls='gb-between'),
            P(p['tagline'], style='margin:0;font-size:12.5px;color:var(--muted)'),
            cls='gb-card'
        ) for k, p in PERSONAS.items()], cls='gb-grid2')
    return Div(Div(Strong('Workspace', style='font-size:16px'), Button('✕', type='button', cls='gb-btn ghost', onclick="gbClose('hub-dlg')"), cls='gb-between'), tbar, body, id='hub-body', style='display:flex;flex-direction:column;gap:14px')

def vault_body_ui():
    keys = vault_names()
    rows = [Div(
        Div(Strong(k['key'], style='font-size:13px'), Span(f'{k["hint"]}{" · " + k["desc"] if k["desc"] else ""}', style='font-size:11.5px;color:var(--muted);font-family:var(--mono)'), cls='gb-row'),
        Button('Remove', type='button', cls='gb-btn danger', hx_post='/vault/delete', hx_vals=json.dumps({'key': k['key']}), hx_swap='none'),
        cls='gb-between'
    ) for k in keys]
    rules = hub.rules()
    r_rows = [Div(
        Span(f'{r["action"]} ({hub.bot_slug(r["bot_path"]) if r["bot_path"] else "all"}): {r["decision"]}', style='font-size:12px;color:var(--muted);font-family:var(--mono)'),
        Button('Revoke', type='button', cls='gb-btn', hx_post=f'/rules/{r["id"]}/delete', hx_swap='none'),
        cls='gb-between'
    ) for r in rules]
    form = Form(
        Div(Input(name='key', placeholder='Key name (e.g. github_token)', required=True, cls='gb-input', style='flex:1'), Input(name='value', type='password', placeholder='Secret value', required=True, cls='gb-input', style='flex:1'), cls='gb-row'),
        Div(Input(name='desc', placeholder='Optional note', cls='gb-input', style='flex:1'), Button('Add Secret', type='submit', cls='gb-btn pri'), cls='gb-row'),
        hx_post='/vault/add', hx_swap='none', style='display:flex;flex-direction:column;gap:8px'
    )
    return Div(
        Div(Strong('Vault'), P('Stored in a private file outside dialogs. Bots reference keys via {{vault:key}} without seeing raw values.', style='margin:0;color:var(--muted);font-size:12.5px'), *rows, form, cls='gb-card'),
        Div(Strong('Auto-Review Rules'), *r_rows, cls='gb-card') if r_rows else '',
        id='vault-body', style='display:flex;flex-direction:column;gap:10px'
    )

def bot_info_ui(b):
    if not b: return Div(id='bot-body')
    slug, p, rts = hub.bot_slug(b['path']), bot_persona(b), hub.routines(b['path'])
    mems, rules = hub.memories(b['path']), hub.rules(b['path'])
    rt_sec = Div(Div('Routines', style='font-size:12px;color:var(--muted)'), *[Div(Div(Strong(r['name']), Span(f'Daily {r["daily_time"]} UTC' if r.get('daily_time') else f'{r["interval_min"]}m', style='font-size:12px;color:var(--muted)'), cls='gb-between'), Div(Button('Run', type='button', cls='gb-btn pri', hx_post=f'/routines/{r["id"]}/run', hx_swap='none'), Button('Pause' if r['enabled'] else 'Resume', type='button', cls='gb-btn', hx_post=f'/routines/{r["id"]}/toggle', hx_swap='none'), hood_link(hub.rusty.link(hub.routine_path(r)), ''), cls='gb-row'), cls='gb-card') for r in rts], style='display:flex;flex-direction:column;gap:8px') if rts else ''
    mem_sec = Div(Div(f'Memory ({len(mems)})', style='font-size:12px;color:var(--muted)'), *[Div(Span(f'[{m["scope"]}] {m["content"]}', style='font-size:12.5px;color:var(--ink)'), Button('×', type='button', cls='gb-btn ghost', hx_post=f'/memories/{m["id"]}/delete?slug={slug}', hx_swap='none'), cls='gb-between') for m in mems[:8]], cls='gb-card') if mems else ''
    rule_sec = Div(Div('Approval Rules', style='font-size:12px;color:var(--muted)'), *[Div(Span(f'{r["action"]}: {r["decision"]}', style='font-size:12px;font-family:var(--mono);color:var(--muted)'), Button('Revoke', type='button', cls='gb-btn', hx_post=f'/rules/{r["id"]}/delete?slug={slug}', hx_swap='none'), cls='gb-between') for r in rules], cls='gb-card') if rules else ''
    tinfo = hub.bot_tools_view(b['path'])
    tog = lambda kind, nm, lbl, on, mono=False: Button(Span(cls='gb-tog-dot'), Span(lbl), type='button', cls=f'gb-tog{" on" if on else ""}', style='font-family:var(--mono)' if mono else None, hx_post=f'/bots/{slug}/tools/toggle', hx_vals=json.dumps({'kind': kind, 'name': nm}), hx_swap='none')
    c_btns = [tog('custom', c['name'], c['name'], c['on'], True) for c in tinfo['custom']]
    tools_sec = Div(
        Div(Strong('Tools', style='font-size:13px'), A('Edit tools in SolveIt ↗', href=hub.rusty.link(b['path']), target='_blank', cls='gb-hood'), cls='gb-between'),
        Div(*[tog('group', g['key'], g['label'], g['on']) for g in tinfo['groups']], cls='gb-tgrid'),
        Div(Div('Custom tools', style='font-size:11.5px;color:var(--dim)'), Div(*c_btns, cls='gb-chips'), style='display:flex;flex-direction:column;gap:6px;padding-top:4px;border-top:1px solid var(--line)') if c_btns else P('Add custom tools in the SolveIt dialog to toggle them here.', style='margin:0;font-size:11.5px;color:var(--dim)'),
        cls='gb-card'
    )
    return Div(
        Div(Div(bot_av(b, 42), Div(Strong(b['name'], style='font-size:16px'), Div(p['role'], style='font-size:12px;color:var(--muted)')), cls='gb-row'), Button('✕', type='button', cls='gb-btn ghost', onclick="gbClose('bot-dlg')"), cls='gb-between'),
        P(b.get('vibe') or p['tagline'], style='margin:0;color:var(--muted);font-size:13.5px'),
        Div(
            Button('Deep Thinking: On' if b['thinking'] else 'Deep Thinking: Off', type='button', cls='gb-btn', hx_post=f'/bots/{slug}/thinking', hx_swap='none'),
            Button('Auto-Review: On' if b.get('auto_review', 1) else 'Auto-Review: Off', type='button', cls='gb-btn', hx_post=f'/bots/{slug}/auto-review', hx_swap='none'),
            Button('Trim context', type='button', cls='gb-btn', hx_post=f'/bots/{slug}/compact', hx_swap='none'),
            A('Export .ipynb', href=f'/bots/{slug}/export', cls='gb-btn'),
            Button('Delete bot', type='button', cls='gb-btn danger', hx_post=f'/bots/{slug}/delete', hx_confirm=f'Delete {b["name"]}?'),
            cls='gb-chips'
        ),
        tools_sec, mem_sec, rule_sec, rt_sec,
        Div(hood_link(hub.rusty.link(b['path'])), cls='gb-between', style='padding-top:8px;border-top:1px solid var(--line)'),
        id='bot-body', style='display:flex;flex-direction:column;gap:14px'
    )

def share_body_ui(b, req):
    if not b: return Div(id='share-body')
    base = str(req.base_url).rstrip('/')
    bot_url = f'{base}/bot/{hub.bot_slug(b["path"])}'
    mine = [pg for pg in hub.pages() if pg['bot_path'] == b['path']]
    pg_rows = [Div(
        Div(Strong(pg['title']), cls='gb-row'),
        Div(Button('Preview', type='button', cls='gb-btn pri', onclick=f'gbOpenPage({json.dumps(pg["slug"])})'), Button('Copy URL', type='button', cls='gb-btn', onclick=f'gbCopy({json.dumps(base + "/pages/" + pg["slug"])}, this)'), A('Open ↗', href=f'/pages/{pg["slug"]}', target='_blank', cls='gb-btn'), cls='gb-row'),
        cls='gb-card'
    ) for pg in mine]
    return Div(
        Div(Strong(f'Share {b["name"]}', style='font-size:16px'), Button('✕', type='button', cls='gb-btn ghost', onclick="gbClose('share-dlg')"), cls='gb-between'),
        Div(Div(Strong('Conversation link', style='font-size:13px'), Button('Copy link', type='button', cls='gb-btn pri', onclick=f'gbCopy({json.dumps(bot_url)}, this)'), cls='gb-between'), Code(bot_url, style='font:12px var(--mono);color:var(--muted);word-break:break-all'), cls='gb-card'),
        Div(Div(Strong('Portable notebook recipe', style='font-size:13px'), A('Export .ipynb', href=f'/bots/{hub.bot_slug(b["path"])}/export', cls='gb-btn'), cls='gb-between'), P('Clean SolveIt notebook with zero Vault secrets.', style='margin:0;font-size:12px;color:var(--muted)'), cls='gb-card'),
        Div(Div('Published Pages', style='font-size:12px;color:var(--muted)'), *pg_rows, style='display:flex;flex-direction:column;gap:8px') if pg_rows else '',
        id='share-body', style='display:flex;flex-direction:column;gap:12px'
    )

def modals_ui():
    opts = [Label(Input(type='radio', name='template', value=k, checked=(k == 'ricy')), avatar_ui(k, 38), Strong(p['name'], style='font-size:12.5px'), Span(p['role'], style='font-size:10.5px;color:var(--muted)'), cls='gb-popt', style=f'--acc:{p["accent"]}') for k, p in PERSONAS.items()]
    new_dlg = Dialog(Form(
        Div(Strong('New Mochi', style='font-size:16px'), Button('✕', type='button', cls='gb-btn ghost', onclick="gbClose('new-bot-dlg')"), cls='gb-between'),
        Div(*opts, cls='gb-pgrid'),
        Input(name='name', placeholder='Name (leave blank for flavor name)', cls='gb-input'),
        Textarea(name='role', rows=2, placeholder='Job description, URLs to watch, or approval rules (optional)...', cls='gb-input'),
        Input(name='import_url', placeholder='Or paste a raw .ipynb URL to adopt a shared mochi (optional)', cls='gb-input'),
        Div(Button('Cancel', type='button', cls='gb-btn', onclick="gbClose('new-bot-dlg')"), Button('Create Mochi', type='submit', cls='gb-btn pri'), cls='gb-row', style='justify-content:flex-end'),
        action='/bots/create', method='post', style='display:flex;flex-direction:column;gap:12px'
    ), id='new-bot-dlg', cls='gb-dlg')
    set_dlg = Dialog(Div(
        Div(Strong('Settings', style='font-size:16px'), Button('✕', type='button', cls='gb-btn ghost', onclick="gbClose('settings-dlg')"), cls='gb-between'),
        Div(Strong('Cloud Computer & Plans'), P('Your mochi bots share a SolveIt Linux workspace and can run on your own AI subscriptions.', style='margin:0;color:var(--muted);font-size:13px'),
            Div(Button('Models & Plans', type='button', cls='gb-btn pri', hx_get='/partials/models', onclick="gbClose('settings-dlg');gbOpen('models-dlg')"), A('Setup Check', href='/setup', cls='gb-btn'), hood_link(hub.rusty.link_base, 'Under the hood ↗'), cls='gb-chips'), cls='gb-card'),
        vault_body_ui(),
        Div(Strong('Shortcuts'), P('⌘N New Mochi · ⌘, Settings · Esc Close drawer or modal', style='margin:0;color:var(--muted);font-size:12.5px;font-family:var(--mono)'), cls='gb-card'),
        Form(Button('Sign out', type='submit', cls='gb-btn'), action='/logout', method='post') if auth_enabled() else '',
        style='display:flex;flex-direction:column;gap:12px'
    ), id='settings-dlg', cls='gb-dlg')
    return (new_dlg, Dialog(hub_body_ui('pages'), id='hub-dlg', cls='gb-dlg'), Dialog(Div(id='bot-body'), id='bot-dlg', cls='gb-dlg'), Dialog(Div(id='share-body'), id='share-dlg', cls='gb-dlg'), Dialog(Div(id='models-body'), id='models-dlg', cls='gb-dlg'), set_dlg)

async def bot_shell(bot=None, open_hub=''):
    msgs, minfo = (await asyncio.gather(hub.rusty.messages(bot['path']), hub.models_info())) if bot else ([], None)
    acc = bot_persona(bot)['accent'] if bot else PERSONAS['ricy']['accent']
    return Div(
        Div(id='rail-scrim', cls='gb-rail-scrim', onclick='gbCloseRail()'),
        rail_ui(bot['path'] if bot else ''),
        Main(chat_pane_ui(bot, msgs, minfo), composer_ui(bot), cls='gb-stage'),
        drawer_ui(),
        *modals_ui(),
        id='shell', cls='gb-shell', style=f'--acc:{acc}', data_bot=bot['path'] if bot else '', data_open_hub=open_hub
    )

async def _hub_route(tab):
    await hub.sync_bots()
    bs = hub.bots()
    return await bot_shell(bs[0] if bs else None, open_hub=tab)

@app.get('/')
async def index():
    await hub.sync_bots()
    bs = hub.bots()
    return await bot_shell(bs[0] if bs else None)

@app.get('/bot/{slug}')
async def bot_view(slug: str):
    await hub.sync_bots()
    b = hub.get_bot(slug)
    return await bot_shell(b) if b else RedirectResponse('/', status_code=303)

@app.get('/pages')
async def pages_view(): return await _hub_route('pages')
@app.get('/routines')
async def routines_view(): return await _hub_route('routines')
@app.get('/marketplace')
async def market_view(): return await _hub_route('templates')
@app.get('/connectors')
async def conn_view(): return await _hub_route('apps')
def _browser_check(bst):
    m, act, exe, url = bst.get('mode', 'container'), bool(bst.get('active')), bst.get('executable') or '', bst.get('cdp_url') or ''
    if m == 'chrome': return ('Browser (My Chrome via solvelink)', act, 'My Chrome connected' if act else ('Offline; open a SolveIt tab with solveit-chrome (container fallback ready)' if exe else 'Offline; open a SolveIt tab with solveit-chrome'))
    if m == 'custom': return ('Browser (Direct Chrome URL)', bool(act or url), url or 'Set Direct Chrome URL in Computer drawer')
    return ('Browser (Container Chromium)', bool(act or exe), exe or 'Not installed')

@app.get('/setup')
async def setup_view():
    minfo, bst = await asyncio.gather(hub.models_info(), hub.browser.status())
    checks = [
        ('Owner authentication enforced', auth_enabled() or not is_public_host(), 'Signed-in owner required on public hosts' if auth_enabled() else ('Local dev mode' if not is_public_host() else 'Set AAI_USER_EMAIL (or SOLVEIT_AUTH_EMAIL) and AAI_USER_KEY')),
        ('Persistent private session secret', sesskey_path().exists(), str(data_dir())),
        _browser_check(bst),
        ('Model catalog connected', bool(minfo['models']), f'{len(minfo["models"])} models available'),
        ('AI subscription plans connected', bool(minfo['plans']), f'{len(minfo["plans"])} plan models ready' if minfo['plans'] else 'Connect Claude, ChatGPT, or Antigravity at solve.it.com/billing#subscriptions'),
    ]
    rows = [Div(Div(Strong(t), Span('Ready' if ok else 'Action needed', style=f'font-size:11.5px;color:{"#86efac" if ok else "#fcd34d"}'), cls='gb-between'), P(d, style='margin:0;font-size:12.5px;color:var(--muted)'), cls='gb-card') for t, ok, d in checks]
    return Main(Div(
        Div(Div(avatar_ui('ricy', 36), H1('Mochi Setup', style='margin:0;font-size:20px;font-weight:650'), cls='gb-row'), A('Open Mochi →', href='/', cls='gb-btn pri'), cls='gb-between'),
        *rows,
        Div(A('Connect AI Plans ↗', href='https://solve.it.com/billing#subscriptions', target='_blank', cls='gb-btn'), hood_link(hub.rusty.link_base, 'Open SolveIt under the hood ↗'), cls='gb-between'),
        style='max-width:560px;margin:0 auto;display:flex;flex-direction:column;gap:12px'
    ), style='min-height:100dvh;padding:max(24px,env(safe-area-inset-top)) 16px 32px;background:var(--bg)')

@app.get('/partials/sync')
async def p_sync(bot: str = '', changed: str = ''):
    b = hub.get_bot(bot) if bot else None
    inc = bool(b and (not changed or changed == b['path']))
    minfo = await hub.models_info() if inc else None
    return Partials(rail_ui(bot), Morph(chat_pane_ui(b, await hub.rusty.messages(b['path']), minfo)) if inc else None, think_btn(b) if inc else None, send_btn(b) if inc else None)

@app.get('/partials/drawer')
def p_drawer(slug: str = ''):
    pg = hub.db.t.pages[slug] if slug and slug in hub.db.t.pages else None
    return Partial(drawer_ui(pg))

@app.get('/partials/hub')
def p_hub(tab: str = 'pages', req=None): return Partial(hub_body_ui(tab, str(req.base_url).rstrip('/') if req else ''))

@app.get('/partials/bot-info')
async def p_bot_info(slug: str = ''):
    b = hub.get_bot(slug)
    if b: await hub.refresh_bot_tools(b['path'])
    return Partial(bot_info_ui(b))

@app.get('/partials/share')
def p_share(slug: str, req): return Partial(share_body_ui(hub.get_bot(slug), req))

@app.get('/partials/models')
async def p_models(slug: str = ''): return Partial(models_body_ui(await hub.models_info(), hub.get_bot(slug) if slug else None))

@app.post('/settings/models')
async def update_models(standard_model: str = '', reasoning_model: str = '', standard_effort: str = 'm', reasoning_effort: str = 'h', slug: str = '', sess=None):
    patch = {k: v for k, v in dict(standard_model=standard_model, reasoning_model=reasoning_model, standard_effort=standard_effort, reasoning_effort=reasoning_effort).items() if v}
    ok = True
    if patch:
        try:
            await hub.rusty.patch_settings(patch)
            if sess is not None: add_toast(sess, 'Model settings updated.')
        except Exception as e:
            ok = False
            if sess is not None: add_toast(sess, f'Model update failed: {e}', 'error')
    minfo = await hub.models_info()
    b = hub.get_bot(slug) if slug else None
    res = Partials(models_body_ui(minfo, b), model_pill_ui(b, minfo) if b else None)
    return (res, HttpHeader('HX-Trigger', 'gbCloseModels')) if ok else res

@app.post('/bots/create')
async def create_bot(name: str = '', template: str = 'ricy', role: str = '', import_url: str = '', sess=None):
    if import_url.strip():
        try: b = await hub.import_bot_url(import_url, name=name, template=template)
        except Exception as e:
            if sess is not None: add_toast(sess, f'Import failed: {e}', 'error')
            return RedirectResponse('/', status_code=303)
    else: b = await hub.create_bot(name, role=role, template=template)
    return RedirectResponse(f'/bot/{hub.bot_slug(b["path"])}', status_code=303)

@app.get('/bots/{slug}/export')
async def export_bot(slug: str):
    b = hub.get_bot(slug)
    if not b: return Response('Not found', status_code=404)
    raw = await hub.export_bot_nb(b['path'])
    return Response(raw, media_type='application/x-ipynb+json', headers={'Content-Disposition': f'attachment; filename="{slug}.ipynb"'})

@app.post('/bots/{slug}/rewind')
async def rewind_bot_rt(slug: str, msg_id: str, sess):
    if b := hub.get_bot(slug):
        n = await hub.rewind_bot(b['path'], msg_id)
        add_toast(sess, f'Rewound {n} later cell(s).')
    return ''

@app.post('/bots/{slug}/fork')
async def fork_bot_rt(slug: str, msg_id: str = ''):
    b = hub.get_bot(slug)
    if not b: return Redirect('/')
    nb = await hub.fork_bot(b['path'], up_to_msg_id=msg_id)
    return Redirect(f'/bot/{hub.bot_slug(nb["path"])}')

@app.post('/bots/{slug}/tools/toggle')
async def toggle_tool_rt(slug: str, kind: str, name: str, sess):
    if b := hub.get_bot(slug):
        try: await hub.toggle_bot_tool(b['path'], kind, name)
        except Exception as e: add_toast(sess, str(e), 'error')
        return Partial(bot_info_ui(hub.get_bot(slug)))
    return ''

@app.post('/bots/{slug}/send')
async def send_msg(slug: str, text: str, sess):
    b = hub.get_bot(slug)
    if b and text.strip() and not await hub.start_turn(b['path'], text.strip()): add_toast(sess, f'{b["name"]} is already working.', 'warning')
    return ''

@app.post('/bots/{slug}/stop')
async def stop_bot(slug: str, sess):
    if b := hub.get_bot(slug):
        await hub.stop_turn(b['path'])
        add_toast(sess, f'Stopped {b["name"]}.')
    return ''

@app.post('/bots/{slug}/compact')
async def compact_bot(slug: str, sess):
    if b := hub.get_bot(slug):
        n = await hub.compact_memory(b['path'])
        add_toast(sess, f'Trimmed {n} older turns from context.')
    return ''

@app.post('/bots/{slug}/thinking')
async def toggle_thinking(slug: str):
    if b := hub.get_bot(slug):
        hub.toggle_thinking(b['path'])
        nb, minfo = hub.get_bot(slug), await hub.models_info()
        return Partials(bot_info_ui(nb), think_btn(nb), model_pill_ui(nb, minfo))
    return ''

@app.post('/bots/{slug}/delete')
async def del_bot(slug: str):
    if b := hub.get_bot(slug): await hub.delete_bot(b['path'])
    return Redirect('/')

@app.post('/approvals/{aid}/reply')
def reply_approval(aid: int, answer: str, sess):
    if answer.strip():
        hub.answer_approval(aid, answer.strip())
        add_toast(sess, 'Reply sent.')
    return ''

@app.post('/routines/{rid}/toggle')
def toggle_routine(rid: int, req):
    r = hub.db.t.routines[rid]
    hub.db.t.routines.update({'id': rid, 'enabled': 0 if r['enabled'] else 1})
    hub.emit('refresh', bot=r['bot_path'])
    return Partials(hub_body_ui('routines', str(req.base_url).rstrip('/')), bot_info_ui(hub.get_bot(r['bot_path'])))

@app.post('/routines/{rid}/run')
async def trigger_routine(rid: int, sess):
    ok = await hub.run_routine(rid)
    add_toast(sess, 'Routine started.' if ok else 'Routine already running.')
    return ''

@app.post('/bots/{slug}/auto-review')
def toggle_auto_review(slug: str):
    if b := hub.get_bot(slug):
        hub.toggle_auto_review(b['path'])
        return Partial(bot_info_ui(hub.get_bot(slug)))
    return ''

AI_EXTS = IMG_EXTS | {'.pdf', '.txt', '.md', '.csv', '.json', '.yaml', '.yml', '.py', '.html', '.xml', '.log'}

@app.post('/bots/{slug}/upload')
async def upload_file(slug: str, file: UploadFile):
    nm = Path(file.filename or 'upload.bin').name
    safe_nm = re.sub(r'[^a-zA-Z0-9._-]+', '_', nm).lstrip('.') or 'upload.bin'
    fname = f'{secrets.token_hex(4)}_{safe_nm}'
    raw = await file.read()
    dest = safe_path(ws_root(), fname)
    dest.write_bytes(raw)
    ai_ref = ''
    if Path(safe_nm).suffix.lower() in AI_EXTS:
        try:
            await hub.rusty.upload_file(f'{BOT_DIR}/uploads/{fname}', raw)
            ai_ref = f'![{safe_nm}](/static/{BOT_DIR}/uploads/{fname}#ai)'
        except Exception: pass
    hub.emit('refresh', bot='')
    return JSONResponse({'rel': fname, 'name': safe_nm, 'ai_ref': ai_ref})

@app.post('/files/delete')
def delete_file(rel: str, sess):
    try:
        p = safe_path(ws_root(), rel)
        if p.is_file(): p.unlink()
        add_toast(sess, f'Deleted {rel}.')
    except Exception as e: add_toast(sess, str(e), 'error')
    return Partial(hub_body_ui('files'))

@app.get('/files/{relpath:path}')
def serve_file(relpath: str):
    try: p = safe_path(ws_root(), relpath)
    except ValueError: return Response('Forbidden', status_code=403)
    if not p.is_file(): return Response('Not found', status_code=404)
    return FileResponse(p)

@app.post('/memories/{mid}/delete')
async def del_memory(mid: int, slug: str = ''):
    if mid in hub.db.t.memories:
        m = hub.db.t.memories[mid]
        bp = m['bot_path'] or (hub.get_bot(slug)['path'] if slug and hub.get_bot(slug) else '')
        hub.db.t.memories.delete(mid)
        if bp: await hub.sync_memory_cell(bp)
    return Partial(bot_info_ui(hub.get_bot(slug))) if slug else ''

@app.post('/rules/{rid}/delete')
def del_rule(rid: int, slug: str = ''):
    if rid in hub.db.t.approval_rules: hub.db.t.approval_rules.delete(rid)
    return Partials(vault_body_ui(), bot_info_ui(hub.get_bot(slug)) if slug else None)

@app.post('/skills/{slug}/toggle')
def toggle_skill(slug: str):
    if slug in hub.db.t.skills:
        s = hub.db.t.skills[slug]
        hub.db.t.skills.update({'slug': slug, 'enabled': 0 if s['enabled'] else 1})
    return Partial(hub_body_ui('skills'))

@app.post('/skills/{slug}/delete')
def del_skill(slug: str):
    if slug in hub.db.t.skills: hub.db.t.skills.delete(slug)
    p = safe_path(skills_root(), f'{slug}.md')
    if p.is_file(): p.unlink()
    return Partial(hub_body_ui('skills'))

@app.get('/partials/vault')
def p_vault(): return Partial(vault_body_ui())

@app.post('/vault/add')
def add_vault_secret(key: str, value: str, desc: str = '', sess=None):
    if key.strip() and value:
        k = vault_set(key, value, desc)
        if sess is not None: add_toast(sess, f'Saved secret "{k}" in Vault.')
    return Partial(vault_body_ui())

@app.post('/vault/delete')
def del_vault_secret(key: str, sess=None):
    vault_del(key)
    if sess is not None: add_toast(sess, f'Removed "{key}" from Vault.')
    return Partial(vault_body_ui())

@app.post('/hooks/{token}')
async def webhook_trigger(token: str, req):
    raw = (await req.body()).decode('utf-8', 'replace').strip()
    res = await hub.trigger_hook(token, payload=raw)
    if not res: return JSONResponse({'error': 'Unknown webhook'}, status_code=404)
    return JSONResponse(res)

def _check_internal(req): return req.headers.get('x-internal-key') == hub.internal_key

@app.post('/internal/delegate')
async def internal_delegate(req):
    if not _check_internal(req): return Response('Forbidden', status_code=403)
    d = await req.json()
    return JSONResponse(await hub.delegate_turn(d.get('from_bot', ''), d.get('target', ''), d.get('task', '')))

@app.post('/internal/hire')
async def internal_hire(req):
    if not _check_internal(req): return Response('Forbidden', status_code=403)
    d = await req.json()
    b = await hub.create_bot(d.get('name', ''), role=d.get('role', ''), template=d.get('persona', 'ricy'))
    return JSONResponse({'name': b['name'], 'slug': hub.bot_slug(b['path']), 'path': b['path']})

@app.post('/internal/sync-memory')
async def internal_sync_memory(req):
    if not _check_internal(req): return Response('Forbidden', status_code=403)
    d = await req.json()
    if bp := d.get('bot_path'): await hub.sync_memory_cell(bp)
    return JSONResponse({'ok': True})

@app.post('/internal/restart')
async def internal_restart(req):
    if not _check_internal(req): return Response('Forbidden', status_code=403)
    asyncio.get_running_loop().call_later(0.4, lambda: os.kill(os.getpid(), signal.SIGTERM))
    return JSONResponse({'ok': True, 'message': 'Mochi restart scheduled.'})

@app.get('/partials/computer')
async def p_computer(): return Partial(computer_drawer_ui(await hub.browser.status()))

@app.post('/browser/mode')
async def browser_mode_rt(mode: str = 'container', cdp_url: str = None, sess=None):
    try: await hub.browser.set_mode(mode, cdp_url=cdp_url)
    except Exception as e:
        if sess is not None: add_toast(sess, str(e), 'error')
    return Partial(computer_drawer_ui(await hub.browser.status()))

def _ws_authed(ws): return not auth_required() or (auth_enabled() and bool(ws.session.get('auth')))

async def computer_ws(ws):
    if not _ws_authed(ws): return await ws.close(code=1008)
    await ws.accept()
    async def send_loop():
        try:
            async for kind, payload in hub.browser.subscribe():
                if kind == 'frame': await ws.send_bytes(payload)
                else: await ws.send_json(payload)
        except Exception as e: await ws.send_json({'type': 'error', 'message': str(e)})
    async def recv_loop():
        while True:
            msg = await ws.receive_json()
            try: await hub.browser.dispatch_input(msg)
            except Exception as e: await ws.send_json({'type': 'error', 'message': str(e)})
    tasks = [asyncio.create_task(send_loop()), asyncio.create_task(recv_loop())]
    try: await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks: t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

app.routes.append(WebSocketRoute('/ws/computer', computer_ws))

@app.post('/browser/record/save')
async def browser_rec_save(req, sess):
    d, md = await req.json(), hub.browser.format_skill()
    if not md: return JSONResponse({'error': 'No recorded steps yet.'}, status_code=400)
    nm = (d.get('name') or '').strip() or f'Browser walkthrough {now_iso()[:10]}'
    sl, desc = slugify(nm), f'Recorded browser walkthrough ({len(hub.browser.steps)} steps)'
    safe_path(skills_root(), f'{sl}.md').write_text(f'# {nm}\n\n> {desc}\n\n{md}\n', encoding='utf-8')
    hub.db.t.skills.upsert({'slug': sl, 'name': nm, 'description': desc, 'bot_path': d.get('bot') or '', 'enabled': 1, 'updated_at': now_iso()}, pk='slug')
    hub.browser.set_record(False, clear=True)
    add_toast(sess, f'Saved skill "{nm}".')
    return JSONResponse({'ok': True, 'slug': sl, 'name': nm})

@app.post('/browser/record/teach')
async def browser_rec_teach(req, sess):
    d, md = await req.json(), hub.browser.format_skill()
    b = hub.get_bot(d.get('bot') or '') or next(iter(hub.bots()), None)
    if not md or not b: return JSONResponse({'error': 'Nothing to send.'}, status_code=400)
    nm = (d.get('name') or '').strip()
    hdr = f'I recorded this walkthrough ("{nm}") in the browser.' if nm else 'I recorded this walkthrough in the browser.'
    await hub.start_turn(b['path'], f'{hdr} Learn it so you can replay or automate it for me:\n\n{md}')
    hub.browser.set_record(False, clear=True)
    add_toast(sess, f'Sent walkthrough to {b["name"]}.')
    return JSONResponse({'ok': True, 'bot': b['name']})

@app.post('/internal/browser/act')
async def internal_browser_act(req):
    if not _check_internal(req): return Response('Forbidden', status_code=403)
    d = await req.json()
    op, routine = d.pop('op', ''), bool(d.pop('routine', False))
    try:
        res = await hub.browser.act(op, allow_fallback=routine, **d)
        return Response(res, media_type='image/png') if op == 'screenshot' else JSONResponse(res)
    except Exception as e: return JSONResponse({'error': str(e)}, status_code=500 if op == 'screenshot' else 200)

@app.post('/mcp/add')
def add_mcp(name: str, url: str, auth_header: str = '', sess=None):
    if name.strip() and url.strip():
        sl = slugify(name)
        hub.db.t.mcp_servers.upsert({'slug': sl, 'name': name.strip(), 'url': url.strip(), 'auth_header': auth_header.strip(), 'enabled': 1, 'updated_at': now_iso()}, pk='slug')
        if sess is not None: add_toast(sess, f'Added MCP server "{name.strip()}".')
    return Partial(hub_body_ui('apps'))

@app.post('/mcp/{slug}/test')
async def test_mcp(slug: str, sess):
    if slug not in hub.db.t.mcp_servers: return ''
    s = hub.db.t.mcp_servers[slug]
    try:
        res, err = await mcp_rpc(s['url'], 'tools/list', auth_header=s.get('auth_header', ''))
        msg = f'MCP error: {err}' if err else f'{s["name"]}: {len((res or {}).get("tools") or [])} tool(s) ready.'
        add_toast(sess, msg, 'error' if err else 'info')
    except Exception as e: add_toast(sess, f'{s["name"]} failed: {e}', 'error')
    return ''

@app.post('/mcp/{slug}/delete')
def del_mcp(slug: str, sess=None):
    if slug in hub.db.t.mcp_servers: hub.db.t.mcp_servers.delete(slug)
    if sess is not None: add_toast(sess, f'Removed MCP server "{slug}".')
    return Partial(hub_body_ui('apps'))

PAGE_CSP = {'Content-Security-Policy': 'sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox'}

@app.get('/pages/{slug}')
def show_page(slug: str, sess):
    if slug not in hub.db.t.pages: return Response('Page not found', status_code=404)
    p = hub.db.t.pages[slug]
    raw_html = p['html'].strip()
    if raw_html.lower().startswith(('<!doctype', '<html')): return HTMLResponse(raw_html, headers=PAGE_CSP)
    b = hub.get_bot(p['bot_path']) if p['bot_path'] else None
    is_owner = bool(sess.get('auth') or not auth_required())
    hl = hood_link(hub.rusty.link(p['bot_path'], p['msg_id'] or None)) if is_owner and p['bot_path'] else ''
    ftr = Footer(Div(bot_av(b, 20) if b else '', Span(f'Built by {b["name"] if b else "Mochi"}', style='color:var(--muted);font-size:12px'), hl, cls='gb-row'), style='margin-top:28px;padding-top:16px;border-top:1px solid var(--line)')
    doc = Html(Head(Meta(charset='utf-8'), Meta(name='viewport', content='width=device-width,initial-scale=1'), Title(p['title']), Style(CSS)), Body(Main(Article(NotStr(raw_html), cls='gb-md'), ftr, style='max-width:52rem;margin:0 auto;padding:32px 24px')))
    return HTMLResponse('<!doctype html>' + to_xml(doc), headers=PAGE_CSP)

@app.get('/events')
async def sse_events():
    async def gen():
        yield sse_message('{}', event='ping')
        async for ev, data in hub.subscribe():
            if ev == 'chunk':
                html = ''.join(to_xml(x) for x in render_reply(data['text'], live=True))
                yield sse_message(json.dumps({'bot': data['bot'], 'html': html}), event='chunk')
            else: yield sse_message(json.dumps(data), event=ev)
    return EventStream(gen())

if __name__ == '__main__':
    from .cli import main
    main()
