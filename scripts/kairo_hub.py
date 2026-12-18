#!/usr/bin/env python3
"""Kairo startup hub: browse recent projects, create templates, open Editor."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from kairo_hub_core import ROOT, TEMPLATES, RecentProjects, create, descriptor, default_recent_path, editor_command, workbench_command

BG, PANEL, FIELD, BORDER = "#1a1c1f", "#25282c", "#202226", "#393d43"
TEXT, MUTED, ACCENT, HOVER = "#eef0f4", "#adb4bf", "#245ac0", "#2966cc"


class Hub(ttk.Frame):
    def __init__(self, parent, build, recent, root=ROOT, renderer="auto"):
        super().__init__(parent, style="Hub.TFrame", padding=24)
        self.parent, self.root = parent, Path(root)
        self.recent = RecentProjects(recent)
        self.build = tk.StringVar(value=str(build))
        self.renderer = tk.StringVar(value=renderer)
        self.name = tk.StringVar(value="My Game")
        self.location = tk.StringVar(value=str(Path.home()))
        self.template = tk.StringVar(value="empty")
        self.status = tk.StringVar(value=self.recent.warning or "Ready")
        self.search = tk.StringVar()
        self.project_summary = tk.StringVar(value="No projects")
        self.process = self.log = self.future = None
        self.process_label = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.pack(fill="both", expand=True)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        style = ttk.Style(parent)
        style.theme_use("clam")
        style.configure(".", font=("TkDefaultFont", 11), background=BG, foreground=TEXT)
        style.configure("Hub.TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Heading.TLabel", font=("TkDefaultFont", 22, "bold"))
        style.configure("Brand.TLabel", font=("TkDefaultFont", 15, "bold"))
        style.configure("TButton", background=PANEL, foreground=TEXT, bordercolor=BORDER, padding=(12, 8))
        style.map("TButton", background=[("active", FIELD)], foreground=[("disabled", MUTED)])
        style.configure("Primary.TButton", background=ACCENT, bordercolor=ACCENT, foreground=TEXT)
        style.map("Primary.TButton", background=[("active", HOVER), ("disabled", PANEL)])
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER, padding=7)
        style.configure("TCombobox", fieldbackground=FIELD, background=PANEL, foreground=TEXT, arrowcolor=TEXT, padding=6)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT, rowheight=32, bordercolor=BORDER)
        style.map("Treeview", background=[("selected", "#284874")], foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=7)
        style.configure("TRadiobutton", background=BG, foreground=TEXT, padding=(4, 5))
        style.map("TRadiobutton", background=[("active", BG)], foreground=[("disabled", MUTED)])
        header = ttk.Frame(self, style="Hub.TFrame")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 20))
        ttk.Label(header, text="KAIRO  /  STUDIO", style="Brand.TLabel").pack(side="left")
        ttk.Label(header, text="Project Hub · 0.1", style="Muted.TLabel").pack(side="right")
        nav = ttk.Frame(self, style="Hub.TFrame", padding=(0, 0, 20, 0))
        nav.grid(row=1, column=0, sticky="ns")
        ttk.Label(nav, text="WORKSPACE", style="Muted.TLabel").pack(anchor="w", pady=(0, 10))
        ttk.Button(nav, text="Projects", command=lambda: self.show("recent")).pack(fill="x", pady=3)
        ttk.Button(nav, text="New project", command=lambda: self.show("new")).pack(fill="x", pady=3)
        ttk.Button(nav, text="Settings", command=lambda: self.show("settings")).pack(fill="x", pady=3)
        ttk.Button(nav, text="Game installer…", command=self.open_game_installer).pack(fill="x", pady=3)
        ttk.Button(nav, text="Specialized games", command=lambda: self.show("specialized")).pack(fill="x", pady=3)
        self.content = ttk.Frame(self, style="Hub.TFrame")
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)
        self.pages = {}
        for key in ("recent", "new", "settings", "specialized"):
            page = ttk.Frame(self.content, style="Hub.TFrame")
            page.grid(row=0, column=0, sticky="nsew")
            page.columnconfigure(0, weight=1)
            self.pages[key] = page
        self.draw_recent()
        self.draw_new()
        self.draw_settings()
        self.draw_specialized()
        ttk.Separator(self).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(16, 8))
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel", wraplength=850).grid(row=3, column=0, columnspan=2, sticky="w")
        self.refresh()
        self.show("recent")
        parent.protocol("WM_DELETE_WINDOW", self.close)

    def show(self, page):
        self.pages[page].tkraise()

    def draw_specialized(self):
        # Keep navigation compact: six specialist modes live on a responsive
        # page, not in a sidebar that grows past the bottom of small windows.
        page = self.pages["specialized"]
        ttk.Label(page, text="Specialized games", style="Heading.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(page, text="Choose a native game workbench.", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 12))
        area = ttk.Frame(page, style="Hub.TFrame")
        area.grid(row=2, column=0, sticky="nsew")
        page.rowconfigure(2, weight=1)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.special_canvas = canvas = tk.Canvas(area, background=BG, highlightthickness=0, height=1, width=1)
        canvas.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(area, orient="vertical", command=canvas.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=scroll.set)
        cards = ttk.Frame(canvas, style="Hub.TFrame")
        cards.columnconfigure(0, weight=1)
        window = canvas.create_window((0, 0), window=cards, anchor="nw")
        cards.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        self.special_buttons = []
        for row, (label, description, action) in enumerate((
            ("Strategy / story / defense", "Five editable strategy, narrative and tower-defense projects.", self.open_lab_workbench),
            ("Racing", "Create and edit Checkpoint Sprint, a native 3D time trial.", self.open_racing_workbench),
            ("Survival worlds", "Generate or resume persistent surface and cave worlds.", self.open_survival_workbench),
            ("Local multiplayer", "Two native game windows on this computer.", self.open_multiplayer_workbench),
            ("Trusted LAN", "Host or join experimental private-network co-op.", self.open_lan_workbench),
        )):
            card = ttk.Frame(cards, style="Hub.TFrame", padding=(0, 4))
            card.grid(row=row, column=0, sticky="ew")
            card.columnconfigure(0, weight=1)
            button = ttk.Button(card, text=label, command=action)
            button.grid(row=0, column=0, sticky="ew")
            caption = ttk.Label(card, text=description, style="Muted.TLabel", wraplength=350)
            caption.grid(row=1, column=0, sticky="w", padx=5, pady=(3, 5))
            self.special_buttons.append(button)
            def reveal(_event, widget=button):
                height, viewport = cards.winfo_height(), canvas.winfo_height()
                if height <= viewport:
                    return
                top = widget.winfo_rooty() - cards.winfo_rooty()
                offset = canvas.canvasy(0)
                if top < offset:
                    canvas.yview_moveto(max(0, top-4)/height)
                elif top+widget.winfo_height() > offset+viewport:
                    canvas.yview_moveto(max(0, top+widget.winfo_height()-viewport+4)/height)
            button.bind("<FocusIn>", reveal)
            def wheel(event):
                direction = -1 if getattr(event, "num", None)==4 or getattr(event, "delta", 0)>0 else 1
                canvas.yview_scroll(direction, "units")
                return "break"
            for widget in (card, button, caption):
                for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    widget.bind(seq, wheel)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind(seq, wheel)

    def draw_recent(self):
        page = self.pages["recent"]
        ttk.Label(page, text="Your projects", style="Heading.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(page, text="Open an existing project or start with a template.", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 16))
        bar = ttk.Frame(page)
        bar.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        ttk.Button(bar, text="Open project…", command=self.browse, style="Primary.TButton").pack(side="left")
        ttk.Button(bar, text="New project", command=lambda: self.show("new")).pack(side="left", padx=8)
        searchbar = ttk.Frame(page)
        searchbar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(searchbar, text="Find").pack(side="left", padx=(0, 8))
        self.search_entry = ttk.Entry(searchbar, textvariable=self.search)
        self.search_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(searchbar, text="Clear", command=lambda: self.search.set("")).pack(side="left", padx=6)
        self.tree = ttk.Treeview(page, columns=("project", "location", "state"), show="headings", selectmode="browse")
        for key, title, width in (("project", "Project", 160), ("location", "Location", 380), ("state", "Status", 85)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=60, stretch=key == "location")
        self.tree.grid(row=4, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(page, orient="vertical", command=self.tree.yview)
        scroll.grid(row=4, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        page.rowconfigure(4, weight=1)
        self.tree.bind("<Double-1>", self.open_clicked)
        self.tree.bind("<Return>", lambda _event: self.open_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.update_project_actions())
        self.search_entry.bind("<Escape>", lambda _event: self.search.set(""))
        self.search_entry.bind("<Return>", lambda _event: self.focus_first_result())
        bottom = ttk.Frame(page)
        bottom.grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 4))
        self.open_button = ttk.Button(bottom, text="Open selected", command=self.open_selected)
        self.open_button.pack(side="left")
        self.tools_button = ttk.Button(bottom, text="Project tools…", command=self.open_workbench_selected)
        self.tools_button.pack(side="left", padx=(8, 0))
        self.remove_button = ttk.Button(bottom, text="Remove from recents", command=self.remove_selected)
        self.remove_button.pack(side="left", padx=8)
        ttk.Label(page, textvariable=self.project_summary, style="Muted.TLabel", wraplength=600).grid(row=6, column=0, columnspan=2, sticky="w")
        self.recent_rows = {}
        self.recent_states = {}
        self.search.trace_add("write", lambda *_args: self.refresh())

    def draw_new(self):
        page = self.pages["new"]
        page.rowconfigure(2, weight=1)
        ttk.Label(page, text="Create a project", style="Heading.TLabel").grid(row=0, column=0, sticky="w")
        filters = ttk.Frame(page, style="Hub.TFrame")
        filters.grid(row=1, column=0, sticky="ew", pady=(3, 12))
        self.template_filter = tk.StringVar()
        self.template_count = tk.StringVar(value=f"{len(TEMPLATES)} templates")
        ttk.Label(filters, text="Find a template", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        self.template_search = ttk.Entry(filters, textvariable=self.template_filter)
        self.template_search.pack(side="left", fill="x", expand=True)
        self.template_search.bind("<Escape>", lambda _event: self.template_filter.set(""))
        ttk.Label(filters, textvariable=self.template_count, style="Muted.TLabel").pack(side="right", padx=(8, 0))
        # Keep the primary action in a fixed footer. Only the form scrolls,
        # so small windows and larger system fonts cannot hide Create.
        scroll_area = ttk.Frame(page, style="Hub.TFrame")
        scroll_area.grid(row=2, column=0, sticky="nsew")
        scroll_area.columnconfigure(0, weight=1)
        scroll_area.rowconfigure(0, weight=1)
        self.new_canvas = canvas = tk.Canvas(scroll_area, background=BG, highlightthickness=0,
                                            borderwidth=0, height=1, width=1)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(scroll_area, orient="vertical", command=canvas.yview)
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        canvas.configure(yscrollcommand=scrollbar.set)
        form = ttk.Frame(canvas, style="Hub.TFrame")
        form.columnconfigure(0, weight=1)
        form_window = canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(form_window, width=event.width))
        self.template_rows = []
        for row, template in enumerate(TEMPLATES):
            frame = ttk.Frame(form, style="Hub.TFrame")
            frame.grid(row=row, column=0, sticky="ew", pady=2)
            radio = ttk.Radiobutton(frame, text=template.title, value=template.key, variable=self.template)
            radio.pack(anchor="w")
            if not template.available:
                radio.configure(state="disabled")
            ttk.Label(frame, text=template.description, style="Muted.TLabel", wraplength=620).pack(anchor="w", padx=24)
            self.template_rows.append((template, frame))
        row = len(TEMPLATES)
        ttk.Separator(form).grid(row=row, column=0, sticky="ew", pady=10)
        ttk.Label(form, text="Project name").grid(row=row+1, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.name).grid(row=row+2, column=0, sticky="ew", pady=(4, 10))
        ttk.Label(form, text="Projects directory").grid(row=row+3, column=0, sticky="w")
        path = ttk.Frame(form)
        path.grid(row=row+4, column=0, sticky="ew", pady=4)
        ttk.Entry(path, textvariable=self.location).pack(side="left", fill="x", expand=True)
        ttk.Button(path, text="Browse…", command=lambda: self.choose_directory(self.location)).pack(side="left", padx=(8, 0))
        footer = ttk.Frame(page, style="Hub.TFrame")
        footer.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(footer, text="Scroll to view all templates and project fields.", style="Muted.TLabel").pack(side="left")
        self.create_button = ttk.Button(footer, text="Create & open editor", style="Primary.TButton", command=self.create_project)
        self.create_button.pack(side="right")
        def filter_templates(*_args):
            query = self.template_filter.get().strip().casefold()
            visible = []
            for template, frame in self.template_rows:
                words = (template.title + " " + template.description + " " + template.key).casefold()
                if all(word in words for word in query.split()):
                    frame.grid()
                    if template.available:
                        visible.append(template.key)
                else:
                    frame.grid_remove()
            if self.template.get() not in visible:
                self.template.set(visible[0] if visible else "")
            self.template_count.set(f"{len(visible)} of {len(TEMPLATES)} templates")
            canvas.yview_moveto(0)
        self.template_filter.trace_add("write", filter_templates)


        def wheel(event):
            if getattr(event, "num", None) == 4:
                units = -1
            elif getattr(event, "num", None) == 5:
                units = 1
            else:
                delta = event.delta
                units = -max(1, abs(delta) // 120) if delta > 0 else max(1, abs(delta) // 120) if delta < 0 else 0
            if units:
                canvas.yview_scroll(units, "units")
            return "break"

        def reveal(event):
            # Tabbing to an off-screen entry or radio brings it into view.
            widget = event.widget
            height = form.winfo_height()
            viewport = canvas.winfo_height()
            if height <= viewport:
                return
            top = widget.winfo_rooty() - form.winfo_rooty()
            bottom = top + widget.winfo_height()
            offset = canvas.canvasy(0)
            if top < offset:
                canvas.yview_moveto(max(0, top - 4) / height)
            elif bottom > offset + viewport:
                canvas.yview_moveto(max(0, bottom - viewport + 4) / height)

        def bind_form(widget):
            # Bind only this page's widgets, never the global Tk event table.
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, wheel, add="+")
            widget.bind("<FocusIn>", reveal, add="+")
            for child in widget.winfo_children():
                bind_form(child)

        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind(sequence, wheel, add="+")
        bind_form(form)

    def draw_settings(self):
        page = self.pages["settings"]
        ttk.Label(page, text="Engine settings", style="Heading.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(page, text="Built engine directory").grid(row=1, column=0, sticky="w", pady=(20, 4))
        path = ttk.Frame(page)
        path.grid(row=2, column=0, sticky="ew")
        ttk.Entry(path, textvariable=self.build).pack(side="left", fill="x", expand=True)
        ttk.Button(path, text="Browse…", command=lambda: self.choose_directory(self.build)).pack(side="left", padx=(8, 0))
        ttk.Label(page, text="Renderer").grid(row=3, column=0, sticky="w", pady=(16, 4))
        ttk.Combobox(page, textvariable=self.renderer, values=("auto", "metal", "vulkan", "opengl", "d3d12"), state="readonly").grid(row=4, column=0, sticky="w")
        ttk.Label(page, text="Opening projects never downloads dependencies or starts a build.", style="Muted.TLabel", wraplength=600).grid(row=5, column=0, sticky="w", pady=20)
        if self.recent.warning:
            ttk.Button(page, text="Recover recent list", command=self.recover_recent).grid(row=6, column=0, sticky="w")

    def recover_recent(self):
        if not self.recent.warning:
            self.status.set("Recent list is healthy.")
            return
        if not messagebox.askyesno("Recover recent projects",
                                  "Keep a backup of the damaged list and start a new list? Project files are unaffected.",
                                  parent=self.parent):
            return
        try:
            backup = self.recent.recover()
            self.refresh()
            self.status.set(f"Recovered recent list. Backup: {backup}")
        except (OSError, ValueError) as error:
            self.status.set(str(error))

    def choose_directory(self, variable):
        value = filedialog.askdirectory(parent=self.parent)
        if value:
            variable.set(value)

    def refresh(self):
        previous = self.selected()
        self.tree.delete(*self.tree.get_children())
        self.recent_rows.clear()
        self.recent_states.clear()
        query = self.search.get().strip().casefold()
        for i, value in enumerate(self.recent.paths):
            p = Path(value)
            try:
                descriptor(p)
                state = "Available"
            except (OSError, ValueError):
                state = "Missing"
            if query and query not in (p.parent.name + " " + str(p) + " " + state).casefold():
                continue
            key = str(i)
            self.recent_rows[key] = value
            self.recent_states[key] = state
            self.tree.insert("", "end", iid=key, values=(p.parent.name, str(p.parent), state))
            if previous == value:
                self.tree.selection_set(key)
                self.tree.focus(key)
        self.update_project_actions()

    def update_project_actions(self):
        selected = self.tree.selection()
        key = selected[0] if selected else None
        available = self.recent_states.get(key) == "Available"
        active = self.process is not None or self.future is not None
        for button in (self.open_button, self.tools_button):
            button.configure(state="normal" if available and not active else "disabled")
        self.remove_button.configure(state="normal" if key in self.recent_rows else "disabled")
        count = len(self.recent_rows)
        summary = f"{count} of {len(self.recent.paths)} recent projects"
        if key in self.recent_rows:
            summary += " · " + self.recent_states[key]
        elif not count:
            summary += " · No matching projects"
        self.project_summary.set(summary)

    def focus_first_result(self):
        items = self.tree.get_children()
        if items:
            self.tree.selection_set(items[0])
            self.tree.focus(items[0])
            self.tree.focus_set()
            self.update_project_actions()
        return "break"

    def open_clicked(self, event):
        row = self.tree.identify_row(event.y)
        if row and self.recent_states.get(row) == "Available":
            self.tree.selection_set(row)
            self.open_selected()
        return "break"

    def selected(self):
        items = self.tree.selection()
        return self.recent_rows.get(items[0]) if items else None

    def browse(self):
        path = filedialog.askopenfilename(parent=self.parent, filetypes=[("Kairo project", "*.kproject")])
        if path:
            self.open_project(path)

    def open_selected(self):
        value = self.selected()
        if value:
            self.open_project(value)
        else:
            self.status.set("Select an available project first.")

    def open_workbench_selected(self):
        value = self.selected()
        if value:
            self.open_workbench(value)
        else:
            self.status.set("Select a project to open its tools.")

    def remove_selected(self):
        value = self.selected()
        if value:
            try:
                self.recent.remove(value)
                self.refresh()
                self.status.set("Removed from recents; project files are unchanged.")
            except (OSError, ValueError) as error:
                self.status.set(str(error))

    def open_lan_workbench(self):
        if self.process is not None or self.future is not None:
            self.status.set("Another project tool or creation is already active.")
            return
        try:
            from kairo_lan_workbench import binaries
            binaries(self.build.get())
            renderer = self.renderer.get()
            if renderer not in ("auto", "metal", "vulkan"):
                raise ValueError("Trusted LAN requires Vulkan or Metal")
            script = self.root / "scripts/kairo_lan_workbench.py"
            if not script.is_file():
                raise ValueError("Multiplayer workbench missing")
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen(
                [sys.executable, "-B", str(script.resolve()), "--build", str(Path(self.build.get()).resolve()),
                 "--renderer", renderer], cwd=self.root, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = "Trusted LAN Workbench"
            self.status.set("Trusted LAN workbench running.")
            self.update_project_actions()
            self.after(100, self.poll_project_tool)
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open LAN Workbench: {error}")

    def open_multiplayer_workbench(self):
        if self.process is not None or self.future is not None:
            self.status.set("Another project tool or creation is already active.")
            return
        try:
            from kairo_multiplayer_workbench import binaries
            binaries(self.build.get())
            renderer = self.renderer.get()
            if renderer not in ("auto", "metal", "vulkan"):
                raise ValueError("Local multiplayer requires Vulkan or Metal")
            script = self.root / "scripts/kairo_multiplayer_workbench.py"
            if not script.is_file():
                raise ValueError("Multiplayer workbench missing")
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen(
                [sys.executable, "-B", str(script.resolve()), "--build", str(Path(self.build.get()).resolve()),
                 "--renderer", renderer], cwd=self.root, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = "Local Multiplayer Workbench"
            self.status.set("Local multiplayer workbench running.")
            self.update_project_actions()
            self.after(100, self.poll_project_tool)
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open Multiplayer Workbench: {error}")

    def open_survival_workbench(self):
        if self.process is not None or self.future is not None:
            self.status.set("Another project tool or creation is already active.")
            return
        try:
            from kairo_survival_workbench import binary
            binary(self.build.get(), "surface")
            binary(self.build.get(), "caves")
            script = self.root / "scripts/kairo_survival_workbench.py"
            if not script.is_file():
                raise ValueError("Survival workbench missing")
            renderer = self.renderer.get()
            if renderer not in ("auto", "vulkan", "metal"):
                raise ValueError("Survival requires Vulkan or Metal")
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen(
                [sys.executable, "-B", str(script.resolve()), "--build", str(Path(self.build.get()).resolve()),
                 "--renderer", renderer], cwd=self.root, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = "Survival Workbench"
            self.status.set("Survival workbench running.")
            self.update_project_actions()
            self.after(100, self.poll_project_tool)
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open Survival Workbench: {error}")

    def open_racing_workbench(self):
        if self.process is not None or self.future is not None:
            self.status.set("Another project tool or creation is already active.")
            return
        try:
            from kairo_racing_workbench import binary
            binary(self.build.get())
            script = self.root / "scripts/kairo_racing_workbench.py"
            if not script.is_file():
                raise ValueError("Racing workbench missing")
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen(
                [sys.executable, "-B", str(script.resolve()), "--build", str(Path(self.build.get()).resolve()),
                 "--renderer", self.renderer.get()], cwd=self.root, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = "Racing Workbench"
            self.status.set("Racing workbench running.")
            self.update_project_actions()
            self.after(100, self.poll_project_tool)
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open Racing Workbench: {error}")

    def open_lab_workbench(self):
        if self.process is not None or self.future is not None:
            self.status.set("Another project tool or creation is already active.")
            return
        try:
            from kairo_lab_workbench import binary
            binary(self.build.get())
            script = self.root / "scripts/kairo_lab_workbench.py"
            if not script.is_file():
                raise ValueError("Specialized workbench missing")
            renderer = self.renderer.get()
            if renderer not in ("auto", "vulkan", "metal"):
                raise ValueError("Strategy and story require Vulkan or Metal; select a compatible renderer.")
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen(
                [sys.executable, "-B", str(script.resolve()), "--build", str(Path(self.build.get()).resolve()),
                 "--renderer", renderer], cwd=self.root, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = "Specialized Project Workbench"
            self.status.set("Strategy, story and defense workbench running.")
            self.update_project_actions()
            self.after(100, self.poll_project_tool)
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open strategy and story workbench: {error}")

    def open_game_installer(self):
        if self.process is not None or self.future is not None:
            self.status.set("Another project tool or creation is already active.")
            return
        script = self.root / "scripts/kairo_game_installer.py"
        try:
            if not script.is_file():
                raise ValueError("Game installer script missing")
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen([sys.executable, "-B", str(script.resolve())],
                                            cwd=self.root, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = "Game installer"
            self.status.set("Game installer running.")
            self.update_project_actions()
            self.after(100, self.poll_project_tool)
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open game installer: {error}")

    def open_project(self, path):
        self.launch_project(path, editor_command, "Editor")

    def open_workbench(self, path):
        self.launch_project(path, workbench_command, "Project Workbench")

    def launch_project(self, path, resolve_command, label):
        # One project tool at a time from this Hub prevents competing edits.
        if self.process is not None or self.future is not None:
            self.status.set("A project tool or project creation is already active.")
            return
        try:
            project = descriptor(path)
            command = resolve_command(project, self.build.get(), self.renderer.get(), self.root)
            self.log = tempfile.TemporaryFile(mode="w+b")
            self.process = subprocess.Popen(command, cwd=project.parent, stdout=self.log, stderr=subprocess.STDOUT)
            self.process_label = label
            self.update_project_actions()
        except (OSError, ValueError) as error:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.status.set(f"Cannot open {label}: {error}")
            return
        try:
            self.recent.touch(project)
            self.refresh()
            self.status.set(f"{label} running · {project.parent.name}")
        except (OSError, ValueError) as error:
            self.status.set(f"{label} running; recent list was not saved: {error}")
        self.show("recent")
        self.after(100, self.poll_project_tool)

    def poll_project_tool(self):
        code = self.process.poll()
        if code is None:
            self.after(100, self.poll_project_tool)
            return
        self.log.seek(0, 2)
        self.log.seek(max(0, self.log.tell() - 4096))
        output = self.log.read(4096).decode("utf-8", errors="replace").strip()
        self.log.close()
        self.log = self.process = None
        label, self.process_label = self.process_label, None
        self.status.set(f"{label} closed." if code == 0 else f"{label} failed ({code}): {output[-500:]}")
        self.update_project_actions()

    def create_project(self):
        if self.future is not None or self.process is not None:
            self.status.set("A project tool or project creation is already active.")
            return
        self.create_button.configure(state="disabled")
        self.status.set("Creating project…")
        # Tk state is read before submission. The worker performs only file I/O.
        self.future = self.worker.submit(create, self.template.get(), self.name.get(), self.location.get(), self.root)
        self.update_project_actions()
        self.after(60, self.poll_create)

    def poll_create(self):
        if not self.future.done():
            self.after(60, self.poll_create)
            return
        future, self.future = self.future, None
        self.create_button.configure(state="normal")
        self.update_project_actions()
        try:
            project = future.result()
        except (OSError, ValueError) as error:
            self.status.set(f"Cannot create project: {error}")
            return
        # Preserve newly created projects in recents even if Editor is missing.
        try:
            self.recent.touch(project)
            self.refresh()
        except (OSError, ValueError) as error:
            self.status.set(f"Created {project}; recents unavailable: {error}")
        self.open_project(project)

    def close(self):
        if self.future is not None:
            self.status.set("Project creation is active; close after it finishes.")
            return
        self.worker.shutdown(wait=False)
        if self.log is not None:
            self.log.close()  # Child has its own handle; do not kill the project tool.
        self.parent.destroy()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=ROOT / "build/game-clang")
    parser.add_argument("--recent", type=Path, default=default_recent_path())
    parser.add_argument("--renderer", choices=("auto", "metal", "vulkan", "opengl", "d3d12"), default="auto")
    args = parser.parse_args(argv)
    window = tk.Tk()
    window.title("Kairo Studio")
    window.configure(background=BG)
    window.geometry("1024x760")
    window.minsize(850, 690)
    Hub(window, args.build, args.recent, renderer=args.renderer)
    window.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
