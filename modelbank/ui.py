"""ModelBank Studio 2.0 — Calm Desktop Minimalist Web UI (Zero External Dependencies).

Aligned with https://modelbank.ai (Swiss Monochrome + Live Emerald) and crafted
for effortless desktop ergonomics:
  - Calm 2-pane spatial geometry (240px whisper-light sidebar + spacious pure canvas)
  - Centered floating composer pill with progressive-disclosure `+` capability menu
  - Unified Model + 4-tier Reasoning Effort selector (`Off / Low / High / XHigh`)
  - Compact 1-click Hardware Auto-Tuner (4G/8G/12G GPU, AI Max+ 395/495, Apple Silicon, Cloud TPU v5e/v6e)
  - Unified Library (Pluggable xhigh-Isolated Skill Cartridges + Local Knowledge Capsules)
  - Focused Multimodal Create Studio + Interactive Sandboxed HTML/SVG/3D Live Preview
  - Clean 2-pane Settings modal, collapsible Inspector drawer, and Cmd/Ctrl+K Command Palette
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

_DEFAULT_THEME_CSS = r"""\
:root {
  color-scheme: light;
  --mb-obsidian: #090E1A; --mb-ink: #0F172A; --mb-ink-elevated: #18181B;
  --mb-emerald: #10B981; --mb-emerald-mid: #059669; --mb-emerald-deep: #007552;
  --mb-emerald-soft: #ECFDF5; --mb-emerald-border: #A7F3D0;
  --mb-cyan: #38BDF8; --mb-indigo: #4F46E5;
  --mb-slate: #64748B; --mb-gold: #F59E0B; --mb-rose: #E11D48;
  --bg-canvas: #FFFFFF; --bg-sidebar: #F9FAFB; --bg-surface: #FFFFFF;
  --bg-surface-subtle: #F7F7F8; --bg-surface-muted: #F1F2F4; --bg-surface-elevated: #FFFFFF;
  --bg-hover: rgba(15, 23, 42, 0.045); --bg-active: rgba(16, 185, 129, 0.10);
  --bg-code: #F6F7F9; --bg-user-bubble: #F3F4F6; --bg-overlay: rgba(15, 23, 42, 0.32);
  --text-primary: #111827; --text-secondary: #374151; --text-muted: #6B7280; --text-faint: #9CA3AF;
  --border: rgba(15, 23, 42, 0.09); --border-subtle: rgba(15, 23, 42, 0.055);
  --border-hover: rgba(15, 23, 42, 0.16); --border-strong: rgba(16, 185, 129, 0.42);
  --accent-primary: #007552; --accent-live: #10B981;
  --shadow-xs: 0 1px 2px rgba(15, 23, 42, 0.04);
  --shadow-card: 0 1px 2px rgba(15, 23, 42, 0.03), 0 6px 20px -6px rgba(15, 23, 42, 0.05);
  --shadow-composer: 0 12px 36px -10px rgba(15, 23, 42, 0.10), 0 2px 8px -2px rgba(15, 23, 42, 0.04);
  --shadow-popover: 0 16px 44px -8px rgba(15, 23, 42, 0.14), 0 2px 10px -2px rgba(15, 23, 42, 0.06);
  --shadow-modal: 0 24px 64px -12px rgba(15, 23, 42, 0.22), 0 4px 16px -4px rgba(15, 23, 42, 0.08);
  --mb-radius-3xl: 24px; --mb-radius-xl: 18px; --mb-radius-lg: 14px;
  --mb-radius: 11px; --mb-radius-sm: 8px; --mb-radius-xs: 6px;
  --mb-font-sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Inter", "Segoe UI", Roboto, sans-serif;
  --mb-font-mono: ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  --badge-cyan-bg: #ECFDF5; --badge-cyan-fg: #047857; --badge-cyan-bd: #A7F3D0;
  --badge-emerald-bg: #ECFDF5; --badge-emerald-fg: #047857; --badge-emerald-bd: #A7F3D0;
  --badge-gold-bg: #FFFBEB; --badge-gold-fg: #B45309; --badge-gold-bd: #FDE68A;
  --badge-rose-bg: #FFF1F2; --badge-rose-fg: #BE123C; --badge-rose-bd: #FECDD3;
  --badge-slate-bg: #F3F4F6; --badge-slate-fg: #4B5563; --badge-slate-bd: rgba(15, 23, 42, 0.08);
}
[data-theme="dark"] {
  color-scheme: dark;
  --bg-canvas: #0B0B0D; --bg-sidebar: #111114; --bg-surface: #16161A;
  --bg-surface-subtle: #131317; --bg-surface-muted: #1E1E24; --bg-surface-elevated: #1C1C22;
  --bg-hover: rgba(255, 255, 255, 0.06); --bg-active: rgba(16, 185, 129, 0.14);
  --bg-code: #101014; --bg-user-bubble: #1E1E24; --bg-overlay: rgba(0, 0, 0, 0.62);
  --text-primary: #F4F4F6; --text-secondary: #D4D4D8; --text-muted: #9CA3AF; --text-faint: #6B7280;
  --border: rgba(255, 255, 255, 0.09); --border-subtle: rgba(255, 255, 255, 0.055);
  --border-hover: rgba(255, 255, 255, 0.18); --border-strong: rgba(52, 211, 153, 0.44);
  --accent-primary: #34D399; --accent-live: #10B981;
  --shadow-composer: 0 16px 44px -8px rgba(0, 0, 0, 0.64), 0 0 0 1px rgba(255, 255, 255, 0.08);
  --shadow-popover: 0 20px 52px -8px rgba(0, 0, 0, 0.74), 0 0 0 1px rgba(255, 255, 255, 0.11);
  --shadow-modal: 0 28px 72px -12px rgba(0, 0, 0, 0.80), 0 0 0 1px rgba(255, 255, 255, 0.10);
  --badge-cyan-bg: rgba(16, 185, 129, 0.14); --badge-cyan-fg: #34D399; --badge-cyan-bd: rgba(16, 185, 129, 0.28);
  --badge-emerald-bg: rgba(16, 185, 129, 0.14); --badge-emerald-fg: #34D399; --badge-emerald-bd: rgba(16, 185, 129, 0.28);
  --badge-gold-bg: rgba(245, 158, 11, 0.14); --badge-gold-fg: #FBBF24; --badge-gold-bd: rgba(245, 158, 11, 0.28);
  --badge-rose-bg: rgba(244, 63, 94, 0.15); --badge-rose-fg: #FB7185; --badge-rose-bd: rgba(244, 63, 94, 0.30);
  --badge-slate-bg: rgba(255, 255, 255, 0.07); --badge-slate-fg: #A1A1AA; --badge-slate-bd: rgba(255, 255, 255, 0.11);
}
.mb-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border-radius: var(--mb-radius-sm); padding: 7px 14px; font-size: 13px; font-weight: 500; line-height: 1.25; font-family: var(--mb-font-sans); cursor: pointer; border: 1px solid transparent; white-space: nowrap; transition: background 140ms ease, border-color 140ms ease, color 140ms ease, opacity 140ms ease; }
.mb-btn:disabled { opacity: 0.42; cursor: not-allowed; }
.mb-btn-primary { background: #111827; color: #FFFFFF; border-color: #111827; }
[data-theme="dark"] .mb-btn-primary { background: #10B981; color: #032216; border-color: #10B981; font-weight: 600; }
.mb-btn-emerald { background: #007552; color: #FFFFFF; border-color: #007552; }
[data-theme="dark"] .mb-btn-emerald { background: #10B981; color: #032216; border-color: #10B981; font-weight: 600; }
.mb-btn-ghost { background: transparent; color: var(--text-secondary); border-color: var(--border); }
.mb-btn-subtle { background: transparent; color: var(--text-muted); border-color: transparent; }
.mb-btn-danger { background: var(--badge-rose-bg); color: var(--badge-rose-fg); border-color: var(--badge-rose-bd); }
.mb-btn-sm { padding: 5px 10px; font-size: 12px; border-radius: var(--mb-radius-xs); }
.mb-icon-btn { width: 32px; height: 32px; padding: 0; border-radius: 9px; display: inline-flex; align-items: center; justify-content: center; background: transparent; border: 1px solid transparent; color: var(--text-muted); cursor: pointer; }
.mb-badge { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 500; border: 1px solid transparent; white-space: nowrap; line-height: 1.4; }
.mb-badge-mono { font-family: var(--mb-font-mono); }
.mb-badge-emerald { background: var(--badge-emerald-bg); color: var(--badge-emerald-fg); border-color: var(--badge-emerald-bd); }
.mb-badge-gold { background: var(--badge-gold-bg); color: var(--badge-gold-fg); border-color: var(--badge-gold-bd); }
.mb-badge-rose { background: var(--badge-rose-bg); color: var(--badge-rose-fg); border-color: var(--badge-rose-bd); }
.mb-badge-slate { background: var(--badge-slate-bg); color: var(--badge-slate-fg); border-color: var(--badge-slate-bd); }
.mb-dot { width: 7px; height: 7px; border-radius: 999px; display: inline-block; flex-shrink: 0; }
.mb-dot-emerald { background: #10B981; box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.20); }
.mb-dot-gold { background: #F59E0B; box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.20); }
.mb-dot-rose { background: #E11D48; box-shadow: 0 0 0 3px rgba(225, 29, 72, 0.18); }
.mb-dot-slate { background: #9CA3AF; }
.mb-switch { position: relative; display: inline-flex; align-items: center; width: 38px; height: 22px; border-radius: 999px; border: none; padding: 2px; background: var(--bg-surface-muted); cursor: pointer; flex-shrink: 0; transition: background 180ms ease; }
.mb-switch::after { content: ""; width: 18px; height: 18px; border-radius: 999px; background: #FFFFFF; box-shadow: 0 1px 3px rgba(0,0,0,0.18); transition: transform 180ms ease; }
.mb-switch[aria-checked="true"] { background: #10B981; }
.mb-switch[aria-checked="true"]::after { transform: translateX(16px); }
.mb-input, .mb-select, .mb-textarea-field { background: var(--bg-surface-subtle); color: var(--text-primary); border: 1px solid var(--border); border-radius: var(--mb-radius-sm); padding: 8px 11px; font-size: 13px; font-family: var(--mb-font-sans); outline: none; width: 100%; }
.mb-input-mono { font-family: var(--mb-font-mono); font-size: 12px; }
.mb-segmented { display: inline-flex; align-items: center; gap: 2px; padding: 3px; border-radius: 10px; background: var(--bg-surface-muted); }
.mb-seg-btn { border: none; background: transparent; color: var(--text-muted); font-size: 12.5px; font-weight: 500; font-family: var(--mb-font-sans); padding: 5px 12px; border-radius: 7px; cursor: pointer; white-space: nowrap; }
.mb-seg-btn.is-active { background: var(--bg-surface); color: var(--text-primary); box-shadow: var(--shadow-xs); }
.mb-gauge-track { position: relative; width: 100%; height: 6px; border-radius: 999px; background: var(--bg-surface-muted); overflow: hidden; }
.mb-gauge-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #007552, #10B981); }
.mb-toast { position: fixed; bottom: 22px; right: 22px; z-index: 260; display: inline-flex; align-items: center; gap: 8px; padding: 10px 15px; border-radius: 11px; background: #111827; color: #F9FAFB; font-size: 13px; font-weight: 500; box-shadow: var(--shadow-popover); opacity: 0; transform: translateY(10px); pointer-events: none; transition: opacity 160ms ease, transform 160ms ease; }
.mb-toast.show { opacity: 1; transform: translateY(0); }
.mb-dd { position: relative; display: inline-block; }
.mb-dd-trigger { width: 100%; height: 36px; padding: 0 11px 0 12px; border-radius: 10px; border: 1px solid var(--border); background: var(--bg-surface); color: var(--text-primary); font-size: 13px; font-weight: 500; font-family: var(--mb-font-sans); display: flex; align-items: center; justify-content: space-between; gap: 8px; cursor: pointer; box-shadow: var(--shadow-xs); }
.mb-dd-chev { flex-shrink: 0; color: var(--text-muted); transition: transform 160ms ease; }
.mb-dd.is-open .mb-dd-chev { transform: rotate(180deg); }
.mb-dd-menu { position: absolute; top: calc(100% + 6px); left: 0; right: auto; min-width: 100%; width: max-content; max-width: 280px; z-index: 240; padding: 5px; border-radius: 13px; background: var(--bg-surface); border: 1px solid var(--border); box-shadow: var(--shadow-popover); display: none; flex-direction: column; gap: 2px; }
.mb-dd.align-right .mb-dd-menu { left: auto; right: 0; }
.mb-dd.is-up .mb-dd-menu { top: auto; bottom: calc(100% + 6px); }
.mb-dd.is-open .mb-dd-menu { display: flex; }
.mb-dd-opt { width: 100%; padding: 8px 10px; border-radius: 9px; border: none; background: transparent; color: var(--text-primary); font-size: 13px; font-weight: 500; font-family: var(--mb-font-sans); display: flex; align-items: center; justify-content: space-between; gap: 12px; cursor: pointer; text-align: left; }
.mb-dd-opt:hover { background: var(--bg-hover); }
.mb-dd-opt.is-selected { background: var(--bg-active); color: var(--accent-primary); font-weight: 600; }
.mb-dd-opt-sub { display: block; font-size: 11px; font-weight: 400; color: var(--text-muted); margin-top: 1px; }
.mb-dd-check { flex-shrink: 0; color: var(--accent-live); opacity: 0; }
.mb-dd-opt.is-selected .mb-dd-check { opacity: 1; }
.mb-btn:focus-visible, .mb-icon-btn:focus-visible, .mb-switch:focus-visible, .mb-seg-btn:focus-visible, .mb-dd-trigger:focus-visible, .mb-dd-opt:focus-visible, .nav-item:focus-visible, .pop-row:focus-visible, .plus-btn:focus-visible, .send-circle-btn:focus-visible, .starter-chip:focus-visible, .model-effort-btn:focus-visible { outline: 2px solid var(--accent-live); outline-offset: 2px; }
"""


def load_theme_css() -> str:
    """Load assets/modelbank_theme.css (checking PyInstaller _MEIPASS first), else embedded tokens."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "modelbank_theme.css")
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / "modelbank_theme.css")
    for css_path in candidates:
        try:
            if css_path.is_file():
                return css_path.read_text(encoding="utf-8")
        except OSError:
            continue
    return _DEFAULT_THEME_CSS


_STUDIO_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ModelBank Studio</title>
  <meta name="color-scheme" content="light dark" />
  <meta name="theme-color" id="mb-theme-color" content="#FFFFFF" />
  <meta name="application-name" content="ModelBank Studio" />
  <link rel="icon" type="image/png" href="/assets/icons/modelbank_app_icon.png" />
  <style>
__MODELBANK_THEME_CSS__

    *, *::before, *::after { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0; height: 100%;
      background: var(--bg-canvas);
      color: var(--text-primary);
      font-family: var(--mb-font-sans);
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
    }

    /* ==============================================================
       Desktop Shell: 240px Whisper Rail + Serene Workspace + Drawers
       ============================================================== */
    .app-shell {
      display: flex;
      height: 100vh;
      width: 100vw;
      overflow: hidden;
      background: var(--bg-canvas);
      position: relative;
    }

    .sidebar-backdrop {
      display: none;
      position: fixed;
      inset: 0;
      z-index: 110;
      background: var(--bg-overlay);
      backdrop-filter: blur(2px);
    }

    .sidebar {
      width: 240px;
      flex-shrink: 0;
      display: flex;
      flex-direction: column;
      background: var(--bg-sidebar);
      border-right: 1px solid var(--border-subtle);
      transition: width 200ms cubic-bezier(0.22, 1, 0.36, 1), opacity 180ms ease;
      user-select: none;
    }
    .app-shell.sidebar-collapsed .sidebar {
      width: 0;
      border-right-color: transparent;
      overflow: hidden;
      opacity: 0;
      pointer-events: none;
    }

    .sb-head {
      height: 54px;
      padding: 0 10px 0 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      flex-shrink: 0;
    }
    .brand-link {
      display: inline-flex;
      align-items: center;
      gap: 9px;
      border: none;
      background: transparent;
      padding: 2px 4px;
      border-radius: 8px;
      color: var(--text-primary);
      min-width: 0;
      cursor: pointer;
      font-family: var(--mb-font-sans);
    }
    .brand-link:focus-visible { outline: 2px solid var(--accent-live); outline-offset: 2px; }
    .brand-name {
      font-size: 14.5px;
      font-weight: 700;
      letter-spacing: -0.02em;
      white-space: nowrap;
    }
    .brand-dot { color: #16C964; }
    .nav-live-dot {
      margin-left: auto;
      width: 6.5px;
      height: 6.5px;
      border-radius: 999px;
      background: #10B981;
      box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.20);
      flex-shrink: 0;
    }
    .nav-live-dot.is-off { background: var(--text-faint); box-shadow: none; opacity: 0.45; }
    .api-url-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 9px 12px;
      border-radius: 10px;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      margin-top: 8px;
      flex-wrap: wrap;
    }
    .api-url-code {
      font-family: var(--mb-font-mono);
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-primary);
      word-break: break-all;
    }
    .api-sub-urls {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 14px;
      margin-top: 6px;
      font-size: 12px;
      color: var(--text-muted);
      font-family: var(--mb-font-mono);
    }
    .api-cfg-row {
      padding: 16px 18px;
      border-bottom: 1px solid var(--border-subtle);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }
    .api-cfg-row:last-child { border-bottom: none; }
    .api-key-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 6px 4px 11px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      font-family: var(--mb-font-mono);
      font-size: 12px;
      color: var(--text-primary);
      max-width: 100%;
      min-width: 0;
    }
    #api-key-display {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      min-width: 0;
      flex: 1;
    }
    #api-scope-seg {
      flex-wrap: wrap;
      max-width: 100%;
    }
    .api-connect-card {
      border: 1px solid var(--border);
      border-radius: 14px;
      background: var(--bg-surface);
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .api-connect-head {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    #api-client-seg {
      width: 100%;
      display: flex;
      flex-wrap: wrap;
    }
    #api-client-seg .mb-seg-btn {
      flex: 1 1 auto;
      padding: 5px 9px;
      font-size: 12px;
      text-align: center;
    }
    .api-call-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 7px 0;
      border-bottom: 1px solid var(--border-subtle);
      font-family: var(--mb-font-mono);
      font-size: 11.5px;
      color: var(--text-secondary);
    }
    .api-call-row:last-child { border-bottom: none; }
    .brand-ver {
      font-size: 10.5px;
      font-weight: 600;
      font-family: var(--mb-font-mono);
      padding: 1px 6px;
      border-radius: 6px;
      background: var(--bg-surface-muted);
      color: var(--text-muted);
      line-height: 1.45;
    }
    .sb-head-actions { display: inline-flex; align-items: center; gap: 2px; flex-shrink: 0; }
    .sb-mobile-close { display: none; }

    .sb-nav {
      padding: 4px 10px 10px;
      display: flex;
      flex-direction: column;
      gap: 2px;
      flex-shrink: 0;
    }
    .nav-item {
      height: 36px;
      padding: 0 10px;
      border-radius: 9px;
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 13.5px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      display: flex;
      align-items: center;
      gap: 10px;
      cursor: pointer;
      text-align: left;
      transition: background 120ms ease, color 120ms ease;
    }
    .nav-item svg { flex-shrink: 0; color: var(--text-muted); transition: color 120ms ease; }
    .nav-item:hover { background: var(--bg-hover); color: var(--text-primary); }
    .nav-item:hover svg { color: var(--text-primary); }
    .nav-item.is-active {
      background: var(--bg-surface);
      color: var(--text-primary);
      font-weight: 600;
      box-shadow: var(--shadow-xs);
    }
    [data-theme="dark"] .nav-item.is-active { background: var(--bg-surface-elevated); }
    .nav-item.is-active svg { color: var(--accent-primary); }

    .sb-section-label {
      padding: 12px 18px 6px;
      font-size: 11px;
      font-weight: 600;
      color: var(--text-faint);
      letter-spacing: 0.02em;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .sb-recents {
      flex: 1;
      overflow-y: auto;
      padding: 0 10px 10px;
      display: flex;
      flex-direction: column;
      gap: 1px;
    }
    .recent-item {
      height: 33px;
      padding: 0 8px 0 10px;
      border-radius: 8px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      cursor: pointer;
      color: var(--text-secondary);
      font-size: 13px;
      transition: background 120ms ease, color 120ms ease;
    }
    .recent-item:hover { background: var(--bg-hover); color: var(--text-primary); }
    .recent-item.is-active { background: var(--bg-active); color: var(--accent-primary); font-weight: 500; }
    .recent-title {
      flex: 1;
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .recent-del {
      width: 22px; height: 22px;
      border: none; background: transparent; color: var(--text-faint);
      border-radius: 6px; cursor: pointer;
      display: inline-flex; align-items: center; justify-content: center;
      opacity: 0; transition: opacity 120ms ease, background 120ms ease, color 120ms ease;
    }
    .recent-item:hover .recent-del, .recent-del:focus-visible { opacity: 1; }
    .recent-del:hover { background: var(--badge-rose-bg); color: var(--badge-rose-fg); }

    .sb-foot {
      padding: 10px;
      border-top: 1px solid var(--border-subtle);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      flex-shrink: 0;
    }
    .sb-status-btn {
      flex: 1;
      min-width: 0;
      height: 34px;
      padding: 0 9px;
      border-radius: 9px;
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 12px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      display: flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      transition: background 120ms ease;
    }
    .sb-status-btn:hover { background: var(--bg-hover); color: var(--text-primary); }
    .sb-status-text {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .sb-foot-actions { display: flex; align-items: center; gap: 2px; flex-shrink: 0; }

    /* ==============================================================
       Main Workspace
       ============================================================== */
    .workspace {
      flex: 1;
      min-width: 0;
      display: flex;
      flex-direction: column;
      position: relative;
      background: var(--bg-canvas);
      overflow: hidden;
    }

    .topbar {
      height: 50px;
      padding: 0 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-shrink: 0;
      z-index: 10;
    }
    .topbar-left, .topbar-right {
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
    }
    .topbar-chat-title {
      font-size: 13.5px;
      font-weight: 600;
      color: var(--text-primary);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      max-width: 340px;
    }
    .ctx-meter {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 4px 8px;
      border-radius: 999px;
      font-size: 11.5px;
      font-family: var(--mb-font-mono);
      color: var(--text-muted);
    }
    .ctx-ring { width: 16px; height: 16px; transform: rotate(-90deg); }
    .ctx-ring-bg { fill: none; stroke: var(--border); stroke-width: 2.2; }
    .ctx-ring-fg {
      fill: none; stroke: var(--accent-live); stroke-width: 2.2;
      stroke-linecap: round;
      transition: stroke-dashoffset 280ms ease;
    }

    .workspace-body {
      flex: 1;
      min-height: 0;
      display: flex;
      overflow: hidden;
      position: relative;
    }

    /* Views */
    .view-pane {
      flex: 1;
      min-width: 0;
      display: none;
      flex-direction: column;
      height: 100%;
      overflow: hidden;
    }
    .view-pane.is-active { display: flex; }

    /* ==============================================================
       VIEW 1: ZEN CHAT CANVAS
       ============================================================== */
    .chat-stage {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      position: relative;
    }
    .chat-stage.is-empty {
      justify-content: center;
      align-items: center;
      padding: 0 24px 7vh;
    }

    .hero-header {
      display: none;
      flex-direction: column;
      align-items: center;
      gap: 12px;
      margin-bottom: 26px;
      text-align: center;
    }
    .chat-stage.is-empty .hero-header { display: flex; }
    .hero-row {
      display: inline-flex;
      align-items: center;
      gap: 13px;
    }
    .hero-title {
      margin: 0;
      font-size: 28px;
      font-weight: 650;
      letter-spacing: -0.025em;
      color: var(--text-primary);
      line-height: 1.2;
    }

    .chat-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 12px 24px 28px;
      display: flex;
      flex-direction: column;
    }
    .chat-stage.is-empty .chat-scroll { display: none; }

    .chat-thread {
      width: 100%;
      max-width: 760px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 24px;
    }

    /* Message Rows */
    .msg-row { display: flex; flex-direction: column; gap: 6px; }
    .msg-row.is-user { align-items: flex-end; }
    .msg-row.is-assistant { align-items: flex-start; }

    .msg-user-bubble {
      max-width: 80%;
      padding: 11px 16px;
      border-radius: 20px;
      background: var(--bg-user-bubble);
      color: var(--text-primary);
      font-size: 14.5px;
      line-height: 1.62;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .msg-user-img {
      max-width: 260px;
      max-height: 200px;
      border-radius: 12px;
      display: block;
      margin-bottom: 8px;
      object-fit: cover;
      border: 1px solid var(--border);
    }

    .msg-assistant-body {
      width: 100%;
      font-size: 14.5px;
      line-height: 1.72;
      color: var(--text-primary);
      word-break: break-word;
    }
    .msg-assistant-body p { margin: 0 0 12px; }
    .msg-assistant-body p:last-child { margin-bottom: 0; }
    .msg-assistant-body h1, .msg-assistant-body h2, .msg-assistant-body h3 {
      margin: 16px 0 8px; font-weight: 650; letter-spacing: -0.015em; line-height: 1.3;
    }
    .msg-assistant-body h1 { font-size: 19px; }
    .msg-assistant-body h2 { font-size: 16.5px; }
    .msg-assistant-body h3 { font-size: 15px; }
    .msg-assistant-body ul, .msg-assistant-body ol { margin: 6px 0 12px; padding-left: 22px; }
    .msg-assistant-body li { margin-bottom: 4px; }
    .msg-assistant-body code.inline-code {
      font-family: var(--mb-font-mono);
      font-size: 12.5px;
      padding: 1.5px 5.5px;
      border-radius: 5px;
      background: var(--bg-code);
      border: 1px solid var(--border-subtle);
    }
    .msg-assistant-body a {
      color: var(--accent-primary);
      text-decoration: underline;
      text-underline-offset: 2px;
    }

    /* Collapsible Minimal Reasoning Accordion */
    .think-box { margin-bottom: 10px; }
    .think-toggle {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: none;
      background: transparent;
      color: var(--text-muted);
      font-size: 12.5px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      padding: 3px 0;
      cursor: pointer;
    }
    .think-toggle:hover { color: var(--text-primary); }
    .think-chev { transition: transform 150ms ease; flex-shrink: 0; color: var(--text-faint); }
    .think-box.is-open .think-chev { transform: rotate(90deg); }
    .think-content {
      margin-top: 6px;
      padding: 8px 14px;
      border-left: 2px solid var(--border);
      color: var(--text-muted);
      font-size: 13px;
      line-height: 1.62;
      white-space: pre-wrap;
    }
    .think-box:not(.is-open) .think-content { display: none; }

    /* Code Blocks with Copy + Interactive Live Preview */
    .code-block {
      margin: 12px 0;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid var(--border);
      background: var(--bg-code);
    }
    .code-block-head {
      height: 34px;
      padding: 0 12px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid var(--border-subtle);
      font-size: 11.5px;
      font-family: var(--mb-font-mono);
      color: var(--text-muted);
    }
    .code-block-actions { display: flex; align-items: center; gap: 4px; }
    .code-block pre {
      margin: 0;
      padding: 13px 14px;
      overflow-x: auto;
      font-family: var(--mb-font-mono);
      font-size: 12.5px;
      line-height: 1.6;
      color: var(--text-primary);
    }

    /* Subtle Metadata Footnotes */
    .msg-meta-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      margin-top: 8px;
    }
    .source-chip {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 9px;
      border-radius: 999px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      color: var(--text-secondary);
      font-size: 11.5px;
      text-decoration: none;
      max-width: 240px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      transition: border-color 120ms ease, color 120ms ease;
    }
    .source-chip:hover { border-color: var(--accent-live); color: var(--accent-primary); }

    .msg-actions {
      display: flex;
      align-items: center;
      gap: 2px;
      margin-top: 4px;
      opacity: 0;
      transition: opacity 140ms ease;
    }
    .msg-row:hover .msg-actions, .msg-row:last-child .msg-actions { opacity: 1; }

    /* ==============================================================
       SIGNATURE FLOATING COMPOSER PILL
       ============================================================== */
    .composer-dock {
      width: 100%;
      max-width: 760px;
      margin: 0 auto;
      padding: 0 20px 20px;
      position: relative;
      flex-shrink: 0;
    }
    .chat-stage.is-empty .composer-dock {
      max-width: 700px;
      padding: 0;
    }

    .composer-pill {
      position: relative;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 24px;
      box-shadow: var(--shadow-composer);
      padding: 14px 14px 11px 16px;
      transition: border-color 160ms ease, box-shadow 160ms ease;
    }
    .composer-pill:focus-within {
      border-color: var(--border-strong);
      box-shadow: var(--shadow-composer), 0 0 0 2px rgba(16, 185, 129, 0.10);
    }
    .composer-pill.is-dragover {
      border-color: var(--accent-live);
      background: var(--bg-active);
    }

    .attach-strip { display: none; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
    .attach-strip.has-items { display: flex; }
    .attach-thumb {
      position: relative;
      width: 56px; height: 56px;
      border-radius: 10px;
      overflow: hidden;
      border: 1px solid var(--border);
    }
    .attach-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .attach-thumb-rm {
      position: absolute; top: 3px; right: 3px;
      width: 18px; height: 18px; border-radius: 999px;
      border: none; background: rgba(15, 23, 42, 0.72); color: #fff;
      font-size: 11px; line-height: 1; cursor: pointer;
      display: inline-flex; align-items: center; justify-content: center;
    }

    .composer-input {
      width: 100%;
      border: none;
      outline: none;
      resize: none;
      background: transparent;
      color: var(--text-primary);
      font-family: var(--mb-font-sans);
      font-size: 15px;
      line-height: 1.55;
      min-height: 44px;
      max-height: 200px;
      padding: 2px 2px 8px;
    }
    .composer-input::placeholder { color: var(--text-faint); }

    .composer-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .composer-left, .composer-right {
      display: flex;
      align-items: center;
      gap: 4px;
      min-width: 0;
    }

    .plus-btn {
      width: 34px; height: 34px;
      border-radius: 999px;
      border: 1px solid transparent;
      background: var(--bg-surface-subtle);
      color: var(--text-secondary);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      transition: background 140ms ease, color 140ms ease, transform 180ms cubic-bezier(0.22, 1, 0.36, 1);
      flex-shrink: 0;
    }
    .plus-btn:hover { background: var(--bg-surface-muted); color: var(--text-primary); }
    .plus-btn.is-open {
      background: var(--bg-surface-muted);
      color: var(--text-primary);
      transform: rotate(45deg);
    }

    .cap-inline-chip {
      height: 30px;
      padding: 0 9px;
      border-radius: 999px;
      border: none;
      background: transparent;
      color: var(--accent-primary);
      font-size: 12.5px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      display: inline-flex;
      align-items: center;
      gap: 5px;
      cursor: pointer;
      white-space: nowrap;
      transition: background 120ms ease;
    }
    .cap-inline-chip:hover { background: var(--bg-active); }
    .cap-inline-chip.is-neutral { color: var(--text-muted); }
    .cap-inline-chip.is-neutral:hover { background: var(--bg-hover); color: var(--text-primary); }

    .model-effort-btn {
      height: 32px;
      padding: 0 10px;
      border-radius: 999px;
      border: none;
      background: transparent;
      color: var(--text-primary);
      font-size: 12.5px;
      font-weight: 600;
      font-family: var(--mb-font-sans);
      display: inline-flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
      max-width: 260px;
      transition: background 120ms ease;
    }
    .model-effort-btn:hover { background: var(--bg-hover); }
    .model-effort-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .model-effort-tier { font-weight: 500; color: var(--text-muted); flex-shrink: 0; }

    .send-circle-btn {
      width: 34px; height: 34px;
      border-radius: 999px;
      border: none;
      background: #10B981;
      color: #FFFFFF;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      flex-shrink: 0;
      transition: background 140ms ease, opacity 140ms ease, transform 90ms ease;
    }
    .send-circle-btn:hover:not(:disabled) { background: #059669; }
    .send-circle-btn:active:not(:disabled) { transform: scale(0.95); }
    .send-circle-btn.is-empty { opacity: 0.36; }
    .send-circle-btn.is-stopping { background: #111827; color: #FFFFFF; opacity: 1; }
    [data-theme="dark"] .send-circle-btn.is-stopping { background: #F4F4F6; color: #111827; }

    .floating-popover {
      position: absolute;
      bottom: calc(100% + 10px);
      z-index: 90;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      box-shadow: var(--shadow-popover);
      padding: 6px;
      max-height: min(340px, 44vh);
      overflow-y: auto;
      display: none;
      flex-direction: column;
      gap: 2px;
      animation: popIn 130ms cubic-bezier(0.22, 1, 0.36, 1);
    }
    .floating-popover.is-open { display: flex; }
    .chat-stage.is-empty .floating-popover.pop-down-on-hero {
      bottom: auto;
      top: calc(100% + 8px);
    }
    @keyframes popIn {
      from { opacity: 0; transform: translateY(4px) scale(0.985); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }
    .pop-cap { left: 10px; width: 248px; }
    .pop-skills { left: 52px; width: 288px; }
    .pop-model { right: 10px; width: 316px; padding: 10px; gap: 10px; }

    .pop-row {
      width: 100%;
      height: 36px;
      padding: 0 10px;
      border-radius: 10px;
      border: none;
      background: transparent;
      color: var(--text-primary);
      font-size: 13px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      cursor: pointer;
      text-align: left;
      flex-shrink: 0;
      transition: background 110ms ease;
    }
    .pop-row:hover, .pop-row.is-kbd-active { background: var(--bg-hover); }
    .pop-row.is-checked { color: var(--accent-primary); }
    .pop-row-left { display: inline-flex; align-items: center; gap: 10px; min-width: 0; }
    .pop-row-left span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .pop-check { color: var(--accent-live); opacity: 0; flex-shrink: 0; }
    .pop-row.is-checked .pop-check { opacity: 1; }
    .pop-sep { height: 1px; background: var(--border-subtle); margin: 4px 8px; flex-shrink: 0; }
    .pop-label {
      font-size: 11px;
      font-weight: 600;
      color: var(--text-faint);
      padding: 2px 6px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .starters-row {
      display: none;
      flex-wrap: wrap;
      justify-content: center;
      gap: 8px;
      margin-top: 18px;
      max-width: 700px;
    }
    .chat-stage.is-empty .starters-row { display: flex; }
    .starter-chip {
      height: 32px;
      padding: 0 13px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-secondary);
      font-size: 12.5px;
      font-family: var(--mb-font-sans);
      cursor: pointer;
      transition: border-color 120ms ease, background 120ms ease, color 120ms ease;
    }
    .starter-chip:hover {
      border-color: var(--border-hover);
      background: var(--bg-surface-subtle);
      color: var(--text-primary);
    }

    /* ==============================================================
       CLEAN PAGE LAYOUTS (Models, Library, Create)
       ============================================================== */
    .page-scroll { flex: 1; overflow-y: auto; padding: 12px 32px 48px; }
    .page-inner { max-width: 920px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }
    .page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
    .page-title { margin: 0; font-size: 22px; font-weight: 650; letter-spacing: -0.02em; color: var(--text-primary); }
    .page-sub { margin: 4px 0 0; font-size: 13px; color: var(--text-muted); }

    .hw-hero-card {
      padding: 18px 20px;
      border-radius: 16px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }
    .hw-hero-left { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
    .hw-hero-kicker { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-muted); }
    .hw-hero-title { font-size: 15.5px; font-weight: 650; color: var(--text-primary); letter-spacing: -0.01em; }
    .hw-hero-tip { font-size: 12.5px; color: var(--text-muted); line-height: 1.45; }
    .hw-hero-actions { display: flex; align-items: center; gap: 8px; flex-shrink: 0; flex-wrap: wrap; }

    .list-surface {
      border: 1px solid var(--border);
      border-radius: 14px;
      background: var(--bg-surface);
      overflow: hidden;
    }
    .tier-row {
      padding: 14px 18px;
      border-bottom: 1px solid var(--border-subtle);
      display: flex;
      flex-direction: column;
      gap: 10px;
      transition: background 110ms ease;
    }
    .tier-row:last-child { border-bottom: none; }
    .tier-row:hover { background: var(--bg-surface-subtle); }
    .tier-row.is-recommended { background: rgba(16, 185, 129, 0.035); }
    .tier-row-main { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
    .tier-info { flex: 1; min-width: 220px; }
    .tier-name-line { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .tier-name { font-size: 14px; font-weight: 600; color: var(--text-primary); }
    .tier-desc { font-size: 12.5px; color: var(--text-muted); margin-top: 2px; line-height: 1.45; }
    .tier-specs {
      display: flex; align-items: center; gap: 14px;
      font-size: 12px; font-family: var(--mb-font-mono); color: var(--text-muted); white-space: nowrap;
    }
    .tier-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
    .tier-cli-drawer {
      display: none; align-items: center; gap: 8px;
      padding: 8px 10px; border-radius: 9px;
      background: var(--bg-code); border: 1px solid var(--border-subtle);
    }
    .tier-cli-drawer.is-open { display: flex; }
    .tier-cli-code {
      flex: 1; min-width: 0; font-family: var(--mb-font-mono); font-size: 11.5px;
      color: var(--text-secondary); overflow-x: auto; white-space: nowrap;
    }

    .footprint-strip {
      display: flex; flex-wrap: wrap; gap: 8px 16px;
      padding: 12px 16px; border-radius: 12px;
      background: var(--bg-surface-subtle); font-size: 12px; color: var(--text-muted);
    }
    .footprint-strip strong { color: var(--text-secondary); font-weight: 600; }

    /* Clean Disclosure Details (No Ugly Native Triangle Marker) */
    .mb-details {
      border: 1px solid var(--border);
      border-radius: 13px;
      padding: 12px 16px;
      background: var(--bg-surface);
    }
    .mb-details-summary {
      list-style: none;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      font-weight: 500;
      color: var(--text-secondary);
      user-select: none;
    }
    .mb-details-summary::-webkit-details-marker { display: none; }
    .mb-details-chev {
      color: var(--text-muted);
      transition: transform 160ms ease;
      flex-shrink: 0;
    }
    .mb-details[open] .mb-details-chev { transform: rotate(90deg); }

    .skill-row {
      padding: 15px 18px; border-bottom: 1px solid var(--border-subtle);
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
    }
    .skill-row:last-child { border-bottom: none; }
    .skill-row-left { flex: 1; min-width: 0; }
    .skill-title-line { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .skill-name { font-size: 14px; font-weight: 600; color: var(--text-primary); }
    .skill-desc { font-size: 12.5px; color: var(--text-muted); margin-top: 3px; line-height: 1.45; }
    .skill-row-right { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }

    .kb-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .kb-row {
      padding: 14px 18px; border-bottom: 1px solid var(--border-subtle);
      display: flex; align-items: flex-start; justify-content: space-between; gap: 14px;
    }
    .kb-row:last-child { border-bottom: none; }
    .kb-title { font-size: 14px; font-weight: 600; color: var(--text-primary); }
    .kb-snippet { font-size: 12.5px; color: var(--text-muted); margin-top: 4px; line-height: 1.5; }

    .create-stage {
      min-height: 300px;
      border-radius: 16px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 12px;
      padding: 20px;
      overflow: hidden;
      position: relative;
    }
    .create-stage img { max-width: 100%; max-height: 440px; border-radius: 12px; }
    .create-stage iframe { width: 100%; height: 420px; border: none; border-radius: 10px; background: #fff; }
    .create-empty { text-align: center; color: var(--text-muted); font-size: 13px; max-width: 380px; line-height: 1.6; }
    .create-result-bar { display: flex; align-items: center; justify-content: flex-end; gap: 8px; width: 100%; }

    /* ==============================================================
       RIGHT SLIDE-OVER DRAWERS (Inspector & Live Code Preview)
       ============================================================== */
    .side-drawer {
      width: 0;
      flex-shrink: 0;
      border-left: 1px solid transparent;
      background: var(--bg-sidebar);
      overflow: hidden;
      display: flex;
      flex-direction: column;
      transition: width 200ms cubic-bezier(0.22, 1, 0.36, 1);
    }
    .side-drawer.is-open { width: 340px; border-left-color: var(--border-subtle); }
    .side-drawer.is-preview.is-open { width: 46%; min-width: 340px; max-width: 680px; }
    .drawer-head {
      height: 50px; padding: 0 14px; border-bottom: 1px solid var(--border-subtle);
      display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-shrink: 0;
    }
    .drawer-title { font-size: 13px; font-weight: 600; color: var(--text-primary); }
    .drawer-body { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 14px; }
    .preview-iframe { width: 100%; height: 100%; border: none; background: #FFFFFF; }
    .stat-block {
      padding: 12px 14px; border-radius: 12px;
      background: var(--bg-surface); border: 1px solid var(--border-subtle);
      display: flex; flex-direction: column; gap: 8px;
    }
    .stat-row { display: flex; align-items: center; justify-content: space-between; font-size: 12px; color: var(--text-muted); }
    .stat-val { font-family: var(--mb-font-mono); color: var(--text-primary); font-weight: 600; }

    /* ==============================================================
       CLEAN MODALS (Settings, New Skill, New Note, Cmd+K Palette)
       ============================================================== */
    .modal-backdrop {
      position: fixed; inset: 0; z-index: 200;
      background: var(--bg-overlay); backdrop-filter: blur(4px);
      display: none; align-items: center; justify-content: center; padding: 20px;
    }
    .modal-backdrop.is-open { display: flex; }
    .modal-card {
      width: 100%; max-width: 520px; max-height: 86vh;
      border-radius: 18px; background: var(--bg-surface);
      border: 1px solid var(--border); box-shadow: var(--shadow-modal);
      display: flex; flex-direction: column; overflow: hidden;
      animation: popIn 150ms cubic-bezier(0.22, 1, 0.36, 1);
    }
    .modal-card.is-wide { max-width: 720px; height: 540px; }
    .modal-head {
      height: 52px; padding: 0 18px; border-bottom: 1px solid var(--border-subtle);
      display: flex; align-items: center; justify-content: space-between; flex-shrink: 0;
    }
    .modal-title { font-size: 15px; font-weight: 650; color: var(--text-primary); }
    .modal-body { padding: 18px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; }
    .modal-foot {
      padding: 12px 18px; border-top: 1px solid var(--border-subtle);
      display: flex; justify-content: flex-end; gap: 8px; flex-shrink: 0;
    }

    .settings-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: 184px minmax(0, 1fr); }
    .settings-nav {
      padding: 10px; background: var(--bg-sidebar); border-right: 1px solid var(--border-subtle);
      display: flex; flex-direction: column; gap: 2px;
    }
    .settings-panel { padding: 20px 22px; overflow-y: auto; display: none; flex-direction: column; gap: 16px; }
    .settings-panel.is-active { display: flex; }
    .setting-row {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
      padding-bottom: 14px; border-bottom: 1px solid var(--border-subtle);
    }
    .setting-row:last-child { border-bottom: none; padding-bottom: 0; }
    .setting-label { font-size: 13.5px; font-weight: 600; color: var(--text-primary); }
    .setting-hint { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
    .field-group { display: flex; flex-direction: column; gap: 6px; }
    .field-label { font-size: 12px; font-weight: 600; color: var(--text-secondary); }

    .cmdk-card {
      width: 100%; max-width: 540px; border-radius: 16px;
      background: var(--bg-surface); border: 1px solid var(--border);
      box-shadow: var(--shadow-modal); overflow: hidden; align-self: flex-start; margin-top: 10vh;
    }
    .cmdk-input-wrap {
      display: flex; align-items: center; gap: 10px;
      padding: 12px 16px; border-bottom: 1px solid var(--border-subtle);
    }
    .cmdk-input {
      flex: 1; border: none; outline: none; background: transparent;
      color: var(--text-primary); font-size: 14.5px; font-family: var(--mb-font-sans);
    }
    .cmdk-list { max-height: 320px; overflow-y: auto; padding: 6px; display: flex; flex-direction: column; gap: 2px; }

    @media (max-width: 980px) {
      .side-drawer.is-open, .side-drawer.is-preview.is-open {
        position: absolute; right: 0; top: 0; bottom: 0; z-index: 80;
        width: min(360px, 88vw); min-width: 0; box-shadow: var(--shadow-modal);
      }
    }
    @media (max-width: 820px) {
      .sidebar { position: fixed; inset: 0 auto 0 0; z-index: 120; box-shadow: var(--shadow-modal); }
      .app-shell:not(.sidebar-collapsed) .sidebar-backdrop { display: block; }
      .sb-mobile-close { display: inline-flex; }
      #api-scope-seg { width: 100%; display: flex; }
      #api-scope-seg .mb-seg-btn { flex: 1 1 auto; text-align: center; }
      .page-scroll { padding: 12px 16px 40px; }
      .settings-grid { grid-template-columns: 1fr; }
      .settings-nav { flex-direction: row; overflow-x: auto; border-right: none; border-bottom: 1px solid var(--border-subtle); }
    }

    /* ==============================================================
       Studio 2.1 Refinement Layer · modelbank.ai Swiss Monochrome + Live Emerald
       Additive only: brand-exact zinc ink scale, #E4E4E7 hairlines, calmer
       focus rings, tactile press feedback, reduced-motion & native chrome.
       ============================================================== */
    html:not([data-theme="dark"]) {
      --bg-sidebar: #FAFAFA;
      --bg-surface-subtle: #FAFAFA;
      --bg-surface-muted: #F4F4F5;
      --bg-code: #FAFAFA;
      --bg-user-bubble: #F4F4F5;
      --bg-hover: rgba(9, 9, 11, 0.045);
      --text-primary: #09090B;
      --text-secondary: #3F3F46;
      --text-muted: #71717A;
      --text-faint: #A1A1AA;
      --border: #E4E4E7;
      --border-subtle: #EFEFF1;
      --border-hover: #D4D4D8;
    }
    :root {
      --mb-ink-2: #52525B;
      --mb-ease-out: cubic-bezier(0.22, 1, 0.36, 1);
      --mb-ring: 0 0 0 3px rgba(16, 185, 129, 0.22);
    }
    html[data-theme="dark"] {
      color-scheme: dark;
      --bg-canvas: #09090B;
      --bg-sidebar: #0F0F11;
      --border: rgba(255, 255, 255, 0.085);
      --border-subtle: rgba(255, 255, 255, 0.05);
      --mb-ring: 0 0 0 3px rgba(52, 211, 153, 0.26);
    }
    html { text-rendering: optimizeLegibility; font-kerning: normal; }
    body { letter-spacing: -0.003em; }
    ::selection { background: rgba(16, 185, 129, 0.22); }
    * { scrollbar-width: thin; scrollbar-color: rgba(113, 113, 122, 0.30) transparent; }
    .brand-ver, .mb-badge-mono, .api-url-code, #ctx-meter { font-variant-numeric: tabular-nums; }

    .mb-btn, .mb-icon-btn, .nav-item, .pop-row, .starter-chip, .mb-seg-btn, .mb-dd-trigger, .mb-dd-opt,
    .send-circle-btn, .plus-btn, .model-effort-btn, .mb-switch {
      transition: background-color 140ms var(--mb-ease-out), border-color 140ms var(--mb-ease-out),
        color 140ms var(--mb-ease-out), box-shadow 180ms var(--mb-ease-out), transform 120ms var(--mb-ease-out),
        opacity 140ms ease;
    }
    .mb-btn:active:not(:disabled), .mb-icon-btn:active, .plus-btn:active, .starter-chip:active,
    .send-circle-btn:active:not(:disabled), .model-effort-btn:active { transform: scale(0.97); }
    .mb-btn-primary { background: #09090B; border-color: #09090B; }
    .mb-btn-primary:hover:not(:disabled) { background: #27272A; border-color: #27272A; }
    .mb-btn-emerald:hover:not(:disabled) { background: #059669; border-color: #059669; }
    [data-theme="dark"] .mb-btn-primary { background: #10B981; border-color: #10B981; }
    [data-theme="dark"] .mb-btn-primary:hover:not(:disabled),
    [data-theme="dark"] .mb-btn-emerald:hover:not(:disabled) { background: #34D399; border-color: #34D399; }
    .mb-btn-ghost:hover:not(:disabled) { background: var(--bg-hover); border-color: var(--border-hover); color: var(--text-primary); }
    .mb-btn-subtle:hover:not(:disabled), .mb-icon-btn:hover { background: var(--bg-hover); color: var(--text-primary); }
    .mb-dd-trigger:hover { border-color: var(--border-hover); }
    .mb-input:focus, .mb-textarea-field:focus { border-color: var(--border-strong); box-shadow: var(--mb-ring); background: var(--bg-surface); }
    .mb-input::placeholder, .mb-textarea-field::placeholder, .cmdk-input::placeholder { color: var(--text-faint); }
    .composer-pill:focus-within { box-shadow: var(--shadow-composer), var(--mb-ring); }
    .starter-chip:hover { box-shadow: var(--shadow-xs); }
    .nav-item.is-active svg { color: var(--accent-primary); }
    .mb-toast { background: #09090B; border: 1px solid rgba(255, 255, 255, 0.08); }
    [data-theme="dark"] .mb-toast { background: #18181B; }
    .mb-btn:focus-visible, .mb-icon-btn:focus-visible, .mb-switch:focus-visible, .mb-seg-btn:focus-visible,
    .mb-dd-trigger:focus-visible, .mb-dd-opt:focus-visible, .nav-item:focus-visible, .pop-row:focus-visible,
    .plus-btn:focus-visible, .send-circle-btn:focus-visible, .starter-chip:focus-visible, .model-effort-btn:focus-visible,
    .brand-link:focus-visible {
      outline: none; box-shadow: 0 0 0 2px var(--bg-canvas), 0 0 0 4px var(--accent-live);
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.01ms !important; animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important; scroll-behavior: auto !important;
      }
    }
    @media (display-mode: standalone), (display-mode: minimal-ui) {
      html, body { overscroll-behavior: none; }
      .sidebar { user-select: none; -webkit-user-select: none; }
    }
  </style>
</head>
<body>
  <div id="app-shell" class="app-shell">
    <div id="sidebar-backdrop" class="sidebar-backdrop" aria-hidden="true"></div>

    <!-- ============================================================
         LEFT SIDEBAR (Calm 4-Destination Desktop Rail)
         ============================================================ -->
    <aside class="sidebar" aria-label="Navigation">
      <div class="sb-head">
        <button id="brand-home-btn" type="button" class="brand-link">
          <svg width="26" height="26" viewBox="0 0 100 100" fill="none" aria-hidden="true">
            <rect x="2" y="2" width="96" height="96" rx="23" fill="#0B0C0E" stroke="rgba(255,255,255,0.14)" stroke-width="2"/>
            <path d="M23 24H31.5L50 42.5L68.5 24H77L50 51L23 24Z" fill="#FFFFFF"/>
            <path d="M21 29L50 58L79 29V76.5H73.4V42.4L50 65.8L26.6 42.4V76.5H21V29Z" fill="#FFFFFF"/>
            <path d="M31.6 55.2L37.4 61V76.5H31.6V55.2Z" fill="#FFFFFF"/>
            <path d="M68.4 55.2V76.5H62.6V61L68.4 55.2Z" fill="#FFFFFF"/>
            <circle cx="85" cy="85" r="5.6" fill="#16C964"/>
          </svg>
          <span class="brand-name">ModelBank<span class="brand-dot">.</span></span>
          <span class="brand-ver">v__MODELBANK_VERSION__</span>
        </button>
        <div class="sb-head-actions">
          <button id="cmdk-open-btn" type="button" class="mb-icon-btn" title="Search (⌘K)" aria-label="Search">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.35-4.35"/></svg>
          </button>
          <button id="sidebar-mobile-close" type="button" class="mb-icon-btn sb-mobile-close" aria-label="Close Sidebar"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
        </div>
      </div>

      <nav class="sb-nav">
        <button type="button" class="nav-item is-active" data-nav="chat" id="nav-new-chat">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>
          <span data-i18n="nav_new_chat">新对话</span>
        </button>
        <button type="button" class="nav-item" data-nav="models" id="nav-models">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>
          <span data-i18n="nav_models">模型</span>
        </button>
        <button type="button" class="nav-item" data-nav="api" id="nav-api">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/></svg>
          <span data-i18n="nav_api">API 服务</span>
          <span id="nav-api-dot" class="nav-live-dot" title="API Ready"></span>
        </button>
        <button type="button" class="nav-item" data-nav="library" id="nav-library">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>
          <span data-i18n="nav_library">技能与记忆</span>
        </button>
        <button type="button" class="nav-item" data-nav="create" id="nav-create">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2Z"/></svg>
          <span data-i18n="nav_create">创作工坊</span>
        </button>
      </nav>

      <div class="sb-section-label">
        <span data-i18n="sb_recents">最近对话</span>
      </div>
      <div id="recent-chats-list" class="sb-recents"></div>

      <div class="sb-foot">
        <button id="sb-status-btn" type="button" class="sb-status-btn" title="Engine & Hardware Status">
          <span id="sb-status-dot" class="mb-dot mb-dot-slate"></span>
          <span id="sb-status-label" class="sb-status-text" data-i18n="status_detecting">探测硬件中…</span>
        </button>
        <div class="sb-foot-actions">
          <button id="theme-toggle-btn" type="button" class="mb-icon-btn" title="Toggle Theme" aria-label="Theme">
            <svg id="theme-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
          </button>
          <button id="lang-toggle-btn" type="button" class="mb-icon-btn" style="font-size:11.5px;font-weight:600;" title="Switch Language">EN</button>
          <button id="settings-open-btn" type="button" class="mb-icon-btn" title="Settings" aria-label="Settings">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/></svg>
          </button>
        </div>
      </div>
    </aside>

    <!-- ============================================================
         MAIN WORKSPACE
         ============================================================ -->
    <main class="workspace">
      <header class="topbar">
        <div class="topbar-left">
          <button id="sidebar-toggle-btn" type="button" class="mb-icon-btn" title="Toggle Sidebar" aria-label="Toggle Sidebar">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18"/></svg>
          </button>
          <span id="topbar-chat-title" class="topbar-chat-title"></span>
        </div>
        <div class="topbar-right">
          <div id="ctx-meter" class="ctx-meter" title="Estimated Context Window">
            <span id="ctx-meter-label">0 / 128k</span>
            <svg class="ctx-ring" viewBox="0 0 20 20" aria-hidden="true">
              <circle class="ctx-ring-bg" cx="10" cy="10" r="7.5"/>
              <circle id="ctx-ring-fg" class="ctx-ring-fg" cx="10" cy="10" r="7.5" stroke-dasharray="47.12" stroke-dashoffset="47.12"/>
            </svg>
          </div>
          <button id="inspector-toggle-btn" type="button" class="mb-icon-btn" title="System Inspector" aria-label="Inspector">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M15 3v18"/></svg>
          </button>
        </div>
      </header>

      <div class="workspace-body">
        <!-- ==================== VIEW 1: CHAT ==================== -->
        <section id="view-chat" class="view-pane is-active" aria-label="Chat">
          <div id="chat-stage" class="chat-stage is-empty">
            <div class="hero-header">
              <div class="hero-row">
                <svg width="40" height="40" viewBox="0 0 100 100" fill="none" aria-hidden="true">
                  <rect x="2" y="2" width="96" height="96" rx="23" fill="#0B0C0E" stroke="rgba(255,255,255,0.14)" stroke-width="2"/>
                  <path d="M23 24H31.5L50 42.5L68.5 24H77L50 51L23 24Z" fill="#FFFFFF"/>
                  <path d="M21 29L50 58L79 29V76.5H73.4V42.4L50 65.8L26.6 42.4V76.5H21V29Z" fill="#FFFFFF"/>
                  <path d="M31.6 55.2L37.4 61V76.5H31.6V55.2Z" fill="#FFFFFF"/>
                  <path d="M68.4 55.2V76.5H62.6V61L68.4 55.2Z" fill="#FFFFFF"/>
                  <circle cx="85" cy="85" r="5.6" fill="#16C964"/>
                </svg>
                <h1 class="hero-title" data-i18n="hero_title">今天想一起构建什么？</h1>
              </div>
            </div>

            <div id="chat-scroll" class="chat-scroll">
              <div id="chat-thread" class="chat-thread"></div>
            </div>

            <!-- Floating Composer Pill -->
            <div class="composer-dock">
              <div id="composer-pill" class="composer-pill">
                <div id="attach-strip" class="attach-strip"></div>
                <textarea id="chat-input" class="composer-input" rows="2" data-i18n-ph="composer_ph" placeholder="输入任何问题，或拖入图片、代码…"></textarea>
                <input id="image-file-input" type="file" accept="image/*" style="display:none;" />

                <div class="composer-bar">
                  <div class="composer-left">
                    <button id="cap-plus-btn" type="button" class="plus-btn" title="Tools & Capabilities" aria-label="Capabilities">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>
                    </button>
                    <div id="active-cap-chips" style="display:flex;align-items:center;gap:2px;flex-wrap:wrap;"></div>
                  </div>
                  <div class="composer-right">
                    <button id="model-effort-btn" type="button" class="model-effort-btn" title="Model & Reasoning Effort">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#10B981" stroke-width="2.2" stroke-linejoin="round"><polygon points="12 2 21 7 21 17 12 22 3 17 3 7 12 2"/></svg>
                      <span id="active-model-label" class="model-effort-name">Qwen4-35B-A3B-ModelBank</span>
                      <span id="active-effort-label" class="model-effort-tier">High</span>
                    </button>
                    <button id="send-btn" type="button" class="send-circle-btn is-empty" title="Send" aria-label="Send">
                      <svg id="send-btn-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5"/><path d="M5 12l7-7 7 7"/></svg>
                    </button>
                  </div>
                </div>

                <!-- Floating + Capability Menu -->
                <div id="cap-popover" class="floating-popover pop-cap pop-down-on-hero" role="menu">
                  <button type="button" class="pop-row" id="cap-add-photo">
                    <span class="pop-row-left">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>
                      <span data-i18n="cap_attach">上传图片与文件 (≤ 8 MB)</span>
                    </span>
                  </button>
                  <div class="pop-sep"></div>
                  <button type="button" class="pop-row is-checked" data-cap="web">
                    <span class="pop-row-left">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10Z"/></svg>
                      <span data-i18n="cap_web">实时联网搜索</span>
                    </span>
                    <svg class="pop-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                  </button>
                  <button type="button" class="pop-row is-checked" data-cap="multiExpert">
                    <span class="pop-row-left">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2Z"/></svg>
                      <span data-i18n="cap_multi">多专家协同</span>
                    </span>
                    <svg class="pop-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                  </button>
                  <button type="button" class="pop-row is-checked" data-cap="vault">
                    <span class="pop-row-left">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/></svg>
                      <span data-i18n="cap_vault">本地知识记忆</span>
                    </span>
                    <svg class="pop-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                  </button>
                  <button type="button" class="pop-row" id="cap-open-skills">
                    <span class="pop-row-left">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>
                      <span data-i18n="cap_skills">热插拔技能卡带</span>
                    </span>
                    <span id="cap-skills-badge" class="mb-badge mb-badge-slate">0</span>
                  </button>
                  <div class="pop-sep"></div>
                  <button type="button" class="pop-row" data-cap="airGap">
                    <span class="pop-row-left">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
                      <span data-i18n="cap_airgap">离线内网模式</span>
                    </span>
                    <svg class="pop-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                  </button>
                </div>

                <!-- Quick Skills Popover -->
                <div id="skills-popover" class="floating-popover pop-skills pop-down-on-hero">
                  <div class="pop-label" data-i18n="quick_skills_title">热插拔技能 (xhigh 自动隔离)</div>
                  <div id="quick-skills-list" style="display:flex;flex-direction:column;gap:2px;"></div>
                  <div class="pop-sep"></div>
                  <button type="button" class="pop-row" id="manage-skills-link">
                    <span class="pop-row-left"><span data-i18n="manage_skills">管理全部技能与卡带 →</span></span>
                  </button>
                </div>

                <!-- Unified Model + Effort Popover -->
                <div id="model-popover" class="floating-popover pop-model pop-down-on-hero">
                  <div>
                    <div class="pop-label" data-i18n="pop_effort_label">思考深度</div>
                    <div class="mb-segmented" style="width:100%;margin-top:4px;" id="effort-seg">
                      <button type="button" class="mb-seg-btn" style="flex:1;" data-effort="off">Off</button>
                      <button type="button" class="mb-seg-btn" style="flex:1;" data-effort="low">Low</button>
                      <button type="button" class="mb-seg-btn is-active" style="flex:1;" data-effort="high">High</button>
                      <button type="button" class="mb-seg-btn" style="flex:1;" data-effort="xhigh">XHigh</button>
                    </div>
                  </div>
                  <div class="pop-sep" style="margin:0;"></div>
                  <div>
                    <div class="pop-label" data-i18n="pop_model_label">模型选择</div>
                    <div id="discovered-models-list" style="display:flex;flex-direction:column;gap:2px;margin-top:4px;max-height:170px;overflow-y:auto;"></div>
                  </div>
                </div>
              </div>
            </div>

            <!-- Whisper-Quiet Starter Prompts -->
            <div id="starters-row" class="starters-row"></div>
          </div>
        </section>

        <!-- ==================== VIEW 2: MODELS ==================== -->
        <section id="view-models" class="view-pane" aria-label="Models">
          <div class="page-scroll">
            <div class="page-inner">
              <div class="page-head">
                <div>
                  <h1 class="page-title" data-i18n="models_title">模型与硬件</h1>
                  <p class="page-sub" data-i18n="models_sub">自动适配本机 GPU / 统一内存 / Cloud TPU，一键启动最合适档位。</p>
                </div>
                <div class="mb-segmented" id="models-filter-seg">
                  <button type="button" class="mb-seg-btn is-active" data-mfilter="rec" data-i18n="mf_rec">本机推荐</button>
                  <button type="button" class="mb-seg-btn" data-mfilter="all" data-i18n="mf_all">全部档位</button>
                  <button type="button" class="mb-seg-btn" data-mfilter="gguf">GGUF</button>
                  <button type="button" class="mb-seg-btn" data-mfilter="strata">Strata v3</button>
                  <button type="button" class="mb-seg-btn" data-mfilter="server">vLLM / TPU</button>
                </div>
              </div>

              <div class="hw-hero-card">
                <div class="hw-hero-left">
                  <div class="hw-hero-kicker">
                    <span id="rt-status-pill" class="mb-badge mb-badge-slate" data-i18n="rt_idle">待机</span>
                    <span id="hw-device-summary" data-i18n="hw_detecting">正在探测硬件…</span>
                  </div>
                  <div id="hw-headline" class="hw-hero-title">Qwen4-35B-A3B-ModelBank · Auto-Fit</div>
                  <div id="hw-tip-line" class="hw-hero-tip"></div>
                </div>
                <div class="hw-hero-actions">
                  <button id="hw-refresh-btn" type="button" class="mb-icon-btn" title="Re-detect Hardware" aria-label="Re-detect">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
                  </button>
                  <button id="rt-launch-auto-btn" type="button" class="mb-btn mb-btn-emerald">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>
                    <span data-i18n="rt_launch_btn">一键启动最优档</span>
                  </button>
                  <button id="rt-stop-btn" type="button" class="mb-btn mb-btn-danger" style="display:none;" data-i18n="rt_stop_btn">停止引擎</button>
                </div>
              </div>
              <div id="rt-feedback-msg" style="font-size:12.5px;color:var(--text-muted);display:none;"></div>

              <div id="hw-tiers-grid" class="list-surface"></div>

              <details class="mb-details">
                <summary class="mb-details-summary">
                  <svg class="mb-details-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="9 18 15 12 9 6"/></svg>
                  <span data-i18n="custom_model_summary">使用本地模型文件 (.gguf / .strata) 启动</span>
                </summary>
                <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;">
                  <input id="rt-model-path-input" class="mb-input mb-input-mono" style="flex:1;min-width:240px;" type="text" data-i18n-ph="model_path_ph" placeholder="/path/to/Qwen4-35B-A3B-ModelBank-UD-Q4_K_XL.gguf" />
                  <button id="rt-launch-custom-btn" type="button" class="mb-btn mb-btn-primary" data-i18n="rt_launch_custom">启动该文件</button>
                </div>
              </details>

              <div class="footprint-strip">
                <span><strong>Strata v3</strong> 15.3–28.1 GB</span>
                <span><strong>Dynamic GGUF</strong> ~25–38 GB (+ 0.9 GB Vision mmproj)</span>
                <span><strong>Official FP8</strong> ~60.2 GB</span>
                <span><strong>Standalone BF16</strong> ~113.7 GB</span>
              </div>
            </div>
          </div>
        </section>

        <!-- ==================== VIEW 2.5: EXTERNAL API & CONNECT ==================== -->
        <section id="view-api" class="view-pane" aria-label="API Server">
          <div class="page-scroll">
            <div class="page-inner">
              <div class="page-head">
                <div>
                  <h1 class="page-title" data-i18n="api_title">API 服务与外部接入</h1>
                  <p class="page-sub" data-i18n="api_sub">一键开放 OpenAI Chat / Responses / Anthropic Messages 三协议接口，无缝接入 OpenCode、Codex CLI、Claude Code 与 Cursor。</p>
                </div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <button id="api-test-btn" type="button" class="mb-btn mb-btn-ghost" data-i18n="api_test_btn">测试连通性</button>
                  <button id="api-power-btn" type="button" class="mb-btn mb-btn-emerald" data-i18n="api_power_on">API 运行中</button>
                </div>
              </div>

              <div class="hw-hero-card" style="flex-direction:column;align-items:stretch;gap:10px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
                  <div class="hw-hero-kicker" style="flex-wrap:wrap;">
                    <span id="api-live-badge" class="mb-badge mb-badge-emerald">LIVE</span>
                    <span class="mb-badge mb-badge-slate mb-badge-mono">/v1/chat/completions</span>
                    <span class="mb-badge mb-badge-slate mb-badge-mono">/v1/responses</span>
                    <span class="mb-badge mb-badge-slate mb-badge-mono">/v1/messages</span>
                  </div>
                  <span id="api-calls-count" class="mb-badge mb-badge-slate mb-badge-mono">0 reqs</span>
                </div>

                <div class="api-url-row">
                  <div style="min-width:0;flex:1;">
                    <div style="font-size:11px;color:var(--text-faint);font-weight:600;margin-bottom:2px;" data-i18n="api_primary_url_lbl">外部调用 Base URL</div>
                    <div id="api-primary-url" class="api-url-code">http://127.0.0.1:8089/v1</div>
                  </div>
                  <button id="api-copy-url-btn" type="button" class="mb-btn mb-btn-ghost mb-btn-sm" data-i18n="copy_btn">复制</button>
                </div>

                <div id="api-alt-urls" class="api-sub-urls"></div>
                <div id="api-test-result" style="font-size:12.5px;color:var(--accent-primary);display:none;"></div>
              </div>

              <div class="list-surface">
                <div class="api-cfg-row">
                  <div style="flex:1;min-width:220px;">
                    <div class="setting-label" data-i18n="api_scope_lbl">谁可以调用此 API？</div>
                    <div id="api-scope-hint" class="setting-hint" data-i18n="api_scope_local_hint">仅限本机应用访问（127.0.0.1），零外网暴露。</div>
                  </div>
                  <div class="mb-segmented" id="api-scope-seg">
                    <button type="button" class="mb-seg-btn is-active" data-apiscope="local" data-i18n="scope_local">仅本机</button>
                    <button type="button" class="mb-seg-btn" data-apiscope="lan" data-i18n="scope_lan">局域网</button>
                    <button type="button" class="mb-seg-btn" data-apiscope="cloudflare" data-i18n="scope_cf">Cloudflare 穿透</button>
                    <button type="button" class="mb-seg-btn" data-apiscope="tailscale">Tailscale</button>
                  </div>
                </div>

                <div class="api-cfg-row">
                  <div style="flex:1;min-width:200px;">
                    <div class="setting-label" data-i18n="api_port_lbl">独立 API 端口</div>
                    <div class="setting-hint" data-i18n="api_port_hint">留空或 0 复用本机端口；局域网/穿透建议使用 8080</div>
                  </div>
                  <input id="api-port-input" class="mb-input mb-input-mono" style="width:124px;text-align:center;" type="number" min="0" max="65535" placeholder="8080" />
                </div>

                <div class="api-cfg-row">
                  <div style="flex:1;min-width:200px;">
                    <div class="setting-label" data-i18n="api_cors_lbl">允许浏览器跨域 (CORS)</div>
                    <div class="setting-hint" data-i18n="api_cors_hint">开启后允许 Open WebUI、Cherry Studio、LobeChat 等浏览器客户端直连</div>
                  </div>
                  <button id="api-cors-switch" type="button" class="mb-switch" role="switch" aria-checked="false" aria-label="CORS"></button>
                </div>

                <div class="api-cfg-row">
                  <div style="min-width:190px;">
                    <div class="setting-label" data-i18n="api_key_lbl">API 密钥鉴权 (Bearer / x-api-key)</div>
                    <div class="setting-hint" data-i18n="api_key_hint">开放局域网或公网穿透时会自动生成并开启密钥保护</div>
                  </div>
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;max-width:100%;">
                    <button id="api-key-switch" type="button" class="mb-switch" role="switch" aria-checked="false" aria-label="Require API Key"></button>
                    <div class="api-key-pill">
                      <span id="api-key-display">sk-mb-••••••••</span>
                      <button id="api-key-eye-btn" type="button" class="mb-icon-btn" style="width:26px;height:26px;" title="Show / Hide" aria-label="Show Key">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>
                      </button>
                      <button id="api-key-copy-btn" type="button" class="mb-icon-btn" style="width:26px;height:26px;" title="Copy Key" aria-label="Copy Key">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                      </button>
                      <button id="api-key-rotate-btn" type="button" class="mb-icon-btn" style="width:26px;height:26px;" title="Rotate Key" aria-label="Rotate Key">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
                      </button>
                    </div>
                  </div>
                </div>

                <div class="api-cfg-row" style="background:var(--bg-surface-subtle);padding:12px 18px;">
                  <div id="api-apply-hint" class="setting-hint" style="margin:0;" data-i18n="api_apply_hint">修改配置后点击应用，热切换端口无需重启 Studio。</div>
                  <button id="api-apply-btn" type="button" class="mb-btn mb-btn-primary" data-i18n="api_apply_btn">应用并生效</button>
                </div>
              </div>

              <div class="api-connect-card">
                <div class="api-connect-head">
                  <div>
                    <div class="setting-label" data-i18n="api_connect_title">一键接入外部工具与 Agent</div>
                    <div class="setting-hint" data-i18n="api_connect_sub">自动填入当前实时地址、模型与密钥，复制即可直接运行</div>
                  </div>
                  <div class="mb-segmented" id="api-client-seg">
                    <button type="button" class="mb-seg-btn is-active" data-apiclient="opencode">OpenCode</button>
                    <button type="button" class="mb-seg-btn" data-apiclient="codex">Codex CLI</button>
                    <button type="button" class="mb-seg-btn" data-apiclient="claudecode">Claude Code</button>
                    <button type="button" class="mb-seg-btn" data-apiclient="cursor">Cursor / Cline</button>
                    <button type="button" class="mb-seg-btn" data-apiclient="hermes">Hermes / OpenClaw</button>
                    <button type="button" class="mb-seg-btn" data-apiclient="sdk">Python / curl</button>
                  </div>
                </div>

                <div class="code-block" style="margin:0;">
                  <div class="code-block-head" style="height:auto;min-height:38px;padding:6px 10px 6px 12px;gap:8px;flex-wrap:wrap;">
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;">
                      <span id="api-client-proto" class="mb-badge mb-badge-emerald">chat + tools</span>
                      <span id="api-client-path" style="font-family:var(--mb-font-mono);font-size:11.5px;color:var(--text-muted);">~/.config/opencode/opencode.json</span>
                    </div>
                    <button id="api-copy-snippet-btn" type="button" class="mb-btn mb-btn-ghost mb-btn-sm" data-i18n="api_copy_cfg">复制配置</button>
                  </div>
                  <pre><code id="api-snippet-code"></code></pre>
                </div>
                <div id="api-client-note" class="setting-hint" style="margin:0;"></div>
              </div>

              <details class="mb-details">
                <summary class="mb-details-summary">
                  <svg class="mb-details-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="9 18 15 12 9 6"/></svg>
                  <span data-i18n="api_recent_summary">最近外部 API 调用记录</span>
                </summary>
                <div id="api-recent-calls" style="margin-top:10px;"></div>
              </details>
            </div>
          </div>
        </section>

        <!-- ==================== VIEW 3: LIBRARY (SKILLS + KNOWLEDGE) ==================== -->
        <section id="view-library" class="view-pane" aria-label="Library">
          <div class="page-scroll">
            <div class="page-inner">
              <div class="page-head">
                <div>
                  <h1 class="page-title" data-i18n="lib_title">技能与记忆</h1>
                  <p class="page-sub" data-i18n="lib_sub">热插拔专精技能卡带（xhigh 深度思考自动隔离）与本地永久知识胶囊。</p>
                </div>
                <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                  <div class="mb-segmented" id="lib-tab-seg">
                    <button type="button" class="mb-seg-btn is-active" data-libtab="skills" data-i18n="lib_tab_skills">技能卡带</button>
                    <button type="button" class="mb-seg-btn" data-libtab="knowledge" data-i18n="lib_tab_kb">本地知识库</button>
                  </div>
                  <button id="open-skill-modal-btn" type="button" class="mb-btn mb-btn-primary" data-i18n="add_skill_btn">+ 新增技能</button>
                  <button id="open-kb-modal-btn" type="button" class="mb-btn mb-btn-primary" style="display:none;" data-i18n="add_kb_btn">+ 新增记忆</button>
                </div>
              </div>

              <div id="lib-panel-skills">
                <div id="skills-cartridges-grid" class="list-surface"></div>
              </div>

              <div id="lib-panel-knowledge" style="display:none;flex-direction:column;gap:14px;">
                <div class="kb-toolbar">
                  <input id="kb-search-input" class="mb-input" style="flex:1;min-width:200px;" type="search" data-i18n-ph="kb_search_ph" placeholder="检索本地知识库…" />
                  <button id="kb-export-btn" type="button" class="mb-btn mb-btn-ghost" data-i18n="kb_export">导出胶囊</button>
                  <button id="kb-cli-restore-btn" type="button" class="mb-btn mb-btn-ghost" data-i18n="kb_cli_restore">复制导入命令</button>
                </div>
                <div id="kb-list" class="list-surface"></div>
              </div>
            </div>
          </div>
        </section>

        <!-- ==================== VIEW 4: CREATE (MULTIMODAL STUDIO) ==================== -->
        <section id="view-create" class="view-pane" aria-label="Create">
          <div class="page-scroll">
            <div class="page-inner">
              <div class="page-head">
                <div>
                  <h1 class="page-title" data-i18n="create_title">创作工坊</h1>
                  <p class="page-sub" data-i18n="create_sub">全模态图像、动态视频与 3D 交互场景一键生成与实时预览。</p>
                </div>
                <div class="mb-segmented" id="create-mode-seg">
                  <button type="button" class="mb-seg-btn is-active" data-cmode="image" data-i18n="cm_image">图像</button>
                  <button type="button" class="mb-seg-btn" data-cmode="video" data-i18n="cm_video">视频</button>
                  <button type="button" class="mb-seg-btn" data-cmode="3d" data-i18n="cm_3d">3D / 动画</button>
                </div>
              </div>

              <div class="composer-pill" style="box-shadow:var(--shadow-card);">
                <textarea id="create-prompt-input" class="composer-input" rows="2" data-i18n-ph="exp_desc_placeholder" placeholder="描述你想生成的画面、动态分镜或 Three.js 3D 交互场景…"></textarea>
                <div class="composer-bar">
                  <div class="composer-left">
                    <span id="create-worker-badge" class="mb-badge mb-badge-emerald" data-i18n="create_native_badge">内置原生合成</span>
                  </div>
                  <div class="composer-right">
                    <button id="create-run-btn" type="button" class="mb-btn mb-btn-emerald" data-i18n="create_run_btn">开始生成</button>
                  </div>
                </div>
              </div>

              <div id="create-stage" class="create-stage">
                <div class="create-empty" data-i18n="create_empty">输入创意描述并点击“开始生成”，结果将在此实时呈现，支持下载保存或带入对话继续精修。</div>
              </div>
            </div>
          </div>
        </section>

        <!-- ==================== RIGHT SLIDE-OVER: INSPECTOR ==================== -->
        <aside id="inspector-drawer" class="side-drawer" aria-label="Inspector">
          <div class="drawer-head">
            <span class="drawer-title" data-i18n="inspector_title">系统监视器</span>
            <button id="inspector-close-btn" type="button" class="mb-icon-btn" aria-label="Close"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
          </div>
          <div class="drawer-body">
            <div class="stat-block">
              <div class="stat-row"><span data-i18n="ins_mode">联网模式</span><span id="ins-mode-val" class="stat-val">--</span></div>
              <div class="stat-row"><span data-i18n="ins_ramdisk">Tier-0 缓存</span><span id="ins-ramdisk-val" class="stat-val">--</span></div>
              <div class="stat-row"><span data-i18n="ins_backends">在线节点</span><span id="ins-nodes-val" class="stat-val">--</span></div>
              <div class="stat-row"><span data-i18n="ins_kb">知识条目</span><span id="ins-kb-val" class="stat-val">--</span></div>
            </div>
            <div class="stat-block">
              <div class="stat-row"><span data-i18n="ins_ram">主机可用内存</span><span id="ins-ram-val" class="stat-val">--%</span></div>
              <div class="mb-gauge-track"><div id="ins-ram-bar" class="mb-gauge-fill" style="width:0%;"></div></div>
              <div class="stat-row" style="margin-top:4px;"><span data-i18n="ins_ssd">磁盘剩余空间</span><span id="ins-ssd-val" class="stat-val">-- GB</span></div>
              <div class="mb-gauge-track"><div id="ins-ssd-bar" class="mb-gauge-fill" style="width:0%;"></div></div>
            </div>
            <div class="stat-block">
              <div class="stat-row"><span data-i18n="ins_audit">最近审计事件</span></div>
              <div id="ins-audit-list" style="display:flex;flex-direction:column;gap:6px;font-size:11.5px;color:var(--text-muted);font-family:var(--mb-font-mono);"></div>
            </div>
          </div>
        </aside>

        <!-- ==================== RIGHT SLIDE-OVER: LIVE CODE PREVIEW ==================== -->
        <aside id="preview-drawer" class="side-drawer is-preview" aria-label="Live Preview">
          <div class="drawer-head">
            <span class="drawer-title" data-i18n="preview_title">实时交互预览</span>
            <button id="preview-close-btn" type="button" class="mb-icon-btn" aria-label="Close"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
          </div>
          <iframe id="preview-iframe" class="preview-iframe" sandbox="allow-scripts" referrerpolicy="no-referrer" title="Artifact Preview"></iframe>
        </aside>
      </div>
    </main>
  </div>

  <!-- ============================================================
       MODAL 1: CLEAN 2-PANE SETTINGS
       ============================================================ -->
  <div id="settings-modal" class="modal-backdrop" role="dialog" aria-modal="true" aria-label="Settings">
    <div class="modal-card is-wide">
      <div class="modal-head">
        <span class="modal-title" data-i18n="settings_title">设置</span>
        <button type="button" class="mb-icon-btn modal-close-btn" data-close="settings-modal" aria-label="Close"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
      </div>
      <div class="settings-grid">
        <div class="settings-nav" id="settings-nav">
          <button type="button" class="nav-item is-active" data-stab="general">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>
            <span data-i18n="stab_general">通用与外观</span>
          </button>
          <button type="button" class="nav-item" data-stab="backends">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><line x1="6" y1="6.5" x2="6.01" y2="6.5"/><line x1="6" y1="17.5" x2="6.01" y2="17.5"/></svg>
            <span data-i18n="stab_backends">后端与安全</span>
          </button>
          <button type="button" class="nav-item" data-stab="about">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
            <span data-i18n="stab_about">关于 ModelBank</span>
          </button>
        </div>

        <div id="sp-general" class="settings-panel is-active">
          <div class="setting-row">
            <div>
              <div class="setting-label" data-i18n="set_theme">外观主题</div>
              <div class="setting-hint" data-i18n="set_theme_hint">切换明亮瑞士极简或纯黑暗夜模式</div>
            </div>
            <div class="mb-segmented" id="set-theme-seg">
              <button type="button" class="mb-seg-btn is-active" data-set-theme="light" data-i18n="theme_light">浅色</button>
              <button type="button" class="mb-seg-btn" data-set-theme="dark" data-i18n="theme_dark">深色</button>
            </div>
          </div>
          <div class="setting-row">
            <div>
              <div class="setting-label" data-i18n="set_lang">界面语言</div>
              <div class="setting-hint">简体中文 / English</div>
            </div>
            <div class="mb-segmented" id="set-lang-seg">
              <button type="button" class="mb-seg-btn is-active" data-set-lang="zh">中文</button>
              <button type="button" class="mb-seg-btn" data-set-lang="en">English</button>
            </div>
          </div>
          <div class="setting-row">
            <div>
              <div class="setting-label" data-i18n="set_net_mode">联网策略</div>
              <div class="setting-hint" data-i18n="set_net_hint">无感联网自动脱敏并落盘审计，或切换纯内网</div>
            </div>
            <div class="mb-dd align-right" id="dd-mode" style="width:196px;">
              <input type="hidden" id="set-mode-select" value="silent_audited" />
              <button type="button" class="mb-dd-trigger" aria-haspopup="listbox" aria-expanded="false">
                <span class="mb-dd-val" data-dd-label>无感联网 + 审计</span>
                <svg class="mb-dd-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
              </button>
              <div class="mb-dd-menu" role="listbox">
                <button type="button" class="mb-dd-opt is-selected" role="option" aria-selected="true" data-dd-val="silent_audited">
                  <span><span data-i18n="mode_silent">无感联网 + 审计</span><span class="mb-dd-opt-sub" data-i18n="mode_silent_sub">默认推荐 · 零打扰自动脱敏</span></span>
                  <svg class="mb-dd-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                </button>
                <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="hybrid_badge">
                  <span><span data-i18n="mode_badge">联网角标提示</span><span class="mb-dd-opt-sub" data-i18n="mode_badge_sub">触发联网时展示来源角标</span></span>
                  <svg class="mb-dd-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                </button>
                <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="offline_only">
                  <span><span data-i18n="mode_offline">纯离线内网</span><span class="mb-dd-opt-sub" data-i18n="mode_offline_sub">彻底阻断外网，仅用本地权重</span></span>
                  <svg class="mb-dd-check" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                </button>
              </div>
            </div>
          </div>
        </div>

        <div id="sp-backends" class="settings-panel">
          <div class="field-group">
            <label class="field-label" for="admin-api-key-input" data-i18n="set_admin_key">管理员密钥 (仅保存在当前会话 sessionStorage)</label>
            <div style="display:flex;gap:8px;">
              <input id="admin-api-key-input" class="mb-input mb-input-mono" type="password" placeholder="Optional X-ModelBank-Admin-Key" />
              <button id="save-admin-key-btn" type="button" class="mb-btn mb-btn-primary" data-i18n="save_btn">保存</button>
            </div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="set_cluster_nodes">热插拔推理节点 (Local / GPU / Cloud TPU)</div>
            <div id="settings-nodes-list" class="list-surface"></div>
          </div>
          <div class="field-group">
            <div class="field-label" data-i18n="set_add_node">连接远程推理节点</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
              <input id="node-id-input" class="mb-input mb-input-mono" style="width:116px;" placeholder="tpu-node" />
              <input id="node-url-input" class="mb-input mb-input-mono" style="flex:1;min-width:165px;" placeholder="http://127.0.0.1:8000" />
              <div class="mb-dd is-up align-right" id="dd-node-type" style="width:116px;">
                <input type="hidden" id="node-type-select" value="vllm" />
                <button type="button" class="mb-dd-trigger" aria-haspopup="listbox" aria-expanded="false">
                  <span class="mb-dd-val mb-input-mono" data-dd-label>vllm</span>
                  <svg class="mb-dd-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
                </button>
                <div class="mb-dd-menu" role="listbox">
                  <button type="button" class="mb-dd-opt is-selected" role="option" aria-selected="true" data-dd-val="vllm"><span>vllm</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                  <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="llama.cpp"><span>llama.cpp</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                  <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="strata"><span>strata</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                  <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="custom"><span>custom</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                </div>
              </div>
              <button id="add-node-btn" type="button" class="mb-btn mb-btn-primary" data-i18n="add_btn">添加</button>
            </div>
          </div>
        </div>

        <div id="sp-about" class="settings-panel">
          <div style="display:flex;align-items:center;gap:12px;">
            <svg width="38" height="38" viewBox="0 0 100 100" fill="none" aria-hidden="true">
              <rect x="2" y="2" width="96" height="96" rx="23" fill="#0B0C0E" stroke="rgba(255,255,255,0.14)" stroke-width="2"/>
              <path d="M23 24H31.5L50 42.5L68.5 24H77L50 51L23 24Z" fill="#FFFFFF"/>
              <path d="M21 29L50 58L79 29V76.5H73.4V42.4L50 65.8L26.6 42.4V76.5H21V29Z" fill="#FFFFFF"/>
              <path d="M31.6 55.2L37.4 61V76.5H31.6V55.2Z" fill="#FFFFFF"/>
              <path d="M68.4 55.2V76.5H62.6V61L68.4 55.2Z" fill="#FFFFFF"/>
              <circle cx="85" cy="85" r="5.6" fill="#16C964"/>
            </svg>
            <div>
              <div style="font-size:15px;font-weight:700;">ModelBank<span class="brand-dot">.</span> Engine &amp; Studio</div>
              <div style="font-size:12px;color:var(--text-muted);">v__MODELBANK_VERSION__ · Apache-2.0 Open Source · Zero External Dependencies</div>
            </div>
          </div>
          <p style="margin:0;font-size:13px;color:var(--text-secondary);line-height:1.65;" data-i18n="about_desc">
            专为 Qwen4-35B-A3B-ModelBank 打造的跨平台桌面推理引擎：零依赖极速启动、4G/8G/12G 显卡与 Apple Silicon / Ryzen AI Max+ / Cloud TPU 全平台自适应、WebGuard 防投毒实时联网、以及 xhigh 隔离的热插拔技能卡带系统。
          </p>
          <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12.5px;">
            <a href="https://modelbank.ai" target="_blank" rel="noopener noreferrer" style="color:var(--accent-primary);">modelbank.ai</a>
            <a href="https://huggingface.co/ModelBank" target="_blank" rel="noopener noreferrer" style="color:var(--accent-primary);">Hugging Face</a>
            <a href="https://github.com/modelbank-ai/modelbank" target="_blank" rel="noopener noreferrer" style="color:var(--accent-primary);">GitHub</a>
            <a href="https://x.com/MaxChinaMax" target="_blank" rel="noopener noreferrer" style="color:var(--accent-primary);">@MaxChinaMax</a>
            <span style="color:var(--text-muted);">modelbankai@gmail.com</span>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- ============================================================
       MODAL 2: INSTALL NEW SKILL CARTRIDGE
       ============================================================ -->
  <div id="skill-modal" class="modal-backdrop" role="dialog" aria-modal="true" aria-label="New Skill Cartridge">
    <div class="modal-card">
      <div class="modal-head">
        <span class="modal-title" data-i18n="skill_modal_title">新增技能卡带</span>
        <button type="button" class="mb-icon-btn modal-close-btn" data-close="skill-modal" aria-label="Close"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
      </div>
      <form id="skill-install-form" class="modal-body">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          <div class="field-group">
            <label class="field-label" for="sk-id-input">Skill ID</label>
            <input id="sk-id-input" class="mb-input mb-input-mono" placeholder="rust-expert" required />
          </div>
          <div class="field-group">
            <label class="field-label" for="sk-name-input" data-i18n="sk_name_lbl">显示名称</label>
            <input id="sk-name-input" class="mb-input" data-i18n-ph="skills_name_placeholder" placeholder="例如：Rust 系统编程专精" />
          </div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          <div class="field-group">
            <label class="field-label" for="sk-fmt-input" data-i18n="sk_fmt_lbl">卡带格式</label>
            <div class="mb-dd" id="dd-sk-fmt" style="width:100%;">
              <input type="hidden" id="sk-fmt-input" value="harness" />
              <button type="button" class="mb-dd-trigger" aria-haspopup="listbox" aria-expanded="false">
                <span class="mb-dd-val mb-input-mono" data-dd-label>harness</span>
                <svg class="mb-dd-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
              </button>
              <div class="mb-dd-menu" role="listbox">
                <button type="button" class="mb-dd-opt is-selected" role="option" aria-selected="true" data-dd-val="harness"><span>harness</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="vllm_lora"><span>vllm_lora</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="gguf_lora"><span>gguf_lora</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
                <button type="button" class="mb-dd-opt" role="option" aria-selected="false" data-dd-val="peft_dir"><span>peft_dir</span><svg class="mb-dd-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg></button>
              </div>
            </div>
          </div>
          <div class="field-group">
            <label class="field-label" for="sk-ref-input" data-i18n="sk_ref_lbl">LoRA 名称或路径</label>
            <input id="sk-ref-input" class="mb-input mb-input-mono" placeholder="可选：adapter 名称/路径" />
          </div>
        </div>
        <div id="sk-lora-id-wrap" class="field-group" style="display:none;">
          <label class="field-label" for="sk-lora-id-input">llama.cpp LoRA Index ID</label>
          <input id="sk-lora-id-input" class="mb-input mb-input-mono" type="number" min="0" max="1024" value="0" />
        </div>
        <div class="field-group">
          <label class="field-label" for="sk-kw-input" data-i18n="sk_kw_lbl">触发关键词（逗号分隔）</label>
          <input id="sk-kw-input" class="mb-input" placeholder="rust, cargo, async" />
        </div>
        <div class="field-group">
          <label class="field-label" for="sk-prompt-input" data-i18n="sk_prompt_lbl">专精系统提示词（默认隔离 xhigh）</label>
          <textarea id="sk-prompt-input" class="mb-textarea-field" rows="3" placeholder="可选：命中该技能时注入的专家指令…"></textarea>
        </div>
        <div id="skill-form-msg" style="font-size:12px;color:var(--text-muted);"></div>
        <div class="modal-foot" style="padding:12px 0 0;border-top:1px solid var(--border-subtle);">
          <button type="button" class="mb-btn mb-btn-ghost modal-close-btn" data-close="skill-modal" data-i18n="cancel_btn">取消</button>
          <button type="submit" class="mb-btn mb-btn-primary" data-i18n="skills_install_btn">安装卡带</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ============================================================
       MODAL 3: ADD KNOWLEDGE NOTE
       ============================================================ -->
  <div id="kb-modal" class="modal-backdrop" role="dialog" aria-modal="true" aria-label="Add Knowledge Note">
    <div class="modal-card">
      <div class="modal-head">
        <span class="modal-title" data-i18n="kb_modal_title">新增本地知识记忆</span>
        <button type="button" class="mb-icon-btn modal-close-btn" data-close="kb-modal" aria-label="Close"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
      </div>
      <form id="kb-add-form" class="modal-body">
        <div class="field-group">
          <label class="field-label" for="kb-title-input" data-i18n="kb_title_lbl">标题</label>
          <input id="kb-title-input" class="mb-input" data-i18n-ph="kb_title_placeholder" placeholder="例如：项目 API 规范与部署约定" required />
        </div>
        <div class="field-group">
          <label class="field-label" for="kb-content-input" data-i18n="kb_content_lbl">内容</label>
          <textarea id="kb-content-input" class="mb-textarea-field" rows="5" data-i18n-ph="kb_content_placeholder" placeholder="输入希望模型永久记住的知识、代码规范或领域资料…" required></textarea>
        </div>
        <div class="modal-foot" style="padding:12px 0 0;border-top:1px solid var(--border-subtle);">
          <button type="button" class="mb-btn mb-btn-ghost modal-close-btn" data-close="kb-modal" data-i18n="cancel_btn">取消</button>
          <button type="submit" class="mb-btn mb-btn-primary" data-i18n="save_btn">保存</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ============================================================
       MODAL 4: CMD+K COMMAND PALETTE
       ============================================================ -->
  <div id="cmdk-modal" class="modal-backdrop" role="dialog" aria-modal="true" aria-label="Command Palette">
    <div class="cmdk-card">
      <div class="cmdk-input-wrap">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:var(--text-muted);"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.35-4.35"/></svg>
        <input id="cmdk-input" class="cmdk-input" data-i18n-ph="cmdk_ph" placeholder="搜索对话、模型、技能或快捷操作…" />
        <span class="mb-badge mb-badge-slate mb-badge-mono">ESC</span>
      </div>
      <div id="cmdk-list" class="cmdk-list"></div>
    </div>
  </div>

  <div id="mb-toast" class="mb-toast" role="status" aria-live="polite"></div>

  <script>
    (function () {
      "use strict";

      var DEFAULT_MODEL = __DEFAULT_MODEL_JSON__;
      var MAX_IMAGE_BYTES = 8 * 1024 * 1024;
      var STORAGE_CHATS_KEY = "mb_studio2_chats_v1";
      var STORAGE_PREFS_KEY = "mb_studio2_prefs_v1";
      var ADMIN_KEY_SESSION = "mb_studio_admin_key";
      var SAFE_IMAGE_MIME_RE = /^image\/(png|jpeg|webp|gif|svg\+xml)$/i;

      var I18N = {
        zh: {
          nav_new_chat: "新对话",
          nav_models: "模型",
          nav_api: "API 服务",
          nav_library: "技能与记忆",
          nav_create: "创作工坊",
          api_title: "API 服务与外部接入",
          api_sub: "一键开放 OpenAI Chat / Responses / Anthropic Messages 三协议接口，无缝接入 OpenCode、Codex CLI、Claude Code 与 Cursor。",
          api_test_btn: "测试连通性",
          api_power_on: "暂停外部 API",
          api_power_off: "开启外部 API",
          api_primary_url_lbl: "外部调用 Base URL",
          api_scope_lbl: "谁可以调用此 API？",
          api_scope_local_hint: "仅限本机应用访问（127.0.0.1），零外网暴露。",
          scope_local: "仅本机",
          scope_lan: "局域网",
          scope_cf: "Cloudflare 穿透",
          api_port_lbl: "独立 API 端口",
          api_port_hint: "留空或 0 复用本机端口；局域网/穿透建议使用 8080",
          api_cors_lbl: "允许浏览器跨域 (CORS)",
          api_cors_hint: "开启后允许 Open WebUI、Cherry Studio、LobeChat 等浏览器客户端直连",
          api_key_lbl: "API 密钥鉴权 (Bearer / x-api-key)",
          api_key_hint: "开放局域网或公网穿透时会自动生成并开启密钥保护",
          api_apply_hint: "修改配置后点击应用，热切换端口无需重启 Studio。",
          api_apply_btn: "应用并生效",
          api_connect_title: "一键接入外部工具与 Agent",
          api_connect_sub: "自动填入当前实时地址、模型与密钥，复制即可直接运行",
          api_copy_cfg: "复制配置",
          api_recent_summary: "最近外部 API 调用记录",
          sb_recents: "最近对话",
          status_detecting: "探测硬件中…",
          hw_detecting: "正在探测硬件…",
          rt_idle: "待机",
          rt_live: "运行中",
          rt_starting: "启动中",
          rt_exited: "已退出",
          hero_title: "今天想一起构建什么？",
          composer_ph: "输入任何问题，或拖入图片、代码…",
          cap_attach: "上传图片与文件 (≤ 8 MB)",
          cap_web: "实时联网搜索",
          cap_multi: "多专家协同",
          cap_vault: "本地知识记忆",
          cap_skills: "热插拔技能卡带",
          cap_airgap: "离线内网模式",
          chip_web: "联网",
          chip_multi: "多专家",
          chip_skills: "技能",
          chip_airgap: "离线",
          quick_skills_title: "热插拔技能 (xhigh 自动隔离)",
          manage_skills: "管理全部技能与卡带 →",
          pop_effort_label: "思考深度",
          pop_model_label: "模型选择",
          models_title: "模型与硬件",
          models_sub: "自动适配本机 GPU / 统一内存 / Cloud TPU，一键启动最合适档位。",
          mf_rec: "本机推荐",
          mf_all: "全部档位",
          rt_launch_btn: "一键启动最优档",
          rt_stop_btn: "停止引擎",
          custom_model_summary: "使用本地模型文件 (.gguf / .strata) 启动",
          model_path_ph: "/path/to/Qwen4-35B-A3B-ModelBank-UD-Q4_K_XL.gguf",
          rt_launch_custom: "启动该文件",
          lib_title: "技能与记忆",
          lib_sub: "热插拔专精技能卡带（xhigh 深度思考自动隔离）与本地永久知识胶囊。",
          lib_tab_skills: "技能卡带",
          lib_tab_kb: "本地知识库",
          add_skill_btn: "+ 新增技能",
          add_kb_btn: "+ 新增记忆",
          kb_search_ph: "检索本地知识库…",
          kb_export: "导出胶囊",
          kb_cli_restore: "复制导入命令",
          create_title: "创作工坊",
          create_sub: "全模态图像、动态视频与 3D 交互场景一键生成与实时预览。",
          cm_image: "图像",
          cm_video: "视频",
          cm_3d: "3D / 动画",
          create_native_badge: "内置原生合成",
          create_ext_badge: "已接入外部专家",
          exp_desc_placeholder: "描述你想生成的画面、动态分镜或 Three.js 3D 交互场景…",
          create_run_btn: "开始生成",
          create_empty: "输入创意描述并点击“开始生成”，结果将在此实时呈现，支持下载保存或带入对话继续精修。",
          create_download: "下载作品",
          create_refine: "带入对话精修",
          inspector_title: "系统监视器",
          ins_mode: "联网模式",
          ins_ramdisk: "Tier-0 缓存",
          ins_backends: "在线节点",
          ins_kb: "知识条目",
          ins_ram: "主机可用内存",
          ins_ssd: "磁盘剩余空间",
          ins_audit: "最近审计事件",
          ins_no_events: "暂无审计事件",
          preview_title: "实时交互预览",
          settings_title: "设置",
          stab_general: "通用与外观",
          stab_backends: "后端与安全",
          stab_about: "关于 ModelBank",
          set_theme: "外观主题",
          set_theme_hint: "切换明亮瑞士极简或纯黑暗夜模式",
          theme_light: "浅色",
          theme_dark: "深色",
          set_lang: "界面语言",
          set_net_mode: "联网策略",
          set_net_hint: "无感联网自动脱敏并落盘审计，或切换纯内网",
          mode_silent: "无感联网 + 审计",
          mode_silent_sub: "默认推荐 · 零打扰自动脱敏",
          mode_badge: "联网角标提示",
          mode_badge_sub: "触发联网时展示来源角标",
          mode_offline: "纯离线内网",
          mode_offline_sub: "彻底阻断外网，仅用本地权重",
          set_admin_key: "管理员密钥 (仅保存在当前会话 sessionStorage)",
          set_cluster_nodes: "热插拔推理节点 (Local / GPU / Cloud TPU)",
          set_add_node: "连接远程推理节点",
          save_btn: "保存",
          add_btn: "添加",
          cancel_btn: "取消",
          about_desc: "专为 Qwen4-35B-A3B-ModelBank 打造的跨平台桌面推理引擎：零依赖极速启动、4G/8G/12G 显卡与 Apple Silicon / Ryzen AI Max+ / Cloud TPU 全平台自适应、WebGuard 防投毒实时联网、以及 xhigh 隔离的热插拔技能卡带系统。",
          skill_modal_title: "新增技能卡带",
          sk_name_lbl: "显示名称",
          skills_name_placeholder: "例如：Rust 系统编程专精",
          sk_fmt_lbl: "卡带格式",
          sk_ref_lbl: "LoRA 名称或路径",
          sk_kw_lbl: "触发关键词（逗号分隔）",
          sk_prompt_lbl: "专精系统提示词（默认隔离 xhigh）",
          skills_install_btn: "安装卡带",
          skills_xhigh_iso: "xhigh 隔离保护",
          kb_modal_title: "新增本地知识记忆",
          kb_title_lbl: "标题",
          kb_title_placeholder: "例如：项目 API 规范与部署约定",
          kb_content_lbl: "内容",
          kb_content_placeholder: "输入希望模型永久记住的知识、代码规范或领域资料…",
          cmdk_ph: "搜索对话、模型、技能或快捷操作…",
          cmdk_toggle_theme: "切换深色 / 浅色主题",
          fit_optimal: "最佳匹配",
          fit_good: "流畅可跑",
          fit_tight: "紧凑可跑",
          fit_incompatible: "需更高显存",
          launch_btn: "启动",
          copy_btn: "复制",
          regen_btn: "重新生成",
          copied_msg: "已复制到剪贴板",
          preview_btn: "预览",
          thinking_label: "深度思考过程",
          img_omitted: "[已上传图片]",
          starters: [
            "用 Three.js 写一个可交互发光晶体",
            "联网检索最新开源 MoE 推理优化",
            "设计一个高并发 Python 异步队列",
            "对比 Apple Metal 与 Cloud TPU v6e"
          ]
        },
        en: {
          nav_new_chat: "New chat",
          nav_models: "Models",
          nav_api: "API Server",
          nav_library: "Library",
          nav_create: "Create",
          api_title: "API Server & Connect",
          api_sub: "Expose OpenAI Chat, Responses, and Anthropic Messages APIs for OpenCode, Codex CLI, Claude Code, Cursor, and external agents.",
          api_test_btn: "Test API",
          api_power_on: "Pause External API",
          api_power_off: "Enable External API",
          api_primary_url_lbl: "External Base URL",
          api_scope_lbl: "Who can access this API?",
          api_scope_local_hint: "Local computer only (127.0.0.1) — safe for local tools.",
          scope_local: "This PC",
          scope_lan: "Local Network",
          scope_cf: "Cloudflare Tunnel",
          api_port_lbl: "Dedicated API Port",
          api_port_hint: "0 shares Studio port; LAN/tunnel recommends 8080",
          api_cors_lbl: "Allow Browser CORS",
          api_cors_hint: "Allows browser-based clients like Open WebUI, LobeChat, and Cherry Studio to connect",
          api_key_lbl: "API Key Auth (Bearer / x-api-key)",
          api_key_hint: "Automatically generated & enabled when opening beyond localhost",
          api_apply_hint: "Hot-applies listener & tunnel changes without restarting Studio.",
          api_apply_btn: "Apply & Bind",
          api_connect_title: "Connect External Tools & Agents",
          api_connect_sub: "Pre-filled with your live URL, active model, and API key",
          api_copy_cfg: "Copy Config",
          api_recent_summary: "Recent External API Calls",
          sb_recents: "Recents",
          status_detecting: "Detecting…",
          hw_detecting: "Detecting hardware…",
          rt_idle: "Idle",
          rt_live: "Live",
          rt_starting: "Starting",
          rt_exited: "Exited",
          hero_title: "What's on your mind today?",
          composer_ph: "Ask anything, or drop images and code…",
          cap_attach: "Add photos & files (≤ 8 MB)",
          cap_web: "Web search",
          cap_multi: "Multi-Expert",
          cap_vault: "Memory vault",
          cap_skills: "Skills",
          cap_airgap: "Offline air-gap",
          chip_web: "Search",
          chip_multi: "Multi-Expert",
          chip_skills: "Skills",
          chip_airgap: "Offline",
          quick_skills_title: "Skill Cartridges (xhigh Isolated)",
          manage_skills: "Manage all skills & cartridges →",
          pop_effort_label: "Reasoning Effort",
          pop_model_label: "Model",
          models_title: "Models & Hardware",
          models_sub: "Auto-fits your GPU, Unified Memory, or Cloud TPU for instant 1-click local launch.",
          mf_rec: "Recommended",
          mf_all: "All Tiers",
          rt_launch_btn: "Start Recommended",
          rt_stop_btn: "Stop Engine",
          custom_model_summary: "Launch with a local .gguf / .strata file",
          model_path_ph: "/path/to/Qwen4-35B-A3B-ModelBank-UD-Q4_K_XL.gguf",
          rt_launch_custom: "Launch File",
          lib_title: "Library",
          lib_sub: "Hot-swappable Skill Cartridges (xhigh isolated) and persistent local Knowledge Capsules.",
          lib_tab_skills: "Skills",
          lib_tab_kb: "Knowledge",
          add_skill_btn: "+ New Skill",
          add_kb_btn: "+ Add Note",
          kb_search_ph: "Search local knowledge…",
          kb_export: "Export Capsule",
          kb_cli_restore: "Copy Restore CLI",
          create_title: "Create",
          create_sub: "Generate images, motion scenes, and interactive 3D visuals with instant live preview.",
          cm_image: "Image",
          cm_video: "Video",
          cm_3d: "3D / Motion",
          create_native_badge: "Native Built-in",
          create_ext_badge: "External Worker Connected",
          exp_desc_placeholder: "Describe an image, motion storyboard, or interactive Three.js 3D scene…",
          create_run_btn: "Generate",
          create_empty: "Describe what you want to create and click Generate. Download results or bring them straight into Chat.",
          create_download: "Download",
          create_refine: "Refine in Chat",
          inspector_title: "Inspector",
          ins_mode: "Network Mode",
          ins_ramdisk: "Tier-0 Cache",
          ins_backends: "Online Nodes",
          ins_kb: "Knowledge Docs",
          ins_ram: "Free Host RAM",
          ins_ssd: "Free Disk Space",
          ins_audit: "Recent Audit Events",
          ins_no_events: "No events yet",
          preview_title: "Live Preview",
          settings_title: "Settings",
          stab_general: "General",
          stab_backends: "Backends & Auth",
          stab_about: "About",
          set_theme: "Appearance",
          set_theme_hint: "Switch between crisp Light and pure Obsidian Dark",
          theme_light: "Light",
          theme_dark: "Dark",
          set_lang: "Language",
          set_net_mode: "Network Policy",
          set_net_hint: "Silent audited web search or strict offline air-gap",
          mode_silent: "Silent Audited",
          mode_silent_sub: "Default · silent web + audit log",
          mode_badge: "Hybrid Badge",
          mode_badge_sub: "Show verified source pill on search",
          mode_offline: "Offline Only",
          mode_offline_sub: "Air-gapped · local weights only",
          set_admin_key: "Admin API Key (stored in sessionStorage only)",
          set_cluster_nodes: "Hot-Plug Backends (Local / GPU / Cloud TPU)",
          set_add_node: "Attach Remote Backend",
          save_btn: "Save",
          add_btn: "Add",
          cancel_btn: "Cancel",
          about_desc: "Cross-platform desktop serving engine built for Qwen4-35B-A3B-ModelBank: zero external dependencies, 4G/8G/12G GPU + Apple Silicon + Ryzen AI Max+ + Cloud TPU auto-tuner, anti-poison WebGuard search, and xhigh-isolated Skill Cartridges.",
          skill_modal_title: "Install Skill Cartridge",
          sk_name_lbl: "Display Name",
          skills_name_placeholder: "e.g. Rust Systems Pro",
          sk_fmt_lbl: "Format",
          sk_ref_lbl: "LoRA Name or Path",
          sk_kw_lbl: "Trigger Keywords (CSV)",
          sk_prompt_lbl: "Specialist System Prompt (xhigh isolated)",
          skills_install_btn: "Install",
          skills_xhigh_iso: "xhigh Protected",
          kb_modal_title: "Add Knowledge Note",
          kb_title_lbl: "Title",
          kb_title_placeholder: "e.g. Project API Conventions",
          kb_content_lbl: "Content",
          kb_content_placeholder: "Enter facts, coding standards, or domain notes to remember permanently…",
          cmdk_ph: "Search chats, models, skills, or actions…",
          cmdk_toggle_theme: "Toggle Light / Dark Mode",
          fit_optimal: "Best Fit",
          fit_good: "Good Fit",
          fit_tight: "Tight",
          fit_incompatible: "Higher VRAM",
          launch_btn: "Launch",
          copy_btn: "Copy",
          regen_btn: "Regenerate",
          copied_msg: "Copied to clipboard",
          preview_btn: "Preview",
          thinking_label: "Reasoning",
          img_omitted: "[Attached image]",
          starters: [
            "Interactive Three.js glowing crystal",
            "Latest open-weight MoE optimizations",
            "Resilient async Python worker queue",
            "Compare Apple Metal vs Cloud TPU v6e"
          ]
        }
      };

      var state = {
        lang: "zh",
        theme: "light",
        activeView: "chat",
        model: DEFAULT_MODEL,
        effort: "high",
        discoveredModels: [],
        chats: [],
        activeChatId: null,
        pendingImage: null,
        streaming: false,
        abortCtrl: null,
        lastAbortAt: 0,
        caps: { web: true, multiExpert: true, vault: true, prefetch: true, airGap: false },
        hardwarePlan: null,
        lastRuntime: null,
        rtStarting: false,
        modelsFilter: "rec",
        skills: [],
        kbDocs: [],
        createMode: "image",
        statusData: null,
        apiData: null,
        apiScopeDraft: "local",
        apiClient: "opencode",
        apiKeyVisible: false,
        lastApiTest: null,
        cmdkItems: [],
        cmdkIndex: 0
      };

      function t(key) {
        var pack = I18N[state.lang] || I18N.zh;
        return pack[key] != null ? pack[key] : (I18N.en[key] || key);
      }

      function showToast(msg) {
        var el = document.getElementById("mb-toast");
        if (!el) return;
        el.textContent = String(msg || "");
        el.classList.add("show");
        clearTimeout(el._timer);
        el._timer = setTimeout(function () { el.classList.remove("show"); }, 2200);
      }

      function copyText(text) {
        if (!text) return;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { showToast(t("copied_msg")); }).catch(function () {});
        }
      }

      function shortModelLabel(id) {
        var s = String(id || DEFAULT_MODEL).trim();
        if (s.indexOf("/") !== -1) s = s.split("/").pop();
        return s || "Qwen4-35B-A3B-ModelBank";
      }

      function getAdminKey() {
        try { return (window.sessionStorage.getItem(ADMIN_KEY_SESSION) || "").trim(); } catch (_e) { return ""; }
      }
      function setAdminKey(val) {
        try {
          var v = String(val || "").trim();
          if (v) window.sessionStorage.setItem(ADMIN_KEY_SESSION, v);
          else window.sessionStorage.removeItem(ADMIN_KEY_SESSION);
        } catch (_e) {}
      }
      function buildApiHeaders(isJson) {
        var h = {};
        if (isJson) h["Content-Type"] = "application/json";
        var ak = getAdminKey();
        if (ak) h["X-ModelBank-Admin-Key"] = ak;
        return h;
      }
      function buildInferenceHeaders(isJson) {
        var h = buildApiHeaders(isJson);
        if (state.apiData && state.apiData.require_api_key && state.apiData.api_key) {
          h["Authorization"] = "Bearer " + state.apiData.api_key;
        }
        return h;
      }
      function handleUnauthorized(resp) {
        if (resp && resp.status === 401) {
          openModal("settings-modal");
          switchSettingsTab("backends");
          showToast(state.lang === "zh" ? "需要管理员密钥，请在设置中填入" : "Admin API Key required — enter it in Settings");
          return true;
        }
        return false;
      }

      /* ==============================================================
         Persistence (Strip large data: images before localStorage!)
         ============================================================== */
      function loadLocalState() {
        try {
          var p = JSON.parse(window.localStorage.getItem(STORAGE_PREFS_KEY) || "{}");
          if (p.lang === "en" || p.lang === "zh") state.lang = p.lang;
          if (p.theme === "dark" || p.theme === "light") state.theme = p.theme;
          if (p.effort && ["off", "low", "high", "xhigh"].indexOf(p.effort) !== -1) state.effort = p.effort;
          if (p.model && typeof p.model === "string") state.model = p.model;
          if (p.caps && typeof p.caps === "object") {
            ["web", "multiExpert", "vault", "prefetch", "airGap"].forEach(function (k) {
              if (typeof p.caps[k] === "boolean") state.caps[k] = p.caps[k];
            });
          }
        } catch (_e) {}
        try {
          var rawChats = JSON.parse(window.localStorage.getItem(STORAGE_CHATS_KEY) || "[]");
          if (Array.isArray(rawChats)) state.chats = rawChats.slice(0, 40);
        } catch (_e) {}
      }

      function savePrefs() {
        try {
          window.localStorage.setItem(STORAGE_PREFS_KEY, JSON.stringify({
            lang: state.lang, theme: state.theme, effort: state.effort, model: state.model, caps: state.caps
          }));
        } catch (_e) {}
      }

      function saveChats() {
        try {
          var safe = state.chats.slice(0, 30).map(function (c) {
            return {
              id: c.id,
              title: c.title,
              updatedAt: c.updatedAt,
              messages: (c.messages || []).map(function (m) {
                var copy = {
                  role: m.role,
                  content: m.content || "",
                  reasoning: m.reasoning || "",
                  meta: m.meta || null,
                  tool_calls: Array.isArray(m.tool_calls) ? m.tool_calls : null,
                  hadImage: !!(m.hadImage || m.image)
                };
                if (m.image && typeof m.image === "string" && !m.image.startsWith("data:")) {
                  copy.image = m.image;
                }
                return copy;
              })
            };
          });
          window.localStorage.setItem(STORAGE_CHATS_KEY, JSON.stringify(safe));
        } catch (_e) {}
      }

      function getActiveChat() {
        if (!state.activeChatId) return null;
        for (var i = 0; i < state.chats.length; i++) {
          if (state.chats[i].id === state.activeChatId) return state.chats[i];
        }
        return null;
      }

      /* ==============================================================
         Theme & Language
         ============================================================== */
      function applyTheme() {
        document.documentElement.setAttribute("data-theme", state.theme);
        var themeMeta = document.getElementById("mb-theme-color");
        if (themeMeta) { themeMeta.setAttribute("content", state.theme === "dark" ? "#09090B" : "#FFFFFF"); }
        var icon = document.getElementById("theme-icon");
        if (icon) {
          icon.innerHTML = state.theme === "dark"
            ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
            : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
        }
        var seg = document.getElementById("set-theme-seg");
        if (seg) {
          Array.prototype.forEach.call(seg.querySelectorAll("[data-set-theme]"), function (b) {
            b.classList.toggle("is-active", b.getAttribute("data-set-theme") === state.theme);
          });
        }
      }

      /* ==============================================================
         Custom Radix/macOS Dropdown Controller (Zero Native <select>)
         ============================================================== */
      var SVG_CLOSE_14 = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';
      var SVG_CLOSE_11 = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';
      var SVG_CHECK_15 = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>';
      var SVG_PLAY_11 = '<svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" stroke="none"><polygon points="6 4 20 12 6 20 6 4"/></svg>';
      var SVG_CHEV_R_13 = '<svg class="think-chev" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>';
      var SVG_THUMB_UP = '<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/></svg>';
      var SVG_THUMB_DOWN = '<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>';

      function closeAllDropdowns(exceptEl) {
        var closedAny = false;
        Array.prototype.forEach.call(document.querySelectorAll(".mb-dd.is-open"), function (dd) {
          if (dd !== exceptEl) {
            dd.classList.remove("is-open");
            var tr = dd.querySelector(".mb-dd-trigger");
            if (tr) tr.setAttribute("aria-expanded", "false");
            closedAny = true;
          }
        });
        return closedAny;
      }

      function syncDropdownDisplay(ddEl, val) {
        if (!ddEl) return;
        var inp = ddEl.querySelector('input[type="hidden"]');
        var lbl = ddEl.querySelector("[data-dd-label]");
        var opts = ddEl.querySelectorAll(".mb-dd-opt");
        var matchedText = "";
        Array.prototype.forEach.call(opts, function (opt) {
          var isSel = opt.getAttribute("data-dd-val") === val;
          opt.classList.toggle("is-selected", isSel);
          opt.setAttribute("aria-selected", isSel ? "true" : "false");
          if (isSel) {
            var firstSpan = opt.querySelector("span > span:first-child") || opt.querySelector("span");
            matchedText = firstSpan ? firstSpan.textContent : val;
          }
        });
        if (inp) inp.value = val;
        if (lbl && matchedText) lbl.textContent = matchedText;
      }

      function wireDropdown(ddId, onChange) {
        var dd = document.getElementById(ddId);
        if (!dd) return;
        var tr = dd.querySelector(".mb-dd-trigger");
        var opts = Array.prototype.slice.call(dd.querySelectorAll(".mb-dd-opt"));
        function openDd(focusOpt) {
          closeAllDropdowns(dd);
          dd.classList.add("is-open");
          if (tr) tr.setAttribute("aria-expanded", "true");
          if (focusOpt && opts.length) {
            var sel = dd.querySelector(".mb-dd-opt.is-selected") || opts[0];
            if (sel) sel.focus();
          }
        }
        if (tr) {
          tr.addEventListener("click", function (ev) {
            ev.stopPropagation();
            if (dd.classList.contains("is-open")) {
              closeAllDropdowns(null);
            } else {
              openDd(false);
            }
          });
          tr.addEventListener("keydown", function (ev) {
            if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
              ev.preventDefault();
              openDd(true);
            }
          });
        }
        opts.forEach(function (opt, idx) {
          opt.addEventListener("click", function (ev) {
            ev.stopPropagation();
            var v = opt.getAttribute("data-dd-val") || "";
            syncDropdownDisplay(dd, v);
            closeAllDropdowns(null);
            if (tr) tr.focus();
            if (onChange) onChange(v);
          });
          opt.addEventListener("keydown", function (ev) {
            if (ev.key === "ArrowDown") {
              ev.preventDefault();
              opts[(idx + 1) % opts.length].focus();
            } else if (ev.key === "ArrowUp") {
              ev.preventDefault();
              opts[(idx - 1 + opts.length) % opts.length].focus();
            } else if (ev.key === "Escape") {
              ev.preventDefault();
              ev.stopPropagation();
              closeAllDropdowns(null);
              if (tr) tr.focus();
            }
          });
        });
      }

      function applyI18n() {
        document.documentElement.lang = state.lang === "zh" ? "zh-CN" : "en";
        var langBtn = document.getElementById("lang-toggle-btn");
        if (langBtn) langBtn.textContent = state.lang === "zh" ? "EN" : "中";
        Array.prototype.forEach.call(document.querySelectorAll("[data-i18n]"), function (el) {
          el.textContent = t(el.getAttribute("data-i18n"));
        });
        Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-ph]"), function (el) {
          el.setAttribute("placeholder", t(el.getAttribute("data-i18n-ph")));
        });
        var seg = document.getElementById("set-lang-seg");
        if (seg) {
          Array.prototype.forEach.call(seg.querySelectorAll("[data-set-lang]"), function (b) {
            b.classList.toggle("is-active", b.getAttribute("data-set-lang") === state.lang);
          });
        }
        var modeHidden = document.getElementById("set-mode-select");
        if (modeHidden) syncDropdownDisplay(document.getElementById("dd-mode"), modeHidden.value || "silent_audited");
        renderStarters();
        renderActiveCapChips();
        if (state.hardwarePlan) renderHardwarePanel(state.hardwarePlan, state.lastRuntime);
        if (state.apiData) renderApiPanel(false);
        renderSkillsList();
        renderKbList();
        updateCreateWorkerBadge();
      }

      /* ==============================================================
         Navigation, Drawers & Modals
         ============================================================== */
      function closeAllPopovers() {
        ["cap-popover", "skills-popover", "model-popover"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el) el.classList.remove("is-open");
        });
        var pb = document.getElementById("cap-plus-btn");
        if (pb) pb.classList.remove("is-open");
      }

      function closePreviewDrawer() {
        var pv = document.getElementById("preview-drawer");
        var ifr = document.getElementById("preview-iframe");
        if (pv) pv.classList.remove("is-open");
        if (ifr) ifr.srcdoc = "";
      }

      function cancelActiveStreamForNav() {
        var ctrl = state.abortCtrl;
        state.abortCtrl = null;
        if (state.streaming) {
          state.lastAbortAt = Date.now();
          state.streaming = false;
          updateSendState();
        }
        if (ctrl) {
          try { ctrl.abort(); } catch (_e) {}
        }
      }

      function switchView(viewName) {
        closeAllPopovers();
        state.activeView = viewName;
        Array.prototype.forEach.call(document.querySelectorAll(".view-pane"), function (el) {
          el.classList.toggle("is-active", el.id === "view-" + viewName);
        });
        Array.prototype.forEach.call(document.querySelectorAll(".sb-nav .nav-item"), function (el) {
          el.classList.toggle("is-active", el.getAttribute("data-nav") === viewName);
        });
        if (window.innerWidth <= 820) {
          document.getElementById("app-shell").classList.add("sidebar-collapsed");
        }
        if (viewName === "models") refreshHardware(false);
        if (viewName === "api") refreshApiStatus();
        if (viewName === "library") { refreshSkills(); refreshKb(); }
        if (viewName === "create") updateCreateWorkerBadge();
      }

      function openModal(id) {
        closeAllPopovers();
        var el = document.getElementById(id);
        if (el) el.classList.add("is-open");
        if (id === "settings-modal") {
          var inp = document.getElementById("admin-api-key-input");
          if (inp) inp.value = getAdminKey();
          refreshStatus();
        }
        if (id === "cmdk-modal") {
          var ci = document.getElementById("cmdk-input");
          if (ci) { ci.value = ""; state.cmdkIndex = 0; renderCmdk(""); setTimeout(function () { ci.focus(); }, 20); }
        }
      }

      function closeModal(id) {
        var el = document.getElementById(id);
        if (el) el.classList.remove("is-open");
      }

      function switchSettingsTab(tab) {
        Array.prototype.forEach.call(document.querySelectorAll("#settings-nav [data-stab]"), function (b) {
          b.classList.toggle("is-active", b.getAttribute("data-stab") === tab);
        });
        Array.prototype.forEach.call(document.querySelectorAll(".settings-panel"), function (p) {
          p.classList.toggle("is-active", p.id === "sp-" + tab);
        });
      }

      function updateContextMeter() {
        var chat = getActiveChat();
        var chars = 0;
        if (chat && Array.isArray(chat.messages)) {
          chat.messages.forEach(function (m) { chars += (m.content || "").length + (m.reasoning || "").length; });
        }
        var estTok = Math.round(chars / 3.6);
        var maxTok = 131072;
        var label = document.getElementById("ctx-meter-label");
        if (label) {
          var curStr = estTok >= 1000 ? (estTok / 1000).toFixed(1) + "k" : String(estTok);
          label.textContent = curStr + " / 128k";
        }
        var ring = document.getElementById("ctx-ring-fg");
        if (ring) {
          var c = 47.12;
          var pct = Math.min(1, estTok / maxTok);
          ring.setAttribute("stroke-dashoffset", String((c * (1 - pct)).toFixed(2)));
        }
      }

      function renderStarters() {
        var box = document.getElementById("starters-row");
        if (!box) return;
        box.textContent = "";
        var list = (I18N[state.lang] || I18N.zh).starters || [];
        list.forEach(function (prompt) {
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "starter-chip";
          btn.textContent = prompt;
          btn.addEventListener("click", function () {
            var inp = document.getElementById("chat-input");
            if (inp) { inp.value = prompt; autoResizeInput(); updateSendState(); sendChatMessage(); }
          });
          box.appendChild(btn);
        });
      }

      /* ==============================================================
         Composer Capabilities, Model & Effort Picker
         ============================================================== */
      function syncCapMenuCheckmarks() {
        Array.prototype.forEach.call(document.querySelectorAll("#cap-popover [data-cap]"), function (row) {
          var k = row.getAttribute("data-cap");
          row.classList.toggle("is-checked", !!state.caps[k]);
        });
      }

      function renderActiveCapChips() {
        syncCapMenuCheckmarks();
        var host = document.getElementById("active-cap-chips");
        if (!host) return;
        host.textContent = "";

        function addChip(label, svgMarkup, onClick, isNeutral) {
          var b = document.createElement("button");
          b.type = "button";
          b.className = "cap-inline-chip" + (isNeutral ? " is-neutral" : "");
          b.innerHTML = svgMarkup;
          var sp = document.createElement("span");
          sp.textContent = label;
          b.appendChild(sp);
          b.addEventListener("click", onClick);
          host.appendChild(b);
        }

        if (state.caps.airGap) {
          addChip(
            t("chip_airgap"),
            '<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>',
            function () { state.caps.airGap = false; state.caps.web = true; savePrefs(); renderActiveCapChips(); },
            true
          );
        } else if (state.caps.web) {
          addChip(
            t("chip_web"),
            '<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="10"/><path d="M2 12h20"/></svg>',
            function () { state.caps.web = false; savePrefs(); renderActiveCapChips(); },
            false
          );
        }
        if (state.caps.multiExpert) {
          addChip(
            t("chip_multi"),
            '<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2Z"/></svg>',
            function () { state.caps.multiExpert = false; savePrefs(); renderActiveCapChips(); },
            false
          );
        }
        var enabledSkills = state.skills.filter(function (s) { return s.enabled; }).length;
        if (enabledSkills > 0) {
          var sb = document.createElement("button");
          sb.type = "button";
          sb.className = "cap-inline-chip";
          sb.innerHTML = '<svg width="13.5" height="13.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>';
          var ssp = document.createElement("span");
          ssp.textContent = t("chip_skills") + " (" + enabledSkills + ")";
          sb.appendChild(ssp);
          var chevWrap = document.createElement("span");
          chevWrap.style.cssText = "display:inline-flex;opacity:0.75;";
          chevWrap.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>';
          sb.appendChild(chevWrap);
          sb.addEventListener("click", function (ev) {
            ev.stopPropagation();
            var sp = document.getElementById("skills-popover");
            var wasOpen = sp && sp.classList.contains("is-open");
            closeAllPopovers();
            if (sp && !wasOpen) { renderQuickSkillsPopover(); sp.classList.add("is-open"); }
          });
          host.appendChild(sb);
        }
      }

      function renderModelEffortLabel() {
        var ml = document.getElementById("active-model-label");
        var el = document.getElementById("active-effort-label");
        if (ml) ml.textContent = shortModelLabel(state.model);
        var map = { off: "Off", low: "Low", high: "High", xhigh: "XHigh" };
        if (el) el.textContent = map[state.effort] || "High";
        var seg = document.getElementById("effort-seg");
        if (seg) {
          Array.prototype.forEach.call(seg.querySelectorAll("[data-effort]"), function (b) {
            b.classList.toggle("is-active", b.getAttribute("data-effort") === state.effort);
          });
        }
      }

      function renderDiscoveredModels() {
        var box = document.getElementById("discovered-models-list");
        if (!box) return;
        box.textContent = "";
        var models = state.discoveredModels.length ? state.discoveredModels : [state.model || DEFAULT_MODEL];
        if (models.indexOf(state.model) === -1) models = [state.model].concat(models);
        models.forEach(function (mid) {
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "pop-row" + (mid === state.model ? " is-checked" : "");
          var left = document.createElement("span");
          left.className = "pop-row-left";
          var nm = document.createElement("span");
          nm.textContent = shortModelLabel(mid);
          nm.title = mid;
          left.appendChild(nm);
          btn.appendChild(left);
          if (mid === state.model) {
            var ck = document.createElement("span");
            ck.className = "pop-check";
            ck.style.opacity = "1";
            ck.style.display = "inline-flex";
            ck.innerHTML = SVG_CHECK_15;
            btn.appendChild(ck);
          }
          btn.addEventListener("click", function () {
            state.model = mid;
            savePrefs();
            renderModelEffortLabel();
            renderDiscoveredModels();
            closeAllPopovers();
          });
          box.appendChild(btn);
        });
      }

      async function refreshModels() {
        try {
          var r = await fetch("/v1/models", { headers: buildInferenceHeaders(false) });
          if (!r.ok) return;
          var d = await r.json();
          if (d && Array.isArray(d.data)) {
            state.discoveredModels = d.data.map(function (x) { return String(x.id || ""); }).filter(Boolean);
            renderDiscoveredModels();
          }
        } catch (_e) {}
      }

      /* ==============================================================
         Safe Markdown Renderer (Zero untrusted innerHTML + Hardened Preview)
         ============================================================== */
      function parseThinkBlocks(raw) {
        var text = String(raw || "");
        var thinks = [];
        text = text.replace(/<think\s*>([\s\S]*?)<\/think\s*>/gi, function (_m, inner) {
          if (inner && inner.trim()) thinks.push(inner.trim());
          return "";
        });
        var openMatch = text.match(/<think\s*>([\s\S]*)$/i);
        if (openMatch) {
          if (openMatch[1] && openMatch[1].trim()) thinks.push(openMatch[1].trim());
          text = text.slice(0, openMatch.index);
        }
        return { reasoning: thinks.join("\n\n"), content: text.trim() };
      }

      function appendInlineFormatted(parent, line) {
        var re = /(`[^`]+`|\*\*[^*]+\*\*|\[([^\]]+)\]\(([^)]+)\))/g;
        var last = 0, m;
        while ((m = re.exec(line)) !== null) {
          if (m.index > last) parent.appendChild(document.createTextNode(line.slice(last, m.index)));
          var tok = m[0];
          if (tok.startsWith("`")) {
            var code = document.createElement("code");
            code.className = "inline-code";
            code.textContent = tok.slice(1, -1);
            parent.appendChild(code);
          } else if (tok.startsWith("**")) {
            var strong = document.createElement("strong");
            strong.textContent = tok.slice(2, -2);
            parent.appendChild(strong);
          } else {
            var lbl = m[2] || "";
            var rawUrl = (m[3] || "").trim();
            if (/^https?:\/\//i.test(rawUrl)) {
              var a = document.createElement("a");
              a.href = rawUrl;
              a.target = "_blank";
              a.rel = "noopener noreferrer";
              a.textContent = lbl;
              parent.appendChild(a);
            } else {
              parent.appendChild(document.createTextNode(lbl));
            }
          }
          last = re.lastIndex;
        }
        if (last < line.length) parent.appendChild(document.createTextNode(line.slice(last)));
      }

      function wrapPreviewHtml(codeText, isSvg) {
        var csp = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\' \'unsafe-eval\' blob:; style-src \'unsafe-inline\'; img-src data: blob:; media-src data: blob:; font-src data:; connect-src \'none\';">';
        if (isSvg) {
          return '<!doctype html><html><head><meta charset="utf-8">' + csp + '</head><body style="margin:0;display:flex;align-items:center;justify-content:center;min-height:100vh;background:#fff;">' + codeText + '</body></html>';
        }
        if (state.caps.airGap) {
          if (/<head[^>]*>/i.test(codeText)) return codeText.replace(/<head[^>]*>/i, function (m) { return m + csp; });
          return '<!doctype html><html><head><meta charset="utf-8">' + csp + '</head><body>' + codeText + '</body></html>';
        }
        return codeText;
      }

      function openLivePreview(codeText, lang) {
        var drawer = document.getElementById("preview-drawer");
        var ins = document.getElementById("inspector-drawer");
        var iframe = document.getElementById("preview-iframe");
        if (!drawer || !iframe) return;
        if (ins) ins.classList.remove("is-open");
        var isSvg = lang === "svg" || (codeText.trim().startsWith("<svg") && codeText.indexOf("<html") === -1);
        iframe.setAttribute("sandbox", isSvg ? "" : "allow-scripts");
        iframe.srcdoc = wrapPreviewHtml(codeText, isSvg);
        drawer.classList.add("is-open");
      }

      function renderMarkdownSafe(container, rawText) {
        container.textContent = "";
        var text = String(rawText || "");
        var fenceRe = /```([^\r\n`]*)\r?\n([\s\S]*?)(?:```|$)/g;
        var pos = 0, m;

        function renderProse(chunk) {
          var lines = chunk.split(/\r?\n/);
          var listEl = null;
          var listTag = "";
          lines.forEach(function (ln) {
            var trimmed = ln.trim();
            if (!trimmed) { listEl = null; listTag = ""; return; }
            var hm = trimmed.match(/^(#{1,3})\s+(.+)$/);
            if (hm) {
              listEl = null; listTag = "";
              var h = document.createElement("h" + hm[1].length);
              appendInlineFormatted(h, hm[2]);
              container.appendChild(h);
              return;
            }
            var ulm = trimmed.match(/^[-*]\s+(.+)$/);
            if (ulm) {
              if (!listEl || listTag !== "ul") { listEl = document.createElement("ul"); listTag = "ul"; container.appendChild(listEl); }
              var li = document.createElement("li");
              appendInlineFormatted(li, ulm[1]);
              listEl.appendChild(li);
              return;
            }
            var olm = trimmed.match(/^\d+\.\s+(.+)$/);
            if (olm) {
              if (!listEl || listTag !== "ol") { listEl = document.createElement("ol"); listTag = "ol"; container.appendChild(listEl); }
              var oli = document.createElement("li");
              appendInlineFormatted(oli, olm[1]);
              listEl.appendChild(oli);
              return;
            }
            listEl = null; listTag = "";
            var p = document.createElement("p");
            appendInlineFormatted(p, trimmed);
            container.appendChild(p);
          });
        }

        while ((m = fenceRe.exec(text)) !== null) {
          if (m.index > pos) renderProse(text.slice(pos, m.index));
          var lang = (m[1] || "code").trim().toLowerCase() || "code";
          var codeBody = m[2] || "";
          var block = document.createElement("div");
          block.className = "code-block";
          var head = document.createElement("div");
          head.className = "code-block-head";
          var langSp = document.createElement("span");
          langSp.textContent = lang;
          head.appendChild(langSp);
          var acts = document.createElement("div");
          acts.className = "code-block-actions";
          var canPreview = (lang === "html" || lang === "htm" || lang === "svg" || /^<!doctype\s+html|^<html|^<svg\b/i.test(codeBody.trim()));
          if (canPreview) {
            var pvBtn = document.createElement("button");
            pvBtn.type = "button";
            pvBtn.className = "mb-btn mb-btn-subtle mb-btn-sm";
            pvBtn.innerHTML = SVG_PLAY_11;
            var pvLbl = document.createElement("span");
            pvLbl.textContent = t("preview_btn");
            pvBtn.appendChild(pvLbl);
            (function (c, l) { pvBtn.addEventListener("click", function () { openLivePreview(c, l); }); })(codeBody, lang);
            acts.appendChild(pvBtn);
          }
          var cpBtn = document.createElement("button");
          cpBtn.type = "button";
          cpBtn.className = "mb-btn mb-btn-subtle mb-btn-sm";
          cpBtn.textContent = t("copy_btn");
          (function (c) { cpBtn.addEventListener("click", function () { copyText(c); }); })(codeBody);
          acts.appendChild(cpBtn);
          head.appendChild(acts);
          block.appendChild(head);
          var pre = document.createElement("pre");
          var codeEl = document.createElement("code");
          codeEl.textContent = codeBody;
          pre.appendChild(codeEl);
          block.appendChild(pre);
          container.appendChild(block);
          pos = fenceRe.lastIndex;
        }
        if (pos < text.length) renderProse(text.slice(pos));
      }

      /* ==============================================================
         Chat Thread & Recents Rendering
         ============================================================== */
      function renderRecents() {
        var box = document.getElementById("recent-chats-list");
        if (!box) return;
        box.textContent = "";
        state.chats.forEach(function (c) {
          var row = document.createElement("div");
          row.className = "recent-item" + (c.id === state.activeChatId ? " is-active" : "");
          var ttl = document.createElement("span");
          ttl.className = "recent-title";
          ttl.textContent = c.title || t("nav_new_chat");
          row.appendChild(ttl);
          var del = document.createElement("button");
          del.type = "button";
          del.className = "recent-del";
          del.innerHTML = SVG_CLOSE_11;
          del.title = "Delete";
          del.addEventListener("click", function (ev) {
            ev.stopPropagation();
            if (state.activeChatId === c.id) {
              cancelActiveStreamForNav();
              state.activeChatId = null;
            }
            state.chats = state.chats.filter(function (x) { return x.id !== c.id; });
            saveChats();
            renderRecents();
            renderChatThread(true);
          });
          row.appendChild(del);
          row.addEventListener("click", function () {
            cancelActiveStreamForNav();
            state.activeChatId = c.id;
            switchView("chat");
            renderRecents();
            renderChatThread(true);
          });
          box.appendChild(row);
        });
      }

      function renderChatThread(forceScroll) {
        var stage = document.getElementById("chat-stage");
        var thread = document.getElementById("chat-thread");
        var topTitle = document.getElementById("topbar-chat-title");
        var sc = document.getElementById("chat-scroll");
        var wasNearBottom = !sc || (sc.scrollHeight - sc.scrollTop - sc.clientHeight < 90);
        var chat = getActiveChat();
        var hasMsgs = !!(chat && chat.messages && chat.messages.length > 0);
        if (stage) stage.classList.toggle("is-empty", !hasMsgs);
        if (topTitle) topTitle.textContent = hasMsgs ? (chat.title || "") : "";
        if (!thread) return;
        thread.textContent = "";
        if (!hasMsgs) { updateContextMeter(); return; }

        chat.messages.forEach(function (m, idx) {
          var row = document.createElement("div");
          row.className = "msg-row " + (m.role === "user" ? "is-user" : "is-assistant");
          if (m.role === "user") {
            var bub = document.createElement("div");
            bub.className = "msg-user-bubble";
            if (m.image) {
              var im = document.createElement("img");
              im.className = "msg-user-img";
              im.src = m.image;
              im.alt = "Attached image";
              bub.appendChild(im);
            } else if (m.hadImage && !m.content) {
              var imgNote = document.createElement("span");
              imgNote.className = "mb-badge mb-badge-slate";
              imgNote.textContent = t("img_omitted");
              bub.appendChild(imgNote);
            }
            if (m.content) bub.appendChild(document.createTextNode(m.content));
            row.appendChild(bub);
          } else {
            var isLatest = idx === chat.messages.length - 1;
            var parsed = parseThinkBlocks(m.content || "");
            var fullReason = [m.reasoning || "", parsed.reasoning || ""].filter(Boolean).join("\n\n");
            if (fullReason) {
              var tb = document.createElement("div");
              var autoOpen = (m._thinkOpen != null) ? !!m._thinkOpen : (state.streaming && isLatest && !parsed.content);
              tb.className = "think-box" + (autoOpen ? " is-open" : "");
              var tbtn = document.createElement("button");
              tbtn.type = "button";
              tbtn.className = "think-toggle";
              tbtn.innerHTML = SVG_CHEV_R_13;
              var tlbl = document.createElement("span");
              tlbl.textContent = t("thinking_label");
              tbtn.appendChild(tlbl);
              (function (msgRef, boxEl, btnEl) {
                btnEl.addEventListener("click", function () {
                  var open = boxEl.classList.toggle("is-open");
                  msgRef._thinkOpen = open;
                });
              })(m, tb, tbtn);
              var tc = document.createElement("div");
              tc.className = "think-content";
              tc.textContent = fullReason;
              tb.appendChild(tbtn);
              tb.appendChild(tc);
              row.appendChild(tb);
            }

            var body = document.createElement("div");
            body.className = "msg-assistant-body";
            if (parsed.content) {
              renderMarkdownSafe(body, parsed.content);
            } else if (Array.isArray(m.tool_calls) && m.tool_calls.length > 0) {
              var tcBlock = document.createElement("div");
              tcBlock.className = "code-block";
              var tcHead = document.createElement("div");
              tcHead.className = "code-block-head";
              tcHead.textContent = "tool_calls (" + m.tool_calls.length + ")";
              var tcPre = document.createElement("pre");
              tcPre.textContent = JSON.stringify(m.tool_calls, null, 2);
              tcBlock.appendChild(tcHead);
              tcBlock.appendChild(tcPre);
              body.appendChild(tcBlock);
            } else if (state.streaming && isLatest) {
              body.textContent = "…";
            }
            row.appendChild(body);

            var meta = m.meta || null;
            if (meta) {
              var mrow = document.createElement("div");
              mrow.className = "msg-meta-row";
              if (meta.skill_cartridge && meta.skill_cartridge.active) {
                var skb = document.createElement("span");
                skb.className = "mb-badge mb-badge-emerald";
                skb.textContent = "Skill · " + (meta.skill_cartridge.skill_id || "active");
                mrow.appendChild(skb);
              }
              var tg = meta.tool_guard;
              var tgBlocked = !!(tg && (Array.isArray(tg.blocked_destructive) ? tg.blocked_destructive.length > 0 : tg.blocked_destructive));
              var tgFlagged = !!(tg && (Array.isArray(tg.flagged_destructive) ? tg.flagged_destructive.length > 0 : tg.flagged_destructive));
              if (tg && (tgBlocked || tgFlagged || Number(tg.normalized_count || 0) > 0 || tg.blocked || tg.normalized)) {
                var tgb = document.createElement("span");
                tgb.className = "mb-badge mb-badge-gold";
                tgb.textContent = tgBlocked ? "ToolGuard · Blocked" : "ToolGuard";
                mrow.appendChild(tgb);
              }
              var srcs = Array.isArray(meta.sources) ? meta.sources : (Array.isArray(meta.web_sources) ? meta.web_sources : (meta.web && Array.isArray(meta.web.sources) ? meta.web.sources : []));
              srcs.slice(0, 5).forEach(function (src) {
                var rawUrl = String((src && (src.url || src.href)) || "").trim();
                if (!/^https?:\/\//i.test(rawUrl)) return;
                var a = document.createElement("a");
                a.className = "source-chip";
                a.href = rawUrl;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.textContent = String((src && src.title) || rawUrl.replace(/^https?:\/\//i, "").split("/")[0]);
                mrow.appendChild(a);
              });
              if (mrow.childNodes.length > 0) row.appendChild(mrow);
            }

            if (!state.streaming || !isLatest) {
              var acts = document.createElement("div");
              acts.className = "msg-actions";
              if (parsed.content) {
                var cpb = document.createElement("button");
                cpb.type = "button";
                cpb.className = "mb-btn mb-btn-subtle mb-btn-sm";
                cpb.textContent = t("copy_btn");
                (function (txt) { cpb.addEventListener("click", function () { copyText(txt); }); })(parsed.content);
                acts.appendChild(cpb);
              }
              if (isLatest) {
                var rgb = document.createElement("button");
                rgb.type = "button";
                rgb.className = "mb-btn mb-btn-subtle mb-btn-sm";
                rgb.textContent = t("regen_btn");
                rgb.addEventListener("click", function () { regenerateLastReply(); });
                acts.appendChild(rgb);
              }
              if (parsed.content) {
                [1, -1].forEach(function (score) {
                  var fb = document.createElement("button");
                  fb.type = "button";
                  fb.className = "mb-icon-btn";
                  fb.style.width = "28px";
                  fb.style.height = "28px";
                  fb.innerHTML = score > 0 ? SVG_THUMB_UP : SVG_THUMB_DOWN;
                  fb.title = score > 0 ? "Helpful (Self-Evolve)" : "Needs improvement";
                  fb.setAttribute("aria-label", fb.title);
                  (function (sc, mRef, msgIdx, contentText) {
                    fb.addEventListener("click", async function () {
                      var prevUser = (msgIdx > 0 && chat.messages[msgIdx - 1]) ? (chat.messages[msgIdx - 1].content || "") : "";
                      var reqMeta = mRef.meta || {};
                      try {
                        var fbResp = await fetch("/v1/modelbank/feedback", {
                          method: "POST",
                          headers: buildApiHeaders(true),
                          body: JSON.stringify({
                            request_id: reqMeta.request_id || ("ui_" + Date.now()),
                            rating: sc,
                            prompt: (prevUser || "[image prompt]").slice(0, 500),
                            response: contentText.slice(0, 1000),
                            context_bucket: reqMeta.context_bucket || undefined,
                            arm_id: reqMeta.arm_id || undefined,
                            effort: state.effort
                          })
                        });
                        if (handleUnauthorized(fbResp)) return;
                        if (!fbResp.ok) {
                          showToast((state.lang === "zh" ? "反馈提交失败: HTTP " : "Feedback failed: HTTP ") + fbResp.status);
                          return;
                        }
                        showToast(sc > 0 ? (state.lang === "zh" ? "已记录正向进化反馈" : "Positive feedback recorded") : (state.lang === "zh" ? "已记录改进反馈" : "Feedback recorded"));
                      } catch (_e) {
                        showToast(state.lang === "zh" ? "反馈提交失败" : "Feedback failed");
                      }
                    });
                  })(score, m, idx, parsed.content);
                  acts.appendChild(fb);
                });
              }
              if (acts.childNodes.length > 0) row.appendChild(acts);
            }
          }
          thread.appendChild(row);
        });
        if (sc && (forceScroll || wasNearBottom)) sc.scrollTop = sc.scrollHeight;
        updateContextMeter();
      }

      /* ==============================================================
         Streaming Chat Send, Regenerate & AbortController
         ============================================================== */
      function updateSendState() {
        var inp = document.getElementById("chat-input");
        var btn = document.getElementById("send-btn");
        var ico = document.getElementById("send-btn-icon");
        if (!btn) return;
        if (state.streaming) {
          btn.classList.remove("is-empty");
          btn.classList.add("is-stopping");
          if (ico) ico.innerHTML = '<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none"/>';
        } else {
          btn.classList.remove("is-stopping");
          var hasVal = !!(inp && inp.value.trim()) || !!state.pendingImage;
          btn.classList.toggle("is-empty", !hasVal);
          if (ico) ico.innerHTML = '<path d="M12 19V5"/><path d="M5 12l7-7 7 7"/>';
        }
      }

      function autoResizeInput() {
        var inp = document.getElementById("chat-input");
        if (!inp) return;
        inp.style.height = "auto";
        inp.style.height = Math.min(200, Math.max(44, inp.scrollHeight)) + "px";
      }

      function renderAttachStrip() {
        var strip = document.getElementById("attach-strip");
        if (!strip) return;
        strip.textContent = "";
        if (!state.pendingImage) { strip.classList.remove("has-items"); return; }
        strip.classList.add("has-items");
        var wrap = document.createElement("div");
        wrap.className = "attach-thumb";
        var im = document.createElement("img");
        im.src = state.pendingImage;
        im.alt = "Upload preview";
        var rm = document.createElement("button");
        rm.type = "button";
        rm.className = "attach-thumb-rm";
        rm.innerHTML = SVG_CLOSE_11;
        rm.addEventListener("click", function () { state.pendingImage = null; renderAttachStrip(); updateSendState(); });
        wrap.appendChild(im);
        wrap.appendChild(rm);
        strip.appendChild(wrap);
      }

      function handleImageFile(file) {
        if (!file || !file.type || !file.type.startsWith("image/")) return;
        if (file.size > MAX_IMAGE_BYTES) {
          showToast(state.lang === "zh" ? "图片超过 8 MB 限制" : "Image exceeds 8 MB limit");
          return;
        }
        var reader = new FileReader();
        reader.onload = function () {
          state.pendingImage = String(reader.result || "");
          renderAttachStrip();
          updateSendState();
        };
        reader.readAsDataURL(file);
      }

      function processSseLine(ln, assistantMsg) {
        var trimmed = ln.trim();
        if (!trimmed.startsWith("data:")) return;
        var raw = trimmed.slice(5).trim();
        if (!raw || raw === "[DONE]") return;
        try {
          var parsed = JSON.parse(raw);
          if (parsed.error && parsed.error.message) {
            assistantMsg.content += (assistantMsg.content ? "\n\n" : "") + "⚠️ " + parsed.error.message;
          }
          if (parsed.modelbank_meta) assistantMsg.meta = parsed.modelbank_meta;
          var delta = parsed.choices && parsed.choices[0] ? parsed.choices[0].delta : null;
          if (delta) {
            if (delta.reasoning_content) assistantMsg.reasoning += delta.reasoning_content;
            else if (delta.reasoning) assistantMsg.reasoning += delta.reasoning;
            if (delta.content) assistantMsg.content += delta.content;
            if (delta.tool_calls && Array.isArray(delta.tool_calls)) {
              assistantMsg.tool_calls = (assistantMsg.tool_calls || []).concat(delta.tool_calls);
              assistantMsg.meta = assistantMsg.meta || {};
              assistantMsg.meta.tool_guard = assistantMsg.meta.tool_guard || { normalized: true };
            }
          }
        } catch (_e) {}
      }

      async function streamAssistantTurn(chat, assistantMsg) {
        var wireMessages = chat.messages.slice(0, -1).map(function (m) {
          if (m.role === "user" && m.image) {
            return {
              role: "user",
              content: [
                { type: "text", text: m.content || "Describe this image." },
                { type: "image_url", image_url: { url: m.image } }
              ]
            };
          }
          return { role: m.role, content: m.content || (m.hadImage ? "[Attached image]" : "") };
        });

        var payload = {
          model: state.model || DEFAULT_MODEL,
          messages: wireMessages,
          stream: true,
          reasoning_effort: state.effort,
          chat_template_kwargs: { reasoning_effort: state.effort },
          modelbank_options: {
            collaboration_mode: state.caps.multiExpert ? "auto" : "off",
            use_kb: !!state.caps.vault,
            prefetch: !state.caps.airGap && !!state.caps.prefetch,
            offline_only: !!state.caps.airGap,
            web_search: !state.caps.airGap && !!state.caps.web
          }
        };
        if (state.caps.web && !state.caps.airGap) payload.web_search = true;

        var myCtrl = new AbortController();
        state.streaming = true;
        state.abortCtrl = myCtrl;
        updateSendState();

        try {
          var resp = await fetch("/v1/chat/completions", {
            method: "POST",
            headers: buildInferenceHeaders(true),
            body: JSON.stringify(payload),
            signal: myCtrl.signal
          });
          if (state.abortCtrl !== myCtrl) return;
          if (!resp.ok) {
            var errText = await resp.text();
            var errMsg = "HTTP " + resp.status;
            try {
              var parsedErr = JSON.parse(errText);
              if (parsedErr && parsedErr.error && parsedErr.error.message) errMsg = parsedErr.error.message;
            } catch (_e) {}
            assistantMsg.content = "⚠️ " + errMsg;
            renderChatThread(true);
            return;
          }
          var ct = (resp.headers.get("content-type") || "").toLowerCase();
          if (ct.indexOf("text/event-stream") === -1) {
            var full = await resp.json();
            if (state.abortCtrl !== myCtrl) return;
            if (full && full.error && full.error.message) {
              assistantMsg.content = "⚠️ " + full.error.message;
            } else {
              var ch = full && full.choices && full.choices[0] ? full.choices[0].message : {};
              assistantMsg.content = (ch && ch.content) || "";
              assistantMsg.reasoning = (ch && (ch.reasoning_content || ch.reasoning)) || "";
              if (ch && Array.isArray(ch.tool_calls)) assistantMsg.tool_calls = ch.tool_calls;
              assistantMsg.meta = full.modelbank_meta || null;
            }
            renderChatThread(true);
            return;
          }
          var reader = resp.body.getReader();
          var dec = new TextDecoder();
          var buf = "";
          while (true) {
            var part = await reader.read();
            if (state.abortCtrl !== myCtrl) { try { reader.cancel(); } catch (_e) {} return; }
            if (part.done) {
              if (buf.trim()) processSseLine(buf, assistantMsg);
              break;
            }
            buf += dec.decode(part.value, { stream: true });
            var lines = buf.split("\n");
            buf = lines.pop() || "";
            for (var i = 0; i < lines.length; i++) processSseLine(lines[i], assistantMsg);
            renderChatThread(false);
          }
        } catch (err) {
          if (state.abortCtrl === myCtrl && !(err && err.name === "AbortError")) {
            assistantMsg.content = assistantMsg.content || ("⚠️ " + String(err && err.message ? err.message : err));
          }
        } finally {
          if (state.abortCtrl === myCtrl) {
            state.streaming = false;
            state.abortCtrl = null;
            updateSendState();
            saveChats();
            renderChatThread(false);
          }
        }
      }

      async function sendChatMessage() {
        if (state.streaming) { cancelActiveStreamForNav(); return; }
        var inp = document.getElementById("chat-input");
        var text = inp ? inp.value.trim() : "";
        if (!text && !state.pendingImage) return;
        closeAllPopovers();

        var chat = getActiveChat();
        if (!chat) {
          chat = { id: "c_" + Date.now(), title: (text || "Image").slice(0, 34), updatedAt: Date.now(), messages: [] };
          state.chats.unshift(chat);
          state.activeChatId = chat.id;
        }
        var imgData = state.pendingImage;
        chat.messages.push({ role: "user", content: text, image: imgData || null, hadImage: !!imgData });
        chat.updatedAt = Date.now();
        var assistantMsg = { role: "assistant", content: "", reasoning: "", meta: null, tool_calls: null };
        chat.messages.push(assistantMsg);

        if (inp) { inp.value = ""; autoResizeInput(); }
        state.pendingImage = null;
        renderAttachStrip();
        saveChats();
        renderRecents();
        renderChatThread(true);

        await streamAssistantTurn(chat, assistantMsg);
      }

      async function regenerateLastReply() {
        if (state.streaming) return;
        var chat = getActiveChat();
        if (!chat || !chat.messages || chat.messages.length < 2) return;
        if (chat.messages[chat.messages.length - 1].role === "assistant") chat.messages.pop();
        var assistantMsg = { role: "assistant", content: "", reasoning: "", meta: null, tool_calls: null };
        chat.messages.push(assistantMsg);
        renderChatThread(true);
        await streamAssistantTurn(chat, assistantMsg);
      }

      /* ==============================================================
         MODELS & HARDWARE AUTO-TUNER (Compact 1-Click Rows)
         ============================================================== */
      function fitLabel(fit) {
        if (fit === "optimal") return { cls: "mb-badge-emerald", txt: t("fit_optimal") };
        if (fit === "good") return { cls: "mb-badge-emerald", txt: t("fit_good") };
        if (fit === "tight") return { cls: "mb-badge-gold", txt: t("fit_tight") };
        return { cls: "mb-badge-slate", txt: t("fit_incompatible") };
      }

      function syncSidebarHardwareBadge(hw, rt) {
        var sbLbl = document.getElementById("sb-status-label");
        var sbDot = document.getElementById("sb-status-dot");
        if (!sbLbl || !sbDot || !hw || !hw.profile) return;
        var p = hw.profile;
        var liveRt = !!(rt && rt.running);
        var countPrefix = (p.gpus && p.gpus.length > 1) ? (p.gpus.length + "× ") : "";
        var shortHw = (p.gpus && p.gpus.length)
          ? (countPrefix + Number(p.effective_vram_gb || 0).toFixed(0) + "G " + String(p.primary_accelerator || "").toUpperCase())
          : ((p.physical_cores || 4) + "C CPU");
        sbLbl.textContent = liveRt ? (t("rt_live") + " · " + shortHw) : shortHw;
        sbDot.className = "mb-dot " + (liveRt ? (rt.ready ? "mb-dot-emerald" : "mb-dot-gold") : "mb-dot-slate");
      }

      function renderHardwarePanel(hw, rt) {
        if (!hw || !hw.profile) return;
        state.hardwarePlan = hw;
        if (rt) state.lastRuntime = rt;
        var p = hw.profile;

        var devSum = document.getElementById("hw-device-summary");
        if (devSum) {
          if (p.gpus && p.gpus.length > 0) {
            var cnt = p.gpus.length > 1 ? (p.gpus.length + "× ") : "";
            devSum.textContent = cnt + p.gpus[0].name + " · " + Number(p.effective_vram_gb || 0).toFixed(1) + " GB " + String(p.primary_accelerator || "").toUpperCase();
          } else {
            devSum.textContent = (p.cpu_brand || "CPU") + " (" + (p.physical_cores || 4) + "C · " + Number(p.total_ram_gb || 0).toFixed(0) + " GB RAM)";
          }
        }
        var hl = document.getElementById("hw-headline");
        if (hl) hl.textContent = state.lang === "zh" ? (hw.headline_zh || hw.headline || "") : (hw.headline || "");
        var tipEl = document.getElementById("hw-tip-line");
        var tips = state.lang === "zh" ? (hw.tuning_tips_zh || []) : (hw.tuning_tips || []);
        if (tipEl) tipEl.textContent = tips[0] || "";

        syncSidebarHardwareBadge(hw, rt || state.lastRuntime);
        renderRuntimeStatus(rt || state.lastRuntime);

        var grid = document.getElementById("hw-tiers-grid");
        if (!grid) return;
        grid.textContent = "";
        var allTiers = hw.tiers || [];
        var filtered = allTiers.filter(function (tier) {
          if (state.modelsFilter === "rec") return tier.recommended || tier.fit === "optimal" || tier.fit === "good";
          if (state.modelsFilter === "gguf") return tier.engine === "llama.cpp";
          if (state.modelsFilter === "strata") return tier.engine === "strata";
          if (state.modelsFilter === "server") return tier.engine === "vllm" || tier.accelerator === "tpu";
          return true;
        });
        if (!filtered.length) filtered = allTiers;

        filtered.forEach(function (tier) {
          var row = document.createElement("div");
          row.className = "tier-row" + (tier.recommended ? " is-recommended" : "");
          var main = document.createElement("div");
          main.className = "tier-row-main";

          var info = document.createElement("div");
          info.className = "tier-info";
          var nline = document.createElement("div");
          nline.className = "tier-name-line";
          var nm = document.createElement("span");
          nm.className = "tier-name";
          nm.textContent = state.lang === "zh" ? (tier.label_zh || tier.label) : tier.label;
          var fm = fitLabel(tier.fit);
          var badge = document.createElement("span");
          badge.className = "mb-badge " + fm.cls;
          badge.textContent = fm.txt;
          nline.appendChild(nm);
          nline.appendChild(badge);
          var desc = document.createElement("div");
          desc.className = "tier-desc";
          desc.textContent = state.lang === "zh" ? (tier.fit_reason_zh || tier.fit_reason) : tier.fit_reason;
          info.appendChild(nline);
          info.appendChild(desc);

          var specs = document.createElement("div");
          specs.className = "tier-specs";
          specs.textContent = tier.disk_gb + " GB  ·  " + Math.round((tier.context_length || 0) / 1024) + "K  ·  " + tier.estimated_tok_s;

          var acts = document.createElement("div");
          acts.className = "tier-actions";

          var drawer = document.createElement("div");
          drawer.className = "tier-cli-drawer";
          var code = document.createElement("code");
          code.className = "tier-cli-code";
          code.textContent = tier.command_str || "";
          var cpBtn = document.createElement("button");
          cpBtn.type = "button";
          cpBtn.className = "mb-btn mb-btn-ghost mb-btn-sm";
          cpBtn.textContent = t("copy_btn");
          cpBtn.addEventListener("click", function () { copyText(tier.command_str || ""); });
          drawer.appendChild(code);
          drawer.appendChild(cpBtn);

          var cliBtn = document.createElement("button");
          cliBtn.type = "button";
          cliBtn.className = "mb-icon-btn";
          cliBtn.title = "CLI Command";
          cliBtn.textContent = ">_";
          cliBtn.style.fontFamily = "var(--mb-font-mono)";
          cliBtn.style.fontSize = "11px";
          cliBtn.addEventListener("click", function () { drawer.classList.toggle("is-open"); });

          var runBtn = document.createElement("button");
          runBtn.type = "button";
          runBtn.className = (tier.recommended ? "mb-btn mb-btn-emerald mb-btn-sm" : "mb-btn mb-btn-ghost mb-btn-sm") + " rt-tier-launch-btn";
          runBtn.textContent = t("launch_btn");
          runBtn.disabled = tier.fit === "incompatible" || !!state.rtStarting;
          runBtn.addEventListener("click", function () { launchManagedTier(tier.tier_id, false); });

          acts.appendChild(cliBtn);
          acts.appendChild(runBtn);
          main.appendChild(info);
          main.appendChild(specs);
          main.appendChild(acts);
          row.appendChild(main);
          row.appendChild(drawer);
          grid.appendChild(row);
        });
      }

      function renderRuntimeStatus(rt) {
        var pill = document.getElementById("rt-status-pill");
        var stopBtn = document.getElementById("rt-stop-btn");
        var autoBtn = document.getElementById("rt-launch-auto-btn");
        if (state.hardwarePlan) syncSidebarHardwareBadge(state.hardwarePlan, rt);
        if (!pill || !rt) return;
        if (rt.running) {
          pill.textContent = rt.ready ? (t("rt_live") + " · :" + (rt.port || 8000)) : (t("rt_starting") + " · PID " + (rt.pid || "bg"));
          pill.className = "mb-badge " + (rt.ready ? "mb-badge-emerald" : "mb-badge-gold");
          if (stopBtn) stopBtn.style.display = "inline-flex";
          if (autoBtn) autoBtn.style.display = "none";
        } else {
          pill.textContent = rt.exit_code ? (t("rt_exited") + " (" + rt.exit_code + ")") : t("rt_idle");
          pill.className = "mb-badge " + (rt.exit_code ? "mb-badge-rose" : "mb-badge-slate");
          if (stopBtn) stopBtn.style.display = "none";
          if (autoBtn) autoBtn.style.display = "inline-flex";
        }
      }

      async function refreshHardware(force) {
        try {
          var r = await fetch("/v1/modelbank/hardware" + (force ? "?refresh=1" : ""), { headers: buildApiHeaders(false) });
          if (!r.ok) return;
          var d = await r.json();
          renderHardwarePanel(d.hardware, d.runtime);
        } catch (_e) {}
      }

      var runtimePollTimer = null;
      function stopRuntimePoller() {
        if (runtimePollTimer) { clearInterval(runtimePollTimer); runtimePollTimer = null; }
      }
      function startRuntimePoller() {
        stopRuntimePoller();
        var ticks = 0;
        runtimePollTimer = setInterval(async function () {
          ticks += 1;
          try {
            var r = await fetch("/v1/modelbank/runtime/status", { headers: buildApiHeaders(false) });
            if (!r.ok) return;
            var d = await r.json();
            if (d && d.runtime) {
              state.lastRuntime = d.runtime;
              renderRuntimeStatus(d.runtime);
              if (!d.runtime.running || d.runtime.ready || ticks >= 90) {
                stopRuntimePoller();
                if (d.runtime.ready) {
                  refreshModels();
                  refreshStatus();
                  showToast(state.lang === "zh" ? "本地引擎已就绪" : "Local engine ready");
                }
              }
            }
          } catch (_e) {}
        }, 2000);
      }

      async function launchManagedTier(tierId, useCustomPath) {
        if (state.rtStarting) return;
        var mp = document.getElementById("rt-model-path-input");
        var customPath = (useCustomPath && mp) ? mp.value.trim() : "";
        if (useCustomPath && !customPath) {
          showToast(state.lang === "zh" ? "请先填写本地 .gguf 或 .strata 路径" : "Enter a local .gguf or .strata file path first");
          return;
        }
        state.rtStarting = true;
        var msg = document.getElementById("rt-feedback-msg");
        if (msg) { msg.style.display = "block"; msg.textContent = state.lang === "zh" ? "正在启动本地推理引擎…" : "Starting local inference runtime…"; }
        try {
          var resp = await fetch("/v1/modelbank/runtime/start", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({ tier_id: tierId || "auto", model_path: customPath })
          });
          if (handleUnauthorized(resp)) return;
          var d = await resp.json();
          if (!resp.ok) {
            if (msg) msg.textContent = (d && d.error && d.error.message) || ("HTTP " + resp.status);
          } else {
            state.lastRuntime = d.runtime;
            renderRuntimeStatus(d.runtime);
            if (d.runtime && d.runtime.running && !d.runtime.ready) startRuntimePoller();
            if (msg) msg.textContent = state.lang === "zh" ? "引擎启动中，就绪后自动接入对话。" : "Runtime starting — auto-attaching to Chat.";
            showToast(state.lang === "zh" ? "已启动本地推理引擎" : "Local runtime launched");
          }
        } catch (err) {
          if (msg) msg.textContent = String(err);
        } finally {
          state.rtStarting = false;
          if (state.hardwarePlan) renderHardwarePanel(state.hardwarePlan, state.lastRuntime);
        }
      }

      async function stopManagedRuntime() {
        stopRuntimePoller();
        try {
          var resp = await fetch("/v1/modelbank/runtime/stop", { method: "POST", headers: buildApiHeaders(true), body: "{}" });
          if (handleUnauthorized(resp)) return;
          var d = await resp.json();
          state.lastRuntime = d.runtime;
          renderRuntimeStatus(d.runtime);
          showToast(state.lang === "zh" ? "已停止本地引擎" : "Local runtime stopped");
        } catch (_e) {}
      }

      /* ==============================================================
         LIBRARY: SKILL CARTRIDGES (Bilingual ZH/EN) & KNOWLEDGE VAULT
         ============================================================== */
      function skillDisplayName(sk) {
        return state.lang === "zh" ? (sk.name_zh || sk.name || sk.skill_id) : (sk.name || sk.skill_id);
      }
      function skillDisplayDesc(sk) {
        return state.lang === "zh" ? (sk.description_zh || sk.description || sk.skill_id) : (sk.description || sk.skill_id);
      }

      async function refreshSkills() {
        try {
          var r = await fetch("/v1/modelbank/skills", { headers: buildApiHeaders(false) });
          if (!r.ok) return;
          var d = await r.json();
          state.skills = Array.isArray(d.cartridges) ? d.cartridges : [];
          var b = document.getElementById("cap-skills-badge");
          if (b) b.textContent = String(state.skills.filter(function (s) { return s.enabled; }).length);
          renderActiveCapChips();
          renderSkillsList();
        } catch (_e) {}
      }

      async function toggleSkill(skillId, nextEnabled) {
        try {
          var resp = await fetch("/v1/modelbank/skills/toggle", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({ skill_id: skillId, enabled: nextEnabled })
          });
          if (handleUnauthorized(resp)) return;
          if (resp.ok) { await refreshSkills(); renderQuickSkillsPopover(); }
        } catch (_e) {}
      }

      function renderQuickSkillsPopover() {
        var box = document.getElementById("quick-skills-list");
        if (!box) return;
        box.textContent = "";
        state.skills.forEach(function (sk) {
          var row = document.createElement("div");
          row.className = "pop-row";
          row.style.cursor = "default";
          var left = document.createElement("span");
          left.className = "pop-row-left";
          var nm = document.createElement("span");
          nm.textContent = skillDisplayName(sk);
          left.appendChild(nm);
          var sw = document.createElement("button");
          sw.type = "button";
          sw.className = "mb-switch";
          sw.setAttribute("role", "switch");
          sw.setAttribute("aria-checked", sk.enabled ? "true" : "false");
          sw.addEventListener("click", function () { toggleSkill(sk.skill_id, !sk.enabled); });
          row.appendChild(left);
          row.appendChild(sw);
          box.appendChild(row);
        });
      }

      function renderSkillsList() {
        var grid = document.getElementById("skills-cartridges-grid");
        if (!grid) return;
        grid.textContent = "";
        if (!state.skills.length) {
          var empty = document.createElement("div");
          empty.style.cssText = "padding:28px;text-align:center;color:var(--text-muted);font-size:13px;";
          empty.textContent = state.lang === "zh" ? "暂无技能卡带" : "No skill cartridges installed";
          grid.appendChild(empty);
          return;
        }
        state.skills.forEach(function (sk) {
          var row = document.createElement("div");
          row.className = "skill-row";
          var left = document.createElement("div");
          left.className = "skill-row-left";
          var tline = document.createElement("div");
          tline.className = "skill-title-line";
          var nm = document.createElement("span");
          nm.className = "skill-name";
          nm.textContent = skillDisplayName(sk);
          tline.appendChild(nm);
          var fmt = document.createElement("span");
          fmt.className = "mb-badge mb-badge-slate mb-badge-mono";
          fmt.textContent = sk.adapter_format || "harness";
          tline.appendChild(fmt);
          if (sk.isolates_xhigh) {
            var iso = document.createElement("span");
            iso.className = "mb-badge mb-badge-emerald";
            iso.textContent = t("skills_xhigh_iso");
            tline.appendChild(iso);
          }
          var desc = document.createElement("div");
          desc.className = "skill-desc";
          desc.textContent = skillDisplayDesc(sk);
          left.appendChild(tline);
          left.appendChild(desc);

          var right = document.createElement("div");
          right.className = "skill-row-right";
          var sw = document.createElement("button");
          sw.type = "button";
          sw.className = "mb-switch";
          sw.setAttribute("role", "switch");
          sw.setAttribute("aria-checked", sk.enabled ? "true" : "false");
          sw.addEventListener("click", function () { toggleSkill(sk.skill_id, !sk.enabled); });
          right.appendChild(sw);
          if (!sk.builtin) {
            var rm = document.createElement("button");
            rm.type = "button";
            rm.className = "mb-icon-btn";
            rm.innerHTML = SVG_CLOSE_14;
            rm.setAttribute("aria-label", "Remove");
            rm.addEventListener("click", async function () {
              var r = await fetch("/v1/modelbank/skills/remove", {
                method: "POST", headers: buildApiHeaders(true), body: JSON.stringify({ skill_id: sk.skill_id })
              });
              if (!handleUnauthorized(r) && r.ok) refreshSkills();
            });
            right.appendChild(rm);
          }
          row.appendChild(left);
          row.appendChild(right);
          grid.appendChild(row);
        });
      }

      async function refreshKb(query) {
        try {
          var q = query ? ("?q=" + encodeURIComponent(query)) : "";
          var r = await fetch("/v1/modelbank/kb" + q, { headers: buildApiHeaders(false) });
          if (handleUnauthorized(r) || !r.ok) return;
          var d = await r.json();
          state.kbDocs = Array.isArray(d.documents) ? d.documents : (Array.isArray(d.results) ? d.results : []);
          renderKbList();
        } catch (_e) {}
      }

      function renderKbList() {
        var box = document.getElementById("kb-list");
        if (!box) return;
        box.textContent = "";
        if (!state.kbDocs.length) {
          var emp = document.createElement("div");
          emp.style.cssText = "padding:28px;text-align:center;color:var(--text-muted);font-size:13px;";
          emp.textContent = state.lang === "zh" ? "本地知识库为空，点击“+ 新增记忆”永久保存领域资料。" : "No local knowledge notes yet.";
          box.appendChild(emp);
          return;
        }
        state.kbDocs.forEach(function (doc) {
          var row = document.createElement("div");
          row.className = "kb-row";
          var left = document.createElement("div");
          left.style.flex = "1";
          var ttl = document.createElement("div");
          ttl.className = "kb-title";
          ttl.textContent = doc.title || "Untitled";
          var snip = document.createElement("div");
          snip.className = "kb-snippet";
          snip.textContent = String(doc.content || "").slice(0, 220);
          left.appendChild(ttl);
          left.appendChild(snip);
          row.appendChild(left);
          if (doc.id != null) {
            var delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "mb-icon-btn";
            delBtn.innerHTML = SVG_CLOSE_14;
            delBtn.setAttribute("aria-label", "Delete");
            delBtn.title = "Delete";
            (function (docId) {
              delBtn.addEventListener("click", async function () {
                var dr = await fetch("/v1/modelbank/kb/" + encodeURIComponent(String(docId)), {
                  method: "DELETE",
                  headers: buildApiHeaders(false)
                });
                if (!handleUnauthorized(dr) && dr.ok) {
                  refreshKb(document.getElementById("kb-search-input").value);
                  showToast(state.lang === "zh" ? "已移除知识条目" : "Note removed");
                }
              });
            })(doc.id);
            row.appendChild(delBtn);
          }
          box.appendChild(row);
        });
      }

      /* ==============================================================
         CREATE STUDIO WORKER BADGE & STATUS / INSPECTOR
         ============================================================== */
      function updateCreateWorkerBadge() {
        var badge = document.getElementById("create-worker-badge");
        if (!badge) return;
        var exps = (state.statusData && Array.isArray(state.statusData.omni_experts)) ? state.statusData.omni_experts : [];
        var targetName = state.createMode === "image" ? "image_gen" : "video_gen";
        var hasExt = exps.some(function (e) { return e && e.name === targetName && e.endpoint_url && e.enabled !== false; });
        badge.textContent = hasExt ? t("create_ext_badge") : t("create_native_badge");
      }

      async function refreshStatus() {
        try {
          var r = await fetch("/v1/modelbank/status", { headers: buildApiHeaders(false) });
          if (!r.ok) return;
          var d = await r.json();
          state.statusData = d;
          updateCreateWorkerBadge();
          var modeStr = d.notification_mode || d.mode || "silent_audited";
          var modeEl = document.getElementById("ins-mode-val");
          if (modeEl) modeEl.textContent = modeStr;
          syncDropdownDisplay(document.getElementById("dd-mode"), modeStr);
          var stg = d.storage || {};
          var rdEl = document.getElementById("ins-ramdisk-val");
          if (rdEl) rdEl.textContent = (stg.ram_cache && stg.ram_cache.mode) || (d.ram_cache && d.ram_cache.mode) || "memory_lru";
          var bp = d.backend_pool || {};
          var ndEl = document.getElementById("ins-nodes-val");
          if (ndEl) ndEl.textContent = (bp.healthy_nodes || 0) + " / " + (bp.total_nodes || 0);
          var kbEl = document.getElementById("ins-kb-val");
          if (kbEl) kbEl.textContent = String(stg.active_experiences != null ? stg.active_experiences : (stg.knowledge_docs || 0));

          var wm = stg.watermarks || d.watermarks || {};
          var ramPct = Number(wm.ram_free_pct || 0);
          var ssdGb = Number(wm.disk_free_gb || 0);
          var ssdPct = Number(wm.disk_free_pct || 0);
          var rv = document.getElementById("ins-ram-val");
          if (rv) rv.textContent = ramPct.toFixed(1) + "%";
          var rb = document.getElementById("ins-ram-bar");
          if (rb) rb.style.width = Math.max(0, Math.min(100, ramPct)) + "%";
          var sv = document.getElementById("ins-ssd-val");
          if (sv) sv.textContent = ssdGb.toFixed(1) + " GB";
          var sb = document.getElementById("ins-ssd-bar");
          if (sb) sb.style.width = Math.max(0, Math.min(100, ssdPct)) + "%";

          var al = document.getElementById("ins-audit-list");
          if (al) {
            al.textContent = "";
            var evs = Array.isArray(d.recent_audit) ? d.recent_audit.slice(0, 6) : [];
            if (!evs.length) {
              al.textContent = t("ins_no_events");
            } else {
              evs.forEach(function (ev) {
                var ln = document.createElement("div");
                var ts = typeof ev.created_at === "number" ? new Date(ev.created_at * 1000).toTimeString().slice(0, 8) : String(ev.created_at || "").slice(11, 19);
                ln.textContent = (ev.event_type || "event") + (ts ? (" · " + ts) : "");
                al.appendChild(ln);
              });
            }
          }

          var nodesBox = document.getElementById("settings-nodes-list");
          if (nodesBox && Array.isArray(bp.nodes)) {
            nodesBox.textContent = "";
            bp.nodes.forEach(function (nd) {
              var nr = document.createElement("div");
              nr.className = "skill-row";
              nr.style.padding = "10px 14px";
              var nl = document.createElement("div");
              var nt = document.createElement("div");
              nt.style.cssText = "font-size:13px;font-weight:600;display:flex;align-items:center;gap:7px;";
              var isHealthy = (nd.enabled !== false) && !nd.draining && (nd.circuit_state !== "OPEN");
              var dot = document.createElement("span");
              dot.className = "mb-dot " + (isHealthy ? "mb-dot-emerald" : "mb-dot-rose");
              nt.appendChild(dot);
              nt.appendChild(document.createTextNode(nd.node_id + " (" + nd.backend_type + ")"));
              var nu = document.createElement("div");
              nu.style.cssText = "font-size:11.5px;font-family:var(--mb-font-mono);color:var(--text-muted);margin-top:2px;";
              nu.textContent = nd.base_url;
              nl.appendChild(nt);
              nl.appendChild(nu);
              nr.appendChild(nl);
              if (nd.node_id && nd.node_id !== "default") {
                var rmNd = document.createElement("button");
                rmNd.type = "button";
                rmNd.className = "mb-icon-btn";
                rmNd.innerHTML = SVG_CLOSE_14;
                rmNd.setAttribute("aria-label", "Remove");
                rmNd.title = "Remove";
                (function (nid) {
                  rmNd.addEventListener("click", async function () {
                    var dr = await fetch("/v1/modelbank/backends/" + encodeURIComponent(nid), {
                      method: "DELETE",
                      headers: buildApiHeaders(false)
                    });
                    if (!handleUnauthorized(dr) && dr.ok) {
                      refreshStatus();
                      showToast(state.lang === "zh" ? "节点已移除" : "Backend removed");
                    }
                  });
                })(nd.node_id);
                nr.appendChild(rmNd);
              }
              nodesBox.appendChild(nr);
            });
          }
        } catch (_e) {}
      }

      /* ==============================================================
         EXTERNAL API SERVER & CONNECT HUB (Strata-Grade Multi-Protocol)
         ============================================================== */
      function sanitizeShellVal(v) {
        return String(v || "").replace(/["'\\`$;\r\n]/g, "");
      }

      function buildClientSnippet(clientId, api, unmaskForCopy) {
        var eps = (api && api.endpoints) || {};
        var baseV1 = sanitizeShellVal(eps.primary_v1 || (window.location.origin + "/v1"));
        var baseRoot = sanitizeShellVal(eps.primary_base || window.location.origin);
        var modelId = sanitizeShellVal(state.model || DEFAULT_MODEL);
        var rawKey = (api && api.require_api_key)
          ? ((unmaskForCopy || state.apiKeyVisible) && api.api_key ? api.api_key : (api.masked_api_key || "YOUR_MODELBANK_API_KEY"))
          : "sk-modelbank-local";
        var apiKeyVal = sanitizeShellVal(rawKey);

        if (clientId === "opencode") {
          return {
            proto: "OpenAI Chat + Tools",
            path: "~/.config/opencode/opencode.json",
            note: state.lang === "zh"
              ? "将此配置保存后直接运行 opencode，自动启用 ModelBank 工具调用与联网专家。"
              : "Save this config and run opencode to use ModelBank chat, tools, and web grounding.",
            code: JSON.stringify({
              "$schema": "https://opencode.ai/config.json",
              "model": "modelbank/" + modelId,
              "provider": {
                "modelbank": {
                  "npm": "@ai-sdk/openai-compatible",
                  "name": "ModelBank",
                  "options": { "baseURL": baseV1, "apiKey": apiKeyVal },
                  "models": (function () { var o = {}; o[modelId] = { "name": shortModelLabel(modelId), "limit": { "context": 131072, "output": 16384 } }; return o; })()
                }
              }
            }, null, 2)
          };
        }
        if (clientId === "codex") {
          return {
            proto: "OpenAI Responses + Tools (/v1/responses)",
            path: "~/.codex/config.toml",
            note: state.lang === "zh"
              ? "ModelBank 原生兼容 OpenAI /v1/responses 流式协议，直接支持 Codex CLI 自主编程。"
              : "ModelBank natively implements /v1/responses SSE streaming for Codex CLI.",
            code: 'model_provider = "modelbank"\nmodel = "' + modelId + '"\n\n[model_providers.modelbank]\nname = "ModelBank"\nbase_url = "' + baseV1 + '"\nwire_api = "responses"\nenv_key = "MODELBANK_API_KEY"\n\n# Terminal:\nexport MODELBANK_API_KEY="' + apiKeyVal + '"\ncodex'
          };
        }
        if (clientId === "claudecode") {
          return {
            proto: "Anthropic Messages + Tools (/v1/messages)",
            path: "Terminal / ~/.claude/settings.json",
            note: state.lang === "zh"
              ? "ModelBank 内置原生 Anthropic /v1/messages 协议适配（含 thinking 与 tool_use），零代理直连 Claude Code。"
              : "Native /v1/messages adapter with thinking blocks and tool_use — zero external proxy required.",
            code: 'export ANTHROPIC_BASE_URL="' + baseRoot + '"\nexport ANTHROPIC_API_KEY="' + apiKeyVal + '"\nexport ANTHROPIC_MODEL="' + modelId + '"\nclaude'
          };
        }
        if (clientId === "cursor") {
          return {
            proto: "OpenAI Compatible (Cursor · Cline · Roo Code · Cherry Studio)",
            path: "Settings → OpenAI API",
            note: state.lang === "zh"
              ? "在 Cursor / Cline / Cherry Studio 中选择 OpenAI Compatible，粘贴下方三项即可接入。"
              : "Select OpenAI Compatible in Cursor, Cline, Roo Code, or Cherry Studio and paste these fields.",
            code: "Base URL : " + baseV1 + "\nAPI Key  : " + apiKeyVal + "\nModel ID : " + modelId
          };
        }
        if (clientId === "hermes") {
          return {
            proto: "Agent OpenAI Chat + Tools",
            path: "~/.hermes/config.yaml",
            note: state.lang === "zh"
              ? "适用于 Hermes Agent、OpenClaw 等自主智能体框架，自动继承本地知识库与 ToolGuard 安全防护。"
              : "Works out-of-the-box with Hermes Agent & OpenClaw, inheriting Knowledge Vault & ToolGuard.",
            code: "model:\n  default: " + modelId + "\n  provider: openai\n  base_url: " + baseV1 + "\n  api_key: " + apiKeyVal + "\n  context_length: 131072"
          };
        }
        return {
          proto: "Python OpenAI SDK & curl",
          path: "Python 3 / Shell",
          note: state.lang === "zh"
            ? "任意 OpenAI SDK 或 HTTP 客户端均可直接调用，支持 reasoning_effort 与流式输出。"
            : "Drop-in compatible with any OpenAI SDK or curl client, including streaming and reasoning_effort.",
          code: 'from openai import OpenAI\n\nclient = OpenAI(base_url="' + baseV1 + '", api_key="' + apiKeyVal + '")\nresp = client.chat.completions.create(\n    model="' + modelId + '",\n    messages=[{"role": "user", "content": "Hello from ModelBank!"}],\n)\nprint(resp.choices[0].message.content)\n\n# curl:\ncurl ' + baseV1 + '/chat/completions \\\n  -H "Content-Type: application/json" \\\n  -H "Authorization: Bearer ' + apiKeyVal + '" \\\n  -d \'{"model":"' + modelId + '","messages":[{"role":"user","content":"Hi"}]}\''
        };
      }

      function renderApiScopeHint(scope, api) {
        var el = document.getElementById("api-scope-hint");
        if (!el) return;
        var caps = (api && api.capabilities) || {};
        var lanIps = Array.isArray(caps.lan_ips) ? caps.lan_ips : [];
        var cf = caps.cloudflared || {};
        var ts = caps.tailscale || {};
        if (scope === "local") {
          el.textContent = t("api_scope_local_hint");
        } else if (scope === "lan") {
          el.textContent = state.lang === "zh"
            ? ("监听 0.0.0.0 供同局域网设备调用" + (lanIps.length ? (" · 检测到本机 IP: " + lanIps.join(", ")) : " · 未检测到局域网 IP"))
            : ("Binds 0.0.0.0 for LAN devices" + (lanIps.length ? (" · Detected IP: " + lanIps.join(", ")) : ""));
        } else if (scope === "cloudflare") {
          el.textContent = cf.installed
            ? (state.lang === "zh" ? "检测到 cloudflared 已就绪 · 将自动创建临时 HTTPS 公网隧道并强制启用 API Key。" : "cloudflared detected · creates a temporary HTTPS tunnel with mandatory API Key.")
            : (state.lang === "zh" ? "未检测到 cloudflared，请先安装：brew install cloudflared（macOS）或 winget install Cloudflare.cloudflared（Windows）。" : "cloudflared not found. Install via `brew install cloudflared` or `winget install Cloudflare.cloudflared`.");
        } else if (scope === "tailscale") {
          el.textContent = ts.ip
            ? (state.lang === "zh" ? ("检测到 Tailscale 组网 IP: " + ts.ip + " · 仅限同一 Tailnet 内安全访问。") : ("Tailscale IP detected: " + ts.ip + " · private tailnet access."))
            : (state.lang === "zh" ? "未检测到活跃的 Tailscale IPv4，请先安装并登录 Tailscale。" : "No active Tailscale IPv4 detected — install & sign in to Tailscale first.");
        }
      }

      function renderApiPanel(syncDraft) {
        var api = state.apiData;
        if (!api) return;
        var shouldSyncDraft = syncDraft !== false;
        var isOn = !!api.enabled;
        var navDot = document.getElementById("nav-api-dot");
        if (navDot) navDot.classList.toggle("is-off", !isOn);

        var badge = document.getElementById("api-live-badge");
        if (badge) {
          badge.className = "mb-badge " + (isOn ? "mb-badge-emerald" : "mb-badge-slate");
          badge.textContent = isOn
            ? (api.dedicated_listener && api.dedicated_listener.listening
                ? ("LIVE · :" + api.dedicated_listener.port)
                : ("LIVE · :" + api.main_port))
            : (state.lang === "zh" ? "已暂停" : "Paused");
        }
        var pbtn = document.getElementById("api-power-btn");
        if (pbtn) {
          pbtn.className = isOn ? "mb-btn mb-btn-danger" : "mb-btn mb-btn-emerald";
          pbtn.textContent = isOn ? t("api_power_on") : t("api_power_off");
        }

        var eps = api.endpoints || {};
        var purl = document.getElementById("api-primary-url");
        if (purl) purl.textContent = eps.primary_v1 || (window.location.origin + "/v1");

        var altBox = document.getElementById("api-alt-urls");
        if (altBox) {
          altBox.textContent = "";
          var alts = [];
          if (eps.local_v1 && eps.local_v1 !== eps.primary_v1) alts.push((state.lang === "zh" ? "本机: " : "Local: ") + eps.local_v1);
          if (Array.isArray(eps.lan_v1) && eps.lan_v1.length && api.access_scope === "lan") {
            eps.lan_v1.slice(0, 2).forEach(function (u) { if (u !== eps.primary_v1) alts.push("LAN: " + u); });
          }
          if (eps.tunnel_v1 && api.access_scope === "cloudflare") alts.push("Tunnel: " + eps.tunnel_v1);
          if (eps.tailscale_v1 && api.access_scope === "tailscale" && eps.tailscale_v1 !== eps.primary_v1) alts.push("Tailscale: " + eps.tailscale_v1);
          alts.forEach(function (txt) {
            var sp = document.createElement("span");
            sp.textContent = txt;
            altBox.appendChild(sp);
          });
        }

        var callsCnt = document.getElementById("api-calls-count");
        var totalReq = (api.metrics && api.metrics.total_requests) || 0;
        if (callsCnt) callsCnt.textContent = totalReq + (state.lang === "zh" ? " 次调用" : " reqs");

        if (shouldSyncDraft) {
          state.apiScopeDraft = api.access_scope || "local";
        }
        Array.prototype.forEach.call(document.querySelectorAll("#api-scope-seg [data-apiscope]"), function (b) {
          b.classList.toggle("is-active", b.getAttribute("data-apiscope") === state.apiScopeDraft);
        });
        renderApiScopeHint(state.apiScopeDraft, api);

        if (shouldSyncDraft) {
          var portInp = document.getElementById("api-port-input");
          if (portInp && document.activeElement !== portInp) {
            portInp.value = api.api_port ? String(api.api_port) : "";
          }
          var corsSw = document.getElementById("api-cors-switch");
          if (corsSw) corsSw.setAttribute("aria-checked", api.cors_allow_all ? "true" : "false");

          var keySw = document.getElementById("api-key-switch");
          if (keySw) keySw.setAttribute("aria-checked", api.require_api_key ? "true" : "false");
        }

        var keyDisp = document.getElementById("api-key-display");
        if (keyDisp) {
          if (!api.has_api_key) {
            keyDisp.textContent = state.lang === "zh" ? "未生成（开启时自动生成）" : "Not generated yet";
          } else {
            keyDisp.textContent = (state.apiKeyVisible && api.api_key) ? api.api_key : (api.masked_api_key || "sk-mb-••••••••");
          }
        }

        // Render active client snippet
        var snip = buildClientSnippet(state.apiClient, api);
        var cpEl = document.getElementById("api-client-proto");
        var cpathEl = document.getElementById("api-client-path");
        var ccodeEl = document.getElementById("api-snippet-code");
        var cnoteEl = document.getElementById("api-client-note");
        if (cpEl) cpEl.textContent = snip.proto;
        if (cpathEl) cpathEl.textContent = snip.path;
        if (ccodeEl) ccodeEl.textContent = snip.code;
        if (cnoteEl) cnoteEl.textContent = snip.note;

        // Re-render latest connectivity test result in active language
        var testResEl = document.getElementById("api-test-result");
        if (testResEl && state.lastApiTest) {
          var td = state.lastApiTest;
          testResEl.style.display = "block";
          testResEl.textContent = td.ok
            ? (state.lang === "zh"
                ? ("连通正常 · " + td.latency_ms + " ms · " + td.models_count + " 个可用模型 (" + td.tested_url + ")")
                : ("Healthy · " + td.latency_ms + " ms · " + td.models_count + " model(s) (" + td.tested_url + ")"))
            : ("HTTP " + (td.http_status || 500));
        }

        // Render recent external API calls
        var recBox = document.getElementById("api-recent-calls");
        if (recBox) {
          recBox.textContent = "";
          var calls = Array.isArray(api.recent_calls) ? api.recent_calls : [];
          if (!calls.length) {
            var emp = document.createElement("div");
            emp.style.cssText = "font-size:12px;color:var(--text-muted);padding:4px 0;";
            emp.textContent = state.lang === "zh" ? "暂无外部 API 调用记录，点击右上角“测试连通性”或使用外部工具发起请求即可实时显示。" : "No API calls recorded yet.";
            recBox.appendChild(emp);
          } else {
            calls.forEach(function (c) {
              var row = document.createElement("div");
              row.className = "api-call-row";
              var left = document.createElement("span");
              left.textContent = (c.method || "POST") + " " + (c.path || "") + " (" + (c.protocol || "") + ")";
              var right = document.createElement("span");
              right.textContent = "HTTP " + (c.status || 200) + " · " + (c.latency_ms || 0) + " ms";
              row.appendChild(left);
              row.appendChild(right);
              recBox.appendChild(row);
            });
          }
        }
      }

      async function refreshApiStatus() {
        try {
          var r = await fetch("/v1/modelbank/api/status", { headers: buildApiHeaders(false) });
          if (!r.ok) return;
          var d = await r.json();
          if (d && d.api) {
            state.apiData = d.api;
            renderApiPanel(true);
          }
        } catch (_e) {}
      }

      async function applyApiConfig(patch) {
        try {
          var r = await fetch("/v1/modelbank/api/config", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify(patch)
          });
          if (handleUnauthorized(r)) return;
          var d = await r.json().catch(function () { return {}; });
          if (!r.ok) {
            showToast((d && d.error && d.error.message) || ("HTTP " + r.status));
            return;
          }
          if (d && d.api) {
            state.apiData = d.api;
            renderApiPanel(true);
            refreshModels();
          }
          if (d && d.key_auto_created) {
            showToast(state.lang === "zh" ? "已自动生成并启用 API Key 保护" : "API Key auto-generated & enabled");
          } else {
            showToast(state.lang === "zh" ? "API 服务配置已生效" : "API settings applied");
          }
        } catch (err) {
          showToast(String(err));
        }
      }

      /* ==============================================================
         CMD+K COMMAND PALETTE (Full Keyboard Nav + Models + Skills + Chats)
         ============================================================== */
      function renderCmdk(q) {
        var box = document.getElementById("cmdk-list");
        if (!box) return;
        box.textContent = "";
        var ql = String(q || "").trim().toLowerCase();
        var items = [
          { lbl: t("nav_new_chat"), fn: function () { cancelActiveStreamForNav(); state.activeChatId = null; switchView("chat"); renderRecents(); renderChatThread(true); } },
          { lbl: t("nav_models"), fn: function () { switchView("models"); } },
          { lbl: t("nav_api"), fn: function () { switchView("api"); } },
          { lbl: t("nav_library"), fn: function () { switchView("library"); } },
          { lbl: t("nav_create"), fn: function () { switchView("create"); } },
          { lbl: t("settings_title"), fn: function () { openModal("settings-modal"); } },
          { lbl: t("cmdk_toggle_theme"), fn: function () { state.theme = state.theme === "light" ? "dark" : "light"; savePrefs(); applyTheme(); } }
        ];
        state.discoveredModels.forEach(function (mid) {
          items.push({ lbl: "Model · " + shortModelLabel(mid), fn: function () { state.model = mid; savePrefs(); renderModelEffortLabel(); switchView("chat"); } });
        });
        state.skills.forEach(function (sk) {
          items.push({ lbl: "Skill · " + skillDisplayName(sk) + (sk.enabled ? " (ON)" : " (OFF)"), fn: function () { toggleSkill(sk.skill_id, !sk.enabled); } });
        });
        state.chats.slice(0, 8).forEach(function (c) {
          items.push({ lbl: "Chat · " + (c.title || "Untitled"), fn: function () { cancelActiveStreamForNav(); state.activeChatId = c.id; switchView("chat"); renderRecents(); renderChatThread(true); } });
        });
        var matched = items.filter(function (it) { return !ql || it.lbl.toLowerCase().indexOf(ql) !== -1; });
        state.cmdkItems = matched;
        if (state.cmdkIndex >= matched.length) state.cmdkIndex = 0;
        matched.forEach(function (it, i) {
          var b = document.createElement("button");
          b.type = "button";
          b.className = "pop-row" + (i === state.cmdkIndex ? " is-kbd-active" : "");
          b.textContent = it.lbl;
          b.addEventListener("click", function () { closeModal("cmdk-modal"); it.fn(); });
          box.appendChild(b);
        });
      }

      /* ==============================================================
         EVENT WIRING
         ============================================================== */
      function init() {
        loadLocalState();
        if (window.innerWidth <= 820) {
          document.getElementById("app-shell").classList.add("sidebar-collapsed");
        }
        applyTheme();
        applyI18n();
        renderModelEffortLabel();
        renderRecents();
        renderChatThread(true);
        updateSendState();

        document.getElementById("brand-home-btn").addEventListener("click", function () {
          cancelActiveStreamForNav();
          state.activeChatId = null;
          switchView("chat");
          renderRecents();
          renderChatThread(true);
        });
        document.getElementById("nav-new-chat").addEventListener("click", function () {
          cancelActiveStreamForNav();
          state.activeChatId = null;
          switchView("chat");
          renderRecents();
          renderChatThread(true);
          var ci = document.getElementById("chat-input");
          if (ci) ci.focus();
        });
        document.getElementById("nav-models").addEventListener("click", function () { switchView("models"); });
        document.getElementById("nav-api").addEventListener("click", function () { switchView("api"); });
        document.getElementById("nav-library").addEventListener("click", function () { switchView("library"); });
        document.getElementById("nav-create").addEventListener("click", function () { switchView("create"); });

        document.getElementById("sidebar-toggle-btn").addEventListener("click", function () {
          document.getElementById("app-shell").classList.toggle("sidebar-collapsed");
        });
        document.getElementById("sidebar-mobile-close").addEventListener("click", function () {
          document.getElementById("app-shell").classList.add("sidebar-collapsed");
        });
        document.getElementById("sidebar-backdrop").addEventListener("click", function () {
          document.getElementById("app-shell").classList.add("sidebar-collapsed");
        });

        document.getElementById("inspector-toggle-btn").addEventListener("click", function () {
          var ins = document.getElementById("inspector-drawer");
          closePreviewDrawer();
          if (ins) {
            var open = ins.classList.toggle("is-open");
            if (open) refreshStatus();
          }
        });
        document.getElementById("inspector-close-btn").addEventListener("click", function () {
          document.getElementById("inspector-drawer").classList.remove("is-open");
        });
        document.getElementById("preview-close-btn").addEventListener("click", closePreviewDrawer);

        document.getElementById("theme-toggle-btn").addEventListener("click", function () {
          state.theme = state.theme === "light" ? "dark" : "light";
          savePrefs(); applyTheme();
        });
        document.getElementById("lang-toggle-btn").addEventListener("click", function () {
          state.lang = state.lang === "zh" ? "en" : "zh";
          savePrefs(); applyI18n();
        });
        document.getElementById("settings-open-btn").addEventListener("click", function () { openModal("settings-modal"); });
        document.getElementById("sb-status-btn").addEventListener("click", function () { switchView("models"); });
        document.getElementById("cmdk-open-btn").addEventListener("click", function () { openModal("cmdk-modal"); });
        var cmdkInp = document.getElementById("cmdk-input");
        cmdkInp.addEventListener("input", function (ev) { state.cmdkIndex = 0; renderCmdk(ev.target.value); });
        cmdkInp.addEventListener("keydown", function (ev) {
          if (!state.cmdkItems.length) return;
          if (ev.key === "ArrowDown") {
            ev.preventDefault();
            state.cmdkIndex = (state.cmdkIndex + 1) % state.cmdkItems.length;
            renderCmdk(cmdkInp.value);
          } else if (ev.key === "ArrowUp") {
            ev.preventDefault();
            state.cmdkIndex = (state.cmdkIndex - 1 + state.cmdkItems.length) % state.cmdkItems.length;
            renderCmdk(cmdkInp.value);
          } else if (ev.key === "Enter") {
            ev.preventDefault();
            var picked = state.cmdkItems[state.cmdkIndex];
            if (picked) { closeModal("cmdk-modal"); picked.fn(); }
          }
        });

        var chatInp = document.getElementById("chat-input");
        chatInp.addEventListener("input", function () { autoResizeInput(); updateSendState(); });
        chatInp.addEventListener("keydown", function (ev) {
          if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); sendChatMessage(); }
        });
        chatInp.addEventListener("paste", function (ev) {
          var items = ev.clipboardData && ev.clipboardData.items;
          if (!items) return;
          for (var i = 0; i < items.length; i++) {
            if (items[i].type && items[i].type.startsWith("image/")) { handleImageFile(items[i].getAsFile()); break; }
          }
        });
        var pill = document.getElementById("composer-pill");
        pill.addEventListener("dragover", function (ev) { ev.preventDefault(); pill.classList.add("is-dragover"); });
        pill.addEventListener("dragleave", function () { pill.classList.remove("is-dragover"); });
        pill.addEventListener("drop", function (ev) {
          ev.preventDefault(); pill.classList.remove("is-dragover");
          if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0]) handleImageFile(ev.dataTransfer.files[0]);
        });
        document.getElementById("send-btn").addEventListener("click", sendChatMessage);

        document.getElementById("cap-plus-btn").addEventListener("click", function (ev) {
          ev.stopPropagation();
          var pop = document.getElementById("cap-popover");
          var wasOpen = pop.classList.contains("is-open");
          closeAllPopovers();
          if (!wasOpen) {
            pop.classList.add("is-open");
            document.getElementById("cap-plus-btn").classList.add("is-open");
          }
        });
        document.getElementById("cap-add-photo").addEventListener("click", function () {
          closeAllPopovers();
          document.getElementById("image-file-input").click();
        });
        document.getElementById("image-file-input").addEventListener("change", function (ev) {
          if (ev.target.files && ev.target.files[0]) handleImageFile(ev.target.files[0]);
          ev.target.value = "";
        });
        Array.prototype.forEach.call(document.querySelectorAll("#cap-popover [data-cap]"), function (row) {
          row.addEventListener("click", function () {
            var k = row.getAttribute("data-cap");
            state.caps[k] = !state.caps[k];
            if (k === "airGap" && state.caps.airGap) state.caps.web = false;
            if (k === "web" && state.caps.web) state.caps.airGap = false;
            savePrefs();
            renderActiveCapChips();
          });
        });
        document.getElementById("cap-open-skills").addEventListener("click", function (ev) {
          ev.stopPropagation();
          closeAllPopovers();
          renderQuickSkillsPopover();
          document.getElementById("skills-popover").classList.add("is-open");
        });
        document.getElementById("manage-skills-link").addEventListener("click", function () { switchView("library"); });

        document.getElementById("model-effort-btn").addEventListener("click", function (ev) {
          ev.stopPropagation();
          var pop = document.getElementById("model-popover");
          var wasOpen = pop.classList.contains("is-open");
          closeAllPopovers();
          if (!wasOpen) { renderDiscoveredModels(); pop.classList.add("is-open"); }
        });
        Array.prototype.forEach.call(document.querySelectorAll("#effort-seg [data-effort]"), function (b) {
          b.addEventListener("click", function () {
            state.effort = b.getAttribute("data-effort");
            savePrefs();
            renderModelEffortLabel();
          });
        });

        Array.prototype.forEach.call(document.querySelectorAll("#models-filter-seg [data-mfilter]"), function (b) {
          b.addEventListener("click", function () {
            state.modelsFilter = b.getAttribute("data-mfilter");
            Array.prototype.forEach.call(document.querySelectorAll("#models-filter-seg .mb-seg-btn"), function (x) {
              x.classList.toggle("is-active", x === b);
            });
            if (state.hardwarePlan) renderHardwarePanel(state.hardwarePlan, state.lastRuntime);
          });
        });
        document.getElementById("hw-refresh-btn").addEventListener("click", function () { refreshHardware(true); });
        document.getElementById("rt-launch-auto-btn").addEventListener("click", function () { launchManagedTier("auto", false); });
        document.getElementById("rt-launch-custom-btn").addEventListener("click", function () { launchManagedTier("auto", true); });
        document.getElementById("rt-stop-btn").addEventListener("click", stopManagedRuntime);

        // External API Server & Connect Hub wiring
        Array.prototype.forEach.call(document.querySelectorAll("#api-scope-seg [data-apiscope]"), function (b) {
          b.addEventListener("click", function () {
            state.apiScopeDraft = b.getAttribute("data-apiscope") || "local";
            Array.prototype.forEach.call(document.querySelectorAll("#api-scope-seg .mb-seg-btn"), function (x) {
              x.classList.toggle("is-active", x === b);
            });
            if (state.apiScopeDraft !== "local") {
              var ksw = document.getElementById("api-key-switch");
              if (ksw) ksw.setAttribute("aria-checked", "true");
              var pi = document.getElementById("api-port-input");
              if (pi && (!pi.value || pi.value === "0")) pi.value = "8080";
            }
            renderApiScopeHint(state.apiScopeDraft, state.apiData);
          });
        });
        Array.prototype.forEach.call(document.querySelectorAll("#api-client-seg [data-apiclient]"), function (b) {
          b.addEventListener("click", function () {
            state.apiClient = b.getAttribute("data-apiclient") || "opencode";
            Array.prototype.forEach.call(document.querySelectorAll("#api-client-seg .mb-seg-btn"), function (x) {
              x.classList.toggle("is-active", x === b);
            });
            renderApiPanel(false);
          });
        });
        document.getElementById("api-cors-switch").addEventListener("click", function () {
          var sw = document.getElementById("api-cors-switch");
          sw.setAttribute("aria-checked", sw.getAttribute("aria-checked") === "true" ? "false" : "true");
        });
        document.getElementById("api-key-switch").addEventListener("click", function () {
          var sw = document.getElementById("api-key-switch");
          sw.setAttribute("aria-checked", sw.getAttribute("aria-checked") === "true" ? "false" : "true");
        });
        document.getElementById("api-power-btn").addEventListener("click", function () {
          var cur = state.apiData ? !!state.apiData.enabled : true;
          applyApiConfig({ enabled: !cur });
        });
        document.getElementById("api-apply-btn").addEventListener("click", function () {
          var rawP = (document.getElementById("api-port-input").value || "").trim();
          var portNum = rawP ? parseInt(rawP, 10) : 0;
          if (isNaN(portNum) || (portNum !== 0 && (portNum < 1024 || portNum > 65535))) {
            showToast(state.lang === "zh" ? "端口需为 0 或 1024–65535" : "Port must be 0 or 1024–65535");
            return;
          }
          applyApiConfig({
            enabled: true,
            access_scope: state.apiScopeDraft,
            api_port: portNum,
            require_api_key: document.getElementById("api-key-switch").getAttribute("aria-checked") === "true",
            cors_allow_all: document.getElementById("api-cors-switch").getAttribute("aria-checked") === "true"
          });
        });
        document.getElementById("api-copy-url-btn").addEventListener("click", function () {
          copyText(document.getElementById("api-primary-url").textContent || "");
        });
        document.getElementById("api-copy-snippet-btn").addEventListener("click", function () {
          var snip = buildClientSnippet(state.apiClient, state.apiData, true);
          copyText((snip && snip.code) || document.getElementById("api-snippet-code").textContent || "");
        });
        document.getElementById("api-key-eye-btn").addEventListener("click", function () {
          state.apiKeyVisible = !state.apiKeyVisible;
          renderApiPanel(false);
        });
        document.getElementById("api-key-copy-btn").addEventListener("click", function () {
          if (state.apiData && state.apiData.api_key) copyText(state.apiData.api_key);
          else showToast(state.lang === "zh" ? "请先开启或生成 API 密钥" : "Enable or generate an API key first");
        });
        document.getElementById("api-key-rotate-btn").addEventListener("click", function () {
          applyApiConfig({ require_api_key: true, rotate_key: true });
        });
        document.getElementById("api-test-btn").addEventListener("click", async function () {
          var resEl = document.getElementById("api-test-result");
          if (resEl) { resEl.style.display = "block"; resEl.textContent = state.lang === "zh" ? "正在探测接口连通性…" : "Probing API endpoint…"; }
          try {
            var r = await fetch("/v1/modelbank/api/test", { method: "POST", headers: buildApiHeaders(true), body: "{}" });
            if (handleUnauthorized(r)) return;
            var d = await r.json();
            state.lastApiTest = d;
            if (resEl) {
              resEl.textContent = d.ok
                ? (state.lang === "zh"
                    ? ("连通正常 · " + d.latency_ms + " ms · " + d.models_count + " 个可用模型 (" + d.tested_url + ")")
                    : ("Healthy · " + d.latency_ms + " ms · " + d.models_count + " model(s) (" + d.tested_url + ")"))
                : ("HTTP " + (d.http_status || r.status));
            }
            refreshApiStatus();
          } catch (err) {
            if (resEl) resEl.textContent = String(err);
          }
        });

        Array.prototype.forEach.call(document.querySelectorAll("#lib-tab-seg [data-libtab]"), function (b) {
          b.addEventListener("click", function () {
            var tab = b.getAttribute("data-libtab");
            Array.prototype.forEach.call(document.querySelectorAll("#lib-tab-seg .mb-seg-btn"), function (x) {
              x.classList.toggle("is-active", x === b);
            });
            document.getElementById("lib-panel-skills").style.display = tab === "skills" ? "block" : "none";
            document.getElementById("lib-panel-knowledge").style.display = tab === "knowledge" ? "flex" : "none";
            document.getElementById("open-skill-modal-btn").style.display = tab === "skills" ? "inline-flex" : "none";
            document.getElementById("open-kb-modal-btn").style.display = tab === "knowledge" ? "inline-flex" : "none";
          });
        });
        document.getElementById("open-skill-modal-btn").addEventListener("click", function () { openModal("skill-modal"); });
        document.getElementById("open-kb-modal-btn").addEventListener("click", function () { openModal("kb-modal"); });
        wireDropdown("dd-sk-fmt", function (val) {
          document.getElementById("sk-lora-id-wrap").style.display = val === "gguf_lora" ? "flex" : "none";
        });
        wireDropdown("dd-node-type", null);
        wireDropdown("dd-mode", async function (val) {
          var r = await fetch("/v1/modelbank/mode", { method: "POST", headers: buildApiHeaders(true), body: JSON.stringify({ mode: val }) });
          if (!handleUnauthorized(r) && r.ok) showToast("Mode: " + val);
        });
        document.getElementById("skill-install-form").addEventListener("submit", async function (ev) {
          ev.preventDefault();
          var fmt = document.getElementById("sk-fmt-input").value;
          var ref = document.getElementById("sk-ref-input").value.trim();
          var payload = {
            skill_id: document.getElementById("sk-id-input").value.trim(),
            name: document.getElementById("sk-name-input").value.trim() || undefined,
            adapter_format: fmt,
            trigger_keywords: document.getElementById("sk-kw-input").value.split(",").map(function (s) { return s.trim(); }).filter(Boolean),
            system_prompt: document.getElementById("sk-prompt-input").value.trim()
          };
          if (fmt === "vllm_lora" && ref) payload.vllm_lora_name = ref;
          if ((fmt === "gguf_lora" || fmt === "peft_dir") && ref) payload.adapter_path = ref;
          if (fmt === "gguf_lora") payload.llamacpp_lora_id = parseInt(document.getElementById("sk-lora-id-input").value || "0", 10);
          var r = await fetch("/v1/modelbank/skills/install", { method: "POST", headers: buildApiHeaders(true), body: JSON.stringify(payload) });
          if (handleUnauthorized(r)) return;
          var d = await r.json();
          if (!r.ok) {
            document.getElementById("skill-form-msg").textContent = (d && d.error && d.error.message) || "Install failed";
          } else {
            closeModal("skill-modal");
            document.getElementById("skill-install-form").reset();
            syncDropdownDisplay(document.getElementById("dd-sk-fmt"), "harness");
            document.getElementById("sk-lora-id-wrap").style.display = "none";
            refreshSkills();
            showToast(state.lang === "zh" ? "技能卡带已安装" : "Skill cartridge installed");
          }
        });

        document.getElementById("kb-search-input").addEventListener("input", function (ev) { refreshKb(ev.target.value); });
        document.getElementById("kb-add-form").addEventListener("submit", async function (ev) {
          ev.preventDefault();
          var r = await fetch("/v1/modelbank/kb", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({
              title: document.getElementById("kb-title-input").value.trim(),
              content: document.getElementById("kb-content-input").value.trim()
            })
          });
          if (handleUnauthorized(r)) return;
          if (r.ok) {
            closeModal("kb-modal");
            document.getElementById("kb-add-form").reset();
            refreshKb();
            showToast(state.lang === "zh" ? "已写入本地知识库" : "Saved to Knowledge Vault");
          }
        });
        document.getElementById("kb-export-btn").addEventListener("click", async function () {
          var r = await fetch("/v1/modelbank/capsule/export", { method: "POST", headers: buildApiHeaders(true), body: "{}" });
          if (handleUnauthorized(r)) return;
          var d = await r.json();
          var name = d.capsule_filename || d.capsule_path || "ok";
          showToast(r.ok ? ((state.lang === "zh" ? "已导出胶囊: " : "Exported: ") + name) : ((d.error && d.error.message) || "Export failed"));
        });
        document.getElementById("kb-cli-restore-btn").addEventListener("click", function () {
          copyText("modelbank capsule-import --data-dir ./modelbank_data --capsule <capsule.tar.gz>");
        });

        Array.prototype.forEach.call(document.querySelectorAll("#create-mode-seg [data-cmode]"), function (b) {
          b.addEventListener("click", function () {
            state.createMode = b.getAttribute("data-cmode");
            Array.prototype.forEach.call(document.querySelectorAll("#create-mode-seg .mb-seg-btn"), function (x) {
              x.classList.toggle("is-active", x === b);
            });
            updateCreateWorkerBadge();
          });
        });

        function renderCreateActionBar(stage, promptText, dlContent, dlFilename, dlMime) {
          var bar = document.createElement("div");
          bar.className = "create-result-bar";
          if (dlContent) {
            var dlBtn = document.createElement("button");
            dlBtn.type = "button";
            dlBtn.className = "mb-btn mb-btn-ghost mb-btn-sm";
            dlBtn.textContent = t("create_download");
            dlBtn.addEventListener("click", function () {
              var blob = new Blob([dlContent], { type: dlMime || "text/plain;charset=utf-8" });
              var url = URL.createObjectURL(blob);
              var a = document.createElement("a");
              a.href = url;
              a.download = dlFilename || "modelbank_creation.txt";
              document.body.appendChild(a);
              a.click();
              document.body.removeChild(a);
              setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
            });
            bar.appendChild(dlBtn);
          }
          var refBtn = document.createElement("button");
          refBtn.type = "button";
          refBtn.className = "mb-btn mb-btn-primary mb-btn-sm";
          refBtn.textContent = t("create_refine");
          refBtn.addEventListener("click", function () {
            switchView("chat");
            var ci = document.getElementById("chat-input");
            if (ci) {
              ci.value = (state.lang === "zh" ? "请继续优化这个创作：" : "Refine this creation: ") + promptText;
              autoResizeInput();
              updateSendState();
              ci.focus();
            }
          });
          bar.appendChild(refBtn);
          stage.appendChild(bar);
        }

        document.getElementById("create-run-btn").addEventListener("click", async function () {
          var prompt = document.getElementById("create-prompt-input").value.trim();
          if (!prompt) return;
          var stage = document.getElementById("create-stage");
          stage.textContent = state.lang === "zh" ? "正在生成…" : "Generating…";
          var ep = (state.createMode === "video" || state.createMode === "3d") ? "/v1/videos/generations" : "/v1/images/generations";
          var body = { prompt: prompt, model: state.model, modality: state.createMode };
          try {
            var r = await fetch(ep, { method: "POST", headers: buildInferenceHeaders(true), body: JSON.stringify(body) });
            if (handleUnauthorized(r)) { stage.textContent = ""; return; }
            var d = await r.json().catch(function () { return {}; });
            if (!r.ok) {
              stage.textContent = (d && d.error && d.error.message) || ("HTTP " + r.status);
              return;
            }
            stage.textContent = "";
            var item = d && d.data && d.data[0] ? d.data[0] : d;
            if (item && item.svg) {
              var ifr = document.createElement("iframe");
              ifr.setAttribute("sandbox", "");
              ifr.setAttribute("referrerpolicy", "no-referrer");
              ifr.srcdoc = wrapPreviewHtml(String(item.svg), true);
              stage.appendChild(ifr);
              renderCreateActionBar(stage, prompt, String(item.svg), "modelbank_art.svg", "image/svg+xml");
            } else if (item && item.artifact && (item.format === "html" || item.format === "html_animation" || String(item.artifact).trim().startsWith("<"))) {
              var ifr2 = document.createElement("iframe");
              ifr2.setAttribute("sandbox", "allow-scripts");
              ifr2.setAttribute("referrerpolicy", "no-referrer");
              ifr2.srcdoc = wrapPreviewHtml(String(item.artifact), false);
              stage.appendChild(ifr2);
              renderCreateActionBar(stage, prompt, String(item.artifact), "modelbank_scene.html", "text/html");
            } else if (item && item.artifact && item.format === "script") {
              var scBox = document.createElement("div");
              scBox.className = "code-block";
              scBox.style.width = "100%";
              var scPre = document.createElement("pre");
              scPre.textContent = String(item.artifact);
              scBox.appendChild(scPre);
              stage.appendChild(scBox);
              renderCreateActionBar(stage, prompt, String(item.artifact), "modelbank_scene.py", "text/x-python");
            } else if (item && item.url && /^https?:\/\//i.test(String(item.url))) {
              var extImg = document.createElement("img");
              extImg.src = String(item.url);
              extImg.alt = "Generated output";
              stage.appendChild(extImg);
              renderCreateActionBar(stage, prompt, "", "", "");
            } else if (item && item.b64_json) {
              var rawMime = String(item.mime_type || "image/png").trim();
              var safeMime = SAFE_IMAGE_MIME_RE.test(rawMime) ? rawMime : "image/png";
              var img = document.createElement("img");
              img.src = "data:" + safeMime + ";base64," + item.b64_json;
              img.alt = "Generated output";
              stage.appendChild(img);
              renderCreateActionBar(stage, prompt, "", "", "");
            } else {
              var pre = document.createElement("pre");
              pre.style.cssText = "margin:0;font-size:12px;max-width:100%;overflow:auto;";
              pre.textContent = JSON.stringify(d, null, 2);
              stage.appendChild(pre);
              renderCreateActionBar(stage, prompt, JSON.stringify(d, null, 2), "modelbank_output.json", "application/json");
            }
          } catch (err) {
            stage.textContent = String(err);
          }
        });

        Array.prototype.forEach.call(document.querySelectorAll("#settings-nav [data-stab]"), function (b) {
          b.addEventListener("click", function () { switchSettingsTab(b.getAttribute("data-stab")); });
        });
        Array.prototype.forEach.call(document.querySelectorAll("#set-theme-seg [data-set-theme]"), function (b) {
          b.addEventListener("click", function () { state.theme = b.getAttribute("data-set-theme"); savePrefs(); applyTheme(); });
        });
        Array.prototype.forEach.call(document.querySelectorAll("#set-lang-seg [data-set-lang]"), function (b) {
          b.addEventListener("click", function () { state.lang = b.getAttribute("data-set-lang"); savePrefs(); applyI18n(); });
        });
        document.getElementById("save-admin-key-btn").addEventListener("click", function () {
          setAdminKey(document.getElementById("admin-api-key-input").value);
          showToast(state.lang === "zh" ? "管理员密钥已保存（当前会话）" : "Admin API key saved (session only)");
          refreshApiStatus().then(function () { refreshModels(); });
          refreshStatus();
          refreshSkills();
        });
        document.getElementById("add-node-btn").addEventListener("click", async function () {
          var r = await fetch("/v1/modelbank/backends", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({
              node_id: document.getElementById("node-id-input").value.trim(),
              base_url: document.getElementById("node-url-input").value.trim(),
              backend_type: document.getElementById("node-type-select").value
            })
          });
          if (handleUnauthorized(r)) return;
          if (r.ok) {
            document.getElementById("node-id-input").value = "";
            document.getElementById("node-url-input").value = "";
            refreshStatus();
            showToast(state.lang === "zh" ? "节点已热接入" : "Backend attached");
          } else {
            var d = await r.json().catch(function () { return {}; });
            showToast((d && d.error && d.error.message) || ("HTTP " + r.status));
          }
        });

        Array.prototype.forEach.call(document.querySelectorAll(".modal-close-btn"), function (b) {
          b.addEventListener("click", function () { closeModal(b.getAttribute("data-close")); });
        });
        Array.prototype.forEach.call(document.querySelectorAll(".modal-backdrop"), function (bd) {
          bd.addEventListener("click", function (ev) { if (ev.target === bd) bd.classList.remove("is-open"); });
        });
        document.addEventListener("click", function (ev) {
          var pillEl = document.getElementById("composer-pill");
          if (pillEl && !pillEl.contains(ev.target)) closeAllPopovers();
          closeAllDropdowns(null);
        });
        document.addEventListener("keydown", function (ev) {
          if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") { ev.preventDefault(); openModal("cmdk-modal"); }
          if (ev.key === "Escape") {
            if (closeAllDropdowns(null)) return;
            var hadPop = !!document.querySelector(".floating-popover.is-open");
            closeAllPopovers();
            if (hadPop) return;
            ["settings-modal", "skill-modal", "kb-modal", "cmdk-modal"].forEach(closeModal);
          }
        });

        refreshHardware(false);
        refreshApiStatus().then(function () { refreshModels(); });
        refreshSkills();
        refreshStatus();
      }

      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
      else init();
    })();
  </script>
</body>
</html>
"""

_TEMPLATE_TOKEN_RE = re.compile(
    r"__MODELBANK_THEME_CSS__|__DEFAULT_MODEL_JSON__|__MODELBANK_VERSION__"
)


def render_control_plane_html(
    default_model: str = "ModelBank/Qwen4-35B-A3B-ModelBank",
    version: str = "2.0.0",
) -> str:
    """Render the self-contained ModelBank Studio 2.0 HTML document safely in a single pass."""
    safe_css = re.sub(r"</style", r"<\\/style", load_theme_css(), flags=re.IGNORECASE)
    safe_model_json = (
        json.dumps(str(default_model or "ModelBank/Qwen4-35B-A3B-ModelBank"), ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    safe_version = html.escape(str(version or "2.0.0"), quote=True)
    replacements = {
        "__MODELBANK_THEME_CSS__": safe_css,
        "__DEFAULT_MODEL_JSON__": safe_model_json,
        "__MODELBANK_VERSION__": safe_version,
    }
    return _TEMPLATE_TOKEN_RE.sub(lambda m: replacements[m.group(0)], _STUDIO_HTML_TEMPLATE)
