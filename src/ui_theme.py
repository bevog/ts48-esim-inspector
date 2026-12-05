"""
Shared visual theme for the desktop and browser GUIs.

Inspired by professional UICC / protocol-analyzer tooling (dense panes, tree+table
workspaces, clear status/log strips, restrained blue-gray palette). Original look
and feel only — no third-party logos, trademarks, or proprietary assets.
"""

from __future__ import annotations

from typing import Dict

# Chrome
HEADER_BG = '#0a3d6b'
HEADER_FG = '#f5f8fb'
HEADER_MUTED = '#b7c9da'
ACCENT = '#1565a8'
ACCENT_INK = '#ffffff'
WORKSPACE = '#d6dee6'
PANEL = '#f3f5f7'
PANEL_RAISED = '#fafbfc'
LINE = '#9aa8b5'
LINE_SOFT = '#c5ced6'
INK = '#1a2430'
MUTED = '#4d5d6d'

# Semantic
OK = '#1b6b3a'
OK_BG = '#e3f0e8'
BAD = '#b42318'
BAD_BG = '#f8e6e4'
WARN = '#8a5a00'
WARN_BG = '#fff3d6'
INFO_BG = '#e4eef7'
EDITED_BG = '#fff6df'
SECRET_FG = '#6a7380'
ROW_HOVER = '#e8f0f7'
ROW_ALT = '#eef2f5'

# Diff row tags (desktop Treeview)
TAG_COLORS: Dict[str, str] = {
    '≠': BAD_BG,
    '−': WARN_BG,
    '+': INFO_BG,
    '🔒': '#eceff2',
    '■': '#ece6f4',
}
VERDICT_COLORS: Dict[str, str] = {
    'MATCH': OK,
    'DIFFERS': BAD,
    'INCOMPLETE EVIDENCE': WARN,
}

# Typography
UI_FONT = ('Segoe UI', 9)
UI_FONT_BOLD = ('Segoe UI', 9, 'bold')
TITLE_FONT = ('Segoe UI', 11, 'bold')
VERDICT_FONT = ('Segoe UI', 14, 'bold')
MONO_FONT = ('Consolas', 9)
MONO_FONT_LG = ('Consolas', 10)
SMALL_FONT = ('Segoe UI', 8)

# CSS custom properties for the browser GUI (kept in sync with the constants above).
CSS_VARS = f"""
  --bg: {WORKSPACE};
  --panel: {PANEL};
  --panel-raised: {PANEL_RAISED};
  --ink: {INK};
  --muted: {MUTED};
  --line: {LINE};
  --line-soft: #c5ced6;
  --brand: {ACCENT};
  --brand-ink: {ACCENT_INK};
  --header: {HEADER_BG};
  --header-fg: {HEADER_FG};
  --header-muted: {HEADER_MUTED};
  --ok: {OK};
  --ok-bg: {OK_BG};
  --bad: {BAD};
  --bad-bg: {BAD_BG};
  --warn: {WARN};
  --warn-bg: {WARN_BG};
  --info-bg: {INFO_BG};
  --edited-bg: {EDITED_BG};
  --secret-fg: {SECRET_FG};
  --row-hover: {ROW_HOVER};
  --radius: 3px;
  --mono: Consolas, "Cascadia Mono", "DejaVu Sans Mono", Menlo, monospace;
  --ui: "Segoe UI", "DejaVu Sans", system-ui, sans-serif;
"""


def apply_ttk_theme(style) -> None:
    """Configure ttk clam styles for a dense lab-tool appearance."""
    if 'clam' in style.theme_names():
        style.theme_use('clam')
    style.configure('.', background=PANEL, foreground=INK, font=UI_FONT, borderwidth=1)
    style.configure('TFrame', background=PANEL)
    style.configure('TLabel', background=PANEL, foreground=INK, font=UI_FONT)
    style.configure('Small.TLabel', background=PANEL, foreground=MUTED, font=SMALL_FONT)
    style.configure('Header.TLabel', background=HEADER_BG, foreground=HEADER_FG, font=TITLE_FONT)
    style.configure('HeaderMuted.TLabel', background=HEADER_BG, foreground=HEADER_MUTED, font=SMALL_FONT)
    style.configure('Header.TFrame', background=HEADER_BG)
    style.configure('Workspace.TFrame', background=WORKSPACE)
    style.configure('Toolbar.TFrame', background=PANEL_RAISED)
    style.configure('Verdict.TLabel', background=PANEL, font=VERDICT_FONT, foreground=INK)
    style.configure('TLabelframe', background=PANEL, foreground=INK, bordercolor=LINE, relief='solid')
    style.configure('TLabelframe.Label', background=PANEL, foreground=ACCENT, font=UI_FONT_BOLD)
    style.configure('TButton', background=PANEL_RAISED, foreground=INK, bordercolor=LINE, focusthickness=1, padding=(8, 3))
    style.map('TButton',
              background=[('active', ROW_HOVER), ('disabled', PANEL)],
              foreground=[('disabled', MUTED)])
    style.configure('Accent.TButton', background=ACCENT, foreground=ACCENT_INK, bordercolor=ACCENT)
    style.map('Accent.TButton',
              background=[('active', '#0f4f84'), ('disabled', '#8aa9c4')],
              foreground=[('disabled', '#e8eef4')])
    style.configure('TCheckbutton', background=PANEL, foreground=INK)
    style.configure('TRadiobutton', background=PANEL, foreground=INK)
    style.configure('TEntry', fieldbackground='#ffffff', foreground=INK, bordercolor=LINE, insertcolor=INK)
    style.configure('TCombobox', fieldbackground='#ffffff', foreground=INK, bordercolor=LINE, arrowsize=14)
    style.configure('TNotebook', background=WORKSPACE, borderwidth=0)
    style.configure('TNotebook.Tab', background=PANEL_RAISED, foreground=MUTED, padding=(10, 4), font=UI_FONT)
    style.map('TNotebook.Tab',
              background=[('selected', PANEL), ('active', ROW_HOVER)],
              foreground=[('selected', ACCENT)])
    style.configure('Treeview',
                    background='#ffffff',
                    fieldbackground='#ffffff',
                    foreground=INK,
                    bordercolor=LINE,
                    rowheight=22,
                    font=UI_FONT)
    style.configure('Treeview.Heading',
                    background=PANEL_RAISED,
                    foreground=MUTED,
                    font=UI_FONT_BOLD,
                    bordercolor=LINE,
                    relief='flat')
    style.map('Treeview',
              background=[('selected', '#c9daf0')],
              foreground=[('selected', INK)])
    style.configure('Horizontal.TProgressbar', background=ACCENT, troughcolor=LINE_SOFT)
    style.configure('Vertical.TScrollbar', background=PANEL_RAISED, troughcolor=WORKSPACE, bordercolor=LINE)
    style.configure('Horizontal.TScrollbar', background=PANEL_RAISED, troughcolor=WORKSPACE, bordercolor=LINE)
    style.configure('Status.TLabel', background='#e8edf2', foreground=INK, font=SMALL_FONT, relief='sunken')


__all__ = [
    'HEADER_BG', 'HEADER_FG', 'HEADER_MUTED', 'ACCENT', 'ACCENT_INK', 'WORKSPACE', 'PANEL',
    'PANEL_RAISED', 'LINE', 'INK', 'MUTED', 'OK', 'OK_BG', 'BAD', 'BAD_BG', 'WARN', 'WARN_BG',
    'INFO_BG', 'EDITED_BG', 'SECRET_FG', 'TAG_COLORS', 'VERDICT_COLORS', 'UI_FONT', 'MONO_FONT',
    'MONO_FONT_LG', 'CSS_VARS', 'apply_ttk_theme',
]
