"""Zero-dependency branded ModelBank Studio Web UI (modelbank.ai Swiss Monochrome + Live Emerald).

Aligned directly to https://modelbank.ai visual identity:
  - Light Canvas / Rail:  #FFFFFF / #FAFAFA / #F6F6F7 (Default Swiss Light-First)
  - Dark OLED Canvas:     #0A0A0A / #111113 / #18181B (1-Click Dark Mode)
  - Primary Ink / CTA:    #0A0A0A / #18181B with #FFFFFF ink
  - Signature Live Accent: Emerald #22C55E / Deep Emerald #007552 / Tint #E8F8EE
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

_DEFAULT_THEME_CSS = """\
:root {
  --mb-obsidian: #090E1A;
  --mb-obsidian-alt: #0B1120;
  --mb-ink: #0A0A0A;
  --mb-ink-elevated: #18181B;
  --mb-emerald: #22C55E;
  --mb-emerald-mid: #16A34A;
  --mb-emerald-deep: #007552;
  --mb-emerald-soft: #E8F8EE;
  --mb-emerald-border: #BBF7D0;
  --mb-cyan: #38BDF8;
  --mb-indigo: #4F46E5;
  --mb-slate: #71717A;
  --mb-platinum: #FAFAFA;
  --mb-gold: #F59E0B;
  --mb-rose: #E11D48;
  --bg-canvas: #FFFFFF;
  --bg-sidebar: #FAFAFA;
  --bg-surface: #FFFFFF;
  --bg-surface-subtle: #F6F6F7;
  --bg-surface-muted: #F4F4F5;
  --bg-surface-elevated: #FFFFFF;
  --bg-hover: #F4F4F5;
  --bg-active: #E8F8EE;
  --bg-code: #F6F6F7;
  --bg-user-bubble: #F4F4F5;
  --text-primary: #0A0A0A;
  --text-secondary: #3F3F46;
  --text-muted: #606069;
  --text-faint: #71717A;
  --border: #E2E2E5;
  --border-subtle: #ECECEE;
  --border-hover: #D4D4D8;
  --border-strong: rgba(0, 117, 82, 0.36);
  --accent-primary: #007552;
  --accent-live: #22C55E;
  --shadow-card: 0 1px 2px rgba(10, 10, 10, 0.03), 0 4px 14px rgba(10, 10, 10, 0.025);
  --shadow-composer: 0 10px 36px rgba(10, 10, 10, 0.06), 0 2px 8px rgba(10, 10, 10, 0.03);
  --shadow-popover: 0 14px 40px rgba(10, 10, 10, 0.12), 0 2px 8px rgba(10, 10, 10, 0.05);
  --mb-radius-3xl: 24px;
  --mb-radius-xl: 18px;
  --mb-radius-lg: 14px;
  --mb-radius: 12px;
  --mb-radius-sm: 9px;
  --mb-radius-xs: 6px;
  --mb-font-sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Inter", "Segoe UI", Roboto, sans-serif;
  --mb-font-mono: ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  --badge-cyan-bg: #E8F8EE; --badge-cyan-fg: #007552; --badge-cyan-bd: #BBF7D0;
  --badge-indigo-bg: #F4F4F5; --badge-indigo-fg: #18181B; --badge-indigo-bd: #E2E2E5;
  --badge-gold-bg: #FEF3C7; --badge-gold-fg: #92400E; --badge-gold-bd: #FDE68A;
  --badge-emerald-bg: #E8F8EE; --badge-emerald-fg: #007552; --badge-emerald-bd: #BBF7D0;
  --badge-rose-bg: #FFF1F2; --badge-rose-fg: #BE123C; --badge-rose-bd: #FECDD3;
  --badge-slate-bg: #F4F4F5; --badge-slate-fg: #52525B; --badge-slate-bd: #E2E2E5;
  --badge-platinum-bg: #18181B; --badge-platinum-fg: #FFFFFF; --badge-platinum-bd: #27272A;
}
[data-theme="dark"] {
  --bg-canvas: #0A0A0A; --bg-sidebar: #111113; --bg-surface: #18181B;
  --bg-surface-subtle: #121215; --bg-surface-muted: #1F1F23; --bg-surface-elevated: #202024;
  --bg-hover: #222226; --bg-active: rgba(34, 197, 94, 0.12);
  --bg-code: #0E0E11; --bg-user-bubble: #1F1F23;
  --text-primary: #FAFAFA; --text-secondary: #D4D4D8; --text-muted: #A1A1AA; --text-faint: #71717A;
  --border: rgba(255, 255, 255, 0.10); --border-subtle: rgba(255, 255, 255, 0.06);
  --border-hover: rgba(255, 255, 255, 0.18); --border-strong: rgba(34, 197, 94, 0.44);
  --accent-primary: #22C55E; --accent-live: #22C55E;
  --shadow-card: 0 1px 2px rgba(0, 0, 0, 0.36), 0 8px 24px rgba(0, 0, 0, 0.28);
  --shadow-composer: 0 14px 40px rgba(0, 0, 0, 0.56), 0 0 0 1px rgba(255, 255, 255, 0.09);
  --shadow-popover: 0 18px 46px rgba(0, 0, 0, 0.68), 0 0 0 1px rgba(255, 255, 255, 0.12);
  --badge-cyan-bg: rgba(34, 197, 94, 0.13); --badge-cyan-fg: #4ADE80; --badge-cyan-bd: rgba(34, 197, 94, 0.30);
  --badge-indigo-bg: rgba(255, 255, 255, 0.07); --badge-indigo-fg: #E4E4E7; --badge-indigo-bd: rgba(255, 255, 255, 0.14);
  --badge-gold-bg: rgba(245, 158, 11, 0.14); --badge-gold-fg: #FBBF24; --badge-gold-bd: rgba(245, 158, 11, 0.32);
  --badge-emerald-bg: rgba(34, 197, 94, 0.14); --badge-emerald-fg: #4ADE80; --badge-emerald-bd: rgba(34, 197, 94, 0.32);
  --badge-rose-bg: rgba(244, 63, 94, 0.15); --badge-rose-fg: #FB7185; --badge-rose-bd: rgba(244, 63, 94, 0.34);
  --badge-slate-bg: rgba(255, 255, 255, 0.06); --badge-slate-fg: #A1A1AA; --badge-slate-bd: rgba(255, 255, 255, 0.12);
  --badge-platinum-bg: #FAFAFA; --badge-platinum-fg: #0A0A0A; --badge-platinum-bd: #E4E4E7;
}
.mb-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border-radius: var(--mb-radius-sm); padding: 8px 14px; font-size: 13px; font-weight: 500; line-height: 1.25; font-family: var(--mb-font-sans); cursor: pointer; border: 1px solid transparent; white-space: nowrap; transition: background 150ms ease, border-color 150ms ease, color 150ms ease, transform 90ms ease, opacity 150ms ease; }
.mb-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.mb-btn-primary { background: #0A0A0A; color: #FFFFFF; border-color: #0A0A0A; }
.mb-btn-primary:hover:not(:disabled) { background: #27272A; }
[data-theme="dark"] .mb-btn-primary { background: #22C55E; color: #052E16; border-color: #22C55E; font-weight: 600; }
.mb-btn-ghost { background: var(--bg-surface); color: var(--text-secondary); border-color: var(--border); }
.mb-btn-ghost:hover:not(:disabled) { color: var(--text-primary); border-color: var(--border-hover); background: var(--bg-hover); }
.mb-btn-danger { background: var(--badge-rose-bg); color: var(--badge-rose-fg); border-color: var(--badge-rose-bd); }
.mb-btn-sm { padding: 5px 10px; font-size: 12px; border-radius: var(--mb-radius-xs); }
.mb-badge { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 500; font-family: var(--mb-font-mono); border: 1px solid transparent; white-space: nowrap; line-height: 1.35; }
.mb-badge-sans { font-family: var(--mb-font-sans); }
.mb-badge-cyan { background: var(--badge-cyan-bg); color: var(--badge-cyan-fg); border-color: var(--badge-cyan-bd); }
.mb-badge-indigo { background: var(--badge-indigo-bg); color: var(--badge-indigo-fg); border-color: var(--badge-indigo-bd); }
.mb-badge-gold { background: var(--badge-gold-bg); color: var(--badge-gold-fg); border-color: var(--badge-gold-bd); }
.mb-badge-emerald { background: var(--badge-emerald-bg); color: var(--badge-emerald-fg); border-color: var(--badge-emerald-bd); }
.mb-badge-rose { background: var(--badge-rose-bg); color: var(--badge-rose-fg); border-color: var(--badge-rose-bd); }
.mb-badge-slate { background: var(--badge-slate-bg); color: var(--badge-slate-fg); border-color: var(--badge-slate-bd); }
.mb-badge-platinum { background: var(--badge-platinum-bg); color: var(--badge-platinum-fg); border-color: var(--badge-platinum-bd); }
.mb-dot { width: 7px; height: 7px; border-radius: 999px; display: inline-block; flex-shrink: 0; }
.mb-dot-emerald { background: #22C55E; box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.22); }
.mb-dot-gold { background: #F59E0B; box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.22); }
.mb-dot-rose { background: #E11D48; box-shadow: 0 0 0 3px rgba(225, 29, 72, 0.20); }
.mb-dot-cyan { background: #22C55E; box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.20); }
.mb-card { background: var(--bg-surface); border: 1px solid var(--border); border-radius: var(--mb-radius-lg); padding: 22px; box-shadow: var(--shadow-card); }
.mb-input, .mb-select, .mb-textarea-field { background: var(--bg-surface-subtle); color: var(--text-primary); border: 1px solid var(--border); border-radius: var(--mb-radius-sm); padding: 9px 12px; font-size: 13px; font-family: var(--mb-font-sans); outline: none; width: 100%; }
.mb-input-mono { font-family: var(--mb-font-mono); font-size: 12.5px; }
.mb-gauge-track { position: relative; width: 100%; height: 8px; border-radius: 999px; background: var(--bg-surface-muted); overflow: hidden; }
.mb-gauge-fill { height: 100%; border-radius: 999px; transition: width 320ms cubic-bezier(0.22, 1, 0.36, 1); }
.mb-gauge-cyan { background: linear-gradient(90deg, #007552, #22C55E); }
.mb-gauge-indigo { background: linear-gradient(90deg, #18181B, #52525B); }
.mb-gauge-gold { background: linear-gradient(90deg, #D97706, #F59E0B); }
.mb-bubble { font-size: 15px; line-height: 1.68; word-break: break-word; }
.mb-bubble-user { align-self: flex-end; max-width: 78%; padding: 11px 16px; border-radius: 18px; border-bottom-right-radius: 5px; background: var(--bg-user-bubble); border: 1px solid var(--border); color: var(--text-primary); }
.mb-bubble-assistant { align-self: flex-start; width: 100%; padding: 4px 2px; color: var(--text-primary); }
.mb-toast { position: fixed; bottom: 24px; right: 24px; z-index: 140; display: inline-flex; align-items: center; gap: 8px; padding: 10px 16px; border-radius: 12px; background: #0A0A0A; border: 1px solid rgba(34, 197, 94, 0.36); color: #FAFAFA; font-size: 13px; font-weight: 500; box-shadow: var(--shadow-popover); opacity: 0; transform: translateY(10px); pointer-events: none; transition: opacity 180ms ease, transform 180ms ease; }
.mb-toast.show { opacity: 1; transform: translateY(0); }
"""


def load_theme_css() -> str:
    """Load assets/modelbank_theme.css (checking PyInstaller _MEIPASS first), else return embedded design tokens."""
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


_STUDIO_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ModelBank Studio — ModelBank AI</title>
  <style>
__MODELBANK_THEME_CSS__

    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      height: 100%;
      background: var(--bg-canvas);
      color: var(--text-primary);
      font-family: var(--mb-font-sans);
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
    }

    /* ==============================================================
       Desktop Shell (244px Soft-Cool Rail + Luminous Main Canvas)
       ============================================================== */
    .studio-app {
      display: grid;
      grid-template-columns: 244px minmax(0, 1fr);
      height: 100vh;
      overflow: hidden;
      background: var(--bg-canvas);
    }

    /* Left Sidebar (Airy Swiss Monochrome Minimalism) */
    .studio-sidebar {
      display: flex;
      flex-direction: column;
      background: var(--bg-sidebar);
      border-right: 1px solid var(--border);
      padding: 14px 12px 12px;
      height: 100vh;
      overflow: hidden;
      z-index: 30;
    }
    .sidebar-top-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      padding: 2px 6px 12px;
    }
    .brand-lockup {
      display: flex;
      align-items: center;
      gap: 7px;
      min-width: 0;
      cursor: pointer;
    }
    .brand-name {
      font-size: 15px;
      font-weight: 700;
      letter-spacing: -0.025em;
      color: var(--text-primary);
      white-space: nowrap;
    }
    .brand-ver {
      font-family: var(--mb-font-mono);
      font-size: 10px;
      font-weight: 600;
      color: var(--text-muted);
      background: var(--bg-hover);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 1px 6px;
      flex-shrink: 0;
    }
    .rail-icon-btn {
      width: 30px;
      height: 30px;
      border-radius: 8px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--text-muted);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      cursor: pointer;
      transition: background 140ms ease, color 140ms ease, border-color 140ms ease;
    }
    .rail-icon-btn:hover {
      background: var(--bg-hover);
      color: var(--text-primary);
    }
    .rail-icon-btn.active {
      background: var(--bg-active);
      color: var(--accent-primary);
    }

    .sidebar-search-wrap {
      display: none;
      padding: 0 4px 10px;
    }
    .sidebar-search-wrap.open {
      display: block;
    }
    .sidebar-search-input {
      width: 100%;
      padding: 7px 10px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-primary);
      font-size: 12.5px;
      font-family: var(--mb-font-sans);
      outline: none;
    }
    .sidebar-search-input:focus {
      border-color: var(--accent-primary);
    }

    /* 5 Calm Navigation Links (Swiss Monochrome + Emerald Active Tint) */
    .nav-links {
      display: flex;
      flex-direction: column;
      gap: 2px;
      padding-bottom: 12px;
    }
    .nav-link {
      display: flex;
      align-items: center;
      gap: 10px;
      width: 100%;
      padding: 8px 10px;
      border-radius: 10px;
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 14px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      text-align: left;
      cursor: pointer;
      transition: background 130ms ease, color 130ms ease;
    }
    .nav-link svg {
      width: 16px;
      height: 16px;
      flex-shrink: 0;
      color: var(--text-muted);
      transition: color 130ms ease;
    }
    .nav-link:hover {
      background: var(--bg-hover);
      color: var(--text-primary);
    }
    .nav-link:hover svg {
      color: var(--text-primary);
    }
    .nav-link.active {
      background: var(--bg-active);
      color: var(--accent-primary);
      font-weight: 600;
    }
    .nav-link.active svg {
      color: var(--accent-primary);
    }

    /* Projects & Recents Scroll Region */
    .sidebar-scroll-body {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      padding: 6px 0 8px;
      border-top: 1px solid var(--border-subtle);
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .rail-group-title {
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.04em;
      color: var(--text-faint);
      padding: 2px 10px 4px;
    }
    .project-item,
    .recent-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      width: 100%;
      padding: 7px 10px;
      border-radius: 9px;
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 13px;
      font-family: var(--mb-font-sans);
      text-align: left;
      cursor: pointer;
      transition: background 120ms ease, color 120ms ease;
    }
    .project-item:hover,
    .recent-item:hover {
      background: var(--bg-hover);
      color: var(--text-primary);
    }
    .recent-item.active {
      background: var(--bg-active);
      color: var(--accent-primary);
      font-weight: 500;
    }
    .recent-title {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      flex: 1;
    }
    .recent-del {
      opacity: 0;
      border: none;
      background: transparent;
      color: var(--text-faint);
      cursor: pointer;
      padding: 0 3px;
      font-size: 14px;
      line-height: 1;
      border-radius: 4px;
    }
    .recent-item:hover .recent-del {
      opacity: 1;
    }
    .recent-del:hover {
      color: var(--mb-rose);
      background: var(--badge-rose-bg);
    }

    /* Bottom Pinned Minimal Utility Bar */
    .sidebar-bottom-bar {
      margin-top: auto;
      padding-top: 10px;
      border-top: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
    }
    .org-mini-link {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      text-decoration: none;
      color: var(--text-secondary);
      font-size: 12px;
      font-weight: 600;
      padding: 4px 5px;
      border-radius: 8px;
      transition: background 130ms ease, color 130ms ease;
      min-width: 0;
      flex-shrink: 0;
    }
    .org-mini-link:hover {
      background: var(--bg-hover);
      color: var(--text-primary);
    }
    .org-avatar {
      width: 22px;
      height: 22px;
      border-radius: 6px;
      background: #0A0A0A;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .bottom-controls {
      display: flex;
      align-items: center;
      gap: 2px;
      flex-shrink: 0;
    }
    .mini-pill-btn {
      height: 26px;
      min-width: 26px;
      padding: 0 5px;
      border-radius: 7px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--text-muted);
      font-size: 11px;
      font-weight: 600;
      font-family: var(--mb-font-sans);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: background 130ms ease, color 130ms ease, border-color 130ms ease;
    }
    .mini-pill-btn:hover {
      background: var(--bg-hover);
      color: var(--text-primary);
      border-color: var(--border);
    }

    /* ==============================================================
       Main Luminous Stage
       ============================================================== */
    .studio-main {
      position: relative;
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
      background: var(--bg-canvas);
    }
    [data-theme="dark"] .studio-main {
      background:
        radial-gradient(ellipse at 50% -14%, rgba(34, 197, 94, 0.07), transparent 54%),
        var(--bg-canvas);
    }
    .mobile-topbar {
      display: none;
      align-items: center;
      justify-content: space-between;
      padding: 10px 14px;
      background: var(--bg-sidebar);
      border-bottom: 1px solid var(--border);
      z-index: 25;
    }
    .sidebar-backdrop {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.35);
      backdrop-filter: blur(3px);
      z-index: 28;
    }

    /* Workspaces */
    .studio-view {
      display: none;
      flex: 1;
      min-height: 0;
      flex-direction: column;
    }
    .studio-view.active {
      display: flex;
    }
    .view-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 36px 44px 64px;
    }
    .view-container {
      max-width: 1080px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 24px;
    }
    .view-header {
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }
    .view-title {
      margin: 0;
      font-size: 24px;
      font-weight: 700;
      letter-spacing: -0.025em;
      color: var(--text-primary);
    }
    .view-subtitle {
      margin: 6px 0 0;
      font-size: 14px;
      color: var(--text-muted);
      line-height: 1.55;
    }

    /* ==============================================================
       VIEW 1: SERENE CENTERED CHAT STAGE (Swiss Editorial Grade)
       ============================================================== */
    .chat-telemetry-strip {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 8px;
      padding: 14px 24px 4px;
      flex-shrink: 0;
      z-index: 12;
    }
    .whisper-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 5px 11px;
      border-radius: 999px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      color: var(--text-muted);
      font-size: 11.5px;
      font-family: var(--mb-font-mono);
      line-height: 1.2;
    }
    .whisper-icon-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 5px 9px;
      border-radius: 999px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      color: var(--text-muted);
      font-size: 11.5px;
      font-family: var(--mb-font-sans);
      cursor: pointer;
      transition: border-color 140ms ease, color 140ms ease;
    }
    .whisper-icon-pill:hover {
      border-color: var(--border-hover);
      color: var(--text-primary);
    }

    /* Empty Centered vs Active Conversation Layout */
    .chat-body-wrap {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      position: relative;
    }
    .chat-body-wrap.is-empty {
      justify-content: center;
      align-items: center;
      padding: 0 24px 48px;
    }
    .chat-body-wrap.is-empty .chat-messages-scroll {
      display: none;
    }
    .chat-body-wrap.is-empty .chat-greeting-box {
      display: flex;
    }
    .chat-body-wrap.is-empty .composer-region {
      width: 100%;
      max-width: 760px;
      padding: 0;
    }
    .chat-body-wrap.is-empty .quick-prompts-row {
      display: flex;
    }

    .chat-body-wrap:not(.is-empty) .chat-greeting-box {
      display: none;
    }
    .chat-body-wrap:not(.is-empty) .quick-prompts-row {
      display: none;
    }
    .chat-body-wrap:not(.is-empty) .chat-messages-scroll {
      display: flex;
      flex: 1;
      overflow-y: auto;
      padding: 16px 24px 28px;
      flex-direction: column;
    }
    .chat-body-wrap:not(.is-empty) .composer-region {
      width: 100%;
      padding: 8px 24px 22px;
      flex-shrink: 0;
    }

    /* Greeting Hero */
    .chat-greeting-box {
      flex-direction: column;
      align-items: center;
      text-align: center;
      margin-bottom: 26px;
    }
    .mb-prism-wrap {
      width: 54px;
      height: 54px;
      border-radius: 15px;
      background: #0A0A0A;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-bottom: 18px;
      box-shadow: 0 8px 24px rgba(10, 10, 10, 0.14), 0 2px 6px rgba(10, 10, 10, 0.08);
    }
    [data-theme="dark"] .mb-prism-wrap {
      border: 1px solid rgba(255, 255, 255, 0.14);
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(34, 197, 94, 0.14);
    }
    .greeting-heading {
      margin: 0;
      font-size: 28px;
      font-weight: 650;
      letter-spacing: -0.03em;
      color: var(--text-primary);
      line-height: 1.25;
    }

    /* Floating Rounded-3xl Composer Card */
    .composer-card {
      position: relative;
      width: 100%;
      max-width: 760px;
      margin: 0 auto;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: var(--mb-radius-3xl);
      padding: 16px 16px 14px 16px;
      box-shadow: var(--shadow-composer);
      transition: border-color 160ms ease, box-shadow 160ms ease;
    }
    .composer-card:focus-within {
      border-color: var(--border-strong);
      box-shadow: 0 12px 38px rgba(10, 10, 10, 0.07), 0 0 0 3px rgba(34, 197, 94, 0.10);
    }
    [data-theme="dark"] .composer-card:focus-within {
      box-shadow: 0 14px 44px rgba(0, 0, 0, 0.55), 0 0 0 3px rgba(34, 197, 94, 0.14);
    }

    .attach-chip {
      display: none;
      align-items: center;
      gap: 9px;
      padding: 5px 10px 5px 6px;
      margin-bottom: 10px;
      border-radius: 12px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      width: fit-content;
    }
    .attach-chip.has-file {
      display: inline-flex;
    }
    .attach-thumb {
      width: 34px;
      height: 34px;
      border-radius: 8px;
      object-fit: cover;
      border: 1px solid var(--border);
    }

    .composer-textarea {
      width: 100%;
      resize: none;
      border: none;
      background: transparent;
      color: var(--text-primary);
      font-family: var(--mb-font-sans);
      font-size: 15px;
      line-height: 1.55;
      min-height: 36px;
      max-height: 180px;
      outline: none;
      padding: 2px 4px 10px 2px;
    }
    .composer-textarea::placeholder {
      color: var(--text-faint);
    }

    .composer-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px 10px;
      padding-top: 6px;
    }
    .composer-left {
      display: flex;
      align-items: center;
      gap: 6px;
      flex: 1 1 220px;
      min-width: 0;
    }
    .composer-right {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: nowrap;
      flex-shrink: 0;
      margin-left: auto;
    }

    /* Circular + Button & Floating Capabilities Popover */
    .plus-menu-wrap {
      position: relative;
      flex-shrink: 0;
    }
    .plus-circle-btn {
      width: 32px;
      height: 32px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      color: var(--text-secondary);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      transition: background 140ms ease, border-color 140ms ease, color 140ms ease, transform 160ms ease;
    }
    .plus-circle-btn:hover {
      background: var(--bg-hover);
      border-color: var(--border-hover);
      color: var(--text-primary);
    }
    .plus-circle-btn.open {
      background: var(--bg-active);
      border-color: var(--border-strong);
      color: var(--accent-primary);
      transform: rotate(45deg);
    }

    .floating-popover {
      display: none;
      position: absolute;
      bottom: calc(100% + 10px);
      left: 0;
      width: 278px;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 6px;
      box-shadow: var(--shadow-popover);
      z-index: 60;
    }
    /* In centered empty-chat mode, open popovers cleanly DOWNWARD so they never cover the logo, greeting, or input */
    .chat-body-wrap.is-empty .floating-popover {
      bottom: auto;
      top: calc(100% + 10px);
    }
    .floating-popover.align-right {
      left: auto;
      right: 0;
      width: 310px;
    }
    .floating-popover.open {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .pop-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      width: 100%;
      padding: 8px 10px;
      border-radius: 10px;
      border: none;
      background: transparent;
      color: var(--text-primary);
      font-size: 13px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      cursor: pointer;
      text-align: left;
      transition: background 120ms ease;
    }
    .pop-item:hover {
      background: var(--bg-hover);
    }
    .pop-item-left {
      display: flex;
      align-items: center;
      gap: 9px;
      min-width: 0;
    }
    .pop-check {
      font-size: 13px;
      font-weight: 700;
      color: var(--accent-primary);
      width: 16px;
      text-align: center;
      flex-shrink: 0;
    }
    .pop-divider {
      height: 1px;
      background: var(--border);
      margin: 4px 6px;
    }

    /* Inline Compact Feature Chips Next to + */
    .inline-cap-pills {
      display: flex;
      align-items: center;
      gap: 5px;
      flex-wrap: wrap;
      min-width: 0;
    }
    .cap-chip {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      height: 26px;
      line-height: 1;
      padding: 0 9px;
      box-sizing: border-box;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      color: var(--text-secondary);
      font-size: 11.5px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      white-space: nowrap;
      cursor: pointer;
      transition: background 130ms ease, border-color 130ms ease, color 130ms ease;
    }
    .cap-chip svg {
      flex-shrink: 0;
    }
    .cap-chip:hover {
      border-color: var(--border-hover);
      background: var(--bg-hover);
    }
    .cap-chip.is-active {
      background: var(--bg-active);
      border-color: var(--badge-emerald-bd);
      color: var(--accent-primary);
    }
    .cap-chip.is-offline {
      background: var(--badge-gold-bg);
      border-color: var(--badge-gold-bd);
      color: var(--badge-gold-fg);
    }

    /* Right Side: Model & Effort Pill + Mic + Circular Send */
    .model-effort-wrap {
      position: relative;
    }
    .model-effort-btn {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      height: 32px;
      padding: 0 11px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      color: var(--text-secondary);
      font-size: 12px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      white-space: nowrap;
      max-width: 240px;
      cursor: pointer;
      transition: background 130ms ease, border-color 130ms ease, color 130ms ease;
    }
    #composer-model-short {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      max-width: 150px;
    }
    .model-effort-btn:hover {
      background: var(--bg-hover);
      border-color: var(--border-hover);
      color: var(--text-primary);
    }
    .effort-tag-inline {
      color: var(--accent-primary);
      font-weight: 600;
    }

    .effort-seg-row {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 4px;
      padding: 4px 6px 6px;
    }
    .effort-seg-opt {
      padding: 5px 4px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--bg-surface-subtle);
      color: var(--text-secondary);
      font-size: 11.5px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      cursor: pointer;
      text-align: center;
    }
    .effort-seg-opt.active {
      background: var(--bg-active);
      border-color: var(--accent-primary);
      color: var(--accent-primary);
      font-weight: 600;
    }

    .mic-circle-btn {
      width: 32px;
      height: 32px;
      border-radius: 999px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--text-muted);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      transition: background 130ms ease, color 130ms ease;
    }
    .mic-circle-btn:hover {
      background: var(--bg-hover);
      color: var(--text-primary);
    }
    .send-circle-btn {
      width: 34px;
      height: 34px;
      border-radius: 999px;
      border: none;
      background: #0A0A0A;
      color: #FFFFFF;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      box-shadow: 0 2px 10px rgba(10, 10, 10, 0.18);
      transition: transform 120ms ease, background 150ms ease, box-shadow 140ms ease, opacity 140ms ease;
    }
    .send-circle-btn:hover:not(:disabled) {
      transform: translateY(-1px);
      background: #007552;
      box-shadow: 0 4px 14px rgba(34, 197, 94, 0.30);
    }
    [data-theme="dark"] .send-circle-btn {
      background: #22C55E;
      color: #052E16;
      box-shadow: 0 3px 14px rgba(34, 197, 94, 0.28);
    }
    [data-theme="dark"] .send-circle-btn:hover:not(:disabled) {
      background: #4ADE80;
    }
    .send-circle-btn:disabled {
      opacity: 0.42;
      cursor: not-allowed;
    }
    .send-circle-btn.is-stopping {
      background: #BE123C;
      color: #FFFFFF;
      box-shadow: 0 3px 14px rgba(190, 18, 60, 0.30);
    }
    .send-circle-btn.is-stopping:hover:not(:disabled) {
      background: #9F1239;
    }
    [data-theme="dark"] .send-circle-btn.is-stopping {
      background: #FB7185;
      color: #4C0519;
    }
    [data-theme="dark"] .send-circle-btn.is-stopping:hover:not(:disabled) {
      background: #FDA4AF;
    }

    /* Whisper-Light Quick Prompt Pills Below Composer */
    .quick-prompts-row {
      margin-top: 18px;
      flex-wrap: wrap;
      align-items: center;
      justify-content: center;
      gap: 9px;
      max-width: 760px;
    }
    .quick-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 8px 14px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-secondary);
      font-size: 13px;
      font-weight: 500;
      font-family: var(--mb-font-sans);
      cursor: pointer;
      box-shadow: 0 1px 2px rgba(10, 10, 10, 0.025);
      transition: background 140ms ease, border-color 140ms ease, color 140ms ease, transform 110ms ease;
    }
    .quick-pill:hover {
      background: var(--bg-active);
      border-color: var(--badge-emerald-bd);
      color: var(--accent-primary);
      transform: translateY(-1px);
    }

    /* Messages Stream */
    .chat-messages-inner {
      width: 100%;
      max-width: 760px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 22px;
    }
    .assistant-row-head {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-muted);
    }
    .assistant-avatar-mini {
      width: 22px;
      height: 22px;
      border-radius: 6px;
      background: var(--mb-obsidian);
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .mb-think-drawer {
      margin-bottom: 12px;
      border: 1px solid var(--badge-gold-bd);
      border-radius: 12px;
      background: var(--badge-gold-bg);
      padding: 8px 13px;
    }
    .mb-think-drawer summary {
      cursor: pointer;
      font-size: 12.5px;
      font-weight: 600;
      color: var(--badge-gold-fg);
      user-select: none;
      list-style: none;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .mb-think-drawer summary::-webkit-details-marker { display: none; }
    .mb-think-body {
      margin-top: 8px;
      padding-top: 8px;
      border-top: 1px solid var(--badge-gold-bd);
      font-size: 12.5px;
      color: var(--text-secondary);
      white-space: pre-wrap;
      font-family: var(--mb-font-mono);
      line-height: 1.55;
    }
    .md-body p { margin: 0 0 11px; }
    .md-body p:last-child { margin-bottom: 0; }
    .md-body h1, .md-body h2, .md-body h3 { margin: 16px 0 8px; font-weight: 650; letter-spacing: -0.015em; color: var(--text-primary); }
    .md-body h1 { font-size: 19px; }
    .md-body h2 { font-size: 16.5px; }
    .md-body h3 { font-size: 15px; }
    .md-body ul, .md-body ol { margin: 6px 0 12px; padding-left: 22px; }
    .md-body li { margin: 4px 0; }
    .md-body blockquote {
      margin: 10px 0;
      padding: 8px 14px;
      border-left: 3px solid var(--accent-primary);
      background: var(--bg-surface-subtle);
      color: var(--text-secondary);
      border-radius: 0 10px 10px 0;
    }
    .md-body a { color: var(--accent-primary); text-decoration: none; }
    .md-body a:hover { text-decoration: underline; }
    .md-inline-code {
      font-family: var(--mb-font-mono);
      font-size: 12.5px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      padding: 1px 6px;
      border-radius: 6px;
      color: var(--accent-primary);
    }
    .md-code-block {
      margin: 12px 0;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--bg-code);
      overflow: hidden;
    }
    .md-code-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 6px 12px;
      background: var(--bg-hover);
      border-bottom: 1px solid var(--border);
      font-family: var(--mb-font-mono);
      font-size: 11px;
      color: var(--text-muted);
    }
    .md-code-block pre {
      margin: 0;
      padding: 13px 15px;
      overflow-x: auto;
      font-family: var(--mb-font-mono);
      font-size: 12.5px;
      line-height: 1.58;
      color: var(--text-primary);
    }
    .user-img-preview {
      max-width: 240px;
      max-height: 180px;
      border-radius: 10px;
      border: 1px solid var(--border);
      margin-bottom: 8px;
      display: block;
    }
    .mb-meta-row {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 12px;
      padding-top: 10px;
      border-top: 1px solid var(--border-subtle);
      align-items: center;
    }
    .mb-feedback-row {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 10px;
      flex-wrap: wrap;
    }
    .mb-correction-box {
      display: none;
      margin-top: 10px;
      gap: 8px;
      flex-direction: column;
      padding: 12px;
      border-radius: 12px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
    }
    .mb-correction-box.open { display: flex; }

    /* ==============================================================
       VIEWS 2-5 SHARED AIRY LAYOUT PRIMITIVES
       ============================================================== */
    .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
    .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
    .hw-banner {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 16px;
      padding: 20px 22px;
      border-radius: var(--mb-radius-lg);
      background: var(--bg-surface);
      border: 1px solid var(--border);
      box-shadow: var(--shadow-card);
    }
    .hw-metric {
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 0;
      padding-right: 12px;
      border-right: 1px solid var(--border);
    }
    .hw-metric:last-child { border-right: none; padding-right: 0; }
    .hw-metric-label { font-size: 12px; color: var(--text-muted); }
    .hw-metric-val { font-family: var(--mb-font-mono); font-size: 18px; font-weight: 700; color: var(--text-primary); }
    .hw-metric-sub { font-size: 11.5px; color: var(--text-faint); }

    .model-card { display: flex; flex-direction: column; gap: 14px; }
    .model-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
    .model-card-name { font-size: 16.5px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-primary); }
    .model-card-sub { font-size: 12.5px; color: var(--text-muted); margin-top: 2px; }
    .spec-pills { display: flex; flex-wrap: wrap; gap: 6px; }
    .cmd-box {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      min-width: 0;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      font-family: var(--mb-font-mono);
      font-size: 11.5px;
      color: var(--text-secondary);
      overflow: hidden;
    }
    .cmd-code { overflow-x: auto; white-space: nowrap; scrollbar-width: none; flex: 1; min-width: 0; }
    .cmd-code::-webkit-scrollbar { display: none; }

    /* View 3: 4-Tier Flow & Watermarks & Pool */
    .tier-flow {
      display: grid;
      grid-template-columns: 1fr 22px 1fr 22px 1fr 22px 1fr;
      align-items: stretch;
      gap: 6px;
    }
    .tier-arrow { display: flex; align-items: center; justify-content: center; color: var(--text-faint); }
    .tier-card {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-top-width: 3px;
      border-radius: var(--mb-radius-lg);
      padding: 16px 17px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      position: relative;
      overflow: hidden;
      box-shadow: var(--shadow-card);
    }
    .tier-0 { border-top-color: #18181B; }
    [data-theme="dark"] .tier-0 { border-top-color: #E4E4E7; }
    .tier-1 { border-top-color: #22C55E; }
    .tier-2 { border-top-color: #71717A; }
    .tier-3 { border-top-color: #007552; }
    [data-theme="dark"] .tier-3 { border-top-color: #16A34A; }
    .tier-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .tier-kicker { font-family: var(--mb-font-mono); font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; }
    .tier-name { font-size: 14px; font-weight: 650; color: var(--text-primary); margin-top: -2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .tier-big-val { font-family: var(--mb-font-mono); font-size: 22px; font-weight: 700; color: var(--text-primary); }
    .tier-meta-list { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: var(--text-muted); font-family: var(--mb-font-mono); }

    .watermark-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px; margin-top: 16px; }
    .watermark-meter { display: flex; flex-direction: column; gap: 8px; }
    .watermark-track-wrap { position: relative; }
    .watermark-floor-line { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--mb-gold); border-radius: 2px; pointer-events: none; z-index: 2; }
    .watermark-note {
      margin-top: 16px;
      padding: 12px 14px;
      border-radius: 10px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      font-size: 12.5px;
      color: var(--text-muted);
      line-height: 1.55;
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .node-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 13px 15px;
      border-radius: 12px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      margin-bottom: 10px;
      flex-wrap: wrap;
    }
    .node-title-line { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-family: var(--mb-font-mono); font-size: 13.5px; font-weight: 700; color: var(--text-primary); }
    .node-sub-line { font-family: var(--mb-font-mono); font-size: 12px; color: var(--text-muted); margin-top: 3px; }
    .inline-form-grid {
      display: grid;
      grid-template-columns: 185px 140px minmax(0, 1fr) auto;
      gap: 10px;
      align-items: center;
      margin-top: 14px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
    }

    /* View 4: Knowledge Capsule & Evolution */
    .kpi-card { display: flex; flex-direction: column; gap: 8px; }
    .kpi-label { font-size: 12.5px; color: var(--text-muted); display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .kpi-val { font-family: var(--mb-font-mono); font-size: 26px; font-weight: 700; letter-spacing: -0.025em; color: var(--text-primary); }
    .kpi-foot { font-size: 12px; color: var(--text-faint); }
    .form-stack { display: flex; flex-direction: column; gap: 12px; }
    .field-label { display: block; font-size: 12px; font-weight: 500; color: var(--text-muted); margin-bottom: 5px; }
    .mb-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
    .mb-table th { text-align: left; padding: 8px 10px; color: var(--text-faint); font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid var(--border); }
    .mb-table td { padding: 9px 10px; border-bottom: 1px solid var(--border-subtle); font-family: var(--mb-font-mono); color: var(--text-secondary); }
    .audit-mini-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 12px; }
    .audit-tile { padding: 12px 14px; border-radius: 10px; background: var(--bg-surface-subtle); border: 1px solid var(--border); }
    .audit-tile-label { font-size: 11.5px; color: var(--text-muted); margin-bottom: 4px; }
    .audit-tile-val { font-family: var(--mb-font-mono); font-size: 20px; font-weight: 700; color: var(--text-primary); }

    /* View 5: Omni Experts */
    .expert-card { display: flex; flex-direction: column; gap: 12px; }
    .expert-card-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
    .expert-icon-box { width: 38px; height: 38px; border-radius: 10px; display: flex; align-items: center; justify-content: center; background: var(--bg-surface-subtle); border: 1px solid var(--border); flex-shrink: 0; }
    .expert-stats-row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; padding-top: 10px; border-top: 1px solid var(--border-subtle); font-size: 11.5px; color: var(--text-muted); font-family: var(--mb-font-mono); }
    .expert-stats-row .cfg-expert-btn { flex-shrink: 0; margin-left: auto; }

    /* Settings & Credits Modal */
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      z-index: 100;
      background: rgba(15, 23, 42, 0.44);
      backdrop-filter: blur(6px);
      align-items: center;
      justify-content: center;
      padding: 20px;
    }
    .modal-overlay.open { display: flex; }
    .modal-panel {
      width: 100%;
      max-width: 620px;
      max-height: 86vh;
      overflow-y: auto;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 22px 24px;
      box-shadow: var(--shadow-popover);
    }
    .modal-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding-bottom: 14px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 16px;
    }
    .modal-health-strip {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      padding: 12px 14px;
      border-radius: 12px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      margin-bottom: 16px;
    }
    .credit-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      margin-bottom: 8px;
    }
    .credit-name { font-weight: 600; font-size: 13.5px; color: var(--text-primary); text-decoration: none; }
    .credit-name:hover { color: var(--accent-primary); }
    .credit-role { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
    .partner-card {
      padding: 14px 16px;
      border-radius: 12px;
      background: var(--bg-surface-subtle);
      border: 1px solid var(--border);
      margin-bottom: 16px;
    }
    .partner-list {
      margin: 8px 0 12px;
      padding-left: 18px;
      font-size: 12.5px;
      color: var(--text-secondary);
      line-height: 1.58;
    }
    .partner-list li { margin: 4px 0; }
    .contact-links-row {
      display: flex;
      flex-wrap: wrap;
      gap: 7px;
      margin-top: 8px;
    }
    .contact-link-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-primary);
      font-size: 11.5px;
      font-weight: 500;
      text-decoration: none;
      transition: border-color 130ms ease, color 130ms ease, background 130ms ease;
    }
    .contact-link-pill:hover {
      border-color: var(--accent-primary);
      color: var(--accent-primary);
      background: var(--bg-active);
    }

    /* Responsive */
    @media (max-width: 1120px) {
      .tier-flow { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
      .tier-arrow { display: none; }
      .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .hw-banner { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .hw-metric { border-right: none; padding-right: 0; }
      .inline-form-grid { grid-template-columns: 1fr 1fr; }
    }
    @media (max-width: 920px) {
      .studio-app { grid-template-columns: 1fr; }
      .mobile-topbar { display: flex; }
      .studio-sidebar {
        position: fixed; top: 0; left: 0; bottom: 0; width: 256px;
        transform: translateX(-100%); transition: transform 200ms ease;
      }
      .studio-sidebar.open { transform: translateX(0); }
      .sidebar-backdrop.open { display: block; }
      .view-scroll { padding: 22px 18px 44px; }
      .grid-2, .grid-3, .watermark-grid { grid-template-columns: 1fr; }
      .greeting-heading { font-size: 22px; }
    }
  </style>
</head>
<body>
  <div class="studio-app">
    <div id="sidebar-backdrop" class="sidebar-backdrop"></div>

    <!-- ============================================================
         Left Navigation Rail (244px, Swiss Monochrome Airy Minimalism)
         ============================================================ -->
    <aside id="studio-sidebar" class="studio-sidebar" aria-label="Workspace Navigation">
      <div class="sidebar-top-row">
        <div id="brand-home-btn" class="brand-lockup" role="button" tabindex="0">
          <svg width="28" height="28" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="ModelBank Official Mark">
            <rect width="32" height="32" rx="7" fill="#0A0A0A"/>
            <path d="M7.5 23V9.5H11.2L15.5 17.1L19.8 9.5H23.5V23H20.3V14.6L16.5 21H14.5L10.7 14.6V23H7.5Z" fill="#FFFFFF"/>
            <circle cx="26.2" cy="24.2" r="2.8" fill="#22C55E"/>
          </svg>
          <span class="brand-name">ModelBank</span>
          <span class="brand-ver">v__MODELBANK_VERSION__</span>
        </div>
        <button id="toggle-search-btn" class="rail-icon-btn" type="button" title="搜索对话 / Search">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        </button>
      </div>

      <div id="sidebar-search-wrap" class="sidebar-search-wrap">
        <input id="sidebar-search-input" class="sidebar-search-input" type="search" placeholder="筛选对话…" />
      </div>

      <!-- 3 Calm Primary Links + Collapsible Advanced Drawer (Zero Bloat) -->
      <nav class="nav-links" aria-label="Primary Views">
        <button id="nav-chat-btn" class="nav-link active" type="button" data-view="chat">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
          <span data-i18n="nav_new_chat">新对话</span>
        </button>
        <button class="nav-link" type="button" data-view="models">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
          <span data-i18n="nav_models">模型与硬件</span>
        </button>
        <button class="nav-link" type="button" data-view="knowledge">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>
          <span data-i18n="nav_knowledge">知识胶囊</span>
        </button>
        <details id="nav-advanced-details" style="margin-top:4px;">
          <summary style="list-style:none;cursor:pointer;padding:6px 10px;font-size:11.5px;font-weight:600;color:var(--text-faint);display:flex;align-items:center;justify-content:space-between;user-select:none;" data-i18n="nav_advanced">高级工具 ▾</summary>
          <div style="display:flex;flex-direction:column;gap:2px;margin-top:2px;">
            <button class="nav-link" type="button" data-view="cluster">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="5" rx="1.5"/><rect x="2" y="10" width="20" height="5" rx="1.5"/><rect x="2" y="17" width="20" height="5" rx="1.5"/></svg>
              <span data-i18n="nav_cluster">四级存储与扩容</span>
            </button>
            <button class="nav-link" type="button" data-view="experts">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/></svg>
              <span data-i18n="nav_experts">全模态专家</span>
            </button>
          </div>
        </details>
      </nav>

      <!-- Projects & Recents -->
      <div class="sidebar-scroll-body">
        <div>
          <div class="rail-group-title" data-i18n="rail_projects">项目</div>
          <button class="project-item" type="button" data-project-prompt="0">
            <span style="display:flex;align-items:center;gap:8px;min-width:0;">
              <span class="mb-dot mb-dot-cyan" style="width:6px;height:6px;box-shadow:none;"></span>
              <span class="recent-title">ModelBank-MB1-Ultra</span>
            </span>
          </button>
          <button class="project-item" type="button" data-project-prompt="1">
            <span style="display:flex;align-items:center;gap:8px;min-width:0;">
              <span class="mb-dot mb-dot-gold" style="width:6px;height:6px;box-shadow:none;"></span>
              <span class="recent-title" data-i18n="proj_shader">3D Shader 实验室</span>
            </span>
          </button>
        </div>

        <div>
          <div class="rail-group-title" data-i18n="rail_recents">最近对话</div>
          <div id="recents-list"></div>
        </div>
      </div>

      <!-- Bottom Pinned Minimal Bar -->
      <div class="sidebar-bottom-bar">
        <a class="org-mini-link" href="https://modelbank.ai" target="_blank" rel="noopener">
          <span class="org-avatar">
            <svg width="22" height="22" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
              <rect width="32" height="32" rx="7" fill="#0A0A0A"/>
              <path d="M7.5 23V9.5H11.2L15.5 17.1L19.8 9.5H23.5V23H20.3V14.6L16.5 21H14.5L10.7 14.6V23H7.5Z" fill="#FFFFFF"/>
              <circle cx="26.2" cy="24.2" r="2.8" fill="#22C55E"/>
            </svg>
          </span>
          <span style="white-space:nowrap;">ModelBank AI</span>
        </a>
        <div class="bottom-controls">
          <button id="theme-toggle-btn" class="mini-pill-btn" type="button" title="切换浅色/深色主题"></button>
          <button id="lang-toggle-btn" class="mini-pill-btn" type="button" title="中文 / EN">中</button>
          <button id="open-credits-btn" class="mini-pill-btn" type="button" title="系统状态与开源致谢">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09c-.66 0-1.25.4-1.51 1z"/></svg>
          </button>
        </div>
      </div>
    </aside>

    <!-- ============================================================
         Main Stage
         ============================================================ -->
    <div class="studio-main">
      <!-- Mobile Header -->
      <div class="mobile-topbar">
        <button id="mobile-menu-btn" class="mb-btn mb-btn-ghost mb-btn-sm" type="button">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>
          ModelBank
        </button>
        <span class="mb-badge mb-badge-gold">MB1-Ultra</span>
      </div>

      <!-- ==========================================================
           VIEW 1: SERENE CENTERED CHAT STUDIO
           ========================================================== -->
      <section id="view-chat" class="studio-view active" aria-label="Chat Studio">
        <!-- Whisper-Quiet Top-Right Telemetry Strip ONLY -->
        <div class="chat-telemetry-strip">
          <div class="whisper-pill" title="Tier-0 Hot Cache & Context Budget">
            <span id="top-health-dot" class="mb-dot mb-dot-emerald" style="width:6px;height:6px;"></span>
            <span id="top-ram-telemetry">RAMDisk &lt;0.05ms</span>
            <span style="opacity:0.4;">&middot;</span>
            <span id="top-ctx-telemetry">1.3k / 262k</span>
          </div>
          <button id="top-web-pill" type="button" class="whisper-icon-pill" title="Anti-Poison Web Gateway Status">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
            <span id="top-web-label" data-i18n="web_auto_badge">Web Auto</span>
          </button>
        </div>

        <div id="chat-body-wrap" class="chat-body-wrap is-empty">
          <!-- Centered Greeting Hero (shown when chat is empty) -->
          <div class="chat-greeting-box">
            <div class="mb-prism-wrap">
              <svg width="46" height="46" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="ModelBank Official Mark">
                <rect width="32" height="32" rx="7" fill="#0A0A0A"/>
                <path d="M7.5 23V9.5H11.2L15.5 17.1L19.8 9.5H23.5V23H20.3V14.6L16.5 21H14.5L10.7 14.6V23H7.5Z" fill="#FFFFFF"/>
                <circle cx="26.2" cy="24.2" r="2.8" fill="#22C55E"/>
              </svg>
            </div>
            <h1 class="greeting-heading" data-i18n="greeting_title">今天想一起攻克什么？</h1>
          </div>

          <!-- Active Messages Scroll Region -->
          <div id="chat-messages-scroll" class="chat-messages-scroll">
            <div id="chat-messages-list" class="chat-messages-inner"></div>
          </div>

          <!-- Floating Rounded-3xl Composer Card -->
          <div class="composer-region">
            <form id="chat-form" class="composer-card">
              <div id="attach-chip" class="attach-chip">
                <img id="attach-thumb" class="attach-thumb" alt="Attached image" src="" />
                <div style="display:flex;flex-direction:column;">
                  <span id="attach-filename" style="font-size:12px;font-weight:600;color:var(--text-primary);">image.png</span>
                  <span style="font-size:10.5px;color:var(--accent-primary);" data-i18n="vision_ready">原生视觉已就绪</span>
                </div>
                <button id="remove-attach-btn" type="button" class="mini-pill-btn" style="height:22px;padding:0 6px;">&times;</button>
              </div>

              <textarea id="chat-input" class="composer-textarea" rows="2" placeholder="尽管提问，支持代码、3D、多模态与实时防投毒检索…"></textarea>

              <div class="composer-bar">
                <div class="composer-left">
                  <input id="image-upload-input" type="file" accept="image/*" style="display:none;" />

                  <!-- Circular + Button + Crisp Floating Popover Menu -->
                  <div class="plus-menu-wrap">
                    <button id="plus-menu-btn" type="button" class="plus-circle-btn" aria-haspopup="true" aria-expanded="false" title="工具与能力 / Tools & Capabilities">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                    </button>
                    <div id="plus-popover" class="floating-popover" role="menu">
                      <button id="pop-upload-btn" type="button" class="pop-item" role="menuitem">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg><span data-i18n="pop_add_files">添加图片与文件</span></span>
                        <span style="font-size:11px;color:var(--text-faint);">Vision</span>
                      </button>
                      <div class="pop-divider"></div>
                      <button type="button" class="pop-item" data-cap-toggle="multiExpert">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg><span data-i18n="pop_multi_expert">多专家协同自检</span></span>
                        <span class="pop-check" data-cap-check="multiExpert">✓</span>
                      </button>
                      <button type="button" class="pop-item" data-cap-toggle="webSearch">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg><span data-i18n="pop_web_search">防投毒联网搜索</span></span>
                        <span class="pop-check" data-cap-check="webSearch">✓</span>
                      </button>
                      <button type="button" class="pop-item" data-cap-toggle="omniExperts">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4"/></svg><span data-i18n="pop_omni">全模态专家协同</span></span>
                        <span class="pop-check" data-cap-check="omniExperts">✓</span>
                      </button>
                      <button type="button" class="pop-item" data-cap-toggle="vault">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg><span data-i18n="pop_vault">本地知识胶囊</span></span>
                        <span class="pop-check" data-cap-check="vault">✓</span>
                      </button>
                      <button type="button" class="pop-item" data-cap-toggle="prefetch">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg><span data-i18n="pop_prefetch">推测式预抓取</span></span>
                        <span class="pop-check" data-cap-check="prefetch">✓</span>
                      </button>
                      <div class="pop-divider"></div>
                      <button type="button" class="pop-item" data-cap-toggle="airGap">
                        <span class="pop-item-left"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg><span data-i18n="pop_airgap">纯内网离线模式</span></span>
                        <span class="pop-check" data-cap-check="airGap"></span>
                      </button>
                    </div>
                  </div>

                  <!-- Inline Compact Active Capability Pills -->
                  <div id="inline-cap-pills" class="inline-cap-pills"></div>
                </div>

                <div class="composer-right">
                  <!-- Clickable Model & Effort Pill -->
                  <div class="model-effort-wrap">
                    <button id="model-effort-btn" type="button" class="model-effort-btn">
                      <span id="composer-model-short">ModelBank-MB1-Ultra</span>
                      <span style="opacity:0.4;">&middot;</span>
                      <span id="composer-effort-label" class="effort-tag-inline">深度</span>
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" style="opacity:0.6;"><polyline points="6 9 12 15 18 9"/></svg>
                    </button>
                    <div id="model-effort-popover" class="floating-popover align-right">
                      <div style="font-size:11px;font-weight:600;color:var(--text-faint);padding:6px 8px 4px;" data-i18n="pop_effort_hdr">思考强度 (Thinking Effort)</div>
                      <div class="effort-seg-row">
                        <button type="button" class="effort-seg-opt" data-effort-choice="" data-i18n="eff_auto">自动</button>
                        <button type="button" class="effort-seg-opt" data-effort-choice="off" data-i18n="eff_off">关闭</button>
                        <button type="button" class="effort-seg-opt" data-effort-choice="low" data-i18n="eff_low">轻量</button>
                        <button type="button" class="effort-seg-opt active" data-effort-choice="high" data-i18n="eff_high">深度</button>
                        <button type="button" class="effort-seg-opt" data-effort-choice="xhigh" data-i18n="eff_xhigh">极致</button>
                      </div>
                      <div class="pop-divider"></div>
                      <div style="font-size:11px;font-weight:600;color:var(--text-faint);padding:4px 8px;" data-i18n="pop_model_hdr">推理模型 (Model)</div>
                      <div id="discovered-models-list"></div>
                      <button type="button" class="pop-item" data-model-choice="ModelBank/ModelBank-MB1-Ultra">
                        <span class="pop-item-left" style="font-family:var(--mb-font-mono);font-size:12px;">ModelBank-MB1-Ultra</span>
                        <span class="mb-badge mb-badge-gold">3B Active</span>
                      </button>
                      <button type="button" class="pop-item" data-model-choice="ModelBank/ModelBank-MB1-Ultra-GGUF">
                        <span class="pop-item-left" style="font-family:var(--mb-font-mono);font-size:12px;">MB1-Ultra-GGUF</span>
                        <span class="mb-badge mb-badge-emerald">Mac/PC</span>
                      </button>
                      <button type="button" class="pop-item" data-model-choice="ModelBank/ModelBank-MB1-Ultra-FP8">
                        <span class="pop-item-left" style="font-family:var(--mb-font-mono);font-size:12px;">MB1-Ultra-FP8</span>
                        <span class="mb-badge mb-badge-indigo">vLLM</span>
                      </button>
                      <div style="display:flex;gap:6px;padding:6px 6px 4px;">
                        <input id="custom-model-input" class="mb-input mb-input-mono" style="padding:6px 9px;font-size:12px;" value="__MODELBANK_DEFAULT_MODEL__" />
                        <button id="apply-model-btn" type="button" class="mb-btn mb-btn-primary mb-btn-sm" data-i18n="apply_btn">应用</button>
                      </div>
                    </div>
                  </div>

                  <!-- Mic Button -->
                  <button id="mic-btn" type="button" class="mic-circle-btn" title="语音输入 / Voice Input">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>
                  </button>

                  <!-- Circular Gradient Up-Arrow Send Button -->
                  <button id="send-btn" type="submit" class="send-circle-btn" title="发送 / Send">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>
                  </button>
                </div>
              </div>
            </form>
          </div>

          <!-- 4 Whisper-Light Quick Prompt Pills Below Composer -->
          <div class="quick-prompts-row">
            <button type="button" class="quick-pill" data-starter-idx="0">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent-primary)" stroke-width="1.9"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>
              <span data-i18n="qp_0">3D / Shader 场景</span>
            </button>
            <button type="button" class="quick-pill" data-starter-idx="1">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--text-secondary)" stroke-width="1.9"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
              <span data-i18n="qp_1">算法深度推导</span>
            </button>
            <button type="button" class="quick-pill" data-starter-idx="2">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent-primary)" stroke-width="1.9"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>
              <span data-i18n="qp_2">检索知识胶囊</span>
            </button>
            <button type="button" class="quick-pill" data-starter-idx="3">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#16A34A" stroke-width="1.9"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
              <span data-i18n="qp_3">防投毒联网核验</span>
            </button>
          </div>
        </div>
      </section>

      <!-- ==========================================================
           VIEW 2: MODEL HUB & LOCAL HARDWARE AUTO-FIT
           ========================================================== -->
      <section id="view-models" class="studio-view" aria-label="Model Hub">
        <div class="view-scroll">
          <div class="view-container">
            <div class="view-header">
              <div>
                <h1 class="view-title" data-i18n="models_title">模型中心与本机硬件适配</h1>
                <p class="view-subtitle" data-i18n="models_sub">实时探测本机内存、NVMe 余量与 RAMDisk 状态，一键复制 ModelBank-MB1-Ultra 官方部署命令。</p>
              </div>
              <span class="mb-badge mb-badge-gold">ModelBank-MB1-Ultra &middot; 35B MoE / 3B Active</span>
            </div>

            <div class="hw-banner">
              <div class="hw-metric">
                <div class="hw-metric-label" data-i18n="hw_gpu_label">本机显卡 / 统一内存</div>
                <div id="hw-gpu-val" class="hw-metric-val">Detecting…</div>
                <div id="hw-gpu-sub" class="hw-metric-sub">NVIDIA / AMD / AI Max+ / Apple M</div>
              </div>
              <div class="hw-metric">
                <div class="hw-metric-label" data-i18n="hw_ram_label">本机可用内存 (RAM)</div>
                <div id="hw-ram-val" class="hw-metric-val">--%</div>
                <div id="hw-ram-sub" class="hw-metric-sub">--</div>
              </div>
              <div class="hw-metric">
                <div class="hw-metric-label" data-i18n="hw_ssd_label">NVMe SSD &amp; RAMDisk</div>
                <div id="hw-ssd-val" class="hw-metric-val">-- GB</div>
                <div id="hw-ssd-sub" class="hw-metric-sub">--% free</div>
                <div id="hw-ramdisk-val" style="display:none;">memory_lru</div>
                <div id="hw-ramdisk-sub" style="display:none;"></div>
              </div>
              <div class="hw-metric" style="min-width:0;">
                <div class="hw-metric-label" data-i18n="hw_rec_label">一键最优适配方案</div>
                <div style="margin-top:2px;max-width:100%;"><span id="hw-rec-badge" class="mb-badge mb-badge-emerald mb-badge-sans" style="max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:inline-block;vertical-align:middle;">Auto-Detecting…</span></div>
                <div id="hw-rec-sub" class="hw-metric-sub" style="margin-top:3px;" data-i18n="hw_rec_desc">支持 4G/8G/12G 显卡、AI Max+ 395/495 与 Apple M</div>
              </div>
            </div>

            <!-- One-Click Universal Hardware Auto-Launcher Card (4G/8G/12G + NVIDIA/AMD/AI Max+ 395/495/Apple M) -->
            <div class="mb-card" style="margin-bottom:18px;display:flex;flex-direction:column;gap:14px;">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
                <div>
                  <div style="font-size:15px;font-weight:700;color:var(--text-primary);" id="hw-headline" data-i18n="hw_launcher_title">全平台一键智能加速启动器（4G / 8G / 12G · NVIDIA / AMD / AI Max+ 395/495 / Apple M）</div>
                  <div style="font-size:12.5px;color:var(--text-muted);margin-top:3px;" id="hw-tip-line" data-i18n="hw_launcher_sub">自动识别显存与统一内存，4G/8G 显卡自动启用 3B 激活热主干驻显存 MoE 分流，告别 OOM。</div>
                </div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span id="rt-status-pill" class="mb-badge mb-badge-slate">Idle</span>
                  <button id="hw-refresh-btn" type="button" class="mb-btn mb-btn-ghost mb-btn-sm" data-i18n="hw_refresh_btn">重新探测硬件</button>
                  <button id="rt-launch-auto-btn" type="button" class="mb-btn mb-btn-primary mb-btn-sm" data-i18n="rt_launch_btn">⚡ 一键本地启动最优档</button>
                  <button id="rt-stop-btn" type="button" class="mb-btn mb-btn-danger mb-btn-sm" style="display:none;" data-i18n="rt_stop_btn">停止本地引擎</button>
                </div>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                <input id="rt-model-path-input" class="mb-input mb-input-mono" style="flex:1;min-width:240px;" type="text" placeholder="可选：填入本地 .gguf 文件路径（留空则直接按 Hugging Face 官方仓库启动）" />
                <span id="rt-feedback-msg" style="font-size:12px;color:var(--text-muted);"></span>
              </div>
              <div id="hw-tiers-grid" class="grid-2" style="margin-top:2px;"></div>
            </div>

            <!-- Pluggable Hot-Swappable Skill Cartridge Hub (Zero Base Retraining + xhigh Isolation) -->
            <div class="mb-card" style="margin-bottom:18px;display:flex;flex-direction:column;gap:14px;">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
                <div>
                  <div style="font-size:15px;font-weight:700;color:var(--text-primary);" data-i18n="skills_title">热插拔技能卡带中心（免重训自由扩容 · xhigh 零污染隔离）</div>
                  <div style="font-size:12.5px;color:var(--text-muted);margin-top:3px;" data-i18n="skills_sub">像插拔游戏卡带一样按需挂载 LoRA / Harness 专精技能；默认隔离 xhigh 深度推理，杜绝数学与竞赛编程掉分。</div>
                </div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span id="skills-count-pill" class="mb-badge mb-badge-emerald">0/3 Active</span>
                  <span id="skills-xhigh-pill" class="mb-badge mb-badge-slate">xhigh Guard: 0</span>
                </div>
              </div>
              <div id="skills-cartridges-grid" class="grid-3"></div>
              <details id="skills-install-details" style="border-top:1px solid var(--border);padding-top:12px;">
                <summary style="cursor:pointer;font-size:12.5px;font-weight:600;color:var(--text-secondary);user-select:none;" data-i18n="skills_add_summary">+ 挂载自定义技能卡带 (LoRA / Harness)</summary>
                <form id="skill-install-form" style="display:flex;flex-direction:column;gap:8px;margin-top:10px;">
                  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;align-items:stretch;">
                    <input id="sk-id-input" class="mb-input mb-input-mono" style="height:36px;" placeholder="skill_id (my-skill)" required />
                    <input id="sk-name-input" class="mb-input" style="height:36px;" placeholder="显示名称" />
                    <select id="sk-fmt-input" class="mb-select mb-input-mono" style="height:36px;white-space:nowrap;">
                      <option value="harness">harness</option>
                      <option value="vllm_lora">vllm_lora</option>
                      <option value="gguf_lora">gguf_lora</option>
                      <option value="peft_dir">peft_dir</option>
                    </select>
                    <input id="sk-ref-input" class="mb-input mb-input-mono" style="height:36px;" placeholder="LoRA 名 / 权重路径" />
                    <input id="sk-lora-id-input" class="mb-input mb-input-mono" style="height:36px;display:none;" type="number" min="0" max="1024" value="0" placeholder="LoRA ID (0)" />
                    <input id="sk-kw-input" class="mb-input" style="height:36px;" placeholder="关键词（逗号分隔）" />
                  </div>
                  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                    <input id="sk-prompt-input" class="mb-input" style="flex:1;min-width:220px;height:36px;" placeholder="可选：专精系统提示词" />
                    <button type="submit" class="mb-btn mb-btn-primary" style="height:36px;padding:0 14px;font-size:12.5px;" data-i18n="skills_install_btn">+ 插入卡带</button>
                  </div>
                </form>
                <div id="skill-form-msg" style="font-size:12px;color:var(--text-muted);margin-top:6px;"></div>
              </details>
            </div>

            <div class="grid-2">
              <article class="mb-card mb-card-interactive model-card">
                <div class="model-card-head">
                  <div>
                    <div class="model-card-name">Strata v3</div>
                    <div class="model-card-sub">Compact / Balanced / Strata-Ultra (+PLE companions)</div>
                  </div>
                  <span class="mb-badge mb-badge-cyan mb-badge-sans" data-i18n="fmt_strata_tag">GPU + RAM + CPU + SSD 四级流式推荐</span>
                </div>
                <p style="margin:0;font-size:13px;color:var(--text-muted);line-height:1.58;" data-i18n="fmt_strata_desc">
                  将活跃 3B 专家驻留显存与 RAM，冷门专家由 NVMe 零拷贝按需流式加载，消费级 8–24 GB 显存即可流畅驱动满血 35B MoE。
                </p>
                <div class="spec-pills">
                  <span class="mb-badge mb-badge-gold">3B / 35B MoE</span>
                  <span class="mb-badge mb-badge-indigo">8–24 GB VRAM + RAM/NVMe</span>
                  <span class="mb-badge mb-badge-slate">15.3–28.1 GB</span>
                  <span class="mb-badge mb-badge-emerald" data-i18n="spec_vision_lossless">Vision 无损</span>
                </div>
                <div class="cmd-box">
                  <code class="cmd-code" id="cmd-strata">modelbank serve --backend http://127.0.0.1:8000 --backend-type strata --backend-model ModelBank/ModelBank-MB1-Ultra --ramdisk-dir auto</code>
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm copy-cmd-btn" data-copy-target="cmd-strata" data-i18n="copy_btn">复制</button>
                </div>
                <div style="display:flex;justify-content:flex-end;">
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm use-model-btn" data-use-model="ModelBank/ModelBank-MB1-Ultra" data-i18n="use_in_chat">在对话中使用 &rarr;</button>
                </div>
              </article>

              <article class="mb-card mb-card-interactive model-card">
                <div class="model-card-head">
                  <div>
                    <div class="model-card-name">Dynamic 2.0 GGUF</div>
                    <div class="model-card-sub">UD-Q4_K_XL ~38.2 GB &middot; UD-Q2_K_XL ~27.6 GB &middot; UD-IQ2_XXS ~25.4 GB + 0.9 GB Vision mmproj</div>
                  </div>
                  <span class="mb-badge mb-badge-emerald mb-badge-sans" data-i18n="fmt_gguf_tag">Mac / PC 单机开箱首选</span>
                </div>
                <p style="margin:0;font-size:13px;color:var(--text-muted);line-height:1.58;" data-i18n="fmt_gguf_desc">
                  针对关键注意力层与视觉投影层保留更高精度，搭配 llama.cpp Metal / CUDA 引擎在 Apple Silicon 与个人工作站即开即用。
                </p>
                <div class="spec-pills">
                  <span class="mb-badge mb-badge-gold">3B / 35B MoE</span>
                  <span class="mb-badge mb-badge-indigo">24–64 GB Unified / RAM</span>
                  <span class="mb-badge mb-badge-slate">~25–38 GB</span>
                  <span class="mb-badge mb-badge-emerald" data-i18n="spec_vision_lossless">Vision 无损</span>
                </div>
                <div class="cmd-box">
                  <code class="cmd-code" id="cmd-gguf">modelbank serve --backend http://127.0.0.1:8080 --backend-type llama.cpp --backend-model ModelBank/ModelBank-MB1-Ultra-GGUF</code>
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm copy-cmd-btn" data-copy-target="cmd-gguf" data-i18n="copy_btn">复制</button>
                </div>
                <div style="display:flex;justify-content:flex-end;">
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm use-model-btn" data-use-model="ModelBank/ModelBank-MB1-Ultra-GGUF" data-i18n="use_in_chat">在对话中使用 &rarr;</button>
                </div>
              </article>

              <article class="mb-card mb-card-interactive model-card">
                <div class="model-card-head">
                  <div>
                    <div class="model-card-name">Official 2D Blockwise FP8</div>
                    <div class="model-card-sub">2D [128,128] FP8 + PLE FP8 &middot; vLLM PagedAttention</div>
                  </div>
                  <span class="mb-badge mb-badge-indigo mb-badge-sans" data-i18n="fmt_fp8_tag">数据中心高并发高吞吐</span>
                </div>
                <p style="margin:0;font-size:13px;color:var(--text-muted);line-height:1.58;" data-i18n="fmt_fp8_desc">
                  原生细粒度 2D Blockwise FP8 权重与 vLLM 连续批处理、Prefix Caching 深度协同，配合 ModelBank Single-Flight 轻松扛住百并发峰值。
                </p>
                <div class="spec-pills">
                  <span class="mb-badge mb-badge-gold">3B / 35B MoE</span>
                  <span class="mb-badge mb-badge-cyan">64–96 GB GPU + vLLM</span>
                  <span class="mb-badge mb-badge-slate">~60.2 GB</span>
                  <span class="mb-badge mb-badge-emerald" data-i18n="spec_vision_lossless">Vision 无损</span>
                </div>
                <div class="cmd-box">
                  <code class="cmd-code" id="cmd-fp8">modelbank serve --backend http://127.0.0.1:8000 --backend-type vllm --backend-model ModelBank/ModelBank-MB1-Ultra-FP8 --ramdisk-dir /dev/shm/modelbank_hot_cache</code>
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm copy-cmd-btn" data-copy-target="cmd-fp8" data-i18n="copy_btn">复制</button>
                </div>
                <div style="display:flex;justify-content:flex-end;">
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm use-model-btn" data-use-model="ModelBank/ModelBank-MB1-Ultra-FP8" data-i18n="use_in_chat">在对话中使用 &rarr;</button>
                </div>
              </article>

              <article class="mb-card mb-card-interactive model-card">
                <div class="model-card-head">
                  <div>
                    <div class="model-card-name">Standalone BF16 Flagship</div>
                    <div class="model-card-sub">69.1 GB active GPU + PLE &middot; Research &amp; Offline RPO</div>
                  </div>
                  <span class="mb-badge mb-badge-platinum mb-badge-sans" data-i18n="fmt_bf16_tag">科研与微调满血原版</span>
                </div>
                <p style="margin:0;font-size:13px;color:var(--text-muted);line-height:1.58;" data-i18n="fmt_bf16_desc">
                  零量化全精度 BF16 旗舰底座，适用于学术评测基准复现、高难长链推理与 Unsloth / TRL 离线零退化 LoRA 持续微调。
                </p>
                <div class="spec-pills">
                  <span class="mb-badge mb-badge-gold">3B / 35B MoE</span>
                  <span class="mb-badge mb-badge-cyan">96 GB+ GPU</span>
                  <span class="mb-badge mb-badge-slate">~113.7 GB</span>
                  <span class="mb-badge mb-badge-emerald" data-i18n="spec_vision_lossless">Vision 无损</span>
                </div>
                <div class="cmd-box">
                  <code class="cmd-code" id="cmd-bf16">modelbank serve --backend http://127.0.0.1:8000 --backend-type vllm --backend-model ModelBank/ModelBank-MB1-Ultra</code>
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm copy-cmd-btn" data-copy-target="cmd-bf16" data-i18n="copy_btn">复制</button>
                </div>
                <div style="display:flex;justify-content:flex-end;">
                  <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm use-model-btn" data-use-model="ModelBank/ModelBank-MB1-Ultra" data-i18n="use_in_chat">在对话中使用 &rarr;</button>
                </div>
              </article>
            </div>
          </div>
        </div>
      </section>

      <!-- ==========================================================
           VIEW 3: 4-TIER STORAGE & HOT-PLUG CLUSTER
           ========================================================== -->
      <section id="view-cluster" class="studio-view" aria-label="Storage and Cluster">
        <div class="view-scroll">
          <div class="view-container">
            <div class="view-header">
              <div>
                <h1 class="view-title" data-i18n="cluster_title">四级存储拓扑与热插拔扩容</h1>
                <p class="view-subtitle" data-i18n="cluster_sub">实时透视 RAMDisk / VRAM / CPU / NVMe 四级流水线、主机水位防爆保护与零丢包热插拔节点池。</p>
              </div>
              <span id="cluster-hit-badge" class="mb-badge mb-badge-cyan">Hit Rate: 0.0%</span>
            </div>

            <div class="tier-flow">
              <div class="tier-card tier-0">
                <div class="tier-head">
                  <div class="tier-kicker" style="color:var(--text-primary);">Tier-0</div>
                  <span class="mb-badge mb-badge-indigo">&lt; 0.05 ms</span>
                </div>
                <div class="tier-name" data-i18n="tier0_name">RAMDisk / 内存热缓存</div>
                <div id="t0-hits" class="tier-big-val">0</div>
                <div class="tier-meta-list">
                  <div id="t0-mode">mode: memory_lru</div>
                  <div id="t0-cap">cap: 0 / 256 MB</div>
                  <div id="t0-pressure">pressure: normal</div>
                </div>
              </div>

              <div class="tier-arrow" aria-hidden="true">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 6 15 12 9 18"/></svg>
              </div>

              <div class="tier-card tier-1">
                <div class="tier-head">
                  <div class="tier-kicker" style="color:var(--accent-primary);">Tier-1</div>
                  <span id="t1-nodes-pill" class="mb-badge mb-badge-emerald">1/1 online</span>
                </div>
                <div class="tier-name" data-i18n="tier1_name">GPU VRAM &amp; Prefix KV</div>
                <div id="t1-inflight" class="tier-big-val">0</div>
                <div class="tier-meta-list">
                  <div>inflight load</div>
                  <div id="t1-invocations">backend calls: 0</div>
                  <div>routing: least-inflight</div>
                </div>
              </div>

              <div class="tier-arrow" aria-hidden="true">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 6 15 12 9 18"/></svg>
              </div>

              <div class="tier-card tier-2">
                <div class="tier-head">
                  <div class="tier-kicker" style="color:var(--mb-slate);">Tier-2</div>
                  <span class="mb-badge mb-badge-slate">Single-Flight</span>
                </div>
                <div class="tier-name" data-i18n="tier2_name">CPU 协同与并发折叠</div>
                <div id="t2-coalesced" class="tier-big-val">0</div>
                <div class="tier-meta-list">
                  <div>coalesced calls saved</div>
                  <div id="t2-total-req">total chat req: 0</div>
                  <div id="t2-active-req">active req: 0</div>
                </div>
              </div>

              <div class="tier-arrow" aria-hidden="true">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 6 15 12 9 18"/></svg>
              </div>

              <div class="tier-card tier-3">
                <div class="tier-head">
                  <div class="tier-kicker" style="color:var(--accent-primary);">Tier-3</div>
                  <span id="t3-fts-pill" class="mb-badge mb-badge-emerald">WAL+FTS5</span>
                </div>
                <div class="tier-name" data-i18n="tier3_name">NVMe SSD WAL + FTS5</div>
                <div id="t3-disk-bytes" class="tier-big-val">0 KB</div>
                <div class="tier-meta-list">
                  <div id="t3-disk-hits">disk hits: 0</div>
                  <div id="t3-hit-rate">total hit rate: 0.0%</div>
                  <div id="t3-guard">reserve floor: healthy</div>
                </div>
              </div>
            </div>

            <section class="mb-card">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
                <div>
                  <h2 style="margin:0;font-size:16px;font-weight:650;" data-i18n="wm_title">主机 SSD 与内存自动预留水位保护</h2>
                  <div style="font-size:12.5px;color:var(--text-muted);margin-top:3px;" data-i18n="wm_sub">动态监测宿主盘与物理内存余量，守住系统安全红线。</div>
                </div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span id="wm-floor-ssd-badge" class="mb-badge mb-badge-slate">15% SSD / 10 GB</span>
                  <span id="wm-floor-ram-badge" class="mb-badge mb-badge-slate">20% RAM</span>
                  <span id="wm-status-badge" class="mb-badge mb-badge-emerald mb-badge-sans" data-i18n="wm_healthy">安全余量充足</span>
                </div>
              </div>

              <div class="watermark-grid">
                <div class="watermark-meter">
                  <div style="display:flex;justify-content:space-between;font-size:13px;">
                    <span style="color:var(--text-secondary);font-weight:500;" data-i18n="wm_ram_free">主机物理内存可用比例 (Host RAM Free)</span>
                    <span id="wm-ram-val" style="font-family:var(--mb-font-mono);font-weight:700;">--%</span>
                  </div>
                  <div class="watermark-track-wrap">
                    <div class="mb-gauge-track" style="height:10px;">
                      <div id="wm-ram-bar" class="mb-gauge-fill mb-gauge-indigo" style="width:0%;"></div>
                    </div>
                    <div id="wm-ram-marker" class="watermark-floor-line" style="left:20%;"></div>
                  </div>
                </div>

                <div class="watermark-meter">
                  <div style="display:flex;justify-content:space-between;font-size:13px;">
                    <span style="color:var(--text-secondary);font-weight:500;" data-i18n="wm_ssd_free">主机 NVMe SSD 可用空间 (Host SSD Free)</span>
                    <span id="wm-ssd-val" style="font-family:var(--mb-font-mono);font-weight:700;">--% (-- GB)</span>
                  </div>
                  <div class="watermark-track-wrap">
                    <div class="mb-gauge-track" style="height:10px;">
                      <div id="wm-ssd-bar" class="mb-gauge-fill mb-gauge-cyan" style="width:0%;"></div>
                    </div>
                    <div id="wm-ssd-marker" class="watermark-floor-line" style="left:15%;"></div>
                  </div>
                </div>
              </div>

              <div class="watermark-note">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#F59E0B" stroke-width="2" style="flex-shrink:0;"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
                <span data-i18n="wm_explain">触达水位自动冻结缓存增长并收缩 RAMDisk 与 SQLite 内存，同时 100% 保护已验证的经验记忆库 —— 永不 OOM、永不写爆磁盘。</span>
              </div>
            </section>

            <section class="mb-card">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;flex-wrap:wrap;">
                <div>
                  <h2 style="margin:0;font-size:16px;font-weight:650;" data-i18n="pool_title">热插拔异构后端推理节点池</h2>
                  <div style="font-size:12.5px;color:var(--text-muted);margin-top:3px;" data-i18n="pool_sub">免重启接入 Strata v3 / vLLM / llama.cpp 节点，支持单节点独立熔断与零丢包优雅摘流。</div>
                </div>
                <span id="pool-count-pill" class="mb-badge mb-badge-cyan">0 nodes</span>
              </div>

              <div id="backend-nodes-container"></div>

              <form id="add-backend-form" class="inline-form-grid">
                <input id="node-id-input" class="mb-input mb-input-mono" placeholder="node_id (strata-2)" required />
                <select id="node-type-input" class="mb-select mb-input-mono">
                  <option value="strata">strata</option>
                  <option value="vllm">vllm</option>
                  <option value="llama.cpp">llama.cpp</option>
                  <option value="custom">custom</option>
                </select>
                <input id="node-url-input" class="mb-input mb-input-mono" placeholder="http://127.0.0.1:8001" required />
                <button class="mb-btn mb-btn-primary" type="submit">
                  <span data-i18n="hot_add_btn">+ 热插拔扩容节点</span>
                </button>
              </form>
              <div id="backend-form-msg" style="font-size:12px;color:var(--text-muted);margin-top:8px;min-height:16px;"></div>
            </section>
          </div>
        </div>
      </section>

      <!-- ==========================================================
           VIEW 4: KNOWLEDGE CAPSULE & SELF-EVOLUTION
           ========================================================== -->
      <section id="view-knowledge" class="studio-view" aria-label="Knowledge Capsule">
        <div class="view-scroll">
          <div class="view-container">
            <div class="view-header">
              <div>
                <h1 class="view-title" data-i18n="kb_title">知识胶囊与零退化自进化中心</h1>
                <p class="view-subtitle" data-i18n="kb_sub">立即生效的私域经验记忆库、UCB1 在线策略路由、永不失忆迁移胶囊与三层防投毒审计。</p>
              </div>
              <span id="kb-ver-header-pill" class="mb-badge mb-badge-gold">Capsule KB v1</span>
            </div>

            <div class="grid-3">
              <div class="mb-card kpi-card">
                <div class="kpi-label">
                  <span data-i18n="kpi_exp_label">已验证活跃经验记忆</span>
                  <span id="kpi-kb-ver" class="mb-badge mb-badge-gold">KB v1</span>
                </div>
                <div id="kpi-exp-val" class="kpi-val">0</div>
                <div id="kpi-exp-foot" class="kpi-foot">FTS5 hits: 0</div>
              </div>

              <div class="mb-card kpi-card">
                <div class="kpi-label">
                  <span data-i18n="kpi_rpo_label">待离线进化 RPO 偏好对</span>
                  <span class="mb-badge mb-badge-indigo">Offline RPO</span>
                </div>
                <div id="kpi-rpo-val" class="kpi-val">0</div>
                <div id="kpi-rpo-foot" class="kpi-foot">Total pairs: 0</div>
              </div>

              <div class="mb-card kpi-card">
                <div class="kpi-label">
                  <span data-i18n="kpi_lora_label">当前生效 LoRA 代数</span>
                  <span class="mb-badge mb-badge-emerald mb-badge-sans" data-i18n="canary_gate_badge">零退化金丝雀门控</span>
                </div>
                <div id="kpi-lora-val" class="kpi-val" style="font-size:21px;">gen-0-base</div>
                <div class="kpi-foot" data-i18n="kpi_lora_foot">任一核心维度下降即自动回滚隔离</div>
              </div>
            </div>

            <div class="grid-2">
              <div style="display:flex;flex-direction:column;gap:18px;">
                <section class="mb-card">
                  <h2 style="margin:0 0 4px;font-size:16px;font-weight:650;" data-i18n="kb_ingest_title">+ 一键录入私有知识</h2>
                  <p style="margin:0 0 14px;font-size:12.5px;color:var(--text-muted);" data-i18n="kb_ingest_sub">写入本地 NVMe SQLite WAL + FTS5 经验库，免训练立即可被后续对话检索注入。</p>
                  <form id="kb-ingest-form" class="form-stack">
                    <div class="grid-2" style="gap:10px;">
                      <div>
                        <label class="field-label" for="kb-title-input" data-i18n="kb_f_title">知识标题</label>
                        <input id="kb-title-input" class="mb-input" placeholder="例如：生产集群超时规范" required />
                      </div>
                      <div>
                        <label class="field-label" for="kb-cat-input" data-i18n="kb_f_cat">分类标签</label>
                        <select id="kb-cat-input" class="mb-select">
                          <option value="enterprise_kb">enterprise_kb</option>
                          <option value="ops">ops</option>
                          <option value="code">code</option>
                          <option value="security">security</option>
                          <option value="general">general</option>
                        </select>
                      </div>
                    </div>
                    <div>
                      <label class="field-label" for="kb-content-input" data-i18n="kb_f_content">事实内容 / 规则明细</label>
                      <textarea id="kb-content-input" class="mb-textarea-field" rows="3" placeholder="输入团队规范、内部端口、API 约束或纠偏事实…" required></textarea>
                    </div>
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
                      <span id="kb-form-msg" style="font-size:12px;color:var(--text-muted);"></span>
                      <button type="submit" class="mb-btn mb-btn-primary">
                        <span data-i18n="kb_submit_btn">立即写入经验库</span>
                      </button>
                    </div>
                  </form>
                </section>

                <section class="mb-card">
                  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
                    <div>
                      <h2 style="margin:0;font-size:16px;font-weight:650;" data-i18n="bandit_title">UCB1 自适应策略路由排行</h2>
                      <div style="font-size:12px;color:var(--text-muted);margin-top:2px;" data-i18n="bandit_sub">按任务上下文自动演化最优推理强度与检索组合</div>
                    </div>
                    <span class="mb-badge mb-badge-cyan">Contextual UCB1</span>
                  </div>
                  <div style="overflow-x:auto;">
                    <table class="mb-table">
                      <thead>
                        <tr>
                          <th data-i18n="col_bucket">上下文桶</th>
                          <th data-i18n="col_arm">策略臂</th>
                          <th data-i18n="col_pulls">次数</th>
                          <th data-i18n="col_reward">均分</th>
                          <th data-i18n="col_lat">延迟</th>
                        </tr>
                      </thead>
                      <tbody id="bandit-tbody">
                        <tr><td colspan="5" style="text-align:center;color:var(--text-faint);padding:18px;" data-i18n="bandit_empty">暂无路由记录，发起对话后将自动学习。</td></tr>
                      </tbody>
                    </table>
                  </div>
                </section>
              </div>

              <div style="display:flex;flex-direction:column;gap:18px;">
                <section class="mb-card">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
                    <h2 style="margin:0;font-size:16px;font-weight:650;" data-i18n="capsule_title">永不失忆迁移胶囊 (Knowledge Capsule)</h2>
                    <span class="mb-badge mb-badge-gold">SHA256 Verified</span>
                  </div>
                  <p style="margin:0 0 14px;font-size:13px;color:var(--text-muted);line-height:1.58;" data-i18n="capsule_desc">
                    基于 SQLite WAL 在线热备，将全部私域经验、Bandit 路由权重与 RPO 偏好队列打包为可移植 .tar.gz 胶囊。换机重装或升级下一代底座时 100% 保留记忆并自动隔离不兼容 LoRA。
                  </p>
                  <div style="display:flex;flex-direction:column;gap:10px;">
                    <div>
                      <div style="font-size:11.5px;color:var(--text-muted);margin-bottom:5px;" data-i18n="capsule_export_lbl">1. 在线热导出迁移胶囊</div>
                      <div class="cmd-box">
                        <code class="cmd-code" id="cmd-cap-exp">modelbank capsule-export --data-dir ./modelbank_data --out ./enterprise_capsule.tar.gz --base-fingerprint modelbank-mb1-ultra-v1</code>
                        <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm copy-cmd-btn" data-copy-target="cmd-cap-exp" data-i18n="copy_btn">复制</button>
                      </div>
                    </div>
                    <div>
                      <div style="font-size:11.5px;color:var(--text-muted);margin-bottom:5px;" data-i18n="capsule_import_lbl">2. 跨节点恢复 / 升级底座无缝迁移</div>
                      <div class="cmd-box">
                        <code class="cmd-code" id="cmd-cap-imp">modelbank capsule-import --data-dir ./new_node_data --capsule ./enterprise_capsule.tar.gz --new-base-fingerprint modelbank-mb1-ultra-v2</code>
                        <button type="button" class="mb-btn mb-btn-ghost mb-btn-sm copy-cmd-btn" data-copy-target="cmd-cap-imp" data-i18n="copy_btn">复制</button>
                      </div>
                    </div>
                  </div>
                </section>

                <section class="mb-card">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                    <div>
                      <h2 style="margin:0;font-size:16px;font-weight:650;" data-i18n="audit_title">三层防投毒与 PII 脱敏审计</h2>
                      <div style="font-size:12px;color:var(--text-muted);margin-top:2px;" data-i18n="audit_sub">出站密钥/内网 IP 脱敏、中英注入中和与断网多级降级</div>
                    </div>
                    <span id="audit-cb-pill" class="mb-badge mb-badge-emerald">Web CB: CLOSED</span>
                  </div>
                  <div class="audit-mini-grid">
                    <div class="audit-tile">
                      <div class="audit-tile-label" data-i18n="audit_web_hits">联网证据缓存命中</div>
                      <div id="audit-web-hits" class="audit-tile-val" style="color:var(--accent-primary);">0</div>
                    </div>
                    <div class="audit-tile">
                      <div class="audit-tile-label" data-i18n="audit_poison">投毒 / 注入拦截次数</div>
                      <div id="audit-poison" class="audit-tile-val" style="color:var(--badge-gold-fg);">0</div>
                    </div>
                    <div class="audit-tile">
                      <div class="audit-tile-label" data-i18n="audit_fallback">断网无感降级次数</div>
                      <div id="audit-fallback" class="audit-tile-val">0</div>
                    </div>
                    <div class="audit-tile">
                      <div class="audit-tile-label" data-i18n="audit_prefetch">投机预取 / 审计日志</div>
                      <div id="audit-prefetch" class="audit-tile-val" style="color:var(--accent-primary);">0 / 0</div>
                    </div>
                  </div>
                </section>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ==========================================================
           VIEW 5: OMNI EXPERTS COORDINATOR
           ========================================================== -->
      <section id="view-experts" class="studio-view" aria-label="Omni Experts">
        <div class="view-scroll">
          <div class="view-container">
            <div class="view-header">
              <div>
                <h1 class="view-title" data-i18n="experts_title">全模态多专家协同中心 (256+N)</h1>
                <p class="view-subtitle" data-i18n="experts_sub">以 ModelBank-MB1-Ultra 256 专家底座为总控，自由挂载 N 个图像、视频、语音微专家，独立熔断永不拖垮主模型。</p>
              </div>
              <span class="mb-badge mb-badge-cyan">256+N Hybrid MoE</span>
            </div>

            <div class="grid-2">
              <article class="mb-card">
                <div class="expert-card-top">
                  <div style="display:flex;gap:12px;align-items:flex-start;">
                    <div class="expert-icon-box" style="color:var(--badge-gold-fg);">
                      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                    </div>
                    <div>
                      <div style="font-size:15.5px;font-weight:700;color:var(--text-primary);">ModelBank-MB1-Ultra (256 MoE · 3B Active + Vision)</div>
                      <div style="font-size:12.5px;color:var(--text-muted);margin-top:4px;line-height:1.55;" data-i18n="core_model_desc">
                        内置 256 路由专家与原生无损视觉理解，负责深度推理、代码工程、SVG/Three.js 生成与微专家总调度。
                      </div>
                    </div>
                  </div>
                  <span class="mb-badge mb-badge-emerald mb-badge-sans" data-i18n="always_active">常驻核心</span>
                </div>
              </article>

              <article class="mb-card">
                <div class="expert-card-top">
                  <div style="display:flex;gap:12px;align-items:flex-start;">
                    <div class="expert-icon-box" style="color:var(--accent-primary);">
                      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
                    </div>
                    <div>
                      <div style="font-size:15.5px;font-weight:700;color:var(--text-primary);" data-i18n="web_brain_title">防投毒联网核验与投机预取大脑</div>
                      <div style="font-size:12.5px;color:var(--text-muted);margin-top:4px;line-height:1.55;" data-i18n="web_brain_desc">
                        三层 PII 脱敏 + 注入净化 + Single-Flight 合并，空闲时段自动预取追问证据，断网秒级切换本地盘库。
                      </div>
                    </div>
                  </div>
                  <span id="experts-web-cb-pill" class="mb-badge mb-badge-emerald">CLOSED</span>
                </div>
              </article>
            </div>

            <div id="experts-grid" class="grid-2"></div>

            <section class="mb-card">
              <h2 style="margin:0 0 4px;font-size:16px;font-weight:650;" data-i18n="attach_expert_title">挂载外部全模态微专家 (Hot-Register)</h2>
              <p style="margin:0 0 14px;font-size:12.5px;color:var(--text-muted);" data-i18n="attach_expert_sub">通过标准 HTTP Worker 接口热挂载生图、视频或语音专家；未挂载或故障时自动无感降级到原生程序化输出。</p>
              <form id="attach-expert-form" class="form-stack">
                <div class="grid-3" style="gap:10px;">
                  <div>
                    <label class="field-label" for="exp-name-input" data-i18n="exp_f_name">专家槽位名 (name)</label>
                    <select id="exp-name-input" class="mb-select mb-input-mono">
                      <option value="image_gen">image_gen</option>
                      <option value="video_gen">video_gen</option>
                      <option value="voice_tts">voice_tts</option>
                      <option value="voice_asr">voice_asr</option>
                    </select>
                  </div>
                  <div>
                    <label class="field-label" for="exp-mod-input" data-i18n="exp_f_mod">模态类型 (modality)</label>
                    <select id="exp-mod-input" class="mb-select mb-input-mono">
                      <option value="image">image</option>
                      <option value="video">video</option>
                      <option value="audio_tts">audio_tts</option>
                      <option value="audio_asr">audio_asr</option>
                      <option value="code_sandbox">code_sandbox</option>
                      <option value="custom">custom</option>
                    </select>
                  </div>
                  <div>
                    <label class="field-label" for="exp-url-input" data-i18n="exp_f_url">Worker HTTP 地址</label>
                    <input id="exp-url-input" class="mb-input mb-input-mono" placeholder="http://127.0.0.1:9001/invoke" required />
                  </div>
                </div>
                <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                  <input id="exp-desc-input" class="mb-input" style="flex:1;min-width:220px;" placeholder="描述该微专家的能力（例如：本地 FLUX / ComfyUI 渲染节点）" />
                  <button type="submit" class="mb-btn mb-btn-primary">
                    <span data-i18n="attach_expert_btn">挂载微专家</span>
                  </button>
                </div>
                <div id="expert-form-msg" style="font-size:12px;color:var(--text-muted);min-height:16px;"></div>
              </form>
            </section>
          </div>
        </div>
      </section>
    </div>
  </div>

  <!-- ==============================================================
       System Health & Open-Source Credits Glass Modal
       ============================================================== -->
  <div id="credits-modal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="credits-modal-title">
    <div class="modal-panel">
      <div class="modal-head">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span class="mb-badge mb-badge-emerald">Apache-2.0 · Commercial Free</span>
          <h2 id="credits-modal-title" style="margin:0;font-size:17px;font-weight:700;" data-i18n="credits_modal_title">系统状态、生态合作与开源致谢</h2>
        </div>
        <button id="close-credits-btn" type="button" class="mb-btn mb-btn-ghost mb-btn-sm">&times;</button>
      </div>

      <div class="modal-health-strip">
        <div>
          <div style="font-size:11px;color:var(--text-muted);">Engine Status</div>
          <div id="modal-health-val" style="font-family:var(--mb-font-mono);font-size:13px;font-weight:700;color:var(--accent-primary);margin-top:3px;">Healthy</div>
        </div>
        <div>
          <div style="font-size:11px;color:var(--text-muted);">RAM / SSD Free</div>
          <div id="modal-hw-val" style="font-family:var(--mb-font-mono);font-size:13px;font-weight:700;color:var(--text-primary);margin-top:3px;">--% / --%</div>
        </div>
        <div>
          <div style="font-size:11px;color:var(--text-muted);">Web Circuit</div>
          <div id="modal-cb-val" style="font-family:var(--mb-font-mono);font-size:13px;font-weight:700;color:var(--text-primary);margin-top:3px;">CLOSED</div>
        </div>
      </div>

      <div class="partner-card" style="padding:12px 14px;margin-bottom:14px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
          <label for="admin-api-key-input" style="font-size:12.5px;font-weight:600;color:var(--text-primary);" data-i18n="admin_key_label">管理密钥 (Admin API Key)</label>
          <span style="font-size:11px;color:var(--text-muted);" data-i18n="admin_key_hint">仅保存在当前标签页 sessionStorage</span>
        </div>
        <div style="display:flex;gap:8px;align-items:center;">
          <input id="admin-api-key-input" class="mb-input mb-input-mono" type="password" autocomplete="off" placeholder="MODELBANK_ADMIN_API_KEY (optional)" />
          <button id="save-admin-key-btn" type="button" class="mb-btn mb-btn-primary mb-btn-sm" data-i18n="save_btn">保存</button>
          <button id="clear-admin-key-btn" type="button" class="mb-btn mb-btn-ghost mb-btn-sm" data-i18n="clear_btn">清除</button>
        </div>
      </div>

      <div class="partner-card">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <div style="font-size:14px;font-weight:700;color:var(--text-primary);" data-i18n="partner_title">生态合作、官方托管与企业支持</div>
          <span class="mb-badge mb-badge-gold mb-badge-sans" data-i18n="partner_license_pill">Apache-2.0 商用 100% 免费 · 零版税</span>
        </div>
        <ul class="partner-list">
          <li data-i18n="partner_1">无服务器推理云厂商：官方认证托管端点与 ModelBank-MB1-Ultra 推理合作</li>
          <li data-i18n="partner_2">硬件与加速器厂商：联合算子优化、量化协同设计与官方硬件基准评测</li>
          <li data-i18n="partner_3">企业私有化部署：纯内网隔离落地、知识胶囊治理与行业 RPO 定制微调</li>
        </ul>
        <div class="contact-links-row">
          <a class="contact-link-pill" href="https://modelbank.ai" target="_blank" rel="noopener">modelbank.ai</a>
          <a class="contact-link-pill" href="https://github.com/modelbank-ai/modelbank" target="_blank" rel="noopener">GitHub</a>
          <a class="contact-link-pill" href="https://huggingface.co/ModelBank" target="_blank" rel="noopener">Hugging Face</a>
          <a class="contact-link-pill" href="https://x.com/MaxChinaMax" target="_blank" rel="noopener">X (@MaxChinaMax)</a>
          <a class="contact-link-pill" href="mailto:modelbankai@gmail.com">modelbankai@gmail.com</a>
        </div>
      </div>

      <p style="margin:0 0 12px;font-size:13px;color:var(--text-muted);line-height:1.58;" data-i18n="credits_modal_intro">
        ModelBank Engine &amp; Studio v__MODELBANK_VERSION__ 由 ModelBank AI (modelbank.ai) 以 Apache-2.0 开源发布（商用与企业部署 100% 免费，零版税）。由衷致谢以下奠基性开源项目：
      </p>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://huggingface.co/Qwen" target="_blank" rel="noopener">Qwen/Qwen4-35B-A3B</a>
          <div class="credit-role" data-i18n="cr_qwen">开源 35B 总参 / 3B 激活 MoE 基础架构</div>
        </div>
        <span class="mb-badge mb-badge-cyan">Apache-2.0</span>
      </div>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://github.com/Niko1221/Strata" target="_blank" rel="noopener">Strata (Niko1221/Strata)</a>
          <div class="credit-role" data-i18n="cr_strata">GPU VRAM / RAM / CPU / NVMe 四级 MoE 流式推理架构</div>
        </div>
        <span class="mb-badge mb-badge-emerald">MIT</span>
      </div>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://github.com/vllm-project/vllm" target="_blank" rel="noopener">vLLM</a>
          <div class="credit-role" data-i18n="cr_vllm">高吞吐 PagedAttention 与 Prefix Caching GPU 推理引擎</div>
        </div>
        <span class="mb-badge mb-badge-cyan">Apache-2.0</span>
      </div>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://github.com/ggml-org/llama.cpp" target="_blank" rel="noopener">llama.cpp</a>
          <div class="credit-role" data-i18n="cr_llamacpp">跨平台 CPU / Metal / CUDA GGUF 本地推理引擎</div>
        </div>
        <span class="mb-badge mb-badge-emerald">MIT</span>
      </div>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://github.com/unslothai/unsloth" target="_blank" rel="noopener">Unsloth</a>
          <div class="credit-role" data-i18n="cr_unsloth">高效低显存 LoRA / QLoRA 离线偏好微调加速框架</div>
        </div>
        <span class="mb-badge mb-badge-indigo">Apache-2.0 / LGPL</span>
      </div>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://github.com/huggingface/trl" target="_blank" rel="noopener">TRL / PEFT</a>
          <div class="credit-role" data-i18n="cr_trl">离线 RPO / DPO 偏好对齐与参数高效 LoRA 适配器生态</div>
        </div>
        <span class="mb-badge mb-badge-cyan">Apache-2.0</span>
      </div>
      <div class="credit-row">
        <div>
          <a class="credit-name" href="https://www.sqlite.org/" target="_blank" rel="noopener">SQLite (WAL + FTS5)</a>
          <div class="credit-role" data-i18n="cr_sqlite">零依赖 ACID 嵌入式事务存储、FTS5 全文检索与热备份引擎</div>
        </div>
        <span class="mb-badge mb-badge-platinum">Public Domain</span>
      </div>
      <div style="margin-top:16px;padding-top:12px;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;font-size:12px;color:var(--text-muted);">
        <span>ModelBank AI &middot; <a href="https://modelbank.ai" target="_blank" rel="noopener" style="color:var(--accent-primary);text-decoration:none;font-weight:600;">modelbank.ai</a> &middot; <a href="mailto:modelbankai@gmail.com" style="color:var(--text-secondary);text-decoration:none;">modelbankai@gmail.com</a></span>
        <span>ModelBank Engine v__MODELBANK_VERSION__</span>
      </div>
    </div>
  </div>

  <!-- Toast Notification -->
  <div id="studio-toast" class="mb-toast" role="status" aria-live="polite"></div>

  <script>
    (function () {
      "use strict";

      var DEFAULT_MODEL = __MODELBANK_DEFAULT_MODEL_JS__;
      var VALID_VIEWS = ["chat", "models", "cluster", "knowledge", "experts"];
      var THREADS_KEY = "modelbank_studio_threads_v1";
      var ADMIN_KEY_STORAGE = "modelbank_admin_api_key";
      var MAX_IMAGE_BYTES = 8 * 1024 * 1024;

      var I18N = {
        zh: {
          page_title: "ModelBank Studio — ModelBank AI",
          nav_new_chat: "新对话",
          nav_models: "模型与硬件",
          nav_advanced: "高级工具 ▾",
          nav_cluster: "四级存储与扩容",
          nav_knowledge: "知识胶囊",
          nav_experts: "全模态专家",
          hw_gpu_label: "本机显卡 / 统一内存",
          hw_launcher_title: "全平台一键智能加速启动器（4G / 8G / 12G · NVIDIA / AMD / AI Max+ 395/495 / Apple M）",
          hw_launcher_sub: "自动识别显存与统一内存，4G/8G 显卡自动启用 3B 激活热主干驻显存 MoE 分流，告别 OOM。",
          hw_refresh_btn: "重新探测硬件",
          rt_launch_btn: "⚡ 一键本地启动最优档",
          rt_stop_btn: "停止本地引擎",
          rt_model_path_placeholder: "可选：填入本地 .gguf 文件路径（留空则直接按 Hugging Face 官方仓库启动）",
          rail_projects: "项目",
          rail_recents: "最近对话",
          proj_shader: "3D Shader 实验室",
          search_placeholder: "筛选对话…",
          kb_title_placeholder: "例如：生产集群超时规范",
          kb_content_placeholder: "输入团队规范、内部端口、API 约束或纠偏事实…",
          exp_desc_placeholder: "描述该微专家的能力（例如：本地 FLUX / ComfyUI 渲染节点）",
          admin_key_label: "管理密钥 (Admin API Key)",
          admin_key_hint: "仅保存在当前标签页 sessionStorage",
          save_btn: "保存",
          clear_btn: "清除",
          admin_key_saved: "管理密钥已保存到当前会话 ✓",
          admin_key_cleared: "已清除管理密钥",
          admin_key_required: "需要管理密钥 (HTTP 401)，请在设置中输入 Admin API Key",
          image_too_large: "图片超过 8 MB 上限，请压缩后再上传。",
          tool_call_label: "工具调用",
          web_auto_badge: "Web Auto",
          web_offline_badge: "纯离线",
          greeting_title: "今天想一起攻克什么？",
          chat_placeholder: "尽管提问，支持代码、3D、多模态与实时防投毒检索…",
          vision_ready: "原生视觉已就绪",
          pop_add_files: "添加图片与文件",
          pop_multi_expert: "多专家协同自检",
          pop_web_search: "防投毒联网搜索",
          pop_omni: "全模态专家协同",
          pop_vault: "本地知识胶囊",
          pop_prefetch: "推测式预抓取",
          pop_airgap: "纯内网离线模式",
          pop_effort_hdr: "思考强度 (Thinking Effort)",
          pop_model_hdr: "推理模型 (Model)",
          eff_auto: "自动",
          eff_off: "关闭",
          eff_low: "轻量",
          eff_high: "深度",
          eff_xhigh: "极致",
          apply_btn: "应用",
          chip_multi_expert: "多专家协同",
          chip_search: "联网",
          chip_vault: "知识胶囊",
          chip_tier: "4-Tier",
          chip_offline: "纯离线",
          qp_0: "3D / Shader 场景",
          qp_1: "算法深度推导",
          qp_2: "检索知识胶囊",
          qp_3: "防投毒联网核验",
          starter_0_prompt: "请用单文件 HTML + Three.js + GLSL Fragment Shader 创建一个发光多面体水晶交互场景，支持平滑轨道旋转与环境折射。",
          starter_1_prompt: "请推导并实现一个高并发线程安全的 LRU + TTL 双级缓存数据结构（Python 3.11+），给出复杂度证明与边界单测。",
          starter_2_prompt: "请检索并总结本地 SQLite WAL + FTS5 知识胶囊中的关键部署规范与系统约束。",
          starter_3_prompt: "请通过防投毒联网核验 SQLite WAL 模式的并发读写特性与 checkpoint 最佳实践，并附上可信来源引用。",
          reasoning_label: "思考过程",
          fb_helpful: "👍 采纳",
          fb_teach: "✏️ 纠错进化",
          fb_placeholder: "输入验证后的正确结论，将立即写入本地经验库与 RPO 进化队列…",
          fb_submit: "提交纠错进化",
          fb_saving: "正在沉淀经验…",
          fb_evolved: "已进化！KB v",
          copy_btn: "复制",
          copied_toast: "已复制 ✓",
          use_in_chat: "在对话中使用 →",
          models_title: "模型中心与本机硬件适配",
          models_sub: "实时探测本机内存、NVMe 余量与 RAMDisk 状态，一键复制 ModelBank-MB1-Ultra 官方部署命令。",
          hw_ram_label: "本机可用内存 (RAM)",
          hw_ssd_label: "NVMe SSD 可用余量",
          hw_ramdisk_label: "Tier-0 RAMDisk 加速层",
          hw_rec_label: "智能分级推荐",
          hw_rec_desc: "兼顾显存、内存与 SSD 吞吐",
          fmt_strata_tag: "GPU + RAM + CPU + SSD 四级流式推荐",
          fmt_strata_desc: "将活跃 3B 专家驻留显存与 RAM，冷门专家由 NVMe 零拷贝按需流式加载，消费级 8–24 GB 显存即可流畅驱动满血 35B MoE。",
          fmt_gguf_tag: "Mac / PC 单机开箱首选",
          fmt_gguf_desc: "针对关键注意力层与视觉投影层保留更高精度，搭配 llama.cpp Metal / CUDA 引擎在 Apple Silicon 与个人工作站即开即用。",
          fmt_fp8_tag: "数据中心高并发高吞吐",
          fmt_fp8_desc: "原生细粒度 2D Blockwise FP8 权重与 vLLM 连续批处理、Prefix Caching 深度协同，配合 ModelBank Single-Flight 轻松扛住百并发峰值。",
          fmt_bf16_tag: "科研与微调满血原版",
          fmt_bf16_desc: "零量化全精度 BF16 旗舰底座，适用于学术评测基准复现、高难长链推理与 Unsloth / TRL 离线零退化 LoRA 持续微调。",
          spec_vision_lossless: "Vision 无损",
          cluster_title: "四级存储拓扑与热插拔扩容",
          cluster_sub: "实时透视 RAMDisk / VRAM / CPU / NVMe 四级流水线、主机水位防爆保护与零丢包热插拔节点池。",
          tier0_name: "RAMDisk / 内存热缓存",
          tier1_name: "GPU VRAM & Prefix KV",
          tier2_name: "CPU 协同与并发折叠",
          tier3_name: "NVMe SSD WAL + FTS5",
          wm_title: "主机 SSD 与内存自动预留水位保护",
          wm_sub: "动态监测宿主盘与物理内存余量，守住系统安全红线。",
          wm_healthy: "安全余量充足",
          wm_active: "水位保护已激活",
          wm_ram_free: "主机物理内存可用比例 (Host RAM Free)",
          wm_ssd_free: "主机 NVMe SSD 可用空间 (Host SSD Free)",
          wm_explain: "触达水位自动冻结缓存增长并收缩 RAMDisk 与 SQLite 内存，同时 100% 保护已验证的经验记忆库 —— 永不 OOM、永不写爆磁盘。",
          pool_title: "热插拔异构后端推理节点池",
          pool_sub: "免重启接入 Strata v3 / vLLM / llama.cpp 节点，支持单节点独立熔断与零丢包优雅摘流。",
          hot_add_btn: "+ 热插拔扩容节点",
          drain_btn: "优雅摘流下线",
          kb_title: "知识胶囊与零退化自进化中心",
          kb_sub: "立即生效的私域经验记忆库、UCB1 在线策略路由、永不失忆迁移胶囊与三层防投毒审计。",
          kpi_exp_label: "已验证活跃经验记忆",
          kpi_rpo_label: "待离线进化 RPO 偏好对",
          kpi_lora_label: "当前生效 LoRA 代数",
          canary_gate_badge: "零退化金丝雀门控",
          kpi_lora_foot: "任一核心维度下降即自动回滚隔离",
          kb_ingest_title: "+ 一键录入私有知识",
          kb_ingest_sub: "写入本地 NVMe SQLite WAL + FTS5 经验库，免训练立即可被后续对话检索注入。",
          kb_f_title: "知识标题",
          kb_f_cat: "分类标签",
          kb_f_content: "事实内容 / 规则明细",
          kb_submit_btn: "立即写入经验库",
          bandit_title: "UCB1 自适应策略路由排行",
          bandit_sub: "按任务上下文自动演化最优推理强度与检索组合",
          col_bucket: "上下文桶",
          col_arm: "策略臂",
          col_pulls: "次数",
          col_reward: "均分",
          col_lat: "延迟",
          bandit_empty: "暂无路由记录，发起对话后将自动学习。",
          capsule_title: "永不失忆迁移胶囊 (Knowledge Capsule)",
          capsule_desc: "基于 SQLite WAL 在线热备，将全部私域经验、Bandit 路由权重与 RPO 偏好队列打包为可移植 .tar.gz 胶囊。换机重装或升级下一代底座时 100% 保留记忆并自动隔离不兼容 LoRA。",
          capsule_export_lbl: "1. 在线热导出迁移胶囊",
          capsule_import_lbl: "2. 跨节点恢复 / 升级底座无缝迁移",
          audit_title: "三层防投毒与 PII 脱敏审计",
          audit_sub: "出站密钥/内网 IP 脱敏、中英注入中和与断网多级降级",
          audit_web_hits: "联网证据缓存命中",
          audit_poison: "投毒 / 注入拦截次数",
          audit_fallback: "断网无感降级次数",
          audit_prefetch: "投机预取 / 审计日志",
          experts_title: "全模态多专家协同中心 (256+N)",
          experts_sub: "以 ModelBank-MB1-Ultra 256 专家底座为总控，自由挂载 N 个图像、视频、语音微专家，独立熔断永不拖垮主模型。",
          core_model_desc: "内置 256 路由专家与原生无损视觉理解，负责深度推理、代码工程、SVG/Three.js 生成与微专家总调度。",
          always_active: "常驻核心",
          web_brain_title: "防投毒联网核验与投机预取大脑",
          web_brain_desc: "三层 PII 脱敏 + 注入净化 + Single-Flight 合并，空闲时段自动预取追问证据，断网秒级切换本地盘库。",
          expert_attached: "已挂载",
          expert_fallback: "原生无感降级",
          expert_configure: "配置挂载",
          attach_expert_title: "挂载外部全模态微专家 (Hot-Register)",
          attach_expert_sub: "通过标准 HTTP Worker 接口热挂载生图、视频或语音专家；未挂载或故障时自动无感降级到原生程序化输出。",
          exp_f_name: "专家槽位名 (name)",
          exp_f_mod: "模态类型 (modality)",
          exp_f_url: "Worker HTTP 地址",
          attach_expert_btn: "挂载微专家",
          credits_modal_title: "系统状态、生态合作与开源致谢",
          credits_modal_intro: "ModelBank Engine & Studio v__MODELBANK_VERSION__ 由 ModelBank AI (modelbank.ai) 以 Apache-2.0 开源发布（商用与企业部署 100% 免费，零版税）。由衷致谢以下奠基性开源项目：",
          partner_title: "生态合作、官方托管与企业支持",
          partner_license_pill: "Apache-2.0 商用 100% 免费 · 零版税",
          partner_1: "无服务器推理云厂商：官方认证托管端点与 ModelBank-MB1-Ultra 推理合作",
          partner_2: "硬件与加速器厂商：联合算子优化、量化协同设计与官方硬件基准评测",
          partner_3: "企业私有化部署：纯内网隔离落地、知识胶囊治理与行业 RPO 定制微调",
          cr_qwen: "开源 35B 总参 / 3B 激活 MoE 基础架构",
          cr_strata: "GPU VRAM / RAM / CPU / NVMe 四级 MoE 流式推理架构",
          cr_vllm: "高吞吐 PagedAttention 与 Prefix Caching GPU 推理引擎",
          cr_llamacpp: "跨平台 CPU / Metal / CUDA GGUF 本地推理引擎",
          cr_unsloth: "高效低显存 LoRA / QLoRA 离线偏好微调加速框架",
          cr_trl: "离线 RPO / DPO 偏好对齐与参数高效 LoRA 适配器生态",
          cr_sqlite: "零依赖 ACID 嵌入式事务存储、FTS5 全文检索与热备份引擎",
          meta_cache: "缓存命中",
          meta_trust: "可信度",
          meta_kb: "经验命中",
          meta_node: "节点",
          meta_collab: "多专家",
          meta_self_corrected: "已自纠 ✓",
          meta_skill: "技能卡带",
          skills_title: "热插拔技能卡带中心（免重训自由扩容 · xhigh 零污染隔离）",
          skills_sub: "像插拔游戏卡带一样按需挂载 LoRA / Harness 专精技能；默认隔离 xhigh 深度推理，杜绝数学与竞赛编程掉分。",
          skills_add_summary: "+ 挂载自定义技能卡带 (LoRA / Harness)",
          skills_install_btn: "+ 插入卡带",
          skills_xhigh_iso: "xhigh 隔离保护",
          skills_active_suffix: "已启用",
          skills_guard_prefix: "xhigh 拦截: ",
          skills_rm_title: "移除卡带",
          skills_removed_prefix: "已移除卡带：",
          skills_plugged_prefix: "卡带已热挂载：",
          skills_name_placeholder: "显示名称",
          skills_ref_placeholder: "LoRA 名 / 权重路径",
          skills_kw_placeholder: "关键词（逗号分隔）",
          skills_prompt_placeholder: "可选：专精系统提示词",
          skills_path_required: "gguf_lora 与 peft_dir 必须填写本地权重路径",
          mic_unsupported: "可在「全模态专家」挂载本地语音 ASR 微专家以启用离线语音输入"
        },
        en: {
          page_title: "ModelBank Studio — ModelBank AI",
          nav_new_chat: "New chat",
          nav_models: "Models & Hardware",
          nav_advanced: "Advanced ▾",
          nav_cluster: "Storage & Cluster",
          nav_knowledge: "Knowledge Capsule",
          nav_experts: "Omni Experts",
          hw_gpu_label: "GPU / Unified Memory",
          hw_launcher_title: "Universal 1-Click Auto-Tuner (4G / 8G / 12G · NVIDIA / AMD / AI Max+ 395/495 / Apple M)",
          hw_launcher_sub: "Auto-detects VRAM & unified memory; enables 3B-active MoE Spine-on-GPU offload on 4G/8G cards with zero OOM.",
          hw_refresh_btn: "Re-scan Hardware",
          rt_launch_btn: "⚡ 1-Click Launch Optimal",
          rt_stop_btn: "Stop Local Engine",
          rt_model_path_placeholder: "Optional: local .gguf / .strata path (leave blank to launch from Hugging Face repo)",
          rail_projects: "Projects",
          rail_recents: "Recents",
          proj_shader: "3D Shader Lab",
          search_placeholder: "Filter chats…",
          kb_title_placeholder: "e.g., Production cluster timeout policy",
          kb_content_placeholder: "Enter team standards, internal ports, API constraints, or verified facts…",
          exp_desc_placeholder: "Describe this worker (e.g., local FLUX / ComfyUI render node)",
          admin_key_label: "Admin API Key",
          admin_key_hint: "Stored only in this tab's sessionStorage",
          save_btn: "Save",
          clear_btn: "Clear",
          admin_key_saved: "Admin API Key saved for this session ✓",
          admin_key_cleared: "Admin API Key cleared",
          admin_key_required: "Admin API Key required (HTTP 401) — enter it in Settings",
          image_too_large: "Image exceeds 8 MB limit; please resize before uploading.",
          tool_call_label: "Tool Call",
          web_auto_badge: "Web Auto",
          web_offline_badge: "Offline",
          greeting_title: "What's on your mind today?",
          chat_placeholder: "Ask anything — code, 3D shaders, Vision, or anti-poisoned web search…",
          vision_ready: "Native Vision ready",
          pop_add_files: "Add photos & files",
          pop_multi_expert: "Multi-Expert Collab",
          pop_web_search: "Anti-Poison Web Search",
          pop_omni: "Omni Experts",
          pop_vault: "Knowledge Capsule",
          pop_prefetch: "Speculative Prefetch",
          pop_airgap: "Air-Gap Offline",
          pop_effort_hdr: "Thinking Effort",
          pop_model_hdr: "Active Model",
          eff_auto: "Auto",
          eff_off: "Off",
          eff_low: "Low",
          eff_high: "High",
          eff_xhigh: "XHigh",
          apply_btn: "Apply",
          chip_multi_expert: "Multi-Expert",
          chip_search: "Search",
          chip_vault: "Capsule",
          chip_tier: "4-Tier",
          chip_offline: "Offline",
          qp_0: "3D / Shader Scene",
          qp_1: "Algorithm Proof",
          qp_2: "Query Capsule",
          qp_3: "Verified Web Check",
          starter_0_prompt: "Create a single-file HTML + Three.js + GLSL fragment shader showcasing a luminous crystal polyhedron with smooth orbit controls and refraction.",
          starter_1_prompt: "Design and implement a thread-safe two-tier LRU + TTL cache in Python 3.11+ with an O(1) complexity proof and unit tests.",
          starter_2_prompt: "Search and summarize verified deployment standards stored in our local SQLite WAL + FTS5 Knowledge Capsule.",
          starter_3_prompt: "Verify SQLite WAL concurrent read/write guarantees and checkpoint best practices via anti-poisoned web search with citations.",
          reasoning_label: "Reasoning",
          fb_helpful: "👍 Helpful",
          fb_teach: "✏️ Teach Correction",
          fb_placeholder: "Enter a verified correction to immediately update local Experience Bank & RPO queue…",
          fb_submit: "Save Evolution",
          fb_saving: "Saving evolution…",
          fb_evolved: "Evolved! KB v",
          copy_btn: "Copy",
          copied_toast: "Copied ✓",
          use_in_chat: "Use in Chat →",
          models_title: "Model Hub & Local Hardware Auto-Fit",
          models_sub: "Live host RAM, NVMe headroom, and Tier-0 RAMDisk diagnostics with 1-click ModelBank-MB1-Ultra launch commands.",
          hw_ram_label: "Host RAM Headroom",
          hw_ssd_label: "NVMe SSD Free Space",
          hw_ramdisk_label: "Tier-0 RAMDisk Mode",
          hw_rec_label: "Smart Tier Recommendation",
          hw_rec_desc: "Balanced VRAM, RAM & NVMe throughput",
          fmt_strata_tag: "4-Tier GPU+RAM+CPU+SSD Streaming",
          fmt_strata_desc: "Keeps hot 3B experts in VRAM & RAM while streaming cold experts from NVMe zero-copy — runs full 35B MoE smoothly on 8–24 GB consumer GPUs.",
          fmt_gguf_tag: "Best All-in-One for Mac & PC",
          fmt_gguf_desc: "Dynamic 2.0 quantization preserves attention and Vision projector precision; runs out of the box via llama.cpp on Apple Silicon & CUDA workstations.",
          fmt_fp8_tag: "Datacenter High-Throughput",
          fmt_fp8_desc: "Official 2D Blockwise FP8 paired with vLLM PagedAttention, Prefix Caching, and ModelBank Single-Flight coalescing for high-concurrency clusters.",
          fmt_bf16_tag: "Full-Precision Research & LoRA",
          fmt_bf16_desc: "Unquantized BF16 flagship weights built for academic benchmark reproduction, ultra-long reasoning, and offline Unsloth / TRL RPO evolution.",
          spec_vision_lossless: "Lossless Vision",
          cluster_title: "4-Tier Storage & Hot-Plug Cluster",
          cluster_sub: "Live RAMDisk / VRAM / CPU / NVMe pipeline telemetry, host watermark protection, and zero-drop dynamic backend scaling.",
          tier0_name: "RAMDisk / In-RAM Hot Cache",
          tier1_name: "GPU VRAM & Prefix KV",
          tier2_name: "CPU Co-Processing & Coalescing",
          tier3_name: "NVMe SSD WAL + FTS5",
          wm_title: "Host SSD & RAM Auto-Reservation Watermark Guard",
          wm_sub: "Continuously monitors host disk and memory floors to protect workstation stability.",
          wm_healthy: "Headroom OK",
          wm_active: "Auto-Reserve Active",
          wm_ram_free: "Host Physical RAM Free",
          wm_ssd_free: "Host NVMe SSD Free Space",
          wm_explain: "Automatically freezes cache growth and shrinks RAMDisk + SQLite memory at the reserve floor while 100% preserving verified Experience Bank — never OOMs, never fills disk.",
          pool_title: "Hot-Plug Dynamic Backend Pool",
          pool_sub: "Scale Strata v3, vLLM, and llama.cpp workers live with per-node circuit breaking and zero-drop graceful drain.",
          hot_add_btn: "+ Hot-Add Node",
          drain_btn: "Graceful Drain",
          kb_title: "Knowledge Capsule & Self-Evolution Center",
          kb_sub: "Instant private Experience Bank, UCB1 contextual routing policy, zero-amnesia migration capsules, and 3-layer anti-poisoning audit.",
          kpi_exp_label: "Active Verified Experiences",
          kpi_rpo_label: "Pending Offline RPO Pairs",
          kpi_lora_label: "Active LoRA Generation",
          canary_gate_badge: "Zero-Regression Canary Gate",
          kpi_lora_foot: "Auto-rolls back and quarantines any regression",
          kb_ingest_title: "+ Private KB Quick Ingest",
          kb_ingest_sub: "Write directly into durable NVMe SQLite WAL + FTS5 memory — immediately searchable with zero retraining.",
          kb_f_title: "Title",
          kb_f_cat: "Category",
          kb_f_content: "Verified Fact / Policy",
          kb_submit_btn: "Ingest to Capsule",
          bandit_title: "UCB1 Self-Tuning Bandit Policy",
          bandit_sub: "Continuously learns optimal effort & retrieval strategy per context bucket",
          col_bucket: "Context Bucket",
          col_arm: "Arm",
          col_pulls: "Pulls",
          col_reward: "Reward",
          col_lat: "Latency",
          bandit_empty: "No bandit pulls yet — start chatting to train routing policy.",
          capsule_title: "Portable Knowledge Capsule",
          capsule_desc: "Consistent SHA256-verified .tar.gz snapshots exported live under SQLite WAL. Redeploy onto new hosts or upgrade base models while keeping 100% of experiences & RPO pairs.",
          capsule_export_lbl: "1. Live Export Knowledge Capsule",
          capsule_import_lbl: "2. Restore or Upgrade Base Model",
          audit_title: "3-Layer Anti-Poisoning & PII Redaction Audit",
          audit_sub: "Outbound secret/IP redaction, EN+ZH injection neutralization, and graceful offline fallbacks",
          audit_web_hits: "Web Cache Hits",
          audit_poison: "Poison Blocked",
          audit_fallback: "Degraded Fallbacks",
          audit_prefetch: "Prefetch / Audit Events",
          experts_title: "All-in-One Omni-Expert Coordinator (256+N)",
          experts_sub: "ModelBank-MB1-Ultra orchestrates 256 native MoE experts plus N pluggable image, video, and voice workers with independent circuit breakers.",
          core_model_desc: "256 routed MoE experts + lossless Vision handling deep reasoning, engineering, native SVG/Three.js generation, and worker orchestration.",
          always_active: "Always Active",
          web_brain_title: "Anti-Poison Web & Speculative Prefetch",
          web_brain_desc: "3-layer PII redaction, injection sanitization, Single-Flight coalescing, and idle follow-up prefetching with instant offline fallback.",
          expert_attached: "Attached",
          expert_fallback: "Native Fallback",
          expert_configure: "Configure",
          attach_expert_title: "Attach Pluggable Specialist Worker",
          attach_expert_sub: "Hot-register an HTTP worker for image, video, or audio synthesis; degrades cleanly to native programmatic output when unattached or tripped.",
          exp_f_name: "Slot Name (name)",
          exp_f_mod: "Modality",
          exp_f_url: "Worker HTTP Endpoint",
          attach_expert_btn: "Attach Worker",
          credits_modal_title: "System Status, Partnerships & Open-Source Credits",
          credits_modal_intro: "ModelBank Engine & Studio v__MODELBANK_VERSION__ is released under Apache-2.0 by ModelBank AI (modelbank.ai) — 100% free for commercial & enterprise use with zero royalties. We gratefully acknowledge the foundational open-source projects powering our ecosystem:",
          partner_title: "Partnerships, Official Inference Hosting & Enterprise Support",
          partner_license_pill: "Apache-2.0 · 100% Commercial Free · Zero Royalties",
          partner_1: "Serverless Inference Cloud Providers: official verified hosted endpoints & hosting partnerships",
          partner_2: "Hardware & Accelerator Vendors: joint kernel optimization, quantization & verified hardware benchmarks",
          partner_3: "Enterprise Private Deployment: air-gapped intranet rollouts, Knowledge Capsule governance & custom fine-tuning",
          cr_qwen: "Open-weight 35B-total / 3B-active MoE foundation architecture",
          cr_strata: "4-tier GPU VRAM / RAM / CPU / NVMe MoE streaming architecture",
          cr_vllm: "High-throughput PagedAttention & Prefix Caching GPU engine",
          cr_llamacpp: "Portable CPU, Metal & CUDA GGUF inference runtime",
          cr_unsloth: "Memory-efficient LoRA / QLoRA offline fine-tuning acceleration",
          cr_trl: "Preference optimization (RPO/DPO) & PEFT LoRA adapter stack",
          cr_sqlite: "Zero-dependency ACID embedded storage, FTS5 & live online backup",
          meta_cache: "Cache",
          meta_trust: "Trust",
          meta_kb: "KB Hits",
          meta_node: "Node",
          meta_collab: "Multi-Expert",
          meta_self_corrected: "Self-Corrected ✓",
          meta_skill: "Skill",
          skills_title: "Pluggable Skill Cartridge Hub (Zero-Retrain Expansion · xhigh Isolated)",
          skills_sub: "Hot-plug domain LoRA or prompt-harness cartridges on demand; xhigh deep reasoning stays isolated by default with 0% regression.",
          skills_add_summary: "+ Plug In Custom Skill Cartridge (LoRA / Harness)",
          skills_install_btn: "+ Plug In",
          skills_xhigh_iso: "xhigh-Isolated",
          skills_active_suffix: "Active",
          skills_guard_prefix: "xhigh Guard: ",
          skills_rm_title: "Remove cartridge",
          skills_removed_prefix: "Removed: ",
          skills_plugged_prefix: "Plugged in: ",
          skills_name_placeholder: "Display name",
          skills_ref_placeholder: "LoRA / path",
          skills_kw_placeholder: "Keywords (CSV)",
          skills_prompt_placeholder: "Optional: specialist system prompt",
          skills_path_required: "Local adapter path is required for gguf_lora and peft_dir",
          mic_unsupported: "Attach a local voice_asr worker in Omni Experts for offline voice input"
        }
      };

      var EXPERT_CATALOG = {
        image_gen: {
          zh_title: "图像生成微专家 (image_gen)",
          en_title: "Image Synthesis Worker (image_gen)",
          zh_fb: "原生无感降级：SVG / HTML5 Canvas / Three.js",
          en_fb: "Native Fallback: SVG / HTML5 Canvas / Three.js"
        },
        video_gen: {
          zh_title: "视频合成微专家 (video_gen)",
          en_title: "Video Synthesis Worker (video_gen)",
          zh_fb: "原生无感降级：Manim / Remotion / Three.js + FFmpeg",
          en_fb: "Native Fallback: Manim / Remotion / Three.js + FFmpeg"
        },
        voice_tts: {
          zh_title: "语音合成微专家 (voice_tts)",
          en_title: "Neural Speech TTS Worker (voice_tts)",
          zh_fb: "原生无感降级：SSML 朗读脚本",
          en_fb: "Native Fallback: SSML Speech Script"
        },
        voice_asr: {
          zh_title: "语音识别微专家 (voice_asr)",
          en_title: "Speech Recognition ASR Worker (voice_asr)",
          zh_fb: "原生无感降级：文本转写直通回退",
          en_fb: "Native Fallback: Direct Transcript Fallback"
        }
      };

      var SAMPLE_THREADS = [
        {
          id: "sample-shader",
          sample: true,
          title_zh: "Three.js 晶体着色器场景",
          title_en: "Three.js Crystal Shader Scene",
          messages: [
            {
              role: "user",
              content: "帮我设计一个轻量 Three.js 折射晶体多面体的核心着色器思路。"
            },
            {
              role: "assistant",
              reasoning: "规划 Fresnel 边缘高光 + 3B 激活快速生成零依赖 GLSL 片段着色器结构。",
              content: "推荐采用 **Fresnel 边缘发光 + 色散折射** 组合，在 60fps 下开销极低：\\n\\n```glsl\\nfloat fresnel = pow(1.0 - max(dot(vNormal, vViewDir), 0.0), 3.0);\\nvec3 col = mix(vec3(0.145, 0.388, 0.922), vec3(0.220, 0.741, 0.973), fresnel);\\ngl_FragColor = vec4(col + fresnel * vec3(0.96, 0.62, 0.04) * 0.35, 1.0);\\n```\\n\\n- 使用 `IcosahedronGeometry(1.4, 1)` 配合 `flatShading` 呈现锐利棱面\\n- 通过 `OrbitControls` 开启阻尼惯性 (`enableDamping = true`)",
              meta: { cache_hit: "ram_response", backend_node: "default", trust_score: 1.0, kb_hits: 1 }
            }
          ]
        },
        {
          id: "sample-wal",
          sample: true,
          title_zh: "SQLite WAL + RAMDisk 调优",
          title_en: "SQLite WAL & RAMDisk Tuning",
          messages: [
            {
              role: "user",
              content: "如何在本地高并发下避免 NVMe SSD 写放大同时保证崩溃不丢数据？"
            },
            {
              role: "assistant",
              reasoning: "结合 Tier-0 tmpfs RAMDisk 热缓存与 Tier-3 SQLite WAL 持久化写穿策略进行说明。",
              content: "ModelBank 采用 **Tier-0 RAMDisk + Tier-3 NVMe SQLite WAL** 分层策略：\\n\\n1. 热点响应与联网证据优先命中 `/dev/shm` 或内存 LRU（`< 0.05 ms`），减少 >90% 重复盘读写。\\n2. 所有核心知识胶囊、RPO 偏好对与 Bandit 权重始终落盘至 `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`。\\n3. 宿主内存或 SSD 触发预留红线时自动收缩热缓存，100% 守护核心经验库。",
              meta: { cache_hit: "disk_response", backend_node: "default", trust_score: 0.96, kb_hits: 2 }
            }
          ]
        },
        {
          id: "sample-guard",
          sample: true,
          title_zh: "防投毒联网核验策略",
          title_en: "Anti-Poisoned Web Verification",
          messages: [
            {
              role: "user",
              content: "简述 ModelBank 联网搜索的三层安全防护流程。"
            },
            {
              role: "assistant",
              reasoning: "梳理出站 PII 脱敏、入站注入中和与断网熔断降级三层架构。",
              content: "ModelBank 联网网关内置 **三层零信任防线**：\\n\\n- **Layer 1 出站脱敏**：查询外发前自动清除 API 密钥、内网 IP、邮箱与本机敏感路径。\\n- **Layer 2 入站净化**：剥离零宽隐形字符与隐藏 HTML，中和中英文提示词注入并按域名可信度打分。\\n- **Layer 3 熔断降级**：上游超时或内网断网时熔断器自动 `OPEN`，毫秒级回退至本地盘库与知识胶囊。",
              meta: { cache_hit: "web_cache", backend_node: "default", trust_score: 0.95, search_used: true }
            }
          ]
        }
      ];

      var state = {
        lang: "zh",
        theme: "light",
        view: "chat",
        model: DEFAULT_MODEL,
        effort: "high",
        caps: {
          multiExpert: true,
          webSearch: true,
          omniExperts: true,
          vault: true,
          prefetch: true,
          airGap: false
        },
        streaming: false,
        activeThreadId: null,
        threads: [],
        conversation: [],
        pendingImage: null,
        searchFilter: "",
        lastStatus: null,
        lastBackends: null,
        lastExperts: null,
        lastRuntime: null,
        lastSkills: null,
        hardwarePlan: null
      };

      function t(key) {
        var pack = I18N[state.lang] || I18N.zh;
        return (pack && pack[key]) || I18N.zh[key] || key;
      }

      function escapeHtml(str) {
        return String(str == null ? "" : str)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      function formatBytes(bytes) {
        var b = Number(bytes || 0);
        if (b >= 1024 * 1024 * 1024) return (b / (1024 * 1024 * 1024)).toFixed(2) + " GB";
        if (b >= 1024 * 1024) return (b / (1024 * 1024)).toFixed(1) + " MB";
        if (b >= 1024) return (b / 1024).toFixed(1) + " KB";
        return Math.round(b) + " B";
      }

      var toastTimer = null;
      function showToast(msg) {
        var el = document.getElementById("studio-toast");
        if (!el) return;
        el.textContent = msg;
        el.classList.add("show");
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(function () { el.classList.remove("show"); }, 2200);
      }

      function copyText(text) {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () {
            showToast(t("copied_toast"));
          }).catch(function () { fallbackCopy(text); });
        } else {
          fallbackCopy(text);
        }
      }

      function fallbackCopy(text) {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); } catch (_e) {}
        document.body.removeChild(ta);
        showToast(t("copied_toast"));
      }

      function syncUrlParams() {
        try {
          var url = new URL(window.location.href);
          url.searchParams.set("view", state.view);
          url.searchParams.set("theme", state.theme);
          url.searchParams.set("lang", state.lang);
          window.history.replaceState({}, "", url.pathname + url.search);
        } catch (_e) {}
      }

      /* ==============================================================
         Threads Persistence (localStorage + Sample Seed)
         ============================================================== */
      function loadThreads() {
        try {
          var raw = window.localStorage.getItem(THREADS_KEY);
          if (raw) {
            var parsed = JSON.parse(raw);
            if (Array.isArray(parsed) && parsed.length > 0) {
              state.threads = parsed;
              return;
            }
          }
        } catch (_e) {}
        state.threads = JSON.parse(JSON.stringify(SAMPLE_THREADS));
      }

      function getAdminKey() {
        try { return window.sessionStorage.getItem(ADMIN_KEY_STORAGE) || ""; } catch (_e) { return ""; }
      }

      function setAdminKey(val) {
        var clean = String(val || "").trim();
        try {
          if (clean) window.sessionStorage.setItem(ADMIN_KEY_STORAGE, clean);
          else window.sessionStorage.removeItem(ADMIN_KEY_STORAGE);
        } catch (_e) {}
        var inp = document.getElementById("admin-api-key-input");
        if (inp) inp.value = clean;
      }

      function buildApiHeaders(withJson) {
        var hdrs = {};
        if (withJson) hdrs["Content-Type"] = "application/json";
        var key = getAdminKey();
        if (key) hdrs["X-ModelBank-Admin-Key"] = key;
        return hdrs;
      }

      function handleUnauthorized(status) {
        if (status === 401) {
          showToast(t("admin_key_required"));
          if (creditsModal) creditsModal.classList.add("open");
          var inp = document.getElementById("admin-api-key-input");
          if (inp) setTimeout(function () { inp.focus(); }, 60);
          return true;
        }
        return false;
      }

      function saveThreads() {
        try {
          var slim = state.threads.slice(0, 24).map(function (th) {
            return {
              id: th.id,
              sample: !!th.sample,
              title: th.title,
              title_zh: th.title_zh,
              title_en: th.title_en,
              messages: (th.messages || []).map(function (m) {
                var copy = {
                  role: m.role,
                  content: m.content,
                  reasoning: m.reasoning || "",
                  meta: m.meta || null
                };
                if (m.image && typeof m.image === "string" && !m.image.startsWith("data:")) {
                  copy.image = m.image;
                }
                return copy;
              })
            };
          });
          window.localStorage.setItem(THREADS_KEY, JSON.stringify(slim));
        } catch (_e) {}
      }

      function threadDisplayTitle(th) {
        if (th.sample) {
          return state.lang === "en" ? (th.title_en || th.title_zh) : (th.title_zh || th.title_en);
        }
        return th.title || (state.lang === "zh" ? "未命名对话" : "Untitled chat");
      }

      function renderRecentsList() {
        var listEl = document.getElementById("recents-list");
        if (!listEl) return;
        var q = (state.searchFilter || "").trim().toLowerCase();
        listEl.innerHTML = "";
        state.threads.forEach(function (th) {
          var label = threadDisplayTitle(th);
          if (q && label.toLowerCase().indexOf(q) === -1) return;
          var btn = document.createElement("div");
          btn.className = "recent-item" + (th.id === state.activeThreadId ? " active" : "");
          btn.setAttribute("role", "button");
          btn.setAttribute("tabindex", "0");

          var titleSpan = document.createElement("span");
          titleSpan.className = "recent-title";
          titleSpan.textContent = label;
          btn.appendChild(titleSpan);

          var delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "recent-del";
          delBtn.title = "Delete";
          delBtn.textContent = "×";
          delBtn.addEventListener("click", function (ev) {
            ev.stopPropagation();
            state.threads = state.threads.filter(function (x) { return x.id !== th.id; });
            saveThreads();
            if (state.activeThreadId === th.id) {
              startFreshChat();
            } else {
              renderRecentsList();
            }
          });
          btn.appendChild(delBtn);

          btn.addEventListener("click", function () { openThread(th.id); });
          listEl.appendChild(btn);
        });
      }

      function updateContextCounter() {
        var chars = 0;
        state.conversation.forEach(function (m) {
          if (typeof m.content === "string") chars += m.content.length;
          else if (Array.isArray(m.content)) {
            m.content.forEach(function (p) { if (p && p.text) chars += p.text.length; });
          }
        });
        var estTokens = Math.max(1300, Math.round(chars * 0.45) + 1200);
        var kStr = (estTokens / 1000).toFixed(1) + "k / 262k";
        var el = document.getElementById("top-ctx-telemetry");
        if (el) el.textContent = kStr;
      }

      function shortModelLabel(modelStr) {
        var clean = String(modelStr || "").trim().replace(/\\/+$/, "");
        if (!clean) return DEFAULT_MODEL.split("/").pop();
        return clean.indexOf("/") !== -1 ? clean.split("/").pop() : clean;
      }

      function cancelActiveStreamForNav() {
        state.chatRunSeq = (state.chatRunSeq || 0) + 1;
        if (state.abortController) {
          try { state.abortController.abort(); } catch (_e) {}
          state.abortController = null;
        }
        state.streaming = false;
        setSendButtonMode(false);
      }

      function startFreshChat() {
        cancelActiveStreamForNav();
        state.activeThreadId = null;
        state.conversation = [];
        clearPendingImage();
        var listEl = document.getElementById("chat-messages-list");
        if (listEl) listEl.innerHTML = "";
        var wrap = document.getElementById("chat-body-wrap");
        if (wrap) wrap.classList.add("is-empty");
        renderRecentsList();
        updateContextCounter();
      }

      function openThread(threadId) {
        var found = null;
        for (var i = 0; i < state.threads.length; i++) {
          if (state.threads[i].id === threadId) { found = state.threads[i]; break; }
        }
        if (!found) return;
        cancelActiveStreamForNav();
        state.activeThreadId = found.id;
        state.conversation = [];
        var listEl = document.getElementById("chat-messages-list");
        listEl.innerHTML = "";
        var wrap = document.getElementById("chat-body-wrap");
        wrap.classList.remove("is-empty");

        var lastUserPrompt = "";
        (found.messages || []).forEach(function (m) {
          if (m.role === "user") {
            lastUserPrompt = typeof m.content === "string" ? m.content : "";
            appendUserBubble(lastUserPrompt, m.image || null);
            state.conversation.push({ role: "user", content: m.content });
          } else if (m.role === "assistant") {
            var card = createAssistantCard(lastUserPrompt);
            card.update(m.reasoning || "", m.content || "");
            card.finalize(m.meta || null);
            state.conversation.push({ role: "assistant", content: m.content || "" });
          }
        });

        setView("chat");
        renderRecentsList();
        updateContextCounter();
      }

      function persistTurnToActiveThread(userPrompt, imageUri, reasoning, answer, meta) {
        var th = null;
        if (state.activeThreadId) {
          for (var i = 0; i < state.threads.length; i++) {
            if (state.threads[i].id === state.activeThreadId) { th = state.threads[i]; break; }
          }
        }
        if (!th || th.sample) {
          th = {
            id: "chat-" + Date.now(),
            sample: false,
            title: String(userPrompt || "").slice(0, 32),
            messages: []
          };
          state.threads.unshift(th);
          state.activeThreadId = th.id;
        }
        th.messages.push({ role: "user", content: userPrompt, image: imageUri || null });
        th.messages.push({ role: "assistant", reasoning: reasoning || "", content: answer || "", meta: meta || null });
        saveThreads();
        renderRecentsList();
      }

      /* ==============================================================
         Theme, Language, View, Capabilities & Model State
         ============================================================== */
      var ICON_SUN = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>';
      var ICON_MOON = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';

      function setTheme(themeName, skipUrl) {
        state.theme = themeName === "dark" ? "dark" : "light";
        document.documentElement.setAttribute("data-theme", state.theme);
        var btn = document.getElementById("theme-toggle-btn");
        if (btn) btn.innerHTML = state.theme === "dark" ? ICON_MOON : ICON_SUN;
        try { window.localStorage.setItem("modelbank_studio_theme", state.theme); } catch (_e) {}
        if (!skipUrl) syncUrlParams();
      }

      function setView(viewName, skipUrl) {
        if (VALID_VIEWS.indexOf(viewName) === -1) viewName = "chat";
        state.view = viewName;
        var views = document.querySelectorAll(".studio-view");
        for (var i = 0; i < views.length; i++) {
          views[i].classList.toggle("active", views[i].id === "view-" + viewName);
        }
        var navs = document.querySelectorAll(".nav-link");
        for (var j = 0; j < navs.length; j++) {
          navs[j].classList.toggle("active", navs[j].getAttribute("data-view") === viewName);
        }
        if (viewName === "cluster" || viewName === "experts") {
          var advDrawer = document.getElementById("nav-advanced-details");
          if (advDrawer) advDrawer.open = true;
        }
        closeMobileSidebar();
        if (!skipUrl) syncUrlParams();
      }

      function effortLabel(val) {
        if (val === "off") return t("eff_off");
        if (val === "low") return t("eff_low");
        if (val === "high") return t("eff_high");
        if (val === "xhigh") return t("eff_xhigh");
        return t("eff_auto");
      }

      function setEffort(val) {
        state.effort = val || "";
        var el = document.getElementById("composer-effort-label");
        if (el) el.textContent = effortLabel(state.effort);
        var opts = document.querySelectorAll("[data-effort-choice]");
        for (var i = 0; i < opts.length; i++) {
          opts[i].classList.toggle("active", (opts[i].getAttribute("data-effort-choice") || "") === state.effort);
        }
      }

      function setActiveModel(modelStr) {
        var clean = String(modelStr || "").trim() || DEFAULT_MODEL;
        state.model = clean;
        var shortName = shortModelLabel(clean);
        var el = document.getElementById("composer-model-short");
        if (el) el.textContent = shortName;
        var inp = document.getElementById("custom-model-input");
        if (inp) inp.value = clean;
      }

      function renderCapabilityChips() {
        var checks = document.querySelectorAll("[data-cap-check]");
        for (var i = 0; i < checks.length; i++) {
          var key = checks[i].getAttribute("data-cap-check");
          checks[i].textContent = state.caps[key] ? "✓" : "";
        }
        var box = document.getElementById("inline-cap-pills");
        if (!box) return;
        var svgUsers = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>';
        var svgGlobe = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>';
        var svgVault = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>';
        var svgZap = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>';
        var svgLock = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>';
        var htmlChips = [];
        if (state.caps.multiExpert) {
          htmlChips.push('<button type="button" class="cap-chip is-active" data-chip-toggle="multiExpert">' + svgUsers + '<span>' + escapeHtml(t("chip_multi_expert")) + '</span></button>');
        }
        if (state.caps.airGap) {
          htmlChips.push('<button type="button" class="cap-chip is-offline" data-chip-toggle="airGap">' + svgLock + '<span>' + escapeHtml(t("chip_offline")) + '</span></button>');
        } else {
          if (state.caps.webSearch) {
            htmlChips.push('<button type="button" class="cap-chip is-active" data-chip-toggle="webSearch">' + svgGlobe + '<span>' + escapeHtml(t("chip_search")) + '</span></button>');
          }
          if (state.caps.vault) {
            htmlChips.push('<button type="button" class="cap-chip is-active" data-chip-toggle="vault">' + svgVault + '<span>' + escapeHtml(t("chip_vault")) + '</span></button>');
          }
          if (state.caps.prefetch || state.caps.omniExperts) {
            htmlChips.push('<button type="button" class="cap-chip" data-chip-open-plus="1">' + svgZap + '<span>' + escapeHtml(t("chip_tier")) + '</span></button>');
          }
        }
        box.innerHTML = htmlChips.join("");

        var topWebLbl = document.getElementById("top-web-label");
        if (topWebLbl) {
          topWebLbl.textContent = state.caps.airGap ? t("web_offline_badge") : t("web_auto_badge");
        }
      }

      function toggleCapability(key) {
        state.caps[key] = !state.caps[key];
        if (key === "airGap" && state.caps.airGap) {
          state.caps.webSearch = false;
          state.caps.prefetch = false;
        } else if ((key === "webSearch" || key === "prefetch") && state.caps[key]) {
          state.caps.airGap = false;
        }
        renderCapabilityChips();
      }

      function applyTranslations() {
        document.documentElement.lang = state.lang === "en" ? "en" : "zh-CN";
        document.title = t("page_title");
        var langBtn = document.getElementById("lang-toggle-btn");
        if (langBtn) langBtn.textContent = state.lang === "en" ? "EN" : "中";
        var nodes = document.querySelectorAll("[data-i18n]");
        for (var i = 0; i < nodes.length; i++) {
          var k = nodes[i].getAttribute("data-i18n");
          if (k) nodes[i].textContent = t(k);
        }
        var chatIn = document.getElementById("chat-input");
        if (chatIn) chatIn.placeholder = t("chat_placeholder");
        var searchIn = document.getElementById("sidebar-search-input");
        if (searchIn) searchIn.placeholder = t("search_placeholder");
        var kbTitleIn = document.getElementById("kb-title-input");
        if (kbTitleIn) kbTitleIn.placeholder = t("kb_title_placeholder");
        var kbContentIn = document.getElementById("kb-content-input");
        if (kbContentIn) kbContentIn.placeholder = t("kb_content_placeholder");
        var expDescIn = document.getElementById("exp-desc-input");
        if (expDescIn) expDescIn.placeholder = t("exp_desc_placeholder");
        var rtModelIn = document.getElementById("rt-model-path-input");
        if (rtModelIn) rtModelIn.placeholder = t("rt_model_path_placeholder");
        var skNameIn = document.getElementById("sk-name-input");
        if (skNameIn) skNameIn.placeholder = t("skills_name_placeholder");
        var skRefIn = document.getElementById("sk-ref-input");
        if (skRefIn) skRefIn.placeholder = t("skills_ref_placeholder");
        var skKwIn = document.getElementById("sk-kw-input");
        if (skKwIn) skKwIn.placeholder = t("skills_kw_placeholder");
        var skPromptIn = document.getElementById("sk-prompt-input");
        if (skPromptIn) skPromptIn.placeholder = t("skills_prompt_placeholder");
        setEffort(state.effort);
        renderCapabilityChips();
        renderRecentsList();
        if (state.lastStatus) renderTelemetryViews();
        if (state.hardwarePlan) renderHardwarePanel(state.hardwarePlan, state.lastRuntime);
        if (state.lastSkills) renderSkillCartridges(state.lastSkills);
      }

      function setLanguage(lang, skipUrl) {
        state.lang = lang === "en" ? "en" : "zh";
        applyTranslations();
        try { window.localStorage.setItem("modelbank_studio_lang", state.lang); } catch (_e) {}
        if (!skipUrl) syncUrlParams();
      }

      /* ==============================================================
         Safe Zero-Dependency Markdown & Code Renderer
         ============================================================== */
      function renderSafeMarkdown(rawText) {
        var src = String(rawText || "").replace(/\\r\\n/g, "\\n");
        var codeBlocks = [];
        src = src.replace(/```([a-zA-Z0-9_+#.-]*)\\n([\\s\\S]*?)```/g, function (_m, lang, code) {
          var idx = codeBlocks.length;
          codeBlocks.push({ lang: lang || "code", code: code });
          return "@@CODEBLOCK_" + idx + "@@";
        });

        var lines = src.split("\\n");
        var htmlParts = [];
        var inUl = false;
        var inOl = false;
        function closeLists() {
          if (inUl) { htmlParts.push("</ul>"); inUl = false; }
          if (inOl) { htmlParts.push("</ol>"); inOl = false; }
        }
        function formatInline(line) {
          var safe = escapeHtml(line);
          safe = safe.replace(/`([^`]+)`/g, '<code class="md-inline-code">$1</code>');
          safe = safe.replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>");
          safe = safe.replace(/\\*([^*]+)\\*/g, "<em>$1</em>");
          safe = safe.replace(/\\[([^\\]]+)\\]\\((https?:\\/\\/[^)\\s]+)\\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
          return safe;
        }
        for (var i = 0; i < lines.length; i++) {
          var ln = lines[i];
          var cbMatch = ln.trim().match(/^@@CODEBLOCK_(\\d+)@@$/);
          if (cbMatch) {
            closeLists();
            var blk = codeBlocks[Number(cbMatch[1])];
            var encodedCode = encodeURIComponent(blk.code);
            htmlParts.push(
              '<div class="md-code-block">' +
                '<div class="md-code-head">' +
                  '<span>' + escapeHtml(blk.lang) + '</span>' +
                  '<button type="button" class="mb-btn mb-btn-ghost mb-btn-sm md-copy-code" data-code="' + encodedCode + '" style="padding:2px 8px;font-size:11px;">' + escapeHtml(t("copy_btn")) + '</button>' +
                '</div>' +
                '<pre><code>' + escapeHtml(blk.code) + '</code></pre>' +
              '</div>'
            );
            continue;
          }
          if (!ln.trim()) { closeLists(); continue; }
          var h3 = ln.match(/^###\\s+(.+)$/);
          var h2 = ln.match(/^##\\s+(.+)$/);
          var h1 = ln.match(/^#\\s+(.+)$/);
          if (h3) { closeLists(); htmlParts.push("<h3>" + formatInline(h3[1]) + "</h3>"); continue; }
          if (h2) { closeLists(); htmlParts.push("<h2>" + formatInline(h2[1]) + "</h2>"); continue; }
          if (h1) { closeLists(); htmlParts.push("<h1>" + formatInline(h1[1]) + "</h1>"); continue; }
          var bq = ln.match(/^>\\s?(.*)$/);
          if (bq) { closeLists(); htmlParts.push("<blockquote>" + formatInline(bq[1]) + "</blockquote>"); continue; }
          var ul = ln.match(/^[-*]\\s+(.+)$/);
          if (ul) {
            if (inOl) { htmlParts.push("</ol>"); inOl = false; }
            if (!inUl) { htmlParts.push("<ul>"); inUl = true; }
            htmlParts.push("<li>" + formatInline(ul[1]) + "</li>");
            continue;
          }
          var ol = ln.match(/^\\d+\\.\\s+(.+)$/);
          if (ol) {
            if (inUl) { htmlParts.push("</ul>"); inUl = false; }
            if (!inOl) { htmlParts.push("<ol>"); inOl = true; }
            htmlParts.push("<li>" + formatInline(ol[1]) + "</li>");
            continue;
          }
          closeLists();
          htmlParts.push("<p>" + formatInline(ln) + "</p>");
        }
        closeLists();
        var joined = htmlParts.join("");
        joined = joined.replace(/@@CODEBLOCK_(\\d+)@@/g, function (_m, num) {
          var blk = codeBlocks[Number(num)];
          return blk ? ('<div class="md-code-block"><pre><code>' + escapeHtml(blk.code) + '</code></pre></div>') : "";
        });
        return joined || "<p></p>";
      }

      function splitThinkTags(rawText) {
        var text = String(rawText || "");
        var reasons = [];
        // Handle Qwen3/Qwen4 prefilled <think> prompt producing leading orphan </think>
        var firstOpen = text.search(/<think\\s*>/i);
        var firstClose = text.search(/<\\/think\\s*>/i);
        if (firstClose !== -1 && (firstOpen === -1 || firstClose < firstOpen)) {
          var preClose = text.slice(0, firstClose).trim();
          if (preClose) reasons.push(preClose);
          text = text.replace(/^[\\s\\S]*?<\\/think\\s*>/i, "");
        }
        // Strip all closed <think>...</think> blocks globally
        text = text.replace(/<think\\s*>([\\s\\S]*?)<\\/think\\s*>/gi, function (_m, inner) {
          var trimmed = String(inner || "").trim();
          if (trimmed) reasons.push(trimmed);
          return "";
        });
        // Handle trailing unclosed <think>... while streaming
        var openMatch = text.match(/<think\\s*>([\\s\\S]*)$/i);
        if (openMatch) {
          var tailThink = String(openMatch[1] || "").trim();
          if (tailThink) reasons.push(tailThink);
          text = text.slice(0, openMatch.index);
        }
        return { reasoning: reasons.join("\\n\\n").trim(), answer: text.trim() };
      }

      /* ==============================================================
         Chat Stream & Message Rendering
         ============================================================== */
      var chatBodyWrap = document.getElementById("chat-body-wrap");
      var chatMessagesScroll = document.getElementById("chat-messages-scroll");
      var chatMessagesList = document.getElementById("chat-messages-list");
      var chatForm = document.getElementById("chat-form");
      var chatInput = document.getElementById("chat-input");
      var sendBtn = document.getElementById("send-btn");

      function autoResizeTextarea() {
        chatInput.style.height = "auto";
        chatInput.style.height = Math.min(180, Math.max(36, chatInput.scrollHeight)) + "px";
      }

      function clearPendingImage() {
        state.pendingImage = null;
        var chip = document.getElementById("attach-chip");
        var inp = document.getElementById("image-upload-input");
        if (chip) chip.classList.remove("has-file");
        if (inp) inp.value = "";
      }

      function appendUserBubble(text, imageDataUri) {
        chatBodyWrap.classList.remove("is-empty");
        var bubble = document.createElement("div");
        bubble.className = "mb-bubble mb-bubble-user";
        if (imageDataUri) {
          var img = document.createElement("img");
          img.className = "user-img-preview";
          img.src = imageDataUri;
          img.alt = "Uploaded image";
          bubble.appendChild(img);
        }
        var txt = document.createElement("div");
        txt.style.whiteSpace = "pre-wrap";
        txt.textContent = text;
        bubble.appendChild(txt);
        chatMessagesList.appendChild(bubble);
        chatMessagesScroll.scrollTop = chatMessagesScroll.scrollHeight;
      }

      function createAssistantCard(userPromptText) {
        chatBodyWrap.classList.remove("is-empty");
        var wrap = document.createElement("div");
        wrap.className = "mb-bubble mb-bubble-assistant";

        var head = document.createElement("div");
        head.className = "assistant-row-head";
        head.innerHTML =
          '<span class="assistant-avatar-mini">' +
            '<svg width="22" height="22" viewBox="0 0 32 32" fill="none"><rect width="32" height="32" rx="7" fill="#0A0A0A"/><path d="M7.5 23V9.5H11.2L15.5 17.1L19.8 9.5H23.5V23H20.3V14.6L16.5 21H14.5L10.7 14.6V23H7.5Z" fill="#FFFFFF"/><circle cx="26.2" cy="24.2" r="2.8" fill="#22C55E"/></svg>' +
          '</span>' +
          '<span>' + escapeHtml(shortModelLabel(state.model)) + '</span>';

        var thinkDetails = document.createElement("details");
        thinkDetails.className = "mb-think-drawer";
        thinkDetails.style.display = "none";
        var thinkSum = document.createElement("summary");
        thinkSum.innerHTML = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg><span>' + escapeHtml(t("reasoning_label")) + '</span>';
        var thinkBody = document.createElement("div");
        thinkBody.className = "mb-think-body";
        thinkDetails.appendChild(thinkSum);
        thinkDetails.appendChild(thinkBody);

        var mdBody = document.createElement("div");
        mdBody.className = "md-body";
        mdBody.innerHTML = '<span style="color:var(--text-faint);">…</span>';

        var toolCallsBox = document.createElement("div");
        toolCallsBox.style.display = "none";
        toolCallsBox.style.marginTop = "8px";
        toolCallsBox.style.flexDirection = "column";
        toolCallsBox.style.gap = "6px";

        var metaRow = document.createElement("div");
        metaRow.className = "mb-meta-row";
        metaRow.style.display = "none";

        var fbRow = document.createElement("div");
        fbRow.className = "mb-feedback-row";
        fbRow.style.display = "none";

        var upBtn = document.createElement("button");
        upBtn.type = "button";
        upBtn.className = "mb-btn mb-btn-ghost mb-btn-sm";
        upBtn.textContent = t("fb_helpful");

        var corrToggleBtn = document.createElement("button");
        corrToggleBtn.type = "button";
        corrToggleBtn.className = "mb-btn mb-btn-ghost mb-btn-sm";
        corrToggleBtn.textContent = t("fb_teach");

        var fbStatus = document.createElement("span");
        fbStatus.style.fontSize = "12px";
        fbStatus.style.color = "var(--text-muted)";

        var corrBox = document.createElement("div");
        corrBox.className = "mb-correction-box";
        var corrInput = document.createElement("textarea");
        corrInput.className = "mb-textarea-field";
        corrInput.rows = 2;
        corrInput.placeholder = t("fb_placeholder");
        var corrSubmit = document.createElement("button");
        corrSubmit.type = "button";
        corrSubmit.className = "mb-btn mb-btn-primary mb-btn-sm";
        corrSubmit.style.alignSelf = "flex-start";
        corrSubmit.textContent = t("fb_submit");
        corrBox.appendChild(corrInput);
        corrBox.appendChild(corrSubmit);

        fbRow.appendChild(upBtn);
        fbRow.appendChild(corrToggleBtn);
        fbRow.appendChild(fbStatus);

        wrap.appendChild(head);
        wrap.appendChild(thinkDetails);
        wrap.appendChild(mdBody);
        wrap.appendChild(toolCallsBox);
        wrap.appendChild(metaRow);
        wrap.appendChild(fbRow);
        wrap.appendChild(corrBox);
        chatMessagesList.appendChild(wrap);
        chatMessagesScroll.scrollTop = chatMessagesScroll.scrollHeight;

        var msgState = { userPrompt: userPromptText, finalAnswer: "", meta: null };

        async function sendFeedback(rating, correctionText) {
          fbStatus.textContent = t("fb_saving");
          fbStatus.style.color = "var(--text-muted)";
          try {
            var res = await fetch("/v1/modelbank/feedback", {
              method: "POST",
              headers: buildApiHeaders(true),
              body: JSON.stringify({
                prompt: msgState.userPrompt,
                response: msgState.finalAnswer,
                rating: rating,
                correction: correctionText || "",
                context_bucket: (msgState.meta && msgState.meta.context_bucket) || "general",
                arm_id: (msgState.meta && msgState.meta.arm_id) || "balanced_kb"
              })
            });
            if (handleUnauthorized(res.status)) {
              fbStatus.textContent = t("admin_key_required");
              fbStatus.style.color = "var(--mb-rose)";
              return;
            }
            var data = await res.json();
            if (res.ok) {
              fbStatus.textContent = t("fb_evolved") + data.kb_version + (data.experience_id ? " (#" + data.experience_id + ")" : "");
              fbStatus.style.color = "var(--accent-primary)";
              corrBox.classList.remove("open");
              refreshTelemetry();
            } else {
              fbStatus.textContent = "Error: " + ((data.error && data.error.message) || res.status);
              fbStatus.style.color = "var(--mb-rose)";
            }
          } catch (err) {
            fbStatus.textContent = "Error: " + err.message;
            fbStatus.style.color = "var(--mb-rose)";
          }
        }

        upBtn.addEventListener("click", function () { sendFeedback(1, ""); });
        corrToggleBtn.addEventListener("click", function () { corrBox.classList.toggle("open"); });
        corrSubmit.addEventListener("click", function () {
          var val = corrInput.value.trim();
          if (val) sendFeedback(-1, val);
        });
        mdBody.addEventListener("click", function (ev) {
          var btn = ev.target.closest(".md-copy-code");
          if (btn) {
            var raw = btn.getAttribute("data-code") || "";
            try { copyText(decodeURIComponent(raw)); } catch (_e) { copyText(raw); }
          }
        });

        return {
          update: function (reasoningText, answerText, toolCallsList) {
            var parsed = splitThinkTags(answerText);
            var combinedReasoning = [reasoningText, parsed.reasoning].filter(Boolean).join("\\n").trim();
            if (combinedReasoning) {
              thinkDetails.style.display = "block";
              thinkBody.textContent = combinedReasoning;
            }
            var hasTools = Array.isArray(toolCallsList) && toolCallsList.length > 0;
            if (parsed.answer || !hasTools) {
              mdBody.style.display = "block";
              mdBody.innerHTML = renderSafeMarkdown(parsed.answer);
            } else {
              mdBody.style.display = "none";
            }
            if (hasTools) {
              toolCallsBox.innerHTML = toolCallsList.map(function (tc) {
                var fnName = (tc && tc.function && tc.function.name) || "tool";
                var fnArgs = (tc && tc.function && tc.function.arguments) || "{}";
                return (
                  '<div class="md-code-block" style="margin:0;">' +
                    '<div class="md-code-head">' +
                      '<span>' + escapeHtml(t("tool_call_label")) + ': ' + escapeHtml(fnName) + '</span>' +
                    '</div>' +
                    '<pre style="margin:0;padding:8px 12px;font-size:12px;"><code>' + escapeHtml(fnArgs) + '</code></pre>' +
                  '</div>'
                );
              }).join("");
              toolCallsBox.style.display = "flex";
            } else {
              toolCallsBox.style.display = "none";
            }
            msgState.finalAnswer = parsed.answer;
            chatMessagesScroll.scrollTop = chatMessagesScroll.scrollHeight;
          },
          finalize: function (meta) {
            msgState.meta = meta || {};
            fbRow.style.display = "flex";
            if (!meta) return;
            var chips = [];
            if (meta.collaboration && meta.collaboration.enabled) {
              var col = meta.collaboration;
              var expCnt = Array.isArray(col.experts_invoked) ? col.experts_invoked.length : 1;
              var colText = t("meta_collab") + ": " + (col.profile || "auto") + " · " + expCnt + "x";
              if (col.self_corrected) colText += " · " + t("meta_self_corrected");
              chips.push('<span class="mb-badge mb-badge-emerald">' + escapeHtml(colText) + '</span>');
            }
            if (meta.skill_cartridge) {
              var sc = meta.skill_cartridge;
              if (sc.active && sc.skill_id) {
                chips.push('<span class="mb-badge mb-badge-cyan">' + escapeHtml(t("meta_skill")) + ': ' + escapeHtml(sc.skill_id) + '</span>');
              } else if (sc.xhigh_isolated && sc.reason === "xhigh_effort_isolated") {
                chips.push('<span class="mb-badge mb-badge-slate">' + escapeHtml(t("skills_xhigh_iso")) + '</span>');
              }
            }
            if (meta.tool_guard) {
              var tg = meta.tool_guard;
              if (Array.isArray(tg.blocked_destructive) && tg.blocked_destructive.length > 0) {
                chips.push('<span class="mb-badge mb-badge-rose">Guard: blocked ' + tg.blocked_destructive.length + '</span>');
              } else if (Array.isArray(tg.flagged_destructive) && tg.flagged_destructive.length > 0) {
                chips.push('<span class="mb-badge mb-badge-gold">Guard: flagged ' + tg.flagged_destructive.length + '</span>');
              } else if (Array.isArray(tg.clamped_actions) && tg.clamped_actions.length > 0) {
                chips.push('<span class="mb-badge mb-badge-gold">Guard: clamped ' + tg.clamped_actions.length + '</span>');
              } else if (Number(tg.normalized_count || 0) > 0) {
                chips.push('<span class="mb-badge mb-badge-cyan">Guard: normalized ' + Number(tg.normalized_count) + '</span>');
              }
            }
            if (meta.cache_hit && meta.cache_hit !== "miss") {
              chips.push('<span class="mb-badge mb-badge-cyan">' + escapeHtml(t("meta_cache")) + ': ' + escapeHtml(meta.cache_hit) + '</span>');
            }
            if (typeof meta.trust_score === "number" && meta.search_used) {
              chips.push('<span class="mb-badge mb-badge-emerald">' + escapeHtml(t("meta_trust")) + ': ' + Math.round(meta.trust_score * 100) + '%</span>');
            }
            if (meta.backend_node) {
              chips.push('<span class="mb-badge mb-badge-indigo">' + escapeHtml(t("meta_node")) + ': ' + escapeHtml(meta.backend_node) + '</span>');
            }
            if (typeof meta.kb_hits === "number" && meta.kb_hits > 0) {
              chips.push('<span class="mb-badge mb-badge-gold">' + escapeHtml(t("meta_kb")) + ': ' + meta.kb_hits + '</span>');
            }
            if (Array.isArray(meta.sources) && meta.sources.length > 0) {
              meta.sources.slice(0, 4).forEach(function (src, idx) {
                var rawUrl = String((src && src.url) || "").trim();
                var label = escapeHtml(((src && src.title) || rawUrl || ("Source " + (idx + 1))).slice(0, 30));
                if (/^https?:\\/\\//i.test(rawUrl)) {
                  var href = escapeHtml(rawUrl);
                  chips.push('<a class="mb-badge mb-badge-emerald" style="text-decoration:none;" href="' + href + '" target="_blank" rel="noopener">[' + (idx + 1) + '] ' + label + '</a>');
                } else {
                  chips.push('<span class="mb-badge mb-badge-slate">[' + (idx + 1) + '] ' + label + '</span>');
                }
              });
            }
            if (chips.length > 0) {
              metaRow.innerHTML = chips.join(" ");
              metaRow.style.display = "flex";
            }
          }
        };
      }

      var SEND_ICON_SVG = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>';
      var STOP_ICON_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="5" y="5" width="14" height="14" rx="2.5"/></svg>';

      function setSendButtonMode(isStreaming) {
        if (!sendBtn) return;
        sendBtn.disabled = false;
        sendBtn.classList.toggle("is-stopping", !!isStreaming);
        sendBtn.innerHTML = isStreaming ? STOP_ICON_SVG : SEND_ICON_SVG;
        sendBtn.title = isStreaming
          ? (state.lang === "zh" ? "停止生成 / Stop" : "Stop generation")
          : (state.lang === "zh" ? "发送 / Send" : "Send");
      }

      async function sendChat(promptText) {
        var trimmed = String(promptText || "").trim();
        if ((!trimmed && !state.pendingImage) || state.streaming) return;

        var runId = (state.chatRunSeq || 0) + 1;
        state.chatRunSeq = runId;
        var controller = typeof AbortController !== "undefined" ? new AbortController() : null;
        state.abortController = controller;
        state.streaming = true;
        setSendButtonMode(true);

        var attachedImg = state.pendingImage ? state.pendingImage.dataUri : null;
        var displayPrompt = trimmed || (state.lang === "zh" ? "请分析这张图片。" : "Please analyze this image.");
        appendUserBubble(displayPrompt, attachedImg);

        var msgContent = attachedImg
          ? [{ type: "text", text: displayPrompt }, { type: "image_url", image_url: { url: attachedImg } }]
          : displayPrompt;
        clearPendingImage();

        var userTurnIndex = state.conversation.length;
        state.conversation.push({ role: "user", content: msgContent });
        updateContextCounter();
        var assistantCard = createAssistantCard(displayPrompt);

        function rollbackUserTurn() {
          if (state.chatRunSeq === runId && state.conversation.length > userTurnIndex) {
            state.conversation.length = userTurnIndex;
            updateContextCounter();
          }
        }

        var payload = {
          model: state.model || DEFAULT_MODEL,
          stream: true,
          messages: state.conversation.slice(),
          modelbank_options: {
            collaboration_mode: state.caps.multiExpert ? "auto" : "off",
            web_search: !(state.caps.airGap || !state.caps.webSearch),
            use_kb: !!state.caps.vault,
            prefetch: !state.caps.airGap && !!state.caps.prefetch
          }
        };
        if (state.effort) payload.effort = state.effort;

        var reasoningAcc = "";
        var contentAcc = "";
        var toolCallsMap = {};
        var finalMeta = null;
        var streamErrorMsg = "";

        function getToolCallsList() {
          return Object.keys(toolCallsMap)
            .sort(function (a, b) { return Number(a) - Number(b); })
            .map(function (k) { return toolCallsMap[k]; });
        }

        try {
          var fetchOpts = {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
          };
          if (controller) fetchOpts.signal = controller.signal;
          var resp = await fetch("/v1/chat/completions", fetchOpts);
          if (state.chatRunSeq !== runId) return;
          if (!resp.ok) {
            var errText = await resp.text();
            assistantCard.update("", "HTTP " + resp.status + ": " + errText, []);
            rollbackUserTurn();
            return;
          }
          var reader = resp.body.getReader();
          var decoder = new TextDecoder("utf-8");
          var buf = "";

          while (true) {
            var chunk = await reader.read();
            if (chunk.done) break;
            if (state.chatRunSeq !== runId) {
              try { await reader.cancel(); } catch (_e) {}
              return;
            }
            buf += decoder.decode(chunk.value, { stream: true });
            var lines = buf.split("\\n");
            buf = lines.pop() || "";
            for (var i = 0; i < lines.length; i++) {
              var line = lines[i].trim();
              if (!line.startsWith("data:")) continue;
              var dataStr = line.slice(5).trim();
              if (!dataStr || dataStr === "[DONE]") continue;
              try {
                var parsed = JSON.parse(dataStr);
                if (parsed.error) {
                  streamErrorMsg = (parsed.error && parsed.error.message) || String(parsed.error);
                  assistantCard.update(reasoningAcc, (contentAcc ? contentAcc + "\\n\\n" : "") + "Error: " + streamErrorMsg, getToolCallsList());
                  continue;
                }
                if (parsed.modelbank_meta) finalMeta = parsed.modelbank_meta;
                var choice = (parsed.choices && parsed.choices[0]) || null;
                var delta = (choice && choice.delta) || {};
                if (delta.reasoning_content) reasoningAcc += delta.reasoning_content;
                if (delta.content) contentAcc += delta.content;
                if (Array.isArray(delta.tool_calls)) {
                  delta.tool_calls.forEach(function (dt) {
                    var tidx = String(dt.index != null ? dt.index : 0);
                    if (!toolCallsMap[tidx]) {
                      toolCallsMap[tidx] = { id: dt.id || "", type: dt.type || "function", function: { name: "", arguments: "" } };
                    }
                    if (dt.id) toolCallsMap[tidx].id = dt.id;
                    if (dt.function) {
                      if (dt.function.name) toolCallsMap[tidx].function.name += dt.function.name;
                      if (dt.function.arguments) toolCallsMap[tidx].function.arguments += dt.function.arguments;
                    }
                  });
                }
                assistantCard.update(reasoningAcc, contentAcc, getToolCallsList());
              } catch (_ignore) {}
            }
          }
          if (state.chatRunSeq !== runId) return;
          if (streamErrorMsg && !contentAcc && !getToolCallsList().length) {
            rollbackUserTurn();
            return;
          }
          if (!finalMeta) {
            finalMeta = {
              cache_hit: resp.headers.get("X-ModelBank-Cache-Hit") || "miss",
              backend_node: resp.headers.get("X-ModelBank-Backend-Node") || "",
              arm_id: resp.headers.get("X-ModelBank-Arm-Id") || ""
            };
          }
          state.conversation.push({ role: "assistant", content: contentAcc });
          assistantCard.finalize(finalMeta);
          persistTurnToActiveThread(displayPrompt, attachedImg, reasoningAcc, contentAcc, finalMeta);
          updateContextCounter();
        } catch (err) {
          if (state.chatRunSeq !== runId) return;
          if (err && err.name === "AbortError") {
            if (contentAcc || reasoningAcc) {
              state.conversation.push({ role: "assistant", content: contentAcc });
              persistTurnToActiveThread(displayPrompt, attachedImg, reasoningAcc, contentAcc, finalMeta || { cache_hit: "stopped" });
              assistantCard.finalize(finalMeta || { cache_hit: "stopped" });
            } else {
              rollbackUserTurn();
              assistantCard.update("", state.lang === "zh" ? "_已停止生成_" : "_Generation stopped_", []);
            }
            showToast(state.lang === "zh" ? "已停止生成" : "Generation stopped");
          } else {
            rollbackUserTurn();
            assistantCard.update("", "Stream failed: " + err.message);
          }
        } finally {
          if (state.chatRunSeq === runId) {
            state.abortController = null;
            state.streaming = false;
            setSendButtonMode(false);
            refreshTelemetry();
          }
        }
      }

      /* ==============================================================
         Live Telemetry Hydration Across All 5 Views
         ============================================================== */
      function cbBadgeClass(cbState) {
        if (cbState === "OPEN") return "mb-badge-rose";
        if (cbState === "HALF_OPEN") return "mb-badge-gold";
        return "mb-badge-emerald";
      }

      function renderTelemetryViews() {
        var st = state.lastStatus || {};
        var bk = state.lastBackends || {};
        var ex = state.lastExperts || {};

        var storage = st.storage || {};
        var wm = storage.watermarks || {};
        var ramCache = storage.ram_cache || {};
        var webGw = st.web_gateway || {};
        var pref = st.prefetcher || {};
        var poolSummary = st.backend_pool || {};

        var cbState = webGw.circuit_state || "CLOSED";
        var ramFree = Number(wm.ram_free_pct != null ? wm.ram_free_pct : 0);
        var ssdFree = Number(wm.disk_free_pct != null ? wm.disk_free_pct : 0);
        var ssdGb = Number(wm.disk_free_gb != null ? wm.disk_free_gb : 0);
        var minRam = Number(wm.min_free_ram_pct != null ? wm.min_free_ram_pct : 20);
        var minSsdPct = Number(wm.min_free_disk_pct != null ? wm.min_free_disk_pct : 15);
        var minSsdGb = Number(wm.min_free_disk_gb != null ? wm.min_free_disk_gb : 10);
        var ramPress = !!wm.ram_pressure_active;
        var ssdFrozen = !!wm.disk_growth_frozen;
        var ramMode = ramCache.mode || "memory_lru";

        /* Whisper-Quiet Top-Right Telemetry Strip */
        var topDot = document.getElementById("top-health-dot");
        if (topDot) topDot.className = "mb-dot " + ((ramPress || ssdFrozen) ? "mb-dot-gold" : "mb-dot-emerald");
        var topRam = document.getElementById("top-ram-telemetry");
        if (topRam) topRam.textContent = (ramMode === "tmpfs_ramdisk" ? "RAMDisk" : "RAM LRU") + " <0.05ms";

        /* Modal Health Strip */
        var mHealth = document.getElementById("modal-health-val");
        if (mHealth) mHealth.textContent = (ramPress || ssdFrozen) ? "Guard Active" : "Healthy";
        var mHw = document.getElementById("modal-hw-val");
        if (mHw) mHw.textContent = ramFree.toFixed(0) + "% / " + ssdFree.toFixed(0) + "%";
        var mCb = document.getElementById("modal-cb-val");
        if (mCb) mCb.textContent = cbState;

        /* View 2: Model Hub Hardware Banner */
        document.getElementById("hw-ram-val").textContent = ramFree.toFixed(1) + "%";
        document.getElementById("hw-ram-sub").textContent = ramPress
          ? (state.lang === "zh" ? "内存紧张 · 已自动收缩缓存" : "Pressure · auto-shrinking cache")
          : (state.lang === "zh" ? "预留红线 ≥ " + minRam.toFixed(0) + "% (健康)" : "Reserve floor ≥ " + minRam.toFixed(0) + "% (OK)");
        document.getElementById("hw-ssd-val").textContent = ssdGb.toFixed(1) + " GB";
        document.getElementById("hw-ssd-sub").textContent = ssdFree.toFixed(1) + "% free" + (ssdFrozen ? " · FROZEN" : "");
        document.getElementById("hw-ramdisk-val").textContent = ramMode;
        document.getElementById("hw-ramdisk-sub").textContent =
          formatBytes(ramCache.current_bytes || 0) + " / " + formatBytes(ramCache.effective_max_bytes || ramCache.max_bytes || 0);

        /* Update top recommendation badge only when /v1/modelbank/hardware hasn't already populated it */
        if (!state.hardwarePlan) {
          var recBadge = document.getElementById("hw-rec-badge");
          var recSub = document.getElementById("hw-rec-sub");
          if (ssdGb >= 80 && ramFree >= 35) {
            recBadge.textContent = state.lang === "zh" ? "推荐 Strata v3 / FP8" : "Strata v3 / FP8 Ready";
            recBadge.className = "mb-badge mb-badge-emerald mb-badge-sans";
            recSub.textContent = state.lang === "zh" ? "磁盘与内存充裕，可畅享四级流式或高并发部署" : "Abundant RAM & SSD headroom for 4-tier or vLLM";
          } else if (ssdGb >= 25) {
            recBadge.textContent = state.lang === "zh" ? "推荐 Dynamic 2.0 GGUF" : "Dynamic 2.0 GGUF Fit";
            recBadge.className = "mb-badge mb-badge-cyan mb-badge-sans";
            recSub.textContent = state.lang === "zh" ? "单机均衡体积，兼顾无损视觉与低占用" : "Balanced footprint with lossless Vision";
          } else {
            recBadge.textContent = state.lang === "zh" ? "紧凑模式 · Strata Compact" : "Compact · Strata v3";
            recBadge.className = "mb-badge mb-badge-gold mb-badge-sans";
            recSub.textContent = state.lang === "zh" ? "磁盘余量偏紧，已启用自动水位守护" : "Tight disk headroom · watermark guard active";
          }
        }

        /* View 3: 4-Tier Storage Visualizer, Watermarks & Pool */
        var hitRatePct = (Number(st.cache_hit_rate || 0) * 100).toFixed(1) + "%";
        document.getElementById("cluster-hit-badge").textContent = "Hit Rate: " + hitRatePct;
        document.getElementById("t0-hits").textContent = String(st.ram_cache_hits || ramCache.hits || 0);
        document.getElementById("t0-mode").textContent = "mode: " + ramMode;
        document.getElementById("t0-cap").textContent = "cap: " + formatBytes(ramCache.current_bytes || 0) + " / " + formatBytes(ramCache.effective_max_bytes || ramCache.max_bytes || 0);
        document.getElementById("t0-pressure").textContent = "pressure: " + (ramCache.under_pressure ? "SHRUNK" : "normal");

        var nodes = bk.backends || [];
        var healthyCount = poolSummary.healthy_nodes != null ? poolSummary.healthy_nodes : nodes.filter(function (n) { return n.circuit_state !== "OPEN" && !n.draining; }).length;
        var totalInflight = nodes.reduce(function (acc, n) { return acc + Number(n.inflight || 0); }, 0);
        document.getElementById("t1-nodes-pill").textContent = healthyCount + "/" + nodes.length + " online";
        document.getElementById("t1-inflight").textContent = String(totalInflight);
        document.getElementById("t1-invocations").textContent = "backend calls: " + (st.backend_invocations || 0);

        document.getElementById("t2-coalesced").textContent = String(st.single_flight_coalesced || 0);
        document.getElementById("t2-total-req").textContent = "total chat req: " + (st.total_chat_requests || 0);
        document.getElementById("t2-active-req").textContent = "active req: " + (st.inflight_requests || 0);

        document.getElementById("t3-disk-bytes").textContent = formatBytes(storage.total_disk_cache_bytes || 0);
        document.getElementById("t3-disk-hits").textContent = "disk hits: " + (st.disk_cache_hits || storage.response_cache_hits || 0);
        document.getElementById("t3-hit-rate").textContent = "total hit rate: " + hitRatePct;
        document.getElementById("t3-fts-pill").textContent = storage.fts5_enabled ? "WAL + FTS5" : "WAL + BM25";
        document.getElementById("t3-guard").textContent = "reserve floor: " + (ssdFrozen ? "FROZEN" : "healthy");

        document.getElementById("wm-floor-ssd-badge").textContent = minSsdPct.toFixed(0) + "% SSD / " + minSsdGb.toFixed(0) + " GB";
        document.getElementById("wm-floor-ram-badge").textContent = minRam.toFixed(0) + "% RAM";
        document.getElementById("wm-ram-val").textContent = ramFree.toFixed(1) + "%";
        document.getElementById("wm-ram-bar").style.width = Math.max(0, Math.min(100, ramFree)) + "%";
        document.getElementById("wm-ram-bar").className = "mb-gauge-fill " + (ramPress ? "mb-gauge-gold" : "mb-gauge-indigo");
        document.getElementById("wm-ram-marker").style.left = Math.max(2, Math.min(95, minRam)) + "%";

        document.getElementById("wm-ssd-val").textContent = ssdFree.toFixed(1) + "% (" + ssdGb.toFixed(1) + " GB)";
        document.getElementById("wm-ssd-bar").style.width = Math.max(0, Math.min(100, ssdFree)) + "%";
        document.getElementById("wm-ssd-bar").className = "mb-gauge-fill " + (ssdFrozen ? "mb-gauge-gold" : "mb-gauge-cyan");
        document.getElementById("wm-ssd-marker").style.left = Math.max(2, Math.min(95, minSsdPct)) + "%";

        var wmBadge = document.getElementById("wm-status-badge");
        if (ssdFrozen || ramPress) {
          wmBadge.textContent = t("wm_active");
          wmBadge.className = "mb-badge mb-badge-gold mb-badge-sans";
        } else {
          wmBadge.textContent = t("wm_healthy");
          wmBadge.className = "mb-badge mb-badge-emerald mb-badge-sans";
        }

        document.getElementById("pool-count-pill").textContent = nodes.length + (nodes.length === 1 ? " node" : " nodes");
        var poolContainer = document.getElementById("backend-nodes-container");
        poolContainer.innerHTML = "";
        nodes.forEach(function (n) {
          var row = document.createElement("div");
          row.className = "node-row";
          var stateCls = n.draining ? "mb-badge-gold" : cbBadgeClass(n.circuit_state);
          var stateLbl = n.draining ? "DRAINING" : (n.circuit_state || "CLOSED");
          var info = document.createElement("div");
          info.innerHTML =
            '<div class="node-title-line">' +
              '<span>' + escapeHtml(n.node_id) + '</span>' +
              '<span class="mb-badge mb-badge-indigo">' + escapeHtml(n.backend_type) + '</span>' +
              '<span class="mb-badge ' + stateCls + '">' + escapeHtml(stateLbl) + '</span>' +
            '</div>' +
            '<div class="node-sub-line">' +
              escapeHtml(n.base_url) + ' &middot; inflight=' + Number(n.inflight || 0) +
              ' &middot; reqs=' + Number(n.total_requests || 0) +
              ' &middot; weight=' + Number(n.weight || 1).toFixed(1) +
            '</div>';
          row.appendChild(info);

          var rightAct = document.createElement("div");
          if (nodes.length > 1) {
            var drBtn = document.createElement("button");
            drBtn.type = "button";
            drBtn.className = "mb-btn mb-btn-danger mb-btn-sm";
            drBtn.textContent = t("drain_btn");
            drBtn.addEventListener("click", function () { drainBackendNode(n.node_id); });
            rightAct.appendChild(drBtn);
          } else {
            var pPill = document.createElement("span");
            pPill.className = "mb-badge mb-badge-slate mb-badge-sans";
            pPill.textContent = state.lang === "zh" ? "主节点" : "Primary";
            rightAct.appendChild(pPill);
          }
          row.appendChild(rightAct);
          poolContainer.appendChild(row);
        });

        /* View 4: Knowledge Capsule */
        var kbVer = storage.kb_version || 1;
        document.getElementById("kb-ver-header-pill").textContent = "Capsule KB v" + kbVer;
        document.getElementById("kpi-kb-ver").textContent = "KB v" + kbVer;
        document.getElementById("kpi-exp-val").textContent = String(storage.active_experiences || 0);
        document.getElementById("kpi-exp-foot").textContent = "FTS5 hits: " + (storage.experience_hits || 0);
        document.getElementById("kpi-rpo-val").textContent = String(storage.rpo_pending_pairs || 0);
        document.getElementById("kpi-rpo-foot").textContent = "Total RPO pairs: " + (storage.rpo_total_pairs || 0);
        document.getElementById("kpi-lora-val").textContent = storage.active_lora_generation || "gen-0-base";

        var auditCb = document.getElementById("audit-cb-pill");
        auditCb.textContent = "Web CB: " + cbState;
        auditCb.className = "mb-badge " + cbBadgeClass(cbState);
        document.getElementById("audit-web-hits").textContent = String(webGw.web_cache_hits || storage.web_cache_hits || 0);
        document.getElementById("audit-poison").textContent = String(webGw.poison_blocked_count || 0);
        document.getElementById("audit-fallback").textContent = String(webGw.degraded_fallbacks || 0);
        document.getElementById("audit-prefetch").textContent = String(pref.prefetches_completed || 0) + " / " + String(storage.audit_log_entries || 0);

        var rankings = st.bandit_rankings || {};
        var tbody = document.getElementById("bandit-tbody");
        var bRows = [];
        Object.keys(rankings).forEach(function (bucket) {
          (rankings[bucket] || []).forEach(function (a) {
            bRows.push(
              '<tr>' +
                '<td><span class="mb-badge mb-badge-indigo">' + escapeHtml(bucket) + '</span></td>' +
                '<td>' + escapeHtml(a.arm_id) + '</td>' +
                '<td>' + Number(a.pulls || 0) + '</td>' +
                '<td style="color:var(--accent-primary);">' + Number(a.mean_reward || 0).toFixed(3) + '</td>' +
                '<td>' + Number(a.avg_latency_ms || 0).toFixed(0) + ' ms</td>' +
              '</tr>'
            );
          });
        });
        tbody.innerHTML = bRows.length > 0
          ? bRows.join("")
          : '<tr><td colspan="5" style="text-align:center;color:var(--text-faint);padding:18px;">' + escapeHtml(t("bandit_empty")) + '</td></tr>';

        /* View 5: Omni Experts */
        var expWebCb = document.getElementById("experts-web-cb-pill");
        expWebCb.textContent = cbState;
        expWebCb.className = "mb-badge " + cbBadgeClass(cbState);

        var expertsMap = ex.experts || st.omni_experts || {};
        var exGrid = document.getElementById("experts-grid");
        exGrid.innerHTML = "";
        var slotOrder = ["image_gen", "video_gen", "voice_tts", "voice_asr"];
        Object.keys(expertsMap).forEach(function (k) {
          if (slotOrder.indexOf(k) === -1) slotOrder.push(k);
        });
        slotOrder.forEach(function (name) {
          var info = expertsMap[name];
          if (!info) return;
          var meta = EXPERT_CATALOG[name] || {
            zh_title: name + " (" + info.modality + ")",
            en_title: name + " (" + info.modality + ")",
            zh_fb: "原生降级策略：" + (info.fallback_strategy || "native_programmatic"),
            en_fb: "Native Fallback: " + (info.fallback_strategy || "native_programmatic")
          };
          var card = document.createElement("article");
          card.className = "mb-card mb-card-interactive expert-card";
          var statusPill = info.enabled
            ? '<span class="mb-badge mb-badge-cyan mb-badge-sans">' + escapeHtml(t("expert_attached")) + '</span>'
            : '<span class="mb-badge mb-badge-slate mb-badge-sans">' + escapeHtml(t("expert_fallback")) + '</span>';
          var cbPill = '<span class="mb-badge ' + cbBadgeClass(info.circuit_state || "CLOSED") + '">CB: ' + escapeHtml(info.circuit_state || "CLOSED") + '</span>';
          card.innerHTML =
            '<div class="expert-card-top">' +
              '<div style="min-width:0;flex:1;">' +
                '<div style="font-size:15px;font-weight:650;color:var(--text-primary);">' + escapeHtml(state.lang === "zh" ? meta.zh_title : meta.en_title) + '</div>' +
                '<div style="font-size:12px;color:var(--text-muted);margin-top:4px;">' + escapeHtml(state.lang === "zh" ? meta.zh_fb : meta.en_fb) + '</div>' +
              '</div>' +
              '<div style="display:flex;gap:6px;flex-wrap:nowrap;flex-shrink:0;align-items:center;">' + statusPill + cbPill + '</div>' +
            '</div>' +
            '<div class="expert-stats-row">' +
              '<span>modality=' + escapeHtml(info.modality) + ' &middot; calls=' + Number(info.invocations || 0) + ' &middot; hits=' + Number(info.cache_hits || 0) + ' &middot; fallbacks=' + Number(info.fallbacks || 0) + '</span>' +
              '<button type="button" class="mb-btn mb-btn-ghost mb-btn-sm cfg-expert-btn" data-exp-name="' + escapeHtml(name) + '" data-exp-mod="' + escapeHtml(info.modality) + '">' + escapeHtml(t("expert_configure")) + '</button>' +
            '</div>';
          exGrid.appendChild(card);
        });
      }

      function renderDiscoveredModels(modelsData) {
        var box = document.getElementById("discovered-models-list");
        if (!box) return;
        // Collect truly LIVE models discovered from healthy probed backends (never false-badge offline fallback!)
        var backends = (state.lastBackends && Array.isArray(state.lastBackends.backends)) ? state.lastBackends.backends : [];
        var liveSet = {};
        var liveList = [];
        backends.forEach(function (n) {
          if (!n || !n.enabled || n.draining || n.circuit_state === "OPEN") return;
          var probed = Array.isArray(n.discovered_models) ? n.discovered_models : [];
          probed.forEach(function (mid) {
            var clean = String(mid || "").trim();
            if (clean && !liveSet[clean]) { liveSet[clean] = true; liveList.push(clean); }
          });
          if (n.model && Number(n.models_probed_at || 0) > 0) {
            var mclean = String(n.model).trim();
            if (mclean && !liveSet[mclean]) { liveSet[mclean] = true; liveList.push(mclean); }
          }
        });
        if (!liveList.length) {
          box.innerHTML = "";
          return;
        }
        var staticBtns = document.querySelectorAll("#model-effort-popover > button[data-model-choice]");
        var staticSet = {};
        for (var s = 0; s < staticBtns.length; s++) {
          var sm = staticBtns[s].getAttribute("data-model-choice") || "";
          if (sm) staticSet[sm] = true;
        }
        var htmlRows = liveList.slice(0, 8).map(function (mid) {
          if (staticSet[mid]) return "";
          var label = shortModelLabel(mid);
          var safeAttr = escapeHtml(mid);
          var safeLabel = escapeHtml(label);
          return '<button type="button" class="pop-item" data-model-choice="' + safeAttr + '">' +
            '<span class="pop-item-left" style="font-family:var(--mb-font-mono);font-size:12px;">' + safeLabel + '</span>' +
            '<span class="mb-badge mb-badge-emerald">LIVE</span></button>';
        }).filter(Boolean);
        box.innerHTML = htmlRows.join("");
      }

      async function refreshTelemetry() {
        try {
          var results = await Promise.all([
            fetch("/v1/modelbank/status").then(function (r) { return r.json(); }),
            fetch("/v1/modelbank/backends").then(function (r) { return r.json(); }),
            fetch("/v1/modelbank/experts").then(function (r) { return r.json(); }),
            fetch("/v1/models").then(function (r) { return r.json(); }).catch(function () { return { data: [] }; }),
            fetch("/v1/modelbank/runtime/status").then(function (r) { return r.json(); }).catch(function () { return null; }),
            fetch("/v1/modelbank/skills", { headers: buildApiHeaders(false) }).then(function (r) { return r.json(); }).catch(function () { return null; })
          ]);
          state.lastStatus = results[0] || {};
          state.lastBackends = results[1] || {};
          state.lastExperts = results[2] || {};
          state.discoveredModels = (results[3] && Array.isArray(results[3].data)) ? results[3].data : [];
          if (results[4] && results[4].runtime) {
            renderRuntimeStatus(results[4].runtime);
          }
          if (results[5] && Array.isArray(results[5].cartridges)) {
            state.lastSkills = results[5];
            renderSkillCartridges(results[5]);
          }
          renderDiscoveredModels(state.discoveredModels);
          renderTelemetryViews();
        } catch (_err) {
          var topDot = document.getElementById("top-health-dot");
          if (topDot) topDot.className = "mb-dot mb-dot-gold";
        }
      }

      async function drainBackendNode(nodeId) {
        var msg = document.getElementById("backend-form-msg");
        msg.textContent = (state.lang === "zh" ? "正在优雅摘流 " : "Draining ") + nodeId + "...";
        try {
          var resp = await fetch("/v1/modelbank/backends/" + encodeURIComponent(nodeId), {
            method: "DELETE",
            headers: buildApiHeaders(false)
          });
          if (handleUnauthorized(resp.status)) {
            msg.textContent = t("admin_key_required");
            msg.style.color = "var(--mb-rose)";
            return;
          }
          var data = await resp.json();
          if (resp.ok) {
            msg.textContent = (state.lang === "zh" ? "已安全下线 " : "Drained cleanly: ") + nodeId;
            msg.style.color = "var(--accent-primary)";
            showToast(msg.textContent);
          } else {
            msg.textContent = "Error: " + ((data.error && data.error.message) || resp.status);
            msg.style.color = "var(--mb-rose)";
          }
          refreshTelemetry();
        } catch (err) {
          msg.textContent = "Error: " + err.message;
          msg.style.color = "var(--mb-rose)";
        }
      }

      /* ==============================================================
         Event Wiring
         ============================================================== */
      var sidebarEl = document.getElementById("studio-sidebar");
      var backdropEl = document.getElementById("sidebar-backdrop");
      function closeMobileSidebar() {
        if (sidebarEl) sidebarEl.classList.remove("open");
        if (backdropEl) backdropEl.classList.remove("open");
      }
      document.getElementById("mobile-menu-btn").addEventListener("click", function () {
        sidebarEl.classList.toggle("open");
        backdropEl.classList.toggle("open");
      });
      backdropEl.addEventListener("click", closeMobileSidebar);

      document.getElementById("theme-toggle-btn").addEventListener("click", function () {
        setTheme(state.theme === "light" ? "dark" : "light");
      });
      document.getElementById("lang-toggle-btn").addEventListener("click", function () {
        setLanguage(state.lang === "zh" ? "en" : "zh");
      });

      /* Quick Filter Search in Sidebar */
      var searchWrap = document.getElementById("sidebar-search-wrap");
      var searchToggle = document.getElementById("toggle-search-btn");
      var searchInput = document.getElementById("sidebar-search-input");
      searchToggle.addEventListener("click", function () {
        var open = searchWrap.classList.toggle("open");
        searchToggle.classList.toggle("active", open);
        if (open) searchInput.focus();
        else { state.searchFilter = ""; searchInput.value = ""; renderRecentsList(); }
      });
      searchInput.addEventListener("input", function () {
        state.searchFilter = searchInput.value || "";
        renderRecentsList();
      });

      /* Navigation Links */
      document.getElementById("brand-home-btn").addEventListener("click", function () {
        startFreshChat();
        setView("chat");
      });
      var navBtns = document.querySelectorAll(".nav-link");
      for (var nIdx = 0; nIdx < navBtns.length; nIdx++) {
        navBtns[nIdx].addEventListener("click", function () {
          var v = this.getAttribute("data-view");
          if (v === "chat") {
            startFreshChat();
            setView("chat");
            chatInput.focus();
          } else {
            setView(v);
          }
        });
      }

      /* Project Shortcuts */
      var projBtns = document.querySelectorAll("[data-project-prompt]");
      for (var pIdx = 0; pIdx < projBtns.length; pIdx++) {
        projBtns[pIdx].addEventListener("click", function () {
          var idx = Number(this.getAttribute("data-project-prompt") || 0);
          var targetId = idx === 1 ? "sample-shader" : "sample-wal";
          var hasTarget = state.threads.some(function (th) { return th.id === targetId; });
          if (hasTarget) openThread(targetId);
          else { startFreshChat(); setView("chat"); chatInput.focus(); }
        });
      }

      /* Floating + Capabilities Popover & Model/Effort Popover */
      var plusBtn = document.getElementById("plus-menu-btn");
      var plusPopover = document.getElementById("plus-popover");
      var modelEffBtn = document.getElementById("model-effort-btn");
      var modelEffPop = document.getElementById("model-effort-popover");

      function closeAllPopovers() {
        plusPopover.classList.remove("open");
        plusBtn.classList.remove("open");
        plusBtn.setAttribute("aria-expanded", "false");
        modelEffPop.classList.remove("open");
      }

      plusBtn.addEventListener("click", function (ev) {
        ev.stopPropagation();
        var willOpen = !plusPopover.classList.contains("open");
        closeAllPopovers();
        if (willOpen) {
          plusPopover.classList.add("open");
          plusBtn.classList.add("open");
          plusBtn.setAttribute("aria-expanded", "true");
        }
      });

      modelEffBtn.addEventListener("click", function (ev) {
        ev.stopPropagation();
        var willOpen = !modelEffPop.classList.contains("open");
        closeAllPopovers();
        if (willOpen) modelEffPop.classList.add("open");
      });

      document.getElementById("top-web-pill").addEventListener("click", function (ev) {
        ev.stopPropagation();
        toggleCapability("airGap");
        showToast(state.caps.airGap ? t("web_offline_badge") : t("web_auto_badge"));
      });

      document.addEventListener("click", function (ev) {
        if (!plusPopover.contains(ev.target) && ev.target !== plusBtn && !modelEffPop.contains(ev.target) && ev.target !== modelEffBtn) {
          closeAllPopovers();
        }
      });

      /* Capability Toggles inside + Popover & Inline Chips */
      plusPopover.addEventListener("click", function (ev) {
        var capBtn = ev.target.closest("[data-cap-toggle]");
        if (capBtn) {
          toggleCapability(capBtn.getAttribute("data-cap-toggle"));
          return;
        }
      });
      document.getElementById("inline-cap-pills").addEventListener("click", function (ev) {
        var chip = ev.target.closest("[data-chip-toggle]");
        if (chip) {
          toggleCapability(chip.getAttribute("data-chip-toggle"));
          return;
        }
        if (ev.target.closest("[data-chip-open-plus]")) {
          ev.stopPropagation();
          plusBtn.click();
        }
      });

      /* Model & Effort Selection */
      modelEffPop.addEventListener("click", function (ev) {
        var effBtn = ev.target.closest("[data-effort-choice]");
        if (effBtn) {
          setEffort(effBtn.getAttribute("data-effort-choice") || "");
          return;
        }
        var modBtn = ev.target.closest("[data-model-choice]");
        if (modBtn) {
          setActiveModel(modBtn.getAttribute("data-model-choice"));
          closeAllPopovers();
        }
      });
      document.getElementById("apply-model-btn").addEventListener("click", function () {
        setActiveModel(document.getElementById("custom-model-input").value);
        closeAllPopovers();
      });

      /* Multimodal Image Upload & Paste (<8 MB client guard) */
      function attachImageFile(file) {
        if (!file) return;
        if (file.size > MAX_IMAGE_BYTES) {
          showToast(t("image_too_large"));
          return;
        }
        var reader = new FileReader();
        reader.onload = function () {
          var dataUri = String(reader.result || "");
          if (dataUri.length > MAX_IMAGE_BYTES * 1.45) {
            showToast(t("image_too_large"));
            return;
          }
          state.pendingImage = { name: file.name || "pasted.png", dataUri: dataUri };
          document.getElementById("attach-thumb").src = state.pendingImage.dataUri;
          document.getElementById("attach-filename").textContent = (file.name || "pasted.png").slice(0, 26);
          document.getElementById("attach-chip").classList.add("has-file");
        };
        reader.readAsDataURL(file);
      }

      var uploadInput = document.getElementById("image-upload-input");
      document.getElementById("pop-upload-btn").addEventListener("click", function () {
        closeAllPopovers();
        uploadInput.click();
      });
      uploadInput.addEventListener("change", function () {
        var file = uploadInput.files && uploadInput.files[0];
        attachImageFile(file);
      });
      chatInput.addEventListener("paste", function (ev) {
        var items = ev.clipboardData && ev.clipboardData.items;
        if (!items) return;
        for (var i = 0; i < items.length; i++) {
          if (items[i].type && items[i].type.indexOf("image/") === 0) {
            var f = items[i].getAsFile();
            if (f) { attachImageFile(f); ev.preventDefault(); break; }
          }
        }
      });
      document.getElementById("remove-attach-btn").addEventListener("click", clearPendingImage);

      /* Mic Input (Browser SpeechRecognition if available, else Omni Experts hint) */
      document.getElementById("mic-btn").addEventListener("click", function () {
        var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) {
          showToast(t("mic_unsupported"));
          return;
        }
        try {
          var recog = new SR();
          recog.lang = state.lang === "en" ? "en-US" : "zh-CN";
          recog.interimResults = false;
          recog.onresult = function (e) {
            var transcript = (e.results && e.results[0] && e.results[0][0] && e.results[0][0].transcript) || "";
            if (transcript) {
              chatInput.value = (chatInput.value ? chatInput.value + " " : "") + transcript;
              autoResizeTextarea();
              chatInput.focus();
            }
          };
          recog.start();
          showToast(state.lang === "zh" ? "正在聆听…" : "Listening…");
        } catch (_e) {
          showToast(t("mic_unsupported"));
        }
      });

      /* Quick Prompt Pills */
      var qPills = document.querySelectorAll("[data-starter-idx]");
      for (var qIdx = 0; qIdx < qPills.length; qIdx++) {
        qPills[qIdx].addEventListener("click", function () {
          var idx = this.getAttribute("data-starter-idx");
          sendChat(t("starter_" + idx + "_prompt"));
        });
      }

      /* Chat Form Submit, Stop Click & Auto-Resize */
      sendBtn.addEventListener("click", function (ev) {
        if (state.streaming) {
          ev.preventDefault();
          ev.stopPropagation();
          state.lastAbortAt = Date.now();
          if (state.abortController) {
            state.abortController.abort();
          }
        }
      });
      chatInput.addEventListener("input", autoResizeTextarea);
      chatInput.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
          ev.preventDefault();
          if (state.streaming) return;
          chatForm.dispatchEvent(new Event("submit"));
        }
      });
      chatForm.addEventListener("submit", function (ev) {
        ev.preventDefault();
        if (state.streaming || (Date.now() - (state.lastAbortAt || 0) < 350)) {
          return;
        }
        var val = chatInput.value;
        chatInput.value = "";
        autoResizeTextarea();
        sendChat(val);
      });

      /* Delegated Copy / Use Model / Configure Expert */
      document.addEventListener("click", function (ev) {
        var cpBtn = ev.target.closest(".copy-cmd-btn");
        if (cpBtn) {
          var targetId = cpBtn.getAttribute("data-copy-target");
          var codeEl = targetId ? document.getElementById(targetId) : null;
          if (codeEl) copyText(codeEl.textContent || "");
          return;
        }
        var useBtn = ev.target.closest(".use-model-btn");
        if (useBtn) {
          var m = useBtn.getAttribute("data-use-model");
          setActiveModel(m);
          setView("chat");
          showToast((state.lang === "zh" ? "已切换模型：" : "Active model: ") + m.split("/").pop());
          return;
        }
        var cfgExp = ev.target.closest(".cfg-expert-btn");
        if (cfgExp) {
          var en = cfgExp.getAttribute("data-exp-name") || "image_gen";
          var em = cfgExp.getAttribute("data-exp-mod") || "image";
          document.getElementById("exp-name-input").value = en;
          document.getElementById("exp-mod-input").value = em;
          document.getElementById("exp-url-input").focus();
        }
      });

      /* Hot-Add Backend Form */
      document.getElementById("add-backend-form").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        var nodeId = document.getElementById("node-id-input").value.trim();
        var backendType = document.getElementById("node-type-input").value;
        var baseUrl = document.getElementById("node-url-input").value.trim();
        var msg = document.getElementById("backend-form-msg");
        if (!nodeId || !baseUrl) return;
        msg.textContent = (state.lang === "zh" ? "正在热插拔接入 " : "Hot-adding ") + nodeId + "...";
        msg.style.color = "var(--text-muted)";
        try {
          var resp = await fetch("/v1/modelbank/backends", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({ node_id: nodeId, backend_type: backendType, base_url: baseUrl, weight: 1.0 })
          });
          if (handleUnauthorized(resp.status)) {
            msg.textContent = t("admin_key_required");
            msg.style.color = "var(--mb-rose)";
            return;
          }
          var data = await resp.json();
          if (resp.ok) {
            msg.textContent = (state.lang === "zh" ? "节点已热上线：" : "Node online: ") + nodeId;
            msg.style.color = "var(--accent-primary)";
            document.getElementById("node-id-input").value = "";
            document.getElementById("node-url-input").value = "";
            showToast(msg.textContent);
            refreshTelemetry();
          } else {
            msg.textContent = "Error: " + ((data.error && data.error.message) || resp.status);
            msg.style.color = "var(--mb-rose)";
          }
        } catch (err) {
          msg.textContent = "Error: " + err.message;
          msg.style.color = "var(--mb-rose)";
        }
      });

      /* Private KB Ingest Form */
      document.getElementById("kb-ingest-form").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        var title = document.getElementById("kb-title-input").value.trim();
        var category = document.getElementById("kb-cat-input").value;
        var content = document.getElementById("kb-content-input").value.trim();
        var msg = document.getElementById("kb-form-msg");
        if (!content) return;
        msg.textContent = state.lang === "zh" ? "正在写入经验库…" : "Ingesting…";
        msg.style.color = "var(--text-muted)";
        try {
          var resp = await fetch("/v1/modelbank/kb", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({ title: title || "private_fact", category: category, content: content })
          });
          if (handleUnauthorized(resp.status)) {
            msg.textContent = t("admin_key_required");
            msg.style.color = "var(--mb-rose)";
            return;
          }
          var data = await resp.json();
          if (resp.ok) {
            msg.textContent = (state.lang === "zh" ? "已录入经验库！KB v" : "Ingested! KB v") + data.kb_version;
            msg.style.color = "var(--accent-primary)";
            document.getElementById("kb-title-input").value = "";
            document.getElementById("kb-content-input").value = "";
            showToast(msg.textContent);
            refreshTelemetry();
          } else {
            msg.textContent = "Error: " + ((data.error && data.error.message) || resp.status);
            msg.style.color = "var(--mb-rose)";
          }
        } catch (err) {
          msg.textContent = "Error: " + err.message;
          msg.style.color = "var(--mb-rose)";
        }
      });

      /* Attach Omni-Expert Form */
      document.getElementById("attach-expert-form").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        var name = document.getElementById("exp-name-input").value;
        var modality = document.getElementById("exp-mod-input").value;
        var endpointUrl = document.getElementById("exp-url-input").value.trim();
        var desc = document.getElementById("exp-desc-input").value.trim();
        var msg = document.getElementById("expert-form-msg");
        if (!endpointUrl) return;
        msg.textContent = state.lang === "zh" ? "正在挂载微专家…" : "Attaching worker…";
        msg.style.color = "var(--text-muted)";
        try {
          var resp = await fetch("/v1/modelbank/experts", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({
              name: name,
              modality: modality,
              endpoint_url: endpointUrl,
              description: desc || (name + " HTTP worker"),
              enabled: true
            })
          });
          if (handleUnauthorized(resp.status)) {
            msg.textContent = t("admin_key_required");
            msg.style.color = "var(--mb-rose)";
            return;
          }
          var data = await resp.json();
          if (resp.ok) {
            msg.textContent = (state.lang === "zh" ? "微专家挂载成功：" : "Worker attached: ") + name;
            msg.style.color = "var(--accent-primary)";
            document.getElementById("exp-url-input").value = "";
            document.getElementById("exp-desc-input").value = "";
            showToast(msg.textContent);
            refreshTelemetry();
          } else {
            msg.textContent = "Error: " + ((data.error && data.error.message) || resp.status);
            msg.style.color = "var(--mb-rose)";
          }
        } catch (err) {
          msg.textContent = "Error: " + err.message;
          msg.style.color = "var(--mb-rose)";
        }
      });

      /* Credits / Settings Modal */
      var creditsModal = document.getElementById("credits-modal");
      document.getElementById("save-admin-key-btn").addEventListener("click", function () {
        setAdminKey(document.getElementById("admin-api-key-input").value);
        showToast(t("admin_key_saved"));
      });
      document.getElementById("clear-admin-key-btn").addEventListener("click", function () {
        setAdminKey("");
        showToast(t("admin_key_cleared"));
      });
      document.getElementById("open-credits-btn").addEventListener("click", function () {
        var inp = document.getElementById("admin-api-key-input");
        if (inp) inp.value = getAdminKey();
        creditsModal.classList.add("open");
      });
      document.getElementById("close-credits-btn").addEventListener("click", function () {
        creditsModal.classList.remove("open");
      });
      creditsModal.addEventListener("click", function (ev) {
        if (ev.target === creditsModal) creditsModal.classList.remove("open");
      });
      document.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") {
          creditsModal.classList.remove("open");
          closeAllPopovers();
        }
      });

      /* ==============================================================
         Universal Hardware Auto-Detector & 1-Click Local Runtime Launcher
         ============================================================== */
      function fitBadgeMeta(fit) {
        if (fit === "optimal") return { cls: "mb-badge-emerald", zh: "最佳推荐", en: "Optimal" };
        if (fit === "good") return { cls: "mb-badge-cyan", zh: "流畅可跑", en: "Good Fit" };
        if (fit === "tight") return { cls: "mb-badge-gold", zh: "紧凑可跑", en: "Tight" };
        return { cls: "mb-badge-slate", zh: "需更高显存", en: "Higher VRAM" };
      }

      function renderHardwarePanel(hw, rt) {
        if (!hw || !hw.profile) return;
        state.hardwarePlan = hw;
        var p = hw.profile;
        var rec = hw.recommended || {};
        var gpuEl = document.getElementById("hw-gpu-val");
        var gpuSub = document.getElementById("hw-gpu-sub");
        if (gpuEl) {
          if (p.gpus && p.gpus.length > 0) {
            gpuEl.textContent = Number(p.effective_vram_gb || 0).toFixed(0) + " GB · " + String(p.primary_accelerator || "").toUpperCase();
            if (gpuSub) gpuSub.textContent = String(p.gpus[0].name || "") + (p.is_unified_memory ? " (Unified)" : "");
          } else {
            gpuEl.textContent = String(p.physical_cores || 4) + "C CPU";
            if (gpuSub) gpuSub.textContent = String(p.cpu_brand || "CPU-Only") + " · " + Number(p.total_ram_gb || 0).toFixed(0) + " GB RAM";
          }
        }
        var recBadge = document.getElementById("hw-rec-badge");
        var recSub = document.getElementById("hw-rec-sub");
        if (recBadge && rec.label) {
          var fullRecLbl = String(state.lang === "zh" ? (rec.label_zh || rec.label) : rec.label);
          var shortRecLbl = fullRecLbl.split("（")[0].split("(")[0].trim() || fullRecLbl;
          recBadge.textContent = shortRecLbl;
          recBadge.title = fullRecLbl;
          recBadge.className = "mb-badge mb-badge-emerald mb-badge-sans";
        }
        if (recSub && rec.estimated_tok_s) {
          recSub.textContent = String(rec.moe_offload_mode || "") + " · " + String(rec.estimated_tok_s);
        }
        var hl = document.getElementById("hw-headline");
        if (hl) hl.textContent = state.lang === "zh" ? (hw.headline_zh || hw.headline || "") : (hw.headline || "");
        var tipEl = document.getElementById("hw-tip-line");
        var tips = state.lang === "zh" ? (hw.tuning_tips_zh || []) : (hw.tuning_tips || []);
        if (tipEl && tips.length) tipEl.textContent = tips[0];

        renderRuntimeStatus(rt);

        var grid = document.getElementById("hw-tiers-grid");
        if (!grid) return;
        grid.textContent = "";
        var tiers = hw.tiers || [];
        tiers.forEach(function (tier) {
          var card = document.createElement("div");
          card.style.cssText = "border:1px solid var(--border);border-radius:12px;padding:14px;background:var(--bg-surface-subtle);display:flex;flex-direction:column;gap:8px;";
          if (tier.recommended) card.style.borderColor = "var(--accent-primary)";

          var head = document.createElement("div");
          head.style.cssText = "display:flex;align-items:flex-start;justify-content:space-between;gap:8px;";
          var title = document.createElement("div");
          title.style.cssText = "font-size:13.5px;font-weight:700;color:var(--text-primary);";
          title.textContent = state.lang === "zh" ? (tier.label_zh || tier.label) : tier.label;
          var fm = fitBadgeMeta(tier.fit);
          var badge = document.createElement("span");
          badge.className = "mb-badge mb-badge-sans " + fm.cls;
          badge.style.cssText = "flex-shrink:0;white-space:nowrap;";
          badge.textContent = state.lang === "zh" ? fm.zh : fm.en;
          head.appendChild(title);
          head.appendChild(badge);
          card.appendChild(head);

          var reason = document.createElement("div");
          reason.style.cssText = "font-size:12px;color:var(--text-muted);line-height:1.5;";
          reason.textContent = state.lang === "zh" ? (tier.fit_reason_zh || tier.fit_reason) : tier.fit_reason;
          card.appendChild(reason);

          var pills = document.createElement("div");
          pills.className = "spec-pills";
          [tier.engine, tier.disk_gb + " GB", tier.estimated_tok_s, "ctx " + Math.round((tier.context_length || 0) / 1024) + "K"].forEach(function (txt) {
            var sp = document.createElement("span");
            sp.className = "mb-badge mb-badge-slate";
            sp.textContent = txt;
            pills.appendChild(sp);
          });
          card.appendChild(pills);

          var cmdBox = document.createElement("div");
          cmdBox.className = "cmd-box";
          var code = document.createElement("code");
          code.className = "cmd-code";
          code.textContent = tier.command_str || "";
          cmdBox.appendChild(code);
          card.appendChild(cmdBox);

          var actions = document.createElement("div");
          actions.style.cssText = "display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap;";
          var copyBtn = document.createElement("button");
          copyBtn.type = "button";
          copyBtn.className = "mb-btn mb-btn-ghost mb-btn-sm";
          copyBtn.textContent = t("copy_btn");
          copyBtn.addEventListener("click", function () {
            copyText(tier.command_str || "");
          });
          var runBtn = document.createElement("button");
          runBtn.type = "button";
          runBtn.className = (tier.recommended ? "mb-btn mb-btn-primary mb-btn-sm" : "mb-btn mb-btn-ghost mb-btn-sm") + " rt-tier-launch-btn";
          runBtn.textContent = state.lang === "zh" ? "⚡ 启动此档" : "⚡ Launch";
          runBtn.disabled = tier.fit === "incompatible" || !!state.rtStarting;
          runBtn.addEventListener("click", function () { launchManagedTier(tier.tier_id); });
          actions.appendChild(copyBtn);
          actions.appendChild(runBtn);
          card.appendChild(actions);

          grid.appendChild(card);
        });
      }

      function renderRuntimeStatus(rt) {
        if (rt) state.lastRuntime = rt;
        var pill = document.getElementById("rt-status-pill");
        var stopBtn = document.getElementById("rt-stop-btn");
        var msg = document.getElementById("rt-feedback-msg");
        if (!pill || !rt) return;
        if (rt.running) {
          pill.textContent = rt.ready ? ("LIVE · " + (rt.tier_id || "local")) : ("Starting · PID " + (rt.pid || "bg"));
          pill.className = "mb-badge " + (rt.ready ? "mb-badge-emerald" : "mb-badge-gold");
          if (stopBtn) stopBtn.style.display = "inline-flex";
        } else if (rt.exit_code != null && rt.exit_code !== 0) {
          pill.textContent = "Exited (" + rt.exit_code + ")";
          pill.className = "mb-badge mb-badge-rose";
          if (stopBtn) stopBtn.style.display = "none";
          if (msg) {
            var tail = Array.isArray(rt.logs_tail) && rt.logs_tail.length ? rt.logs_tail[rt.logs_tail.length - 1] : "";
            msg.textContent = rt.last_error || tail || ("Runtime exited with code " + rt.exit_code);
            msg.style.color = "var(--mb-rose)";
          }
        } else {
          pill.textContent = "Idle";
          pill.className = "mb-badge mb-badge-slate";
          if (stopBtn) stopBtn.style.display = "none";
        }
      }

      function setLaunchButtonsBusy(busy) {
        state.rtStarting = !!busy;
        var autoBtn = document.getElementById("rt-launch-auto-btn");
        if (autoBtn) autoBtn.disabled = !!busy;
        var btns = document.querySelectorAll(".rt-tier-launch-btn");
        for (var i = 0; i < btns.length; i++) {
          if (busy) btns[i].disabled = true;
        }
        if (!busy && state.hardwarePlan) {
          renderHardwarePanel(state.hardwarePlan, state.lastRuntime);
        }
      }

      async function refreshHardware(force) {
        try {
          var url = "/v1/modelbank/hardware" + (force ? "?refresh=1" : "");
          var r = await fetch(url, { headers: buildApiHeaders(false) });
          if (!r.ok) return;
          var data = await r.json();
          renderHardwarePanel(data.hardware, data.runtime);
        } catch (_e) {}
      }

      async function launchManagedTier(tierId) {
        if (state.rtStarting) return;
        setLaunchButtonsBusy(true);
        var msg = document.getElementById("rt-feedback-msg");
        var mp = document.getElementById("rt-model-path-input");
        if (msg) {
          msg.textContent = state.lang === "zh" ? "正在按本机硬件最优参数启动…" : "Starting with hardware-tuned flags…";
          msg.style.color = "var(--text-muted)";
        }
        try {
          var resp = await fetch("/v1/modelbank/runtime/start", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({
              tier_id: tierId || "auto",
              model_path: mp ? mp.value.trim() : "",
            }),
          });
          var data = await resp.json();
          if (handleUnauthorized(resp.status)) {
            if (msg) { msg.textContent = t("admin_key_required"); msg.style.color = "var(--mb-rose)"; }
            return;
          }
          if (resp.ok) {
            renderRuntimeStatus(data.runtime);
            if (msg) {
              msg.textContent = (state.lang === "zh" ? "已启动本地引擎 -> " : "Local engine starting -> ") + (data.runtime && data.runtime.backend_url || "");
              msg.style.color = "var(--accent-primary)";
            }
            showToast(state.lang === "zh" ? "本地引擎已启动 ✓" : "Local engine started ✓");
            refreshTelemetry();
          } else {
            var errTxt = (data.error && data.error.message) || String(resp.status);
            if (msg) { msg.textContent = errTxt; msg.style.color = "var(--mb-rose)"; }
          }
        } catch (err) {
          if (msg) { msg.textContent = "Error: " + err.message; msg.style.color = "var(--mb-rose)"; }
        } finally {
          setLaunchButtonsBusy(false);
        }
      }

      async function stopManagedRuntime() {
        var msg = document.getElementById("rt-feedback-msg");
        try {
          var resp = await fetch("/v1/modelbank/runtime/stop", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: "{}",
          });
          var data = await resp.json();
          if (handleUnauthorized(resp.status)) {
            if (msg) { msg.textContent = t("admin_key_required"); msg.style.color = "var(--mb-rose)"; }
            return;
          }
          if (resp.ok) {
            renderRuntimeStatus(data.runtime);
            if (msg) { msg.textContent = state.lang === "zh" ? "本地引擎已安全停止" : "Local engine stopped"; msg.style.color = "var(--text-muted)"; }
            showToast(state.lang === "zh" ? "已停止本地引擎" : "Local engine stopped");
            refreshTelemetry();
          } else {
            if (msg) { msg.textContent = (data.error && data.error.message) || String(resp.status); msg.style.color = "var(--mb-rose)"; }
          }
        } catch (err) {
          if (msg) { msg.textContent = "Error: " + err.message; msg.style.color = "var(--mb-rose)"; }
        }
      }

      var hwRefreshBtn = document.getElementById("hw-refresh-btn");
      if (hwRefreshBtn) hwRefreshBtn.addEventListener("click", function () { refreshHardware(true); });
      var rtLaunchAutoBtn = document.getElementById("rt-launch-auto-btn");
      if (rtLaunchAutoBtn) rtLaunchAutoBtn.addEventListener("click", function () { launchManagedTier("auto"); });
      var rtStopBtn = document.getElementById("rt-stop-btn");
      if (rtStopBtn) rtStopBtn.addEventListener("click", stopManagedRuntime);

      /* ==============================================================
         Pluggable Hot-Swappable Skill Cartridge Hub UI
         ============================================================== */
      function renderSkillCartridges(data) {
        if (!data || !Array.isArray(data.cartridges)) return;
        var countPill = document.getElementById("skills-count-pill");
        if (countPill) {
          countPill.textContent = Number(data.enabled || 0) + "/" + Number(data.total || 0) + " " + t("skills_active_suffix");
          countPill.className = "mb-badge " + (Number(data.enabled || 0) > 0 ? "mb-badge-emerald" : "mb-badge-slate");
        }
        var xhPill = document.getElementById("skills-xhigh-pill");
        if (xhPill) {
          xhPill.textContent = t("skills_guard_prefix") + Number(data.total_xhigh_protected || 0);
        }
        var grid = document.getElementById("skills-cartridges-grid");
        if (!grid) return;
        var sig = JSON.stringify([state.lang, data.registry_version, data.enabled, data.total, data.total_xhigh_protected, data.cartridges]);
        if (grid.dataset && grid.dataset.sig === sig) return;
        if (grid.dataset) grid.dataset.sig = sig;
        grid.textContent = "";
        data.cartridges.forEach(function (c) {
          var card = document.createElement("div");
          card.style.cssText = "border:1px solid var(--border);border-radius:12px;padding:13px;background:var(--bg-surface-subtle);display:flex;flex-direction:column;gap:8px;";
          if (c.enabled) card.style.borderColor = "var(--accent-primary)";

          var top = document.createElement("div");
          top.style.cssText = "display:flex;align-items:flex-start;justify-content:space-between;gap:8px;";
          var titleWrap = document.createElement("div");
          titleWrap.style.cssText = "min-width:0;flex:1;";
          var nm = document.createElement("div");
          nm.style.cssText = "font-size:13.5px;font-weight:700;color:var(--text-primary);";
          nm.textContent = state.lang === "zh" ? (c.name_zh || c.name || c.skill_id) : (c.name || c.skill_id);
          var idLine = document.createElement("div");
          idLine.style.cssText = "font-family:var(--mb-font-mono);font-size:11px;color:var(--text-faint);margin-top:2px;overflow-wrap:anywhere;";
          idLine.textContent = c.skill_id + " · " + (c.adapter_format || "harness") + " · scale=" + Number(c.scale != null ? c.scale : 1).toFixed(2);
          titleWrap.appendChild(nm);
          titleWrap.appendChild(idLine);

          var toggleBtn = document.createElement("button");
          toggleBtn.type = "button";
          toggleBtn.className = c.enabled ? "mb-btn mb-btn-primary mb-btn-sm" : "mb-btn mb-btn-ghost mb-btn-sm";
          toggleBtn.textContent = c.enabled ? "ON" : "OFF";
          toggleBtn.addEventListener("click", function () { toggleSkillCartridge(c.skill_id, !c.enabled); });

          top.appendChild(titleWrap);
          top.appendChild(toggleBtn);
          card.appendChild(top);

          var desc = document.createElement("div");
          desc.style.cssText = "font-size:12px;color:var(--text-muted);line-height:1.48;";
          desc.textContent = state.lang === "zh" ? (c.description_zh || c.description || "") : (c.description || "");
          card.appendChild(desc);

          var foot = document.createElement("div");
          foot.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-top:auto;";
          var badges = document.createElement("div");
          badges.style.cssText = "display:flex;gap:5px;flex-wrap:wrap;";
          if (c.isolates_xhigh) {
            var isoB = document.createElement("span");
            isoB.className = "mb-badge mb-badge-emerald mb-badge-sans";
            isoB.textContent = t("skills_xhigh_iso");
            badges.appendChild(isoB);
          }
          var hitB = document.createElement("span");
          hitB.className = "mb-badge mb-badge-slate";
          hitB.textContent = "hits=" + Number(c.invocations || 0);
          badges.appendChild(hitB);
          foot.appendChild(badges);

          if (!c.builtin) {
            var rmBtn = document.createElement("button");
            rmBtn.type = "button";
            rmBtn.className = "mb-btn mb-btn-danger mb-btn-sm";
            rmBtn.textContent = "×";
            rmBtn.title = t("skills_rm_title");
            rmBtn.addEventListener("click", function () { removeSkillCartridge(c.skill_id); });
            foot.appendChild(rmBtn);
          }
          card.appendChild(foot);
          grid.appendChild(card);
        });
      }

      async function toggleSkillCartridge(skillId, enabled) {
        try {
          var resp = await fetch("/v1/modelbank/skills/toggle", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({ skill_id: skillId, enabled: !!enabled }),
          });
          if (handleUnauthorized(resp.status)) return;
          var data = await resp.json();
          if (resp.ok && data.skills) {
            state.lastSkills = data.skills;
            renderSkillCartridges(data.skills);
            showToast((enabled ? "ON: " : "OFF: ") + skillId);
          } else {
            showToast("Error: " + ((data.error && data.error.message) || resp.status));
          }
        } catch (err) {
          showToast("Error: " + err.message);
        }
      }

      async function removeSkillCartridge(skillId) {
        try {
          var resp = await fetch("/v1/modelbank/skills/remove", {
            method: "POST",
            headers: buildApiHeaders(true),
            body: JSON.stringify({ skill_id: skillId }),
          });
          if (handleUnauthorized(resp.status)) return;
          var data = await resp.json();
          if (resp.ok && data.skills) {
            state.lastSkills = data.skills;
            renderSkillCartridges(data.skills);
            showToast(t("skills_removed_prefix") + skillId);
          } else {
            showToast("Error: " + ((data.error && data.error.message) || resp.status));
          }
        } catch (err) {
          showToast("Error: " + err.message);
        }
      }

      var skFmtEl = document.getElementById("sk-fmt-input");
      var skLoraIdEl = document.getElementById("sk-lora-id-input");
      if (skFmtEl && skLoraIdEl) {
        skFmtEl.addEventListener("change", function () {
          skLoraIdEl.style.display = skFmtEl.value === "gguf_lora" ? "" : "none";
        });
      }

      var skForm = document.getElementById("skill-install-form");
      if (skForm) {
        skForm.addEventListener("submit", async function (ev) {
          ev.preventDefault();
          var sid = document.getElementById("sk-id-input").value.trim();
          var sname = document.getElementById("sk-name-input").value.trim();
          var sfmt = document.getElementById("sk-fmt-input").value;
          var sref = document.getElementById("sk-ref-input").value.trim();
          var skw = document.getElementById("sk-kw-input").value.trim();
          var sprompt = document.getElementById("sk-prompt-input").value.trim();
          var msg = document.getElementById("skill-form-msg");
          if (!sid) return;
          if ((sfmt === "gguf_lora" || sfmt === "peft_dir") && !sref) {
            if (msg) { msg.textContent = t("skills_path_required"); msg.style.color = "var(--mb-rose)"; }
            return;
          }
          var payload = {
            skill_id: sid,
            name: sname || sid,
            adapter_format: sfmt,
            enabled: true,
            allowed_efforts: ["off", "low", "high"],
            trigger_buckets: ["*"],
            trigger_keywords: skw ? skw.split(",").map(function (x) { return x.trim(); }).filter(Boolean) : [],
            system_prompt: sprompt
          };
          if (sfmt === "vllm_lora") {
            payload.vllm_lora_name = sref || sid;
          } else if (sfmt === "gguf_lora") {
            var lidRaw = skLoraIdEl ? parseInt(skLoraIdEl.value, 10) : 0;
            payload.llamacpp_lora_id = isNaN(lidRaw) ? 0 : Math.max(0, Math.min(1024, lidRaw));
            payload.adapter_path = sref;
          } else if (sfmt === "peft_dir") {
            payload.adapter_path = sref;
          }
          try {
            var resp = await fetch("/v1/modelbank/skills/install", {
              method: "POST",
              headers: buildApiHeaders(true),
              body: JSON.stringify(payload),
            });
            if (handleUnauthorized(resp.status)) {
              if (msg) { msg.textContent = t("admin_key_required"); msg.style.color = "var(--mb-rose)"; }
              return;
            }
            var data = await resp.json();
            if (resp.ok && data.skills) {
              state.lastSkills = data.skills;
              renderSkillCartridges(data.skills);
              skForm.reset();
              if (skLoraIdEl) skLoraIdEl.style.display = "none";
              if (msg) { msg.textContent = t("skills_plugged_prefix") + sid; msg.style.color = "var(--accent-primary)"; }
              showToast(t("skills_plugged_prefix") + sid);
            } else {
              if (msg) { msg.textContent = "Error: " + ((data.error && data.error.message) || resp.status); msg.style.color = "var(--mb-rose)"; }
            }
          } catch (err) {
            if (msg) { msg.textContent = "Error: " + err.message; msg.style.color = "var(--mb-rose)"; }
          }
        });
      }

      /* Boot: Honor ?view=...&theme=...&lang=... URL params first */
      (function boot() {
        loadThreads();
        var params = new URLSearchParams(window.location.search || "");
        var savedTheme = "light";
        var savedLang = "zh";
        try {
          savedTheme = window.localStorage.getItem("modelbank_studio_theme") || "light";
          savedLang = window.localStorage.getItem("modelbank_studio_lang") || "zh";
        } catch (_e) {}

        var qTheme = params.has("theme") ? (params.get("theme") || "light").toLowerCase() : savedTheme;
        var qLang = params.has("lang") ? (params.get("lang") || "zh").toLowerCase() : savedLang;
        var qView = (params.get("view") || "chat").toLowerCase();

        setActiveModel(DEFAULT_MODEL);
        var adminKeyIn = document.getElementById("admin-api-key-input");
        if (adminKeyIn) adminKeyIn.value = getAdminKey();
        setTheme(qTheme === "dark" ? "dark" : "light", true);
        setLanguage(qLang === "en" ? "en" : "zh", true);
        setView(VALID_VIEWS.indexOf(qView) !== -1 ? qView : "chat", true);
        updateContextCounter();
        refreshTelemetry();
        refreshHardware(false);
        setInterval(refreshTelemetry, 4000);
      })();
    })();
  </script>
</body>
</html>
"""


def render_control_plane_html(
    default_model: str = "ModelBank/ModelBank-MB1-Ultra",
    version: str = "1.1.0",
) -> str:
    """Render the complete zero-dependency single-file ModelBank Studio Web UI."""
    safe_model = html.escape(default_model, quote=True)
    safe_model_js = json.dumps(str(default_model)).replace("</", "<\\/")
    safe_ver = html.escape(version, quote=True)
    theme_css = load_theme_css()
    return (
        _STUDIO_HTML_TEMPLATE.replace("__MODELBANK_THEME_CSS__", theme_css)
        .replace("__MODELBANK_DEFAULT_MODEL_JS__", safe_model_js)
        .replace("__MODELBANK_DEFAULT_MODEL__", safe_model)
        .replace("__MODELBANK_VERSION__", safe_ver)
    )
