"""
Desktop GUI (tkinter) for the TS.48 eSIM Profile Inspector.

Same features as the browser GUI: read a card through any interface (or open a
dump/package), compare with TS.48 v7 or another profile, inspect files with the
difference marks, and export the result. All card access is read-only.
"""

import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Dict, List, Optional

try:
    from . import app_service as svc
    from .card_reader import inventory_rows
    from .diff import MARKS
    from .euicc import euicc_rows
    from .exporters import SecretLeakError
    from .security import redact_file_for_display
    from .uicc_names import is_sensitive_key
except ImportError:
    import app_service as svc
    from card_reader import inventory_rows
    from diff import MARKS
    from euicc import euicc_rows
    from exporters import SecretLeakError
    from security import redact_file_for_display
    from uicc_names import is_sensitive_key

APP_TITLE = 'TS.48 eSIM Profile Inspector'
FILE_TYPES = [('Dumps and packages', '*.json *.txt *.hex *.der *.upp *.bin *.zip'), ('All files', '*.*')]
DIFF_MARKS = ('≠', '−', '+')
TAG_COLORS = {'≠': '#fdeceb', '−': '#fff4dd', '+': '#eaf1ff', '🔒': '#f1f1f1', '■': '#f4ecff'}
VERDICT_COLORS = {'MATCH': '#1e7b3c', 'DIFFERS': '#c0261c', 'INCOMPLETE EVIDENCE': '#9a5b00'}


class InspectorGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(APP_TITLE)
        width = min(1280, root.winfo_screenwidth() - 40)
        height = min(820, root.winfo_screenheight() - 80)
        root.geometry(f'{width}x{height}')
        root.minsize(min(980, width), min(560, height))
        self.profile = None
        self.diff = None
        self.events: 'queue.Queue[tuple]' = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.option_vars: Dict[str, tk.StringVar] = {}
        self.diff_rows: Dict[str, Dict[str, Any]] = {}
        self._only_diff_auto = False

        style = ttk.Style()
        if 'vista' in style.theme_names():
            style.theme_use('vista')
        elif 'clam' in style.theme_names():
            style.theme_use('clam')
        style.configure('Verdict.TLabel', font=('Segoe UI', 16, 'bold'))
        style.configure('Small.TLabel', foreground='#5d6b7e')

        self.status = tk.StringVar(value='Ready. Card access is read-only.')
        self._build_menubar()
        ttk.Label(root, textvariable=self.status, relief=tk.SUNKEN, anchor=tk.W, padding=(6, 2)).pack(fill=tk.X, side=tk.BOTTOM)
        paned = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)
        side_outer = ttk.Frame(paned)
        canvas = tk.Canvas(side_outer, highlightthickness=0, width=340)
        side_scroll = ttk.Scrollbar(side_outer, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=side_scroll.set)
        side_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        side = ttk.Frame(canvas, padding=8)
        window = canvas.create_window((0, 0), window=side, anchor='nw')
        side.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.bind('<Enter>', lambda _e: canvas.bind_all('<MouseWheel>', lambda e: canvas.yview_scroll(int(-e.delta / 120), 'units')))
        canvas.bind('<Leave>', lambda _e: canvas.unbind_all('<MouseWheel>'))
        main = ttk.Frame(paned, padding=(4, 8, 8, 8))
        paned.add(side_outer, weight=0)
        paned.add(main, weight=1)
        self._build_sidebar(side)
        self._build_main(main)
        self.status.set('Ready. Card access is read-only. Press F1 for Using help.')
        self.root.bind('<F1>', lambda _e: self._show_using_menu())
        self.root.after(100, self._drain_events)
        self._render_all()

    # ------------------------------------------------------------ help / using
    def _build_menubar(self) -> None:
        try:
            from .help_topics import HELP_TOPICS, about_text
            from .paths import find_user_manual
        except ImportError:
            from help_topics import HELP_TOPICS, about_text
            from paths import find_user_manual

        self._help_topics = HELP_TOPICS
        self._about_text = about_text
        self._find_user_manual = find_user_manual

        menubar = tk.Menu(self.root)
        tools = tk.Menu(menubar, tearoff=0)
        tools.add_command(label='Inspect current profile…', command=self._inspect_current)
        tools.add_command(label='Find files in current profile…', command=self._find_in_current)
        tools.add_separator()
        tools.add_command(label='Copy verdict', command=self._copy_verdict)
        tools.add_command(label='Run offline self-test…', command=self._run_self_test)
        menubar.add_cascade(label='Tools', menu=tools)

        using = tk.Menu(menubar, tearoff=0)
        for topic in HELP_TOPICS:
            using.add_command(
                label=topic['title'],
                command=lambda topic_id=topic['id']: self._show_help_topic(topic_id),
            )
        using.add_separator()
        using.add_command(label='Open User Manual…', command=self._open_user_manual)
        using.add_command(label='Open User Manual in browser GUI…', command=self._open_manual_in_browser)
        menubar.add_cascade(label='Using', menu=using)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label='Using the Inspector\tF1', command=self._show_using_menu)
        help_menu.add_command(label='User Manual…', command=self._open_user_manual)
        help_menu.add_separator()
        help_menu.add_command(label='About', command=self._show_about)
        menubar.add_cascade(label='Help', menu=help_menu)
        self.root.config(menu=menubar)

    def _show_using_menu(self) -> None:
        win = tk.Toplevel(self.root)
        win.title('Using the Inspector')
        win.geometry('720x520')
        win.transient(self.root)
        frame = ttk.Frame(win, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text='Using the Inspector', font=('Segoe UI', 14, 'bold')).pack(anchor=tk.W)
        ttk.Label(
            frame,
            text='Pick a topic for a short guide, or open the full User Manual.',
            style='Small.TLabel',
            wraplength=680,
        ).pack(anchor=tk.W, pady=(0, 8))
        body = ttk.PanedWindow(frame, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(body)
        right = ttk.Frame(body)
        body.add(left, weight=1)
        body.add(right, weight=3)
        listbox = tk.Listbox(left, exportselection=False, height=16)
        listbox.pack(fill=tk.BOTH, expand=True)
        for topic in self._help_topics:
            listbox.insert(tk.END, topic['title'])
        detail = scrolledtext.ScrolledText(right, wrap=tk.WORD, height=18, font=('Segoe UI', 10))
        detail.pack(fill=tk.BOTH, expand=True)
        detail.configure(state=tk.DISABLED)

        def show_selected(_event=None) -> None:
            selection = listbox.curselection()
            if not selection:
                return
            topic = self._help_topics[selection[0]]
            detail.configure(state=tk.NORMAL)
            detail.delete('1.0', tk.END)
            detail.insert(tk.END, f"{topic['title']}\n\n{topic['summary']}\n\n{topic['body']}\n")
            detail.configure(state=tk.DISABLED)

        listbox.bind('<<ListboxSelect>>', show_selected)
        if self._help_topics:
            listbox.selection_set(0)
            show_selected()
        buttons = ttk.Frame(frame)
        buttons.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(buttons, text='Open topic in User Manual', command=lambda: self._open_user_manual(
            self._help_topics[listbox.curselection()[0]]['manual_anchor'] if listbox.curselection() else None
        )).pack(side=tk.LEFT)
        ttk.Button(buttons, text='Open full User Manual', command=self._open_user_manual).pack(side=tk.LEFT, padx=6)
        ttk.Button(buttons, text='Close', command=win.destroy).pack(side=tk.RIGHT)

    def _show_help_topic(self, topic_id: str) -> None:
        topic = next((item for item in self._help_topics if item['id'] == topic_id), None)
        if not topic:
            return
        messagebox.showinfo(topic['title'], f"{topic['summary']}\n\n{topic['body']}")

    def _open_user_manual(self, anchor: Optional[str] = None) -> None:
        if not isinstance(anchor, str):
            anchor = None
        path = self._find_user_manual()
        if not path.is_file():
            messagebox.showerror('User Manual', f'USER_MANUAL.md was not found.\nLooked for: {path}')
            return
        # Open the Markdown with the OS handler (works offline). Also try the
        # browser GUI renderer when it is already running on the default port.
        opened = False
        try:
            if sys.platform.startswith('win'):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == 'darwin':
                import subprocess
                subprocess.Popen(['open', str(path)])
            else:
                import subprocess
                subprocess.Popen(['xdg-open', str(path)])
            opened = True
        except Exception:
            try:
                webbrowser.open(path.resolve().as_uri())
                opened = True
            except Exception as exc:
                messagebox.showerror('User Manual', f'Could not open the manual:\n{exc}')
                return
        try:
            self._open_manual_in_browser(anchor)
        except Exception:
            pass
        if opened:
            self.status.set(f'Opened User Manual ({path.name}).')

    def _open_manual_in_browser(self, anchor: Optional[str] = None) -> None:
        if not isinstance(anchor, str):
            anchor = None
        fragment = f'#{anchor}' if anchor else ''
        webbrowser.open(f'http://127.0.0.1:48148/manual{fragment}')

    def _show_about(self) -> None:
        messagebox.showinfo('About', self._about_text())

    def _inspect_current(self) -> None:
        if self.profile is None:
            messagebox.showinfo('Inspect', 'Read a card or open a file first.')
            return
        summary = svc.inspect_profile(self.profile)
        lines = [
            f"Source: {summary['source']}",
            f"Files: {summary['file_count']}  {summary['status_counts']}",
            f"Complete: {summary['complete']}",
            '',
            'Critical TS.48 files:',
        ]
        for item in summary['critical']:
            lines.append(f"  {'✓' if item['present'] else '−'} {item['name']} ({item['status']})")
        if summary['applications']:
            lines.append('')
            lines.append('Applications:')
            for app in summary['applications']:
                lines.append(f"  {app['name']}: {app.get('aid') or '—'}")
        messagebox.showinfo('Inspect profile', '\n'.join(lines))

    def _find_in_current(self) -> None:
        if self.profile is None:
            messagebox.showinfo('Find', 'Read a card or open a file first.')
            return
        from tkinter import simpledialog
        query = simpledialog.askstring('Find files', 'Path, name or file ID contains:')
        if not query:
            return
        hits = svc.find_files(self.profile, query, limit=40)
        if not hits:
            messagebox.showinfo('Find', f'No files matched {query!r}.')
            return
        text = '\n'.join(f"{row.get('Path')}  {row.get('Name') or ''}  {row.get('Status') or ''}" for row in hits)
        messagebox.showinfo('Find', text[:4000])

    def _copy_verdict(self) -> None:
        if self.diff is None and self.profile is None:
            messagebox.showinfo('Copy verdict', 'Nothing to copy yet.')
            return
        if self.diff is not None:
            text = f"{self.diff.verdict}\nBaseline: {self.diff.baseline_label}\n" + '\n'.join(self.diff.reasons or [])
        else:
            text = f'Inventory only: {self.profile.label} ({len(self.profile.file_records)} files)'
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.status.set('Verdict copied to the clipboard.')
        except Exception as exc:
            messagebox.showerror('Copy verdict', str(exc))

    def _run_self_test(self) -> None:
        report = svc.run_self_tests()
        lines = [f"{'✓' if item['ok'] else '✗'} {item['name']}: {item['detail']}" for item in report['results']]
        title = f"Self-test {'passed' if report['ok'] else 'failed'} ({report['passed']}/{report['total']})"
        messagebox.showinfo(title, '\n'.join(lines))
        self.status.set(title)

    # ------------------------------------------------------------ sidebar
    def _build_sidebar(self, side: ttk.Frame) -> None:
        source = ttk.LabelFrame(side, text='1  Source', padding=8)
        source.pack(fill=tk.X)
        self.source = tk.StringVar(value='card')
        row = ttk.Frame(source)
        row.pack(fill=tk.X)
        ttk.Radiobutton(row, text='Read a card', value='card', variable=self.source, command=self._on_source).pack(side=tk.LEFT)
        ttk.Radiobutton(row, text='Open a file', value='file', variable=self.source, command=self._on_source).pack(side=tk.LEFT, padx=12)

        self.card_frame = ttk.Frame(source)
        ttk.Label(self.card_frame, text='Interface').pack(anchor=tk.W, pady=(6, 0))
        self.interface_names = dict(svc.INTERFACES)
        self.interface = ttk.Combobox(self.card_frame, state='readonly', values=list(self.interface_names.values()), width=42)
        self.interface.current(0)
        self.interface.bind('<<ComboboxSelected>>', lambda _e: self._build_interface_options())
        self.interface.pack(fill=tk.X)
        self.options_frame = ttk.Frame(self.card_frame)
        self.options_frame.pack(fill=tk.X)
        ttk.Label(self.card_frame, text='Scan depth').pack(anchor=tk.W, pady=(6, 0))
        self.depth = tk.StringVar(value='catalog')
        for key, label in svc.SCAN_DEPTHS.items():
            ttk.Radiobutton(self.card_frame, text=label, value=key, variable=self.depth).pack(anchor=tk.W)
        self.include_euicc = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.card_frame, text='Read eUICC information (EID, EUICCInfo, profiles)', variable=self.include_euicc).pack(anchor=tk.W, pady=(4, 0))
        ttk.Label(self.card_frame, text='PIN1 (optional)').pack(anchor=tk.W, pady=(6, 0))
        self.pin = ttk.Entry(self.card_frame, show='•')
        self.pin.pack(fill=tk.X)
        ttk.Label(self.card_frame, text='PIN2 (optional)').pack(anchor=tk.W, pady=(6, 0))
        self.pin2 = ttk.Entry(self.card_frame, show='•')
        self.pin2.pack(fill=tk.X)
        ttk.Label(self.card_frame, text='ADM (optional)').pack(anchor=tk.W, pady=(6, 0))
        self.adm = ttk.Entry(self.card_frame, show='•')
        self.adm.pack(fill=tk.X)
        ttk.Label(self.card_frame, text='ADM key ref').pack(anchor=tk.W, pady=(6, 0))
        self.adm_ref = ttk.Combobox(self.card_frame, state='readonly',
                                    values=['0x0A', '0x0B', '0x0C', '0x0D', '0x0E'], width=12)
        self.adm_ref.set('0x0A')
        self.adm_ref.pack(anchor=tk.W)
        ttk.Label(self.card_frame,
                  text='Each wrong PIN/ADM uses one attempt. Values are sent only in VERIFY and never shown, logged or exported.',
                  style='Small.TLabel', wraplength=300).pack(anchor=tk.W)

        self.file_frame = ttk.Frame(source)
        ttk.Label(self.file_frame, text='Dump, saved scan or SAIP package').pack(anchor=tk.W, pady=(6, 0))
        self.source_path = tk.StringVar()
        self._path_row(self.file_frame, self.source_path)
        self.card_frame.pack(fill=tk.X)
        self._build_interface_options()

        base = ttk.LabelFrame(side, text='2  Compare with', padding=8)
        base.pack(fill=tk.X, pady=8)
        self.kind_names = dict(svc.BASELINE_KINDS)
        self.baseline_kind = ttk.Combobox(base, state='readonly', values=list(self.kind_names.values()), width=42)
        self.baseline_kind.current(0)
        self.baseline_kind.bind('<<ComboboxSelected>>', lambda _e: self._on_baseline_kind())
        self.baseline_kind.pack(fill=tk.X)
        self.ts48_frame = ttk.Frame(base)
        ttk.Label(self.ts48_frame, text='TS.48 package variant').pack(anchor=tk.W, pady=(6, 0))
        self.variant = ttk.Combobox(self.ts48_frame, state='readonly', values=svc.ts48_variant_choices())
        self.variant.current(0)
        self.variant.pack(fill=tk.X)
        installed = svc.environment_status()['ts48_variants']
        hint = (f"Installed variants: {', '.join(installed)}" if installed else
                'Per-variant references are not installed; the bundled summary is used and cannot prove a full match. '
                'Choose "Another package" with the official TS.48 v7 SAIP zip, or run build-reference.')
        ttk.Label(self.ts48_frame, text=hint, style='Small.TLabel', wraplength=300).pack(anchor=tk.W)
        self.ts48_frame.pack(fill=tk.X)
        self.file_base_frame = ttk.Frame(base)
        ttk.Label(self.file_base_frame, text='Baseline file').pack(anchor=tk.W, pady=(6, 0))
        self.baseline_path = tk.StringVar()
        self._path_row(self.file_base_frame, self.baseline_path)
        ttk.Label(self.file_base_frame, text='Package inside a zip (optional)').pack(anchor=tk.W, pady=(6, 0))
        self.baseline_member = ttk.Entry(self.file_base_frame)
        self.baseline_member.pack(fill=tk.X)

        actions = ttk.Frame(side)
        actions.pack(fill=tk.X)
        self.run_button = ttk.Button(actions, text='Read card and compare', command=self._run)
        self.run_button.pack(fill=tk.X)
        self.demo_button = ttk.Button(actions, text='Try sample profile', command=self._run_demo)
        self.demo_button.pack(fill=tk.X, pady=(4, 0))
        if not svc.demo_scan_path().is_file():
            self.demo_button.configure(state=tk.DISABLED)
        row = ttk.Frame(actions)
        row.pack(fill=tk.X, pady=4)
        self.cancel_button = ttk.Button(row, text='Cancel', command=self.cancel.set, state=tk.DISABLED)
        self.cancel_button.pack(side=tk.LEFT, expand=True, fill=tk.X)
        self.recompare_button = ttk.Button(row, text='Compare again', command=self._recompare, state=tk.DISABLED)
        self.recompare_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))

        export = ttk.LabelFrame(side, text='3  Export', padding=8)
        export.pack(fill=tk.X, pady=8)
        self.export_buttons: List[ttk.Button] = []
        for index, (fmt, label) in enumerate(svc.FORMATS.items()):
            button = ttk.Button(export, text=label.split(' (')[0], state=tk.DISABLED, command=lambda f=fmt: self._export(f))
            button.grid(row=index // 3, column=index % 3, sticky='ew', padx=2, pady=2)
            self.export_buttons.append(button)
        for column in range(3):
            export.columnconfigure(column, weight=1)
        self.export_diffs_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(export, text='Differences only in export', variable=self.export_diffs_only).grid(
            row=(len(svc.FORMATS) + 2) // 3, column=0, columnspan=3, sticky='w', padx=2, pady=(6, 0))
        self.save_scan_button = ttk.Button(export, text='Save scan JSON', state=tk.DISABLED, command=self._save_scan)
        self.save_scan_button.grid(row=(len(svc.FORMATS) + 3) // 3 + 1, column=0, columnspan=3, sticky='ew', padx=2, pady=(6, 2))
        ttk.Button(side, text='Open the browser GUI', command=self._open_browser_gui).pack(fill=tk.X)

    def _path_row(self, parent, variable: tk.StringVar) -> None:
        row = ttk.Frame(parent)
        row.pack(fill=tk.X)
        ttk.Entry(row, textvariable=variable).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row, text='Browse…', command=lambda: self._browse(variable)).pack(side=tk.LEFT, padx=(4, 0))

    def _browse(self, variable: tk.StringVar) -> None:
        path = filedialog.askopenfilename(title='Choose a file', filetypes=FILE_TYPES)
        if path:
            variable.set(path)

    def _interface_kind(self) -> str:
        label = self.interface.get()
        return next(kind for kind, name in self.interface_names.items() if name == label)

    def _build_interface_options(self) -> None:
        for child in self.options_frame.winfo_children():
            child.destroy()
        self.option_vars = {}
        kind = self._interface_kind()
        for option in svc.INTERFACE_OPTIONS.get(kind, []):
            ttk.Label(self.options_frame, text=option['label']).pack(anchor=tk.W, pady=(6, 0))
            var = tk.StringVar(value=option.get('default', ''))
            self.option_vars[option['name']] = var
            if option.get('choices'):
                ttk.Combobox(self.options_frame, state='readonly', textvariable=var, values=option['choices']).pack(fill=tk.X)
            elif option.get('device_list'):
                row = ttk.Frame(self.options_frame)
                row.pack(fill=tk.X)
                box = ttk.Combobox(row, textvariable=var)
                box.pack(side=tk.LEFT, fill=tk.X, expand=True)
                ttk.Button(row, text='↻', width=3, command=lambda b=box, k=kind: self._load_devices(k, b)).pack(side=tk.LEFT, padx=(4, 0))
                self._load_devices(kind, box)
            elif option.get('file'):
                self._path_row(self.options_frame, var)
            else:
                ttk.Entry(self.options_frame, textvariable=var).pack(fill=tk.X)
            if option.get('help'):
                ttk.Label(self.options_frame, text=option['help'], style='Small.TLabel', wraplength=300).pack(anchor=tk.W)
        if kind == 'virtual':
            ttk.Label(
                self.options_frame,
                text='Built-in virtual eSIM — no hardware. Test PIN1=1234, PIN2=5678, '
                     'ADM=0123456789ABCDEF (ref 0x0A). Values are never logged or exported.',
                style='Small.TLabel', wraplength=300,
            ).pack(anchor=tk.W, pady=(6, 0))
        elif kind == 'simulated':
            ttk.Label(
                self.options_frame,
                text='Leave the file empty to use the built-in virtual eSIM, or choose a dump/package.',
                style='Small.TLabel', wraplength=300,
            ).pack(anchor=tk.W, pady=(4, 0))

    def _load_devices(self, kind: str, box: ttk.Combobox) -> None:
        try:
            devices = svc.list_devices(kind)
        except Exception as exc:
            devices = []
            self.status.set(f'Could not list devices: {exc}')
        box['values'] = devices
        if devices and not box.get():
            box.set(devices[0])
        if not devices:
            self.status.set('No device found for this interface. Connect it and select ↻.')

    def _on_source(self) -> None:
        card = self.source.get() == 'card'
        self.card_frame.pack_forget()
        self.file_frame.pack_forget()
        (self.card_frame if card else self.file_frame).pack(fill=tk.X)
        self.run_button.configure(text='Read card and compare' if card else 'Open file and compare')

    def _baseline_kind(self) -> str:
        label = self.baseline_kind.get()
        return next(kind for kind, name in self.kind_names.items() if name == label)

    def _on_baseline_kind(self) -> None:
        self.ts48_frame.pack_forget()
        self.file_base_frame.pack_forget()
        kind = self._baseline_kind()
        if kind == 'ts48':
            self.ts48_frame.pack(fill=tk.X)
        elif kind == 'file':
            self.file_base_frame.pack(fill=tk.X)

    # ------------------------------------------------------------ main area
    def _build_main(self, main: ttk.Frame) -> None:
        banner = ttk.Frame(main, padding=(4, 0, 4, 6))
        banner.pack(fill=tk.X)
        self.verdict = ttk.Label(banner, text='No profile yet', style='Verdict.TLabel')
        self.verdict.pack(anchor=tk.W)
        self.verdict_text = ttk.Label(banner, text='', wraplength=880, justify=tk.LEFT)
        self.verdict_text.pack(anchor=tk.W)
        self.counts = ttk.Label(banner, text='', style='Small.TLabel')
        self.counts.pack(anchor=tk.W)
        self.progress = ttk.Progressbar(main, mode='indeterminate')

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        self._build_compare_tab()
        self._build_files_tab()
        self._build_apps_tab()
        self._build_euicc_tab()
        log = ttk.Frame(self.notebook, padding=4)
        self.log = scrolledtext.ScrolledText(log, height=10, font=('Consolas', 9))
        self.log.pack(fill=tk.BOTH, expand=True)
        self.notebook.add(log, text='Log')
        self._build_about_tab()

    def _tree(self, parent, columns, widths, height=14) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True)
        tree = ttk.Treeview(frame, columns=columns, show='headings', height=height)
        for column, width in zip(columns, widths):
            tree.heading(column, text=column)
            tree.column(column, width=width, anchor=tk.W, stretch=column in ('Details', 'Content', 'Value'))
        scroll_y = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        scroll_x = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=tree.xview)
        tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        tree.grid(row=0, column=0, sticky='nsew')
        scroll_y.grid(row=0, column=1, sticky='ns')
        scroll_x.grid(row=1, column=0, sticky='ew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        for mark, color in TAG_COLORS.items():
            tree.tag_configure(mark, background=color)
        return tree

    def _detail_box(self, parent) -> tk.Text:
        text = scrolledtext.ScrolledText(parent, height=9, font=('Consolas', 9), wrap=tk.WORD)
        text.pack(fill=tk.BOTH, pady=(6, 0))
        text.tag_configure('diff', background='#ffd6d3', foreground='#a1160c')
        text.tag_configure('head', font=('Segoe UI', 9, 'bold'))
        text.tag_configure('rec', foreground='#5d6b7e')
        text.configure(state=tk.DISABLED)
        return text

    def _build_compare_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(tab, text='Comparison')
        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(bar, text='Filter').pack(side=tk.LEFT)
        self.compare_filter = tk.StringVar()
        self.compare_filter.trace_add('write', lambda *_: self._render_compare())
        ttk.Entry(bar, textvariable=self.compare_filter, width=30).pack(side=tk.LEFT, padx=4)
        ttk.Label(bar, text='Mark').pack(side=tk.LEFT, padx=(8, 0))
        self.mark_filter = ttk.Combobox(bar, state='readonly', width=34,
                                        values=['All marks'] + [f'{mark}  {text}' for mark, text in MARKS.items()])
        self.mark_filter.current(0)
        self.mark_filter.bind('<<ComboboxSelected>>', lambda _e: self._render_compare())
        self.mark_filter.pack(side=tk.LEFT, padx=4)
        self.only_diff = tk.BooleanVar()
        ttk.Checkbutton(bar, text='Differences only', variable=self.only_diff,
                        command=self._on_only_diff).pack(side=tk.LEFT, padx=8)
        self.compare_tree = self._tree(tab, ('Mark', 'Path', 'Name', 'Expected', 'Actual', 'Details'), (50, 210, 140, 170, 170, 360))
        self.compare_tree.bind('<<TreeviewSelect>>', self._on_compare_select)
        self.compare_tree.bind('<Double-1>', self._edit_from_compare)
        self.compare_detail = self._detail_box(tab)
        ttk.Label(tab, text='   '.join(f'{mark} {text}' for mark, text in MARKS.items()), style='Small.TLabel', wraplength=900).pack(anchor=tk.W, pady=(4, 0))

    def _build_files_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=4)
        self.files_tab = tab
        self.notebook.add(tab, text='Files')
        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(bar, text='Filter').pack(side=tk.LEFT)
        self.files_filter = tk.StringVar()
        self.files_filter.trace_add('write', lambda *_: self._render_files())
        ttk.Entry(bar, textvariable=self.files_filter, width=36).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text='Clear', width=6, command=lambda: self.files_filter.set('')).pack(side=tk.LEFT)
        self.show_missing = tk.BooleanVar()
        ttk.Checkbutton(bar, text='Show missing', variable=self.show_missing,
                        command=self._render_files).pack(side=tk.LEFT, padx=(8, 0))
        self.editable_only = tk.BooleanVar()
        ttk.Checkbutton(bar, text='Editable only', variable=self.editable_only,
                        command=self._render_files).pack(side=tk.LEFT, padx=(8, 0))
        self.files_count = tk.StringVar(value='')
        ttk.Label(bar, textvariable=self.files_count, style='Small.TLabel').pack(side=tk.RIGHT)
        self.edit_banner = ttk.Label(tab, text='', foreground='#8a4b08', wraplength=1000)
        self.edit_banner.pack(anchor=tk.W, pady=(0, 2))
        self.files_tree = self._tree(tab, ('Path', 'Name', 'Structure', 'Size', 'Status', 'SW', 'Content'),
                                     (220, 140, 100, 90, 100, 60, 360), height=12)
        self.files_tree.tag_configure('edited', background='#fff8e6')
        self.files_tree.tag_configure('secret', foreground='#777777')
        self.files_tree.bind('<<TreeviewSelect>>', self._on_file_select)
        self.file_detail = self._detail_box(tab)
        edit = ttk.LabelFrame(tab, text='Edit content (offline — not written to the card)', padding=6)
        edit.pack(fill=tk.BOTH, expand=False, pady=(6, 0))
        self.edit_key = tk.StringVar()
        self.edit_hint = tk.StringVar(value='Select a non-secret file to edit its hex or records.')
        self.edit_status = tk.StringVar(value='')
        ttk.Label(edit, textvariable=self.edit_hint, style='Small.TLabel', wraplength=980).pack(anchor=tk.W)
        self.edit_text = scrolledtext.ScrolledText(edit, height=6, wrap=tk.CHAR, font=('Consolas', 10))
        self.edit_text.pack(fill=tk.BOTH, expand=True, pady=4)
        self.edit_text.bind('<KeyRelease>', lambda _e: self._refresh_edit_status())
        buttons = ttk.Frame(edit)
        buttons.pack(fill=tk.X)
        self.apply_edit_button = ttk.Button(buttons, text='Apply edit', command=self._apply_file_edit, state=tk.DISABLED)
        self.apply_edit_button.pack(side=tk.LEFT)
        self.save_json_button = ttk.Button(buttons, text='Save JSON', command=self._save_profile_json, state=tk.DISABLED)
        self.save_json_button.pack(side=tk.LEFT, padx=6)
        ttk.Label(buttons, textvariable=self.edit_status, style='Small.TLabel').pack(side=tk.LEFT, padx=8)

    def _build_apps_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(tab, text='Applications')
        self.apps_tree = self._tree(tab, ('Mark', 'Application', 'Expected AID', 'Actual AID', 'In EF_DIR', 'Channel', 'Status'),
                                    (50, 100, 260, 260, 80, 70, 160), height=6)
        ttk.Label(tab, text='Secret profile elements (values are never shown)').pack(anchor=tk.W, pady=(8, 2))
        self.secrets_tree = self._tree(tab, ('Mark', 'Element', 'Result'), (50, 260, 200), height=6)
        ttk.Label(tab, text='Application checks').pack(anchor=tk.W, pady=(8, 2))
        self.app_issues = self._detail_box(tab)

    def _build_euicc_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(tab, text='eUICC')
        self.euicc_tree = self._tree(tab, ('Field', 'Value'), (260, 600))

    def _build_about_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(tab, text='About')
        env = svc.environment_status()
        text = (
            f'{APP_TITLE}\n\n'
            'Reads every file of an eSIM/UICC profile (MF, TELECOM, USIM, ISIM, CSIM and eUICC information) and compares it\n'
            'with the GSMA TS.48 v7 Generic Test Profile or with another profile package, dump or saved scan.\n\n'
            'Safety\n'
            '  • Card access is read-only: SELECT, READ BINARY, READ RECORD, GET RESPONSE, STATUS, MANAGE CHANNEL,\n'
            '    VERIFY (only when you enter a PIN) and read-only ES10 STORE DATA requests. Nothing is written.\n'
            '  • Ki/K, OPc, ADM, PIN, PUK and activation secrets are never shown, logged or exported.\n'
            '    Only match / mismatch / not provided is reported.\n\n'
            'Environment\n'
            f"  • PC/SC: {env['pcsc']}\n  • AT modem: {env['at']}\n  • FTDI bridges: {env['ftdi']}\n  • SAIP decoder: {env['pysim']}\n"
            f"  • TS.48 variant references installed: {', '.join(env['ts48_variants']) or 'none (bundled summary only)'}\n"
        )
        ttk.Label(tab, text=text, justify=tk.LEFT).pack(anchor=tk.W)

    # ------------------------------------------------------------ actions
    def _baseline_spec(self) -> Dict[str, Any]:
        kind = self._baseline_kind()
        spec: Dict[str, Any] = {'kind': kind}
        if kind == 'ts48':
            spec['variant'] = self.variant.get() or 'auto'
        elif kind == 'file':
            path = self.baseline_path.get().strip()
            if not path:
                raise ValueError('Choose the baseline file.')
            spec.update(path=path, member=self.baseline_member.get().strip() or None)
        return spec

    def _run(self) -> None:
        if self.busy:
            return
        try:
            baseline = self._baseline_spec()
            if self.source.get() == 'card':
                kind = self._interface_kind()
                options = {name: var.get() for name, var in self.option_vars.items()}
                pin = self.pin.get() or None
                pin2 = self.pin2.get() or None
                adm = self.adm.get() or None
                adm_ref = self.adm_ref.get() or '0x0A'
                self.pin.delete(0, tk.END)
                self.pin2.delete(0, tk.END)
                self.adm.delete(0, tk.END)
                args = ('scan', kind, options, pin, pin2, adm, adm_ref, self.depth.get(),
                        self.include_euicc.get(), baseline)
            else:
                path = self.source_path.get().strip()
                if not path or not Path(path).exists():
                    raise ValueError('Choose a dump or package that exists.')
                args = ('load', path, baseline)
        except ValueError as exc:
            messagebox.showwarning(APP_TITLE, str(exc))
            return
        self._set_busy(True)
        self.log.delete('1.0', tk.END)
        self.cancel.clear()
        threading.Thread(target=self._worker, args=args, daemon=True).start()

    def _run_demo(self) -> None:
        if self.busy:
            return
        path = svc.demo_scan_path()
        if not path.is_file():
            messagebox.showwarning(APP_TITLE, 'Bundled sample profile is missing.')
            return
        try:
            baseline = self._baseline_spec()
        except ValueError as exc:
            messagebox.showwarning(APP_TITLE, str(exc))
            return
        self._set_busy(True)
        self.log.delete('1.0', tk.END)
        self.cancel.clear()
        self.status.set('Loading the sample profile…')
        threading.Thread(target=self._worker, args=('load', str(path), baseline), daemon=True).start()

    def _worker(self, action: str, *args) -> None:
        log = lambda message: self.events.put(('log', message))  # noqa: E731
        try:
            if action == 'scan':
                kind, options, pin, pin2, adm, adm_ref, depth, include_euicc, baseline = args
                profile = svc.scan(kind, options, pin=pin, pin2=pin2, adm=adm, adm_ref=adm_ref,
                                   depth=depth, include_euicc=include_euicc,
                                   progress=log, should_stop=self.cancel.is_set)
            else:
                path, baseline = args
                log(f'Loading {Path(path).name}')
                profile = svc.load_file(path)
            for error in profile.errors:
                log(f'Error: {error}')
            diff = None
            if baseline['kind'] != 'none' and (profile.files or profile.applications):
                log('Comparing…')
                diff = svc.run_compare(profile, baseline['kind'], variant=baseline.get('variant', 'auto'),
                                       path=baseline.get('path'), member=baseline.get('member'))
                log(f'Verdict: {diff.verdict}' if diff else 'No comparison')
            self.events.put(('done', profile, diff))
        except Exception as exc:
            self.events.put(('error', str(exc)))

    def _recompare(self) -> None:
        if not self.profile:
            return
        try:
            spec = self._baseline_spec()
            self.root.config(cursor='watch')
            self.root.update_idletasks()
            self.diff = svc.run_compare(self.profile, spec['kind'], variant=spec.get('variant', 'auto'),
                                        path=spec.get('path'), member=spec.get('member'))
            self._render_all()
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))
        finally:
            self.root.config(cursor='')

    def _drain_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == 'log':
                    self.log.insert(tk.END, event[1] + '\n')
                    self.log.see(tk.END)
                    self.status.set(event[1])
                elif event[0] == 'done':
                    self.profile, self.diff = event[1], event[2]
                    self._only_diff_auto = False
                    self._set_busy(False)
                    self._render_all()
                    self.status.set('Done.' if not self.diff else f'Done: {self.diff.verdict}')
                elif event[0] == 'error':
                    self._set_busy(False)
                    self.status.set('Failed.')
                    messagebox.showerror(APP_TITLE, event[1])
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.run_button.configure(state=tk.DISABLED if busy else tk.NORMAL)
        demo_enabled = (not busy) and svc.demo_scan_path().is_file()
        self.demo_button.configure(state=tk.NORMAL if demo_enabled else tk.DISABLED)
        self.cancel_button.configure(state=tk.NORMAL if busy and self.source.get() == 'card' else tk.DISABLED)
        if busy:
            self.progress.pack(fill=tk.X, before=self.notebook, pady=(0, 6))
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.pack_forget()

    def _save_scan(self) -> None:
        if not self.profile:
            return
        path = filedialog.asksaveasfilename(
            title='Save scan JSON', defaultextension='.json',
            initialfile=f"esim-scan-{time.strftime('%Y%m%d-%H%M%S')}.json",
            filetypes=[('Scan JSON', '*.json'), ('All files', '*.*')])
        if not path:
            return
        try:
            written = svc.save_scan(self.profile, path)
            self.status.set(f'Saved scan {written}')
            messagebox.showinfo(APP_TITLE, f'Saved reusable scan:\n{written}')
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def _export(self, fmt: str) -> None:
        if not self.profile:
            return
        base = 'esim-comparison' if self.diff else 'esim-inventory'
        label = svc.FORMATS[fmt]
        path = filedialog.asksaveasfilename(title=f'Export {label}', defaultextension=f'.{fmt}',
                                            initialfile=f"{base}-{time.strftime('%Y%m%d-%H%M%S')}.{fmt}",
                                            filetypes=[(label, f'*.{fmt}'), ('All files', '*.*')])
        if not path:
            return
        try:
            report = svc.make_report(self.profile, self.diff, differences_only=self.export_diffs_only.get())
            written = svc.export_report(report, path, fmt)
            messagebox.showinfo(APP_TITLE, 'Exported:\n' + '\n'.join(str(item) for item in written))
        except SecretLeakError as exc:
            messagebox.showerror(APP_TITLE, f'Export stopped to protect secrets:\n{exc}')
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f'Export failed:\n{exc}')

    def _open_browser_gui(self) -> None:
        try:
            from . import webapp
        except ImportError:
            import webapp
        try:
            server = webapp.make_server(webapp.DEFAULT_PORT)
        except OSError:
            webbrowser.open(f'http://127.0.0.1:{webapp.DEFAULT_PORT}/')
            return
        threading.Thread(target=server.serve_forever, daemon=True).start()
        webbrowser.open(f'http://127.0.0.1:{webapp.DEFAULT_PORT}/')

    # ------------------------------------------------------------ rendering
    def _render_all(self) -> None:
        for button in self.export_buttons:
            button.configure(state=tk.NORMAL if self.profile else tk.DISABLED)
        self.save_scan_button.configure(state=tk.NORMAL if self.profile else tk.DISABLED)
        self.recompare_button.configure(state=tk.NORMAL if self.profile else tk.DISABLED)
        self._update_edit_banner()
        if not self.profile:
            self.verdict.configure(text='No profile yet', foreground='#17202c')
            self.verdict_text.configure(
                text='Choose an interface and select "Read card and compare", open a dump, or click "Try sample profile" (no hardware).')
            self.counts.configure(text='')
        elif not self.diff:
            self.verdict.configure(text='Inventory only', foreground='#1f5eff')
            self.verdict_text.configure(text=f'{self.profile.label} — no comparison was run.')
            self.counts.configure(text='')
        else:
            diff = self.diff
            counts = diff.counts()
            if not self._only_diff_auto and any(counts.get(mark) for mark in DIFF_MARKS):
                self.only_diff.set(True)
                self._only_diff_auto = True
            self.verdict.configure(text=diff.verdict, foreground=VERDICT_COLORS.get(diff.verdict, '#17202c'))
            lines = [f'Profile: {diff.profile_label}    Baseline: {diff.baseline_label}',
                     f'Summary: {diff.summary_text()}']
            lines += [f'• {r}' for r in diff.reasons]
            lines += [f'Note: {n}' for n in diff.notes]
            self.verdict_text.configure(text='\n'.join(lines))
            self.counts.configure(text='   '.join(
                f"{item['mark']} {item['label']} {item['count']}" for item in diff.summary()))
        self._render_compare()
        self._render_files()
        self._render_apps()
        self._render_euicc()

    def _on_only_diff(self) -> None:
        self._only_diff_auto = True
        self._render_compare()

    def _render_compare(self) -> None:
        tree = self.compare_tree
        tree.delete(*tree.get_children())
        self.diff_rows = {}
        if not self.diff:
            return
        text = self.compare_filter.get().lower()
        mark_choice = self.mark_filter.get()
        mark = None if mark_choice == 'All marks' else mark_choice.split()[0]
        for index, row in enumerate(self.diff.rows):
            if mark and row.mark != mark:
                continue
            if self.only_diff.get() and row.mark not in DIFF_MARKS and row.status != 'secret mismatch':
                continue
            if text and text not in ' '.join([row.key, row.name, row.status, *row.details]).lower():
                continue
            key = f'r{index}'
            self.diff_rows[key] = row
            path = row.key + ('  [critical]' if row.critical else '')
            tree.insert('', tk.END, iid=key, values=(row.mark, path, row.name, row.expected, row.actual, '; '.join(row.details)),
                        tags=(row.mark,))
        if self.diff.variant_fit:
            for item in self.diff.variant_fit:
                fit = item.get('fit_label') or ('best fit' if item['best'] else 'not fit')
                tree.insert('', tk.END, values=('', f"Fit: {item['baseline']}", '', f"{item['differences']} differences",
                                                item['verdict'], fit))

    def _write_detail(self, box: tk.Text, parts: List[tuple]) -> None:
        box.configure(state=tk.NORMAL)
        box.delete('1.0', tk.END)
        for text, tag in parts:
            box.insert(tk.END, text, tag) if tag else box.insert(tk.END, text)
        box.configure(state=tk.DISABLED)

    @staticmethod
    def _hex_parts(hex_text: str, marked, record_size: int) -> List[tuple]:
        marked = set(marked or [])
        data = [hex_text[i:i + 2] for i in range(0, len(hex_text), 2)]
        parts: List[tuple] = []
        for index, byte in enumerate(data):
            if record_size and index % record_size == 0:
                parts.append((('\n' if index else '') + f'#{index // record_size + 1:<3} ', 'rec'))
            parts.append((byte, 'diff' if index in marked else None))
            parts.append((' ', None))
        parts.append(('\n', None))
        return parts

    def _on_compare_select(self, _event=None) -> None:
        selection = self.compare_tree.selection()
        row = self.diff_rows.get(selection[0]) if selection else None
        if not row:
            return
        parts = [(f'{row.mark} {row.name} — {row.key}\n', 'head'), (f'Status: {row.status}\n', None),
                 (f'Expected: {row.expected}\nActual:   {row.actual}\n', None)]
        if row.details:
            parts.append(('Details: ' + '; '.join(row.details) + '\n', None))
        if row.sensitive:
            parts.append(('Secret file: content is never shown. Only match / mismatch / not provided is reported.\n', None))
        record_size = row.record_size if row.diff_records else 0
        if row.expected_hex:
            parts.append(('\nExpected\n', 'head'))
            parts += self._hex_parts(row.expected_hex, row.diff_bytes, record_size)
        if row.actual_hex:
            parts.append(('\nActual\n', 'head'))
            parts += self._hex_parts(row.actual_hex, row.diff_bytes, record_size)
        if self.profile and svc.is_editable(self.profile, row.key):
            parts.append(('\nDouble-click the row to edit this file offline (then Compare again).\n', None))
        self._write_detail(self.compare_detail, parts)

    def _edit_from_compare(self, _event=None) -> None:
        selection = self.compare_tree.selection()
        row = self.diff_rows.get(selection[0]) if selection else None
        if not row or not self.profile or not svc.is_editable(self.profile, row.key):
            return
        self.notebook.select(self.files_tab)
        self.files_filter.set(row.key)
        self._render_files()
        if self.files_tree.exists(row.key):
            self.files_tree.selection_set(row.key)
            self.files_tree.focus(row.key)
            self.files_tree.see(row.key)
            self._on_file_select()

    def _render_files(self) -> None:
        tree = self.files_tree
        previous = list(tree.selection())
        tree.delete(*tree.get_children())
        if not self.profile:
            self.files_count.set('')
            return
        text = self.files_filter.get().strip().lower()
        edited = getattr(self.profile, 'edited_keys', set()) or set()
        shown = 0
        total = 0
        first_iid = None
        for row in inventory_rows(self.profile):
            key = row['Path']
            total += 1
            if row['Status'] == 'missing' and not self.show_missing.get():
                continue
            if self.editable_only.get() and not svc.is_editable(self.profile, key):
                continue
            haystack = f"{row['Path']} {row['Name']} {row.get('File_ID', '')} {row.get('Application', '')} {row['Structure']}".lower()
            if text and text not in haystack:
                continue
            tags = []
            if key in edited:
                tags.append('edited')
            if row['Content'] == '[REDACTED]':
                tags.append('secret')
            iid = key or None
            tree.insert('', tk.END, iid=iid, values=(row['Path'], row['Name'], row['Structure'], row['Size'],
                                                     row['Status'], row['SW'], row['Content']), tags=tuple(tags))
            if first_iid is None and iid:
                first_iid = iid
            shown += 1
        self.files_count.set(f'Showing {shown} of {total}')
        restore = [iid for iid in previous if iid and tree.exists(iid)]
        if restore:
            tree.selection_set(restore)
            tree.see(restore[0])
        elif shown == 1 and first_iid:
            tree.selection_set(first_iid)
            tree.see(first_iid)
            self._on_file_select()

    def _on_file_select(self, _event=None) -> None:
        selection = self.files_tree.selection()
        if not selection or not self.profile:
            return
        record = self.profile.files.get(selection[0])
        if not record:
            return
        safe = redact_file_for_display(record)
        fields = [('File ID', 'file_id'), ('Application', 'application'), ('Structure', 'structure'), ('Size', 'length'),
                  ('Record size', 'record_size'), ('Records', 'num_records'), ('Access', 'access_type'),
                  ('Channel', 'channel'), ('Status', 'read_status'), ('Status word', 'sw'), ('AID', 'aid'),
                  ('Note', 'content_note')]
        parts = [(f"{safe.get('name') or ''} — {selection[0]}\n", 'head')]
        parts += [(f'{label}: {safe[key]}\n', None) for label, key in fields if safe.get(key) not in (None, '')]
        if safe.get('content_hex') == '[REDACTED]' or safe.get('sensitive'):
            parts.append(('\nSecret file: content is never shown.\n', None))
        elif isinstance(safe.get('records_hex'), list) and safe['records_hex']:
            parts.append(('\nRecords\n', 'head'))
            size = safe.get('record_size') or len(safe['records_hex'][0]) // 2
            parts += self._hex_parts(''.join(safe['records_hex']), [], size)
        elif safe.get('content_hex'):
            parts.append(('\nContent\n', 'head'))
            parts += self._hex_parts(safe['content_hex'], [], 0)
        if safe.get('fcp_hex') and safe['fcp_hex'] != '[REDACTED]':
            parts.append(('\nFCP\n', 'head'))
            parts += self._hex_parts(safe['fcp_hex'], [], 0)
        self._write_detail(self.file_detail, parts)
        self._load_edit_pane(selection[0], record)

    def _load_edit_pane(self, key: str, record: Dict[str, Any]) -> None:
        self.edit_key.set(key)
        self.edit_text.configure(state=tk.NORMAL)
        self.edit_text.delete('1.0', tk.END)
        info = svc.describe_edit_target(self.profile, key)
        if not info.get('editable'):
            self.edit_hint.set(f"{key}: {info.get('reason')}")
            self.edit_status.set('')
            self.apply_edit_button.configure(state=tk.DISABLED)
            return
        if info.get('mode') == 'records':
            lines = record.get('records_hex') or []
            self.edit_text.insert('1.0', '\n'.join(lines))
            size = info.get('record_size') or 0
            self.edit_hint.set(
                f"{key} ({info.get('name') or 'file'}): one hex record per line"
                + (f', {size} bytes each' if size else '')
                + '. Apply keeps changes in memory only.')
        else:
            self.edit_text.insert('1.0', record.get('content_hex') or '')
            self.edit_hint.set(
                f"{key} ({info.get('name') or 'file'}): single hex string. Apply keeps changes in memory only.")
        self.apply_edit_button.configure(state=tk.NORMAL)
        self._refresh_edit_status()

    def _edit_payload(self) -> Dict[str, Any]:
        key = self.edit_key.get().strip()
        raw = self.edit_text.get('1.0', tk.END).strip()
        info = svc.describe_edit_target(self.profile, key) if self.profile and key else {}
        if info.get('mode') == 'records':
            return {'key': key, 'records_hex': [line.strip() for line in raw.splitlines() if line.strip()]}
        return {'key': key, 'content_hex': raw}

    def _refresh_edit_status(self) -> None:
        if not self.profile or not self.edit_key.get().strip() or self.apply_edit_button['state'] == tk.DISABLED:
            return
        payload = self._edit_payload()
        ok, message = svc.validate_file_content(
            self.profile, payload['key'],
            content_hex=payload.get('content_hex'),
            records_hex=payload.get('records_hex'))
        self.edit_status.set(('OK — ' if ok else 'Invalid — ') + message)

    def _apply_file_edit(self) -> None:
        if not self.profile:
            return
        payload = self._edit_payload()
        key = payload.get('key') or ''
        if not key:
            return
        ok, message = svc.validate_file_content(
            self.profile, key,
            content_hex=payload.get('content_hex'),
            records_hex=payload.get('records_hex'))
        if not ok:
            messagebox.showerror(APP_TITLE, message)
            self.edit_status.set('Invalid — ' + message)
            return
        try:
            svc.set_file_content(self.profile, key,
                                 content_hex=payload.get('content_hex'),
                                 records_hex=payload.get('records_hex'))
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))
            return
        self.diff = None
        self._render_all()
        self.status.set(f'Updated {key} ({message}; offline — not written to the card)')
        if self.files_tree.exists(key):
            self.files_tree.selection_set(key)
            self.files_tree.see(key)
            self._on_file_select()

    def _save_profile_json(self) -> None:
        if not self.profile:
            return
        path = filedialog.asksaveasfilename(
            title='Save profile JSON', defaultextension='.json',
            initialfile=f"profile-{time.strftime('%Y%m%d-%H%M%S')}.json",
            filetypes=[('JSON profile', '*.json'), ('All files', '*.*')])
        if not path:
            return
        try:
            written = svc.save_profile_json(self.profile, path)
            messagebox.showinfo(APP_TITLE, f'Saved {written}\n(JSON only; not written to a card)')
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def _update_edit_banner(self) -> None:
        dirty = bool(self.profile and getattr(self.profile, 'edited', False))
        edited = sorted(getattr(self.profile, 'edited_keys', set()) or set()) if self.profile else []
        if dirty:
            sample = ', '.join(edited[:4]) + ('…' if len(edited) > 4 else '')
            self.edit_banner.configure(
                text=(f'Offline edits pending ({len(edited)} file'
                      f"{'s' if len(edited) != 1 else ''}"
                      f"{': ' + sample if sample else ''}). "
                      'In memory only — use Save JSON. Not written to the card.'))
        else:
            self.edit_banner.configure(text='')
        self.save_json_button.configure(state=tk.NORMAL if self.profile else tk.DISABLED)

    def _render_apps(self) -> None:
        for tree in (self.apps_tree, self.secrets_tree):
            tree.delete(*tree.get_children())
        issues: List[tuple] = []
        if self.diff:
            for app in self.diff.applications:
                self.apps_tree.insert('', tk.END, values=(app.get('mark'), app['application'], app.get('expected_aid'), app.get('actual_aid'),
                                                          app.get('in_ef_dir'), app.get('channel'), app.get('status')),
                                      tags=(app.get('mark'),))
            for item in self.diff.secrets:
                self.secrets_tree.insert('', tk.END, values=('■', item['element'], item['status']))
            for name, check in (self.diff.rule_checks.get('application_checks') or {}).items():
                issues += [(f'{name}: {issue}\n', None) for issue in check.get('issues', [])]
                if check.get('note'):
                    issues.append((f"{name}: {check['note']}\n", 'rec'))
        elif self.profile:
            for name, app in self.profile.applications.items():
                self.apps_tree.insert('', tk.END, values=('', name, '', app.get('aid', ''), app.get('in_ef_dir'), app.get('channel'),
                                                          'not selectable' if app.get('selected') is False else 'present'))
        self._write_detail(self.app_issues, issues or [('No application issues.\n', 'rec')])

    def _render_euicc(self) -> None:
        self.euicc_tree.delete(*self.euicc_tree.get_children())
        if self.profile:
            for field, value in euicc_rows(self.profile.euicc):
                self.euicc_tree.insert('', tk.END, values=(field, value))


def main() -> None:
    root = tk.Tk()
    InspectorGUI(root)
    root.mainloop()


if __name__ == '__main__':
    sys.exit(main())
