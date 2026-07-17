"""tkinter desktop interface for PDF Workflow Assistant.

This module owns every visible GUI control: scan settings, the Summary panel,
the Report tab, the File Structure tab, context menus, and popup dialogs. It
delegates long-running work to ``workflow.run_qa`` and ``page_equalizer`` on
background threads, then updates tkinter widgets from the main thread.
"""

from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
import os
import sys
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .config import FILENAME_PRESETS, FilenamePreset, load_custom_presets, preset_names, save_custom_presets
from .formatting import format_file_size
from .filename_validator import DEFAULT_FILENAME_PATTERN, validate_filename_pattern
from .features import ENABLE_NAME_CHECKS
from .models import (
    QA_MODE_DEEP,
    QA_MODE_FAST,
    QA_MODE_STANDARD,
    QA_MODES,
    PHOTO_EXTENSIONS,
    PdfInspection,
    QaResult,
    QaSummary,
    SkippedFile,
)
from .page_size import (
    STANDARD_PAGE_SIZES,
    STANDARD_SCANNER_BED_LABEL,
    PageSize,
    load_custom_page_sizes,
    save_custom_page_sizes,
)
from .page_equalizer import equalize_pdf_tree, preview_equalization
from .pdf_metadata import read_pdf_metadata
from .project_profiles import HERRON_PROFILE, PROJECT_PROFILES
from .preferences import APP_VERSION, AppPreferences, ProjectPreset, load_preferences, load_project_presets, save_preferences, save_project_presets
from .scanner import find_non_pdf_files, find_pdf_files
from .workflow import QaScanCancelled, run_qa, summarize


class PdfWorkflowApp(tk.Tk):
    """Desktop GUI for running the PDF workflow QA checks."""

    def __init__(self) -> None:
        super().__init__()

        # App window setup: title, saved size/position, minimum usable size, and icon.
        self.preferences = load_preferences()
        self.title(f"PDF Workflow Assistant {APP_VERSION}")
        self.geometry(self.preferences.geometry)
        self.minsize(920, 600)
        icon_path = _resource_path("assets/app_icon.png")
        self.state("zoomed")

        if icon_path.exists():
            self._app_icon = tk.PhotoImage(file=icon_path)
            self.iconphoto(True, self._app_icon)

        # Tkinter variables are the live values behind entries, dropdowns, labels,
        # counters, and progress widgets. Changing one updates the matching widget.
        self.qa_target = tk.StringVar()
        self.filename_pattern = tk.StringVar(value=self.preferences.filename_pattern)
        self.filename_preset = tk.StringVar(value=self.preferences.filename_preset)
        self.standard_page_size = tk.StringVar(value=self.preferences.page_size)
        self.project_profile = tk.StringVar(value=self.preferences.project_profile)
        self.qa_mode = tk.StringVar(value=self.preferences.qa_mode)
        self.status_text = tk.StringVar(value="Choose a supported file or folder to begin.")
        self.progress_text = tk.StringVar(value="")
        self.current_file_text = tk.StringVar(value="")
        self.progress_value = tk.DoubleVar(value=0)
        self.max_pages_per_pdf = tk.StringVar(value=str(self.preferences.max_pages))
        self.report_filter = tk.StringVar(value="All files")
        self.document_total_text = tk.StringVar(value="0")
        self.map_total_text = tk.StringVar(value="0")
        self.photo_total_text = tk.StringVar(value="0")

        # Background scan state. The worker thread sends messages through
        # result_queue so tkinter widgets are only updated on the main UI thread.
        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.cancel_event = threading.Event()

        # Result lookup tables connect visible Treeview rows back to source files
        # and PdfInspection objects for right-click menus, details windows, filters,
        # and the File Structure tab.
        self.inspections_by_row: dict[str, PdfInspection] = {}
        self.latest_inspections: list[PdfInspection] = []
        self.latest_skipped_files: list[SkippedFile] = []
        self.summary_actions: dict[str, tuple[str, str]] = {}
        self.results_drag_anchor: str | None = None
        self.row_paths: dict[str, Path] = {}
        self.row_kinds: dict[str, str] = {}
        self.all_result_rows: list[str] = []
        self.structure_paths: dict[str, Path] = {}
        self.structure_kinds: dict[str, str] = {}
        self.structure_inspections: dict[str, PdfInspection] = {}
        self.activity_messages: list[str] = []

        # Saved user-created settings loaded before the controls are built.
        self.project_presets = load_project_presets()
        self.custom_presets = load_custom_presets()
        self.all_presets = [*FILENAME_PRESETS, *self.custom_presets]
        self.custom_page_sizes = load_custom_page_sizes()

        self._configure_styles()
        self._build_menu()
        self._build_layout()
        self.protocol("WM_DELETE_WINDOW", self._close_app)

    def _configure_styles(self) -> None:
        """Define shared colors/fonts used by labels, panels, tables, and progress."""
        style = ttk.Style(self)
        style.theme_use("clam")

        # General app surfaces: the main background is light gray; framed panels
        # such as Summary/Report use white so the controls read as separate areas.
        style.configure("TFrame", background="#f5f7fb")
        style.configure("Panel.TFrame", background="#ffffff", relief="solid", borderwidth=1)
        style.configure("InlinePanel.TFrame", background="#ffffff", relief="flat", borderwidth=0)

        # Text styles: title, normal labels, summary headings, and large totals.
        style.configure("TLabel", background="#f5f7fb", font=("Segoe UI", 10))
        style.configure("Panel.TLabel", background="#ffffff")
        style.configure("Title.TLabel", background="#f5f7fb", font=("Segoe UI", 18, "bold"))
        style.configure("Summary.TLabel", background="#ffffff", font=("Segoe UI", 10, "bold"))
        style.configure("ReportTotal.TLabel", background="#ffffff", font=("Segoe UI", 14, "bold"))
        style.configure("ReportTotalCaption.TLabel", background="#ffffff", foreground="#4b5563", font=("Segoe UI", 9))
        style.configure("TButton", font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))

        # Table styles used by Summary, Report, File Structure, and detail windows.
        style.configure("Treeview", rowheight=28, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

        # Main QA progress bar: this is the green bar next to Run QA Check.
        style.configure(
            "Green.Horizontal.TProgressbar",
            troughcolor="#e5e7eb",
            background="#16a34a",
            lightcolor="#16a34a",
            darkcolor="#15803d",
        )
        style.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", "#111827")])

    def _build_menu(self) -> None:
        """Build the top toolbar/menu row."""
        menu_bar = tk.Menu(self)

        # Options menu: page-size settings and PDF page equalization tools live here.
        options_menu = tk.Menu(menu_bar, tearoff=False)

        # Filename/client-name checks are future functionality. The menu is hidden
        # in this release unless ENABLE_NAME_CHECKS is turned on in features.py.
        if ENABLE_NAME_CHECKS:
            naming_rules_menu = tk.Menu(options_menu, tearoff=False)
            naming_rules_menu.add_command(label="Make a New Rule", command=self._open_new_rule_dialog)
            naming_rules_menu.add_command(label="Delete Selected Custom Rule", command=self._delete_current_rule)
            options_menu.add_cascade(label="File Naming Rules", menu=naming_rules_menu)
        options_menu.add_command(label="Page Sizes", command=self._open_page_sizes_dialog)
        options_menu.add_separator()
        options_menu.add_command(label="Equalize PDF Pages", command=self._equalize_pdf_pages)

        # Project Presets menu: hidden while name/profile checks are disabled.
        project_menu = tk.Menu(menu_bar, tearoff=False)
        self.project_menu = project_menu
        project_menu.add_command(label="Save Current Settings as Preset", command=self._save_project_preset)
        project_menu.add_command(label="Manage Project Presets", command=self._manage_project_presets)
        project_menu.add_separator()
        for preset in self.project_presets:
            project_menu.add_command(label=preset.name, command=lambda item=preset: self._apply_saved_project_preset(item))

        # View menu: currently toggles the activity log at the bottom of the app.
        view_menu = tk.Menu(menu_bar, tearoff=False)
        view_menu.add_command(label="Toggle Activity Log", command=self._toggle_activity_log)
        menu_bar.add_cascade(label="Options", menu=options_menu)
        if ENABLE_NAME_CHECKS:
            menu_bar.add_cascade(label="Project Presets", menu=project_menu)
        menu_bar.add_cascade(label="View", menu=view_menu)
        menu_bar.add_command(label=f"About {APP_VERSION}", command=lambda: messagebox.showinfo("About", f"PDF Workflow Assistant\nVersion {APP_VERSION}"))
        self.configure(menu=menu_bar)

    def _build_layout(self) -> None:
        """Create every visible section in the main application window."""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # Header section: app title and one-line purpose text at the top.
        header = ttk.Frame(self, padding=(18, 10, 18, 4))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        ttk.Label(header, text="PDF Workflow Assistant", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Validate project folders, classify scans and photos, and review exceptions.",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        # Controls panel: all settings the user chooses before starting QA.
        controls = ttk.Frame(self, style="Panel.TFrame", padding=10)
        controls.grid(row=1, column=0, sticky="ew", padx=18, pady=(8, 12))
        controls.columnconfigure(1, weight=1)

        # File or Folder selector: text box plus small buttons for choosing input.
        ttk.Label(controls, text="File or folder", style="Panel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(controls, textvariable=self.qa_target).grid(row=0, column=1, sticky="ew")
        target_actions = ttk.Frame(controls, style="InlinePanel.TFrame")
        target_actions.grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Button(target_actions, text="Folder", width=5, command=self._choose_project_folder).grid(row=0, column=0, padx=(0, 4))
        ttk.Button(target_actions, text="File", width=5, command=self._choose_pdf_file).grid(row=0, column=1, padx=(4, 0
                                                                                                                    ))
        

        # Count Pages Larger Than dropdown: controls which PDF pages become Maps.
        ttk.Label(controls, text="Count Pages Larger Than:", style="Panel.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        self.page_size_menu = ttk.Combobox(
            controls,
            textvariable=self.standard_page_size,
            values=self._page_size_names(),
            state="readonly"
        )
        self.page_size_menu.grid(row=2, column=1, sticky="w", pady=(10, 0))

        # QA mode dropdown: trades speed for OCR/detail depth.
        ttk.Label(controls, text="QA mode", style="Panel.TLabel").grid(row=3, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        qa_mode_menu = ttk.Combobox(
            controls,
            textvariable=self.qa_mode,
            values=QA_MODES,
            state="readonly",
        )
        qa_mode_menu.grid(row=3, column=1, sticky="w", pady=(10, 0))

        # Project profile dropdown: future customer-specific behavior. Hidden in
        # the current release when name/profile checking is disabled.
        profile_label = ttk.Label(controls, text="Project profile", style="Panel.TLabel")
        profile_label.grid(row=4, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        profile_menu = ttk.Combobox(
            controls,
            textvariable=self.project_profile,
            values=PROJECT_PROFILES,
            state="readonly",
        )
        profile_menu.grid(row=4, column=1, sticky="ew", pady=(10, 0))
        profile_menu.bind("<<ComboboxSelected>>", self._apply_project_profile)

        # Filename preset dropdown: future filename-rule selector. Hidden in this
        # release, but retained so the feature can be re-enabled later.
        preset_label = ttk.Label(controls, text="Filename preset", style="Panel.TLabel")
        preset_label.grid(row=5, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        preset_menu = ttk.Combobox(
            controls,
            textvariable=self.filename_preset,
            values=[preset.name for preset in self.all_presets],
            state="readonly",
        )
        self.preset_menu = preset_menu
        preset_menu.grid(row=5, column=1, sticky="ew", pady=(10, 0))
        preset_menu.bind("<<ComboboxSelected>>", self._apply_filename_preset)

        # Filename rule text box: future regex rule editor. Hidden with the preset
        # controls while filename checks are disabled.
        rule_label = ttk.Label(controls, text="Filename rule", style="Panel.TLabel")
        rule_label.grid(row=6, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        rule_entry = ttk.Entry(controls, textvariable=self.filename_pattern)
        rule_entry.grid(row=6, column=1, sticky="ew", pady=(10, 0))

        if not ENABLE_NAME_CHECKS:
            for widget in (profile_label, profile_menu, preset_label, preset_menu, rule_label, rule_entry):
                widget.grid_remove()

        # Maximum pages per PDF field: used for warnings and the equalization tool.
        ttk.Label(controls, text="Maximum pages per PDF", style="Panel.TLabel").grid(row=7, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        ttk.Spinbox(controls, from_=1, to=100000, textvariable=self.max_pages_per_pdf, width=12).grid(row=7, column=1, sticky="w", pady=(10, 0))

        # Run/Cancel/Progress row: starts QA, cancels after the current file, and
        # shows the green progress bar plus the current file text.
        scan_actions = ttk.Frame(controls, style="InlinePanel.TFrame")
        scan_actions.grid(row=8, column=1, sticky="ew", pady=(12, 0))
        scan_actions.columnconfigure(2, weight=1)

        self.run_button = ttk.Button(scan_actions, text="Run QA Check", style="Accent.TButton", command=self._start_scan)
        self.run_button.grid(row=0, column=0, sticky="w", ipadx=28)
        self.cancel_button = ttk.Button(scan_actions, text="Cancel", command=self._cancel_scan, state="disabled")
        self.cancel_button.grid(row=0, column=1, sticky="w", padx=(8, 12))
        self.progress_bar = ttk.Progressbar(scan_actions, variable=self.progress_value, maximum=100, mode="determinate", length=220, style="Green.Horizontal.TProgressbar")
        self.progress_bar.grid(row=0, column=2, sticky="ew")
        ttk.Label(scan_actions, textvariable=self.progress_text, style="Panel.TLabel").grid(row=0, column=3, padx=(8, 0), sticky="e")
        ttk.Label(scan_actions, textvariable=self.current_file_text, style="Panel.TLabel").grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(4, 0)
        )

        # Body section: left Summary panel plus right tabbed results area.
        body = ttk.Frame(self, padding=(18, 0, 18, 12))
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # Summary panel: compact totals and clickable warning categories.
        summary_panel = ttk.Frame(body, style="Panel.TFrame", padding=14)
        summary_panel.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        summary_panel.columnconfigure(0, weight=1)
        summary_panel.rowconfigure(1, weight=1)

        ttk.Label(summary_panel, text="Summary", style="Summary.TLabel").grid(row=0, column=0, sticky="w")
        self.summary_table = ttk.Treeview(summary_panel, columns=("metric", "value"), show="headings", height=11)
        self.summary_table.heading("metric", text="Metric")
        self.summary_table.heading("value", text="Value")
        self.summary_table.column("metric", width=170, minwidth=140)
        self.summary_table.column("value", width=90, minwidth=70, anchor="e")
        self.summary_table.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.summary_table.bind("<Double-1>", self._show_summary_details_from_double_click)
        self.summary_table.bind("<Button-3>", self._show_summary_context_menu)
        self.summary_context_menu = tk.Menu(self, tearoff=False)
        self.summary_context_menu.add_command(label="View Files", command=self._view_selected_summary_files)

        # Results panel: contains the Report tab and File Structure tab.
        results_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        results_panel.grid(row=0, column=1, sticky="nsew")
        results_panel.columnconfigure(0, weight=1)
        results_panel.rowconfigure(0, weight=1)

        results_notebook = ttk.Notebook(results_panel)
        results_notebook.grid(row=0, column=0, sticky="nsew")
        self.results_notebook = results_notebook

        # Report tab: Excel-friendly table with production counts and QA flags.
        report_tab = ttk.Frame(results_notebook, style="InlinePanel.TFrame", padding=8)
        report_tab.columnconfigure(0, weight=1)
        report_tab.rowconfigure(1, weight=1)
        results_notebook.add(report_tab, text="Report")

        # File Structure tab: manager-friendly folder/file tree.
        structure_tab = ttk.Frame(results_notebook, style="InlinePanel.TFrame", padding=8)
        structure_tab.columnconfigure(0, weight=1)
        structure_tab.rowconfigure(1, weight=1)
        results_notebook.add(structure_tab, text="File Structure")

        # Report filter row: filters visible rows without changing scan data.
        report_header = ttk.Frame(report_tab, style="InlinePanel.TFrame")
        report_header.grid(row=0, column=0, sticky="ew")
        report_header.columnconfigure(0, weight=1)
        ttk.Label(report_header, text="Report", style="Summary.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(report_header, text="Show", style="Panel.TLabel").grid(row=0, column=1, padx=(8, 6))
        filter_menu = ttk.Combobox(report_header, textvariable=self.report_filter, state="readonly", width=20,
            values=("All files", "PDFs", "Photos", "Photo backs", "Files with warnings", "Large scans", "Non-OCR files"))
        filter_menu.grid(row=0, column=2, sticky="e")
        filter_menu.bind("<<ComboboxSelected>>", self._apply_report_filter)

        # Report table columns. The first six columns are the copy/paste-friendly
        # production counts used for Excel: File Name, Documents, Maps, Photos,
        # Photo Backs, and Total.
        columns = (
            "file_name",
            "documents",
            "maps",
            "photos",
            "photo_backs",
            "total",
            "folder",
            "cropped",
            "largest_page",
            "name_valid",
            "dup_name",
            "dup_content",
            "searchable",
            "without_text",
            "profile_warnings",
            "over_limit",
        )
        self.results_table_columns = columns
        self.report_copy_columns = columns[:6]
        self.results_table = ttk.Treeview(report_tab, columns=columns, show="headings", selectmode="extended")

        # Hide inactive future name-check columns in the packaged release.
        if not ENABLE_NAME_CHECKS:
            self.results_table.configure(displaycolumns=tuple(column for column in columns if column not in {"name_valid", "dup_name", "profile_warnings"}))
        headings = {
            "file_name": "File Name",
            "documents": "Documents",
            "maps": "Maps",
            "photos": "Photos",
            "photo_backs": "Photo Backs",
            "total": "Total",
            "folder": "Folder",
            "cropped": "Cropped",
            "largest_page": "Largest Page",
            "name_valid": "Name OK",
            "dup_name": "Dup Name",
            "dup_content": "Dup Content",
            "searchable": "Searchable",
            "without_text": "No Text Pages",
            "profile_warnings": "Profile Warnings",
            "over_limit": "Over Page Limit",
        }
        widths = {
            "file_name": 240,
            "documents": 85,
            "maps": 70,
            "photos": 70,
            "photo_backs": 90,
            "total": 70,
            "folder": 120,
            "cropped": 80,
            "largest_page": 120,
            "name_valid": 80,
            "dup_name": 85,
            "dup_content": 100,
            "searchable": 90,
            "without_text": 130,
            "profile_warnings": 180,
            "over_limit": 105,
        }
        for column in columns:
            self.results_table.heading(column, text=headings[column], command=lambda name=column: self._sort_report(name))
            self.results_table.column(
                column,
                width=widths[column],
                minwidth=60,
                stretch=column in {"file_name", "profile_warnings"},
                anchor="e" if column in {"documents", "maps", "photos", "photo_backs", "total"} else "w",
            )

        # Report table scrolling, row colors, mouse drag selection, right-click
        # menu, double-click Details, and Ctrl+C copy behavior.
        y_scroll = ttk.Scrollbar(report_tab, orient="vertical", command=self.results_table.yview)
        x_scroll = ttk.Scrollbar(report_tab, orient="horizontal", command=self.results_table.xview)
        self.results_table.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.results_table.tag_configure("warning", background="#fff4ce")
        self.results_table.tag_configure("error", background="#fde7e9")
        self.results_table.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.results_table.bind("<ButtonPress-1>", self._start_results_drag_selection)
        self.results_table.bind("<B1-Motion>", self._drag_select_results_rows)
        self.results_table.bind("<Button-3>", self._show_results_context_menu)
        self.results_table.bind("<Double-1>", self._show_details_from_double_click)
        self.results_table.bind("<Control-c>", self._copy_selected_results_to_clipboard)
        y_scroll.grid(row=1, column=1, sticky="ns", pady=(10, 0))
        x_scroll.grid(row=2, column=0, sticky="ew")

        # Totals bar beneath the Report table: prominent Documents/Maps/Photos.
        totals_bar = ttk.Frame(report_tab, style="InlinePanel.TFrame", padding=(4, 10, 4, 2))
        totals_bar.grid(row=3, column=0, sticky="ew")
        for column in range(3):
            totals_bar.columnconfigure(column, weight=1)
        self._build_report_total(totals_bar, 0, "Documents", self.document_total_text)
        self._build_report_total(totals_bar, 1, "Maps", self.map_total_text)
        self._build_report_total(totals_bar, 2, "Photos", self.photo_total_text)

        self.results_context_menu = tk.Menu(self, tearoff=False)
        self.results_context_menu.add_command(label="See Details", command=self._view_selected_details)
        self.results_context_menu.add_command(label="Open File", command=self._open_selected_file)
        self.results_context_menu.add_command(label="Open Containing Folder", command=self._open_selected_folder)
        self.results_context_menu.add_command(label="Copy Report Columns", command=self._copy_selected_results_to_clipboard)

        # Build the File Structure tab after the Report tab so it can share the
        # same source-path and details-window helper methods.
        self._build_structure_tab(structure_tab)

        # Status bar and optional activity log at the bottom of the app.
        status_bar = ttk.Frame(self, padding=(18, 0, 18, 14))
        status_bar.grid(row=3, column=0, sticky="ew")
        status_bar.columnconfigure(0, weight=1)
        ttk.Label(status_bar, textvariable=self.status_text).grid(row=0, column=0, sticky="w")
        self.activity_frame = ttk.Frame(self, padding=(18, 0, 18, 10))
        self.activity_text = tk.Text(self.activity_frame, height=5, wrap="word", state="disabled", font=("Consolas", 9))
        self.activity_text.pack(fill="both", expand=True)

    def _choose_project_folder(self) -> None:
        """Folder button: choose a project folder to scan recursively."""
        folder = filedialog.askdirectory(title="Choose folder")
        if folder:
            self.qa_target.set(folder)

    def _build_report_total(self, parent: ttk.Frame, column: int, caption: str, variable: tk.StringVar) -> None:
        """Create one large total in the Documents/Maps/Photos bar."""
        group = ttk.Frame(parent, style="InlinePanel.TFrame")
        group.grid(row=0, column=column, sticky="ew", padx=8)
        ttk.Label(group, text=caption, style="ReportTotalCaption.TLabel").pack()
        ttk.Label(group, textvariable=variable, style="ReportTotal.TLabel").pack()

    def _build_structure_tab(self, parent: ttk.Frame) -> None:
        """File Structure tab: manager-friendly folder tree and right-click menu."""
        # Header row: tab title plus buttons for expanding/collapsing the tree.
        header = ttk.Frame(parent, style="InlinePanel.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Project Structure", style="Summary.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(header, text="Expand All", command=lambda: self._set_structure_open(True)).grid(row=0, column=1, padx=(8, 4))
        ttk.Button(header, text="Collapse All", command=lambda: self._set_structure_open(False)).grid(row=0, column=2, padx=(4, 0))

        # Main structure tree: #0 is the folder/file name column; the extra
        # columns show file type, rolled-up counts, and warning text.
        columns = ("type", "counts", "warnings")
        self.structure_tree = ttk.Treeview(parent, columns=columns, show="tree headings", selectmode="browse")
        self.structure_tree.heading("#0", text="Name")
        self.structure_tree.heading("type", text="Type")
        self.structure_tree.heading("counts", text="Counts")
        self.structure_tree.heading("warnings", text="Warnings")
        self.structure_tree.column("#0", width=420, minwidth=220, stretch=True)
        self.structure_tree.column("type", width=110, minwidth=90)
        self.structure_tree.column("counts", width=230, minwidth=150)
        self.structure_tree.column("warnings", width=140, minwidth=100)
        self.structure_tree.tag_configure("warning", background="#fff4ce")
        self.structure_tree.tag_configure("error", background="#fde7e9")
        self.structure_tree.bind("<Button-3>", self._show_structure_context_menu)

        # Tree scrollbars: managers may review large nested folder structures.
        y_scroll = ttk.Scrollbar(parent, orient="vertical", command=self.structure_tree.yview)
        x_scroll = ttk.Scrollbar(parent, orient="horizontal", command=self.structure_tree.xview)
        self.structure_tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.structure_tree.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        y_scroll.grid(row=1, column=1, sticky="ns", pady=(10, 0))
        x_scroll.grid(row=2, column=0, sticky="ew")

        # File Structure right-click menu. Menu items are enabled/disabled based
        # on whether the clicked row is a folder, file, or PDF with details.
        self.structure_context_menu = tk.Menu(self, tearoff=False)
        self.structure_context_menu.add_command(label="See Details", command=self._view_selected_structure_details)
        self.structure_context_menu.add_command(label="Open", command=self._open_selected_structure_path)
        self.structure_context_menu.add_command(label="Open Containing Folder", command=self._open_selected_structure_folder)
        self.structure_context_menu.add_command(label="Copy Name", command=self._copy_selected_structure_name)

    def _choose_pdf_file(self) -> None:
        """File button: choose one PDF or photo file instead of a whole folder."""
        file_path = filedialog.askopenfilename(
            title="Choose PDF or photo file",
            filetypes=[("Supported files", "*.pdf *.img *.jpg *.jpeg *.png *.tif *.tiff *.bmp *.gif *.webp *.heic *.heif *.dng *.cr2 *.cr3 *.nef *.arw"), ("All files", "*.*")],
        )
        if file_path:
            self.qa_target.set(file_path)

    def _apply_filename_preset(self, _event: tk.Event) -> None:
        """Filename preset dropdown: copy the selected regex into the rule box."""
        selected_name = self.filename_preset.get()
        for preset in self.all_presets:
            if preset.name == selected_name:
                self.filename_pattern.set(preset.pattern)
                return

    def _apply_project_profile(self, _event: tk.Event) -> None:
        """Project profile dropdown: apply linked defaults for known projects."""
        if self.project_profile.get() == HERRON_PROFILE:
            self._select_filename_preset("Herron Project")

    def _select_filename_preset(self, preset_name: str) -> None:
        """Programmatically select a filename preset by name."""
        for preset in self.all_presets:
            if preset.name == preset_name:
                self.filename_preset.set(preset.name)
                self.filename_pattern.set(preset.pattern)
                return

    def _open_new_rule_dialog(self) -> None:
        """Options > File Naming Rules > Make a New Rule."""
        RuleBuilderDialog(self, self._save_new_rule)

    def _open_page_sizes_dialog(self) -> None:
        """Options > Page Sizes."""
        PageSizesDialog(self)

    def _page_size_names(self) -> list[str]:
        """Return built-in and custom page-size preset names for the dropdown."""
        return [*STANDARD_PAGE_SIZES.keys(), *sorted(self.custom_page_sizes.keys())]

    def _refresh_page_sizes(self, select_name: str | None = None) -> None:
        """Reload custom page sizes after the Page Sizes dialog saves/deletes one."""
        self.custom_page_sizes = load_custom_page_sizes()
        self.page_size_menu.configure(values=self._page_size_names())
        if select_name:
            self.standard_page_size.set(select_name)

    def _save_new_rule(self, preset_name: str, pattern: str) -> None:
        """Persist a custom filename rule created in RuleBuilderDialog."""
        existing_names = preset_names(self.all_presets)
        if preset_name.lower() in existing_names:
            messagebox.showerror("Duplicate rule name", "A rule with that name already exists.")
            return

        self.custom_presets.append(FilenamePreset(preset_name, pattern))
        save_custom_presets(self.custom_presets)
        self._refresh_presets(select_name=preset_name)
        self.filename_pattern.set(pattern)
        messagebox.showinfo("Rule saved", f"Saved filename rule:\n{preset_name}")

    def _delete_current_rule(self) -> None:
        """Options > File Naming Rules > Delete Selected Custom Rule."""
        selected_name = self.filename_preset.get()
        built_in_names = preset_names(FILENAME_PRESETS)
        if selected_name.lower() in built_in_names:
            messagebox.showerror("Built-in rule", "Built-in filename rules cannot be deleted.")
            return

        matching = [preset for preset in self.custom_presets if preset.name == selected_name]
        if not matching:
            messagebox.showerror("Custom rule not selected", "Choose a saved custom rule before deleting.")
            return

        confirmed = messagebox.askyesno("Delete filename rule", f"Delete this saved rule?\n\n{selected_name}")
        if not confirmed:
            return

        self.custom_presets = [preset for preset in self.custom_presets if preset.name != selected_name]
        save_custom_presets(self.custom_presets)
        self._refresh_presets(select_name=FILENAME_PRESETS[0].name)
        self.filename_pattern.set(FILENAME_PRESETS[0].pattern)

    def _refresh_presets(self, select_name: str) -> None:
        """Refresh filename preset dropdown after custom rules change."""
        self.all_presets = [*FILENAME_PRESETS, *self.custom_presets]
        self.preset_menu.configure(values=[preset.name for preset in self.all_presets])
        self.filename_preset.set(select_name)

    def _start_scan(self) -> None:
        """Run QA Check button: validate settings, confirm, then start scanning."""
        target_text = self.qa_target.get().strip()
        if not target_text:
            # Blank Path("") resolves to the current working directory, which
            # could accidentally scan the app/project folder. Treat an empty
            # File or folder box as "nothing selected" and do not start QA.
            self.status_text.set("Choose a file or folder before running QA.")
            return

        target_path = Path(target_text).expanduser()
        filename_pattern = self.filename_pattern.get().strip()
        standard_page_size = self.standard_page_size.get()
        project_profile = self.project_profile.get()
        qa_mode = self.qa_mode.get()

        # Validate numeric page limit before any filesystem work begins.
        try:
            max_pages_per_pdf = int(self.max_pages_per_pdf.get())
        except ValueError:
            messagebox.showerror("Invalid page limit", "Maximum pages per PDF must be a whole number.")
            return
        if max_pages_per_pdf < 1:
            messagebox.showerror("Invalid page limit", "Maximum pages per PDF must be at least 1.")
            return

        # Validate scan target and hidden filename-rule state.
        if not target_path.exists():
            messagebox.showerror("Invalid target", "Choose an existing PDF file or folder before running the QA check.")
            return
        if target_path.is_file() and target_path.suffix.lower() not in {".pdf", *PHOTO_EXTENSIONS}:
            messagebox.showerror("Invalid file", "Choose a supported PDF or photo file, or a folder containing them.")
            return
        if not filename_pattern:
            messagebox.showerror("Invalid filename rule", "The filename rule cannot be blank.")
            return

        # Pre-scan review dialog: shows discovered counts and the chosen options
        # before the user commits to running a potentially long scan.
        pdf_count = len(find_pdf_files(target_path))
        other_paths = find_non_pdf_files(target_path)
        photo_count = sum(path.suffix.lower() in PHOTO_EXTENSIONS for path in other_paths)
        skipped_count = len(other_paths) - photo_count
        name_settings = (
            f"Project profile: {project_profile}\nFilename preset: {self.filename_preset.get()}\n"
            if ENABLE_NAME_CHECKS else ""
        )
        confirmed = messagebox.askyesno(
            "Review QA settings",
            f"Target: {target_path}\n\n{name_settings}"
            f"Large-page threshold: {standard_page_size}\nMaximum PDF pages: {max_pages_per_pdf:,}\n"
            f"QA mode: {qa_mode}\n\n{_qa_mode_description(qa_mode)}\n\n"
            f"Found: {pdf_count:,} PDFs, {photo_count:,} photos, {skipped_count:,} other files\n\nRun this QA check?",
        )
        if not confirmed:
            return

        # Prepare the UI for a background scan.
        self._save_current_preferences()
        self._log_activity(f"Started QA: {target_path}")

        self._clear_results()
        self.cancel_event.clear()
        self.run_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.status_text.set("Scanning PDFs...")
        self.progress_value.set(0)
        self.progress_text.set("0%")
        self.current_file_text.set("Preparing scan...")

        # Run the scan on a background thread so the tkinter event loop remains
        # responsive while large folders are being inspected.
        thread = threading.Thread(
            target=self._scan_worker,
            args=(target_path, filename_pattern, standard_page_size, project_profile, max_pages_per_pdf, qa_mode),
            daemon=True,
        )
        thread.start()
        self.after(100, self._poll_result_queue)

    def _cancel_scan(self) -> None:
        """Cancel button: request cancellation after the current file completes."""
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status_text.set("Cancelling after the current file finishes...")

    def _scan_worker(
        self,
        target_path: Path,
        filename_pattern: str,
        standard_page_size: str,
        project_profile: str,
        max_pages_per_pdf: int,
        qa_mode: str,
    ) -> None:
        """Background worker: performs the slow scan away from the tkinter thread."""
        try:
            def progress_callback(current: int, total: int, path: Path) -> None:
                # Worker threads should not touch widgets directly. They send
                # progress messages to the queue for _poll_result_queue to handle.
                self.result_queue.put(("progress", (current, total, path.name)))

            qa_result = run_qa(
                target_path,
                filename_pattern,
                standard_page_size,
                progress_callback,
                project_profile,
                self.cancel_event.is_set,
                max_pages_per_pdf,
                ENABLE_NAME_CHECKS,
                qa_mode,
            )
            summary = summarize(qa_result)
        except QaScanCancelled as exc:
            partial = exc.result or QaResult([], [])
            self.result_queue.put(("cancelled", (partial, summarize(partial))))
            return
        except Exception as exc:
            self.result_queue.put(("error", exc))
            return

        self.result_queue.put(("success", (qa_result, summary)))

    def _poll_result_queue(self) -> None:
        """Main-thread queue reader: updates progress, errors, and final results."""
        try:
            status, payload = self.result_queue.get_nowait()
        except queue.Empty:
            self.after(100, self._poll_result_queue)
            return

        # Progress message: update the green progress bar and current file label.
        if status == "progress":
            current, total, file_name = payload
            percent = (current / total * 100) if total else 100
            self.progress_value.set(percent)
            self.progress_text.set(f"{percent:.0f}%")
            self.current_file_text.set(f"Scanning {current:,} of {total:,}: {file_name}")
            self.after(100, self._poll_result_queue)
            return

        self.run_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")

        # Cancelled scan: keep and display partial results.
        if status == "cancelled":
            qa_result, summary = payload
            self._show_results(qa_result, summary)
            self.status_text.set("Scan cancelled. Partial results are shown.")
            self.progress_text.set("")
            self.progress_value.set(0)
            self.current_file_text.set("")
            self._log_activity(f"Scan cancelled; retained {summary.total_pdfs:,} completed PDF rows.")
            return

        # Failed scan: show the exception message without crashing the app.
        if status == "error":
            messagebox.showerror("QA check failed", str(payload))
            self.status_text.set("Scan failed.")
            self.progress_text.set("")
            self.progress_value.set(0)
            self.current_file_text.set("")
            return

        # Successful scan: populate Summary, Report, File Structure, totals, and
        # the completion message.
        qa_result, summary = payload
        self._show_results(qa_result, summary)
        self.progress_value.set(100)
        self.progress_text.set("100%")
        self.current_file_text.set("")
        self.status_text.set("Scan complete. Results are shown in the app.")
        warnings = sum(1 for inspection in qa_result.inspections if _inspection_has_warning(inspection))
        self._log_activity(f"Scan complete: {summary.total_pdfs:,} PDFs, {summary.total_photos:,} photos, {warnings:,} warnings.")
        messagebox.showinfo(
            "QA check complete",
            f"{summary.total_pdfs:,} PDFs reviewed\n{summary.total_photos:,} photos\n{summary.total_photo_backs:,} photo backs\n"
            f"{warnings:,} warning flags\n\nResults are shown in the app.",
        )

    def _clear_results(self) -> None:
        """Clear Summary, Report, File Structure, and lookup tables before a scan."""
        for item_id in self.results_table.get_children():
            self.results_table.delete(item_id)
        for item_id in self.summary_table.get_children():
            self.summary_table.delete(item_id)
        self.inspections_by_row.clear()
        self.summary_actions.clear()
        self.latest_inspections = []
        self.latest_skipped_files = []
        self.document_total_text.set("0")
        self.map_total_text.set("0")
        self.photo_total_text.set("0")
        self.row_paths.clear()
        self.row_kinds.clear()
        self.all_result_rows.clear()
        for item_id in self.structure_tree.get_children():
            self.structure_tree.delete(item_id)
        self.structure_paths.clear()
        self.structure_kinds.clear()
        self.structure_inspections.clear()

    def _show_results(self, qa_result: QaResult, summary: QaSummary) -> None:
        """Populate all visible result views after a scan finishes."""
        self.latest_inspections = qa_result.inspections
        self.latest_skipped_files = qa_result.skipped_files

        # Totals shown in both Summary and the prominent report totals bar.
        document_total = sum(_regular_document_pages(inspection) for inspection in qa_result.inspections) + summary.total_photo_backs
        map_total = sum(inspection.large_format_pages for inspection in qa_result.inspections)
        photo_total = summary.total_photos
        self.document_total_text.set(f"{document_total:,}")
        self.map_total_text.set(f"{map_total:,}")
        self.photo_total_text.set(f"{photo_total:,}")

        # Summary table rows. Rows with action keys can be double-clicked or
        # right-clicked to open a detail list.
        self._add_summary_row("Total PDFs", f"{summary.total_pdfs:,}")
        self._add_summary_row("Total Pages", f"{summary.total_pages:,}")
        self._add_summary_row("Documents", f"{document_total:,}")
        self._add_summary_row("Maps", f"{map_total:,}")
        self._add_summary_row("Photos", f"{photo_total:,}")
        self._add_summary_row("Photo Backs", f"{summary.total_photo_backs:,}")
        self._add_summary_row("Total File Size", format_file_size(summary.total_file_size_bytes))
        self._add_summary_row("QA Mode", self.qa_mode.get())
        files_with_warnings = sum(1 for inspection in qa_result.inspections if _inspection_has_warning(inspection))
        self._add_summary_row("Files with Warnings", f"{files_with_warnings:,}", "all_warnings")
        self._add_summary_row("Files Over Page Limit", f"{summary.files_over_page_limit:,}", "over_page_limit")
        self._add_summary_row("Files with Large Pages", f"{summary.files_with_large_pages:,}", "large_pages")
        self._add_summary_row("Files With Non-OCR", f"{summary.files_with_non_ocr_pages:,}", "non_ocr")
        if ENABLE_NAME_CHECKS:
            self._add_summary_row("Invalid Names", f"{summary.invalid_filenames:,}", "invalid_names")
        if ENABLE_NAME_CHECKS:
            self._add_summary_row("Duplicate Names", f"{summary.duplicate_filenames:,}", "duplicate_names")
        self._add_summary_row("Duplicate Contents", f"{summary.duplicate_contents:,}", "duplicate_contents")
        self._add_summary_row("Skipped Non-PDF Files", f"{summary.skipped_non_pdf_files:,}", "skipped_non_pdf")
        if ENABLE_NAME_CHECKS:
            self._add_summary_row("Profile Warnings", f"{summary.files_with_profile_warnings:,}", "profile_warnings")

        # Report tab PDF rows: one row per inspected PDF.
        for inspection in qa_result.inspections:
            documents = _regular_document_pages(inspection)
            maps = inspection.large_format_pages
            photos = 0
            photo_backs = 0
            item_id = self.results_table.insert(
                "",
                "end",
                values=(
                    inspection.file_name,
                    documents,
                    maps,
                    photos,
                    photo_backs,
                    documents + maps + photos,
                    inspection.folder,
                    inspection.cropped_pages,
                    inspection.largest_page_size_label,
                    _format_bool(inspection.filename_valid),
                    _format_bool(inspection.duplicate_name),
                    _format_bool(inspection.duplicate_content),
                    _format_searchable_text(inspection),
                    inspection.non_ocr_page_numbers_label,
                    inspection.project_profile_issues_label,
                    _format_bool(inspection.exceeds_page_limit),
                ),
                tags=("error",) if not inspection.can_open else (("warning",) if _inspection_has_warning(inspection) else ()),
            )
            self.inspections_by_row[item_id] = inspection
            self.row_paths[item_id] = inspection.file_path
            self.row_kinds[item_id] = "pdf"
            self.all_result_rows.append(item_id)

        # Report tab photo rows: photo backs count as Documents, front images
        # count as Photos, and both appear in the same Excel-friendly table.
        for photo in qa_result.photo_files:
            documents = 1 if photo.is_back else 0
            photos = 0 if photo.is_back else 1
            photo_backs = 1 if photo.is_back else 0
            item_id = self.results_table.insert(
                "",
                "end",
                values=(
                    photo.file_name,
                    documents,
                    0,
                    photos,
                    photo_backs,
                    documents + photos,
                    photo.folder,
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ),
            )
            self.row_paths[item_id] = photo.file_path
            self.row_kinds[item_id] = "photo_back" if photo.is_back else "photo"
            self.all_result_rows.append(item_id)

        self._populate_file_structure(qa_result)

    def _populate_file_structure(self, qa_result: QaResult) -> None:
        """Fill the File Structure tab with folders, files, counts, and warnings."""
        entries = self._file_structure_entries(qa_result)
        root_path = self._file_structure_root_path(qa_result)
        folder_nodes: dict[Path, str] = {}
        folder_counts: dict[Path, list[int]] = {}
        folder_warning_counts: dict[Path, int] = {}
        child_positions: dict[Path, tuple[int, int]] = _structure_child_positions(entries, root_path)

        def add_folder_counts(folder_path: Path, documents: int, maps: int, photos: int, has_warning: bool) -> None:
            """Accumulate child file counts into each ancestor folder."""
            counts = folder_counts.setdefault(folder_path, [0, 0, 0])
            counts[0] += documents
            counts[1] += maps
            counts[2] += photos
            if has_warning:
                folder_warning_counts[folder_path] = folder_warning_counts.get(folder_path, 0) + 1

        # First pass: calculate rolled-up folder counts before inserting rows.
        for entry in entries:
            for folder_path in _ancestor_folders(entry["path"], root_path):
                add_folder_counts(
                    folder_path,
                    int(entry["documents"]),
                    int(entry["maps"]),
                    int(entry["photos"]),
                    bool(entry["warnings"]),
                )

        # Root folder row at the top of the tree.
        root_id = self.structure_tree.insert(
            "",
            "end",
            text=_structure_row_label(root_path, root_path, "folder", _folder_display_name(root_path), child_positions),
            values=("Folder", "", ""),
            open=True,
        )
        self.structure_paths[root_id] = root_path
        self.structure_kinds[root_id] = "folder"
        folder_nodes[root_path] = root_id

        def ensure_folder(folder_path: Path) -> str:
            """Insert a folder row and any missing parent folder rows."""
            folder_path = folder_path.resolve()
            if folder_path in folder_nodes:
                return folder_nodes[folder_path]
            try:
                folder_path.relative_to(root_path)
                parent_path = folder_path.parent
            except ValueError:
                parent_path = root_path

            parent_id = ensure_folder(parent_path)
            item_id = self.structure_tree.insert(
                parent_id,
                "end",
                text=_structure_row_label(folder_path, root_path, "folder", _folder_display_name(folder_path), child_positions),
                values=("Folder", "", ""),
                open=True,
            )
            self.structure_paths[item_id] = folder_path
            self.structure_kinds[item_id] = "folder"
            folder_nodes[folder_path] = item_id
            return item_id

        # File rows: PDFs, photos, photo backs, and skipped non-PDF files.
        for entry in entries:
            parent_id = ensure_folder(entry["path"].parent)
            tags = ("warning",) if entry["warnings"] else ()
            if entry["kind"] == "pdf" and entry["inspection"] is not None and not entry["inspection"].can_open:
                tags = ("error",)
            item_id = self.structure_tree.insert(
                parent_id,
                "end",
                text=_structure_row_label(entry["path"], root_path, str(entry["kind"]), entry["path"].name, child_positions),
                values=(
                    entry["type"],
                    _structure_count_label(int(entry["documents"]), int(entry["maps"]), int(entry["photos"])),
                    "; ".join(str(message) for message in entry["warnings"]),
                ),
                tags=tags,
            )
            self.structure_paths[item_id] = entry["path"]
            self.structure_kinds[item_id] = str(entry["kind"])
            if entry["inspection"] is not None:
                self.structure_inspections[item_id] = entry["inspection"]

        # Final pass: write rolled-up counts/warning counts onto folder rows.
        for folder_path, item_id in folder_nodes.items():
            documents, maps, photos = folder_counts.get(folder_path, [0, 0, 0])
            warning_count = folder_warning_counts.get(folder_path, 0)
            self.structure_tree.item(
                item_id,
                values=("Folder", _structure_count_label(documents, maps, photos), _structure_warning_count_label(warning_count)),
                tags=("warning",) if warning_count else (),
            )

    def _file_structure_entries(self, qa_result: QaResult) -> list[dict[str, object]]:
        """Convert QA result objects into normalized rows for the structure tree."""
        entries: list[dict[str, object]] = []

        # PDFs can carry document/map counts and warnings.
        for inspection in qa_result.inspections:
            entries.append({
                "path": inspection.file_path.resolve(),
                "kind": "pdf",
                "type": "PDF",
                "documents": _regular_document_pages(inspection),
                "maps": inspection.large_format_pages,
                "photos": 0,
                "warnings": _release_warning_messages(inspection),
                "inspection": inspection,
            })

        # Photos and photo backs use filename rules from PhotoFile.is_back.
        for photo in qa_result.photo_files:
            entries.append({
                "path": photo.file_path.resolve(),
                "kind": "photo_back" if photo.is_back else "photo",
                "type": "Photo Back" if photo.is_back else "Photo",
                "documents": 1 if photo.is_back else 0,
                "maps": 0,
                "photos": 0 if photo.is_back else 1,
                "warnings": [],
                "inspection": None,
            })

        # Skipped files are included so managers can spot unexpected content.
        for skipped_file in qa_result.skipped_files:
            entries.append({
                "path": skipped_file.file_path.resolve(),
                "kind": "other",
                "type": skipped_file.extension,
                "documents": 0,
                "maps": 0,
                "photos": 0,
                "warnings": ["Skipped non-PDF file"],
                "inspection": None,
            })

        return sorted(entries, key=lambda entry: str(entry["path"]).lower())

    def _file_structure_root_path(self, qa_result: QaResult) -> Path:
        """Choose the root folder label for the File Structure tab."""
        target_path = Path(self.qa_target.get()).expanduser()
        if target_path.exists():
            target_path = target_path.resolve()
            return target_path if target_path.is_dir() else target_path.parent
        if qa_result.inspections:
            return qa_result.inspections[0].root_path.resolve()
        if qa_result.photo_files:
            return qa_result.photo_files[0].root_path.resolve()
        if qa_result.skipped_files:
            return qa_result.skipped_files[0].root_path.resolve()
        return Path.cwd()

    def _add_summary_row(self, metric: str, value: str, action_key: str | None = None) -> None:
        """Insert one Summary row and optionally register a detail action."""
        item_id = self.summary_table.insert("", "end", values=(metric, value))
        if action_key:
            self.summary_actions[item_id] = (action_key, metric)

    def _show_summary_context_menu(self, event: tk.Event) -> None:
        """Summary right-click menu: enables View Files only for actionable rows."""
        row_id = self.summary_table.identify_row(event.y)
        if not row_id:
            return

        self.summary_table.selection_set(row_id)
        self.summary_table.focus(row_id)
        state = "normal" if row_id in self.summary_actions else "disabled"
        self.summary_context_menu.entryconfigure("View Files", state=state)
        self.summary_context_menu.tk_popup(event.x_root, event.y_root)

    def _show_summary_details_from_double_click(self, event: tk.Event) -> None:
        """Summary double-click: open detail list for clickable metrics."""
        row_id = self.summary_table.identify_row(event.y)
        if not row_id or row_id not in self.summary_actions:
            return

        self.summary_table.selection_set(row_id)
        self.summary_table.focus(row_id)
        self._view_selected_summary_files()

    def _view_selected_summary_files(self) -> None:
        """Open the Summary detail popup for the currently selected metric row."""
        selected_rows = self.summary_table.selection()
        if not selected_rows:
            return

        action = self.summary_actions.get(selected_rows[0])
        if action is None:
            return

        action_key, title = action
        rows = self._summary_detail_rows(action_key)
        SummaryFilesWindow(self, title, rows)

    def _summary_detail_rows(self, action_key: str) -> list[tuple[str, str, str, Path]]:
        """Build file/detail rows for Summary popups."""
        rows: list[tuple[str, str, str, Path]] = []
        if action_key == "skipped_non_pdf":
            return [
                (item.file_name, item.folder, f"{item.extension} - skipped because it is not a PDF", item.file_path)
                for item in self.latest_skipped_files
            ]

        for inspection in self.latest_inspections:
            detail = _summary_detail_for_inspection(action_key, inspection)
            if detail:
                rows.append((inspection.file_name, inspection.folder, detail, inspection.file_path))
        return rows

    def _start_results_drag_selection(self, event: tk.Event) -> None:
        """Report table mouse-down: start selecting rows by dragging."""
        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            self.results_drag_anchor = None
            return

        self.results_drag_anchor = row_id
        self.results_table.selection_set(row_id)
        self.results_table.focus(row_id)

    def _drag_select_results_rows(self, event: tk.Event) -> str:
        """Report table drag: select every row between the anchor and cursor."""
        if not self.results_drag_anchor:
            return "break"

        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            return "break"

        row_ids = list(self.results_table.get_children())
        try:
            start = row_ids.index(self.results_drag_anchor)
            end = row_ids.index(row_id)
        except ValueError:
            return "break"

        if start > end:
            start, end = end, start
        self.results_table.selection_set(row_ids[start : end + 1])
        return "break"

    def _show_results_context_menu(self, event: tk.Event) -> None:
        """Report right-click menu: Details, Open File, Open Folder, Copy."""
        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            return

        if row_id not in self.results_table.selection():
            self.results_table.selection_set(row_id)
        self.results_table.focus(row_id)
        self.results_context_menu.tk_popup(event.x_root, event.y_root)

    def _show_details_from_double_click(self, event: tk.Event) -> None:
        """Report double-click: open PDF Details for the selected PDF row."""
        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            return

        self.results_table.selection_set(row_id)
        self.results_table.focus(row_id)
        self._view_selected_details()

    def _view_selected_details(self) -> None:
        """Report menu action: open details for selected PDF row."""
        selected_rows = self.results_table.selection()
        if not selected_rows:
            return

        inspection = self.inspections_by_row.get(selected_rows[0])
        if inspection is None:
            messagebox.showerror("Metadata unavailable", "The selected row is no longer available.")
            return

        self._open_metadata_window(inspection)

    def _open_metadata_window(self, inspection: PdfInspection) -> None:
        """Create the PDF Details window used by Report and File Structure rows."""
        try:
            metadata_rows = read_pdf_metadata(inspection.file_path)
        except Exception as exc:
            messagebox.showerror("Metadata unavailable", f"Could not read metadata for:\n{inspection.file_path}\n\n{exc}")
            return

        MetadataWindow(self, inspection, metadata_rows)

    def _copy_selected_results_to_clipboard(self, _event: tk.Event | None = None) -> str:
        """Copy selected Report rows' first production-count columns for Excel."""
        selected_rows = self.results_table.selection()
        if not selected_rows:
            selected_rows = self.results_table.get_children()
        if not selected_rows:
            return "break"

        headings = [
            self.results_table.heading(column).get("text", column)
            for column in self.report_copy_columns
        ]
        copy_indexes = [self.results_table_columns.index(column) for column in self.report_copy_columns]
        lines = ["\t".join(str(value) for value in headings)]
        for row_id in selected_rows:
            values = self.results_table.item(row_id, "values")
            report_values = [values[index] for index in copy_indexes]
            lines.append("\t".join(str(value) for value in report_values))

        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.status_text.set(f"Copied {len(selected_rows):,} report rows to the clipboard.")
        return "break"

    def _apply_report_filter(self, _event: tk.Event | None = None) -> None:
        """Report Show dropdown: hide rows that do not match the selected filter."""
        selected_filter = self.report_filter.get()
        for row_id in self.all_result_rows:
            self.results_table.detach(row_id)
        for row_id in self.all_result_rows:
            values = self.results_table.item(row_id, "values")
            kind = self.row_kinds.get(row_id, "")
            inspection = self.inspections_by_row.get(row_id)
            matches = (
                selected_filter == "All files"
                or (selected_filter == "PDFs" and kind == "pdf")
                or (selected_filter == "Photos" and kind == "photo")
                or (selected_filter == "Photo backs" and kind == "photo_back")
                or (selected_filter == "Files with warnings" and inspection is not None and _inspection_has_warning(inspection))
                or (selected_filter == "Large scans" and bool(values[2]))
                or (
                    selected_filter == "Non-OCR files"
                    and inspection is not None
                    and (inspection.pages_without_text > 0 or inspection.searchable_text is False)
                )
            )
            if matches:
                self.results_table.move(row_id, "", "end")
        self.status_text.set(f"Showing {len(self.results_table.get_children()):,} of {len(self.all_result_rows):,} report rows.")

    def _sort_report(self, column: str) -> None:
        """Report column heading click: sort currently visible rows."""
        rows = list(self.results_table.get_children())
        index = self.results_table_columns.index(column)

        def key(row_id: str):
            value = self.results_table.item(row_id, "values")[index]
            try:
                return (0, float(value))
            except (TypeError, ValueError):
                return (1, str(value).lower())

        descending = getattr(self, "_sort_state", (None, False))[0] == column and not getattr(self, "_sort_state", (None, False))[1]
        for position, row_id in enumerate(sorted(rows, key=key, reverse=descending)):
            self.results_table.move(row_id, "", position)
        self._sort_state = (column, descending)

    def _selected_source_path(self) -> Path | None:
        """Return the source path for the selected Report row."""
        selected = self.results_table.selection()
        return self.row_paths.get(selected[0]) if selected else None

    def _open_selected_file(self) -> None:
        """Report right-click Open File."""
        path = self._selected_source_path()
        if path:
            os.startfile(path)

    def _open_selected_folder(self) -> None:
        """Report right-click Open Containing Folder."""
        path = self._selected_source_path()
        if path:
            os.startfile(path.parent)

    def _show_structure_context_menu(self, event: tk.Event) -> None:
        """File Structure right-click menu: configure actions for the clicked row."""
        row_id = self.structure_tree.identify_row(event.y)
        if not row_id:
            return

        self.structure_tree.selection_set(row_id)
        self.structure_tree.focus(row_id)
        path = self.structure_paths.get(row_id)
        kind = self.structure_kinds.get(row_id)
        has_path = path is not None and path.exists()
        open_label = "Open Folder" if kind == "folder" else "Open File"

        self.structure_context_menu.entryconfigure(0, state="normal" if row_id in self.structure_inspections else "disabled")
        self.structure_context_menu.entryconfigure(1, label=open_label, state="normal" if has_path else "disabled")
        self.structure_context_menu.entryconfigure(2, state="normal" if has_path else "disabled")
        self.structure_context_menu.entryconfigure(3, state="normal" if path is not None else "disabled")
        self.structure_context_menu.tk_popup(event.x_root, event.y_root)

    def _selected_structure_row(self) -> str | None:
        """Return the selected File Structure row id."""
        selected = self.structure_tree.selection()
        return selected[0] if selected else None

    def _selected_structure_path(self) -> Path | None:
        """Return the source path for the selected File Structure row."""
        row_id = self._selected_structure_row()
        return self.structure_paths.get(row_id) if row_id else None

    def _view_selected_structure_details(self) -> None:
        """File Structure right-click See Details; available for PDF rows."""
        row_id = self._selected_structure_row()
        if not row_id:
            return
        inspection = self.structure_inspections.get(row_id)
        if inspection is None:
            messagebox.showerror("Metadata unavailable", "Details are only available for PDF rows.")
            return
        self._open_metadata_window(inspection)

    def _open_selected_structure_path(self) -> None:
        """File Structure right-click Open File/Open Folder."""
        path = self._selected_structure_path()
        if path and path.exists():
            os.startfile(path)

    def _open_selected_structure_folder(self) -> None:
        """File Structure right-click Open Containing Folder."""
        path = self._selected_structure_path()
        if not path or not path.exists():
            return
        os.startfile(path.parent)

    def _copy_selected_structure_name(self) -> None:
        """File Structure right-click Copy Name."""
        path = self._selected_structure_path()
        if not path:
            return
        self.clipboard_clear()
        self.clipboard_append(path.name or str(path))
        self.status_text.set("Copied selected file structure name to the clipboard.")

    def _set_structure_open(self, is_open: bool) -> None:
        """Expand All / Collapse All button handler."""
        for item_id in self.structure_tree.get_children():
            self._set_structure_item_open(item_id, is_open)

    def _set_structure_item_open(self, item_id: str, is_open: bool) -> None:
        """Recursively open or close one File Structure branch."""
        self.structure_tree.item(item_id, open=is_open)
        for child_id in self.structure_tree.get_children(item_id):
            self._set_structure_item_open(child_id, is_open)

    def _toggle_activity_log(self) -> None:
        """View > Toggle Activity Log."""
        if self.activity_frame.winfo_manager():
            self.activity_frame.grid_remove()
        else:
            self.activity_frame.grid(row=4, column=0, sticky="ew")

    def _log_activity(self, message: str) -> None:
        """Append one line to the optional activity log."""
        self.activity_messages.append(message)
        self.activity_text.configure(state="normal")
        self.activity_text.insert("end", message + "\n")
        self.activity_text.see("end")
        self.activity_text.configure(state="disabled")

    def _save_current_preferences(self) -> None:
        """Persist the current GUI settings to the user's preferences file."""
        try:
            max_pages = int(self.max_pages_per_pdf.get())
        except ValueError:
            max_pages = 500
        save_preferences(AppPreferences(
            project_profile=self.project_profile.get(),
            filename_preset=self.filename_preset.get(),
            filename_pattern=self.filename_pattern.get(),
            page_size=self.standard_page_size.get(),
            max_pages=max_pages,
            qa_mode=self.qa_mode.get(),
            geometry=self.geometry(),
        ))

    def _close_app(self) -> None:
        """Window close handler: save preferences before exiting."""
        self._save_current_preferences()
        self.destroy()

    def _save_project_preset(self) -> None:
        """Project Presets > Save Current Settings as Preset."""
        name = simpledialog.askstring("Save project preset", "Preset name:", parent=self)
        if not name:
            return
        preset = ProjectPreset(
            name.strip(),
            self.project_profile.get(),
            self.filename_preset.get(),
            self.filename_pattern.get(),
            self.standard_page_size.get(),
            int(self.max_pages_per_pdf.get()),
            self.qa_mode.get(),
        )
        self.project_presets = [item for item in self.project_presets if item.name.lower() != preset.name.lower()]
        self.project_presets.append(preset)
        save_project_presets(self.project_presets)
        self._refresh_project_preset_menu()
        self._log_activity(f"Saved project preset: {preset.name}")

    def _manage_project_presets(self) -> None:
        """Project Presets > Manage Project Presets."""
        if not self.project_presets:
            messagebox.showinfo("Project presets", "No saved project presets.")
            return
        names = "\n".join(item.name for item in self.project_presets)
        name = simpledialog.askstring("Delete project preset", f"Saved presets:\n\n{names}\n\nEnter a preset name to delete, or Cancel:", parent=self)
        if not name:
            return
        remaining = [item for item in self.project_presets if item.name.lower() != name.strip().lower()]
        if len(remaining) == len(self.project_presets):
            messagebox.showerror("Preset not found", "No saved preset has that name.")
            return
        self.project_presets = remaining
        save_project_presets(self.project_presets)
        self._refresh_project_preset_menu()

    def _refresh_project_preset_menu(self) -> None:
        """Rebuild Project Presets menu after save/delete."""
        self.project_menu.delete(3, "end")
        for preset in self.project_presets:
            self.project_menu.add_command(label=preset.name, command=lambda item=preset: self._apply_saved_project_preset(item))

    def _apply_saved_project_preset(self, preset: ProjectPreset) -> None:
        """Apply one saved project preset to the main controls."""
        self.project_profile.set(preset.project_profile)
        self.filename_preset.set(preset.filename_preset)
        self.filename_pattern.set(preset.filename_pattern)
        self.standard_page_size.set(preset.page_size)
        self.max_pages_per_pdf.set(str(preset.max_pages))
        self.qa_mode.set(preset.qa_mode)
        self.status_text.set(f"Applied project preset: {preset.name}")

    def _equalize_pdf_pages(self) -> None:
        """Options > Equalize PDF Pages: rebalance PDFs into page-limited files."""
        target_text = self.qa_target.get().strip()
        if not target_text:
            messagebox.showerror("Folder required", "Choose a folder in the main window before equalizing PDF pages.")
            self.status_text.set("Choose a folder before equalizing PDF pages.")
            return

        target = Path(target_text).expanduser()
        if not target.is_dir():
            messagebox.showerror("Folder required", "Choose a folder in the main window before equalizing PDF pages.")
            return

        try:
            max_pages = int(self.max_pages_per_pdf.get())
        except ValueError:
            messagebox.showerror("Invalid page limit", "Maximum pages per PDF must be a whole number.")
            return
        if max_pages < 1:
            messagebox.showerror("Invalid page limit", "Maximum pages per PDF must be at least 1.")
            return

        preview = preview_equalization(target, max_pages)
        if not preview.source_files:
            messagebox.showinfo("No PDFs found", "The selected folder and its subfolders do not contain any PDF files.")
            return
        if not preview.files_over_limit:
            messagebox.showinfo("Equalization not needed", f"All {preview.source_files:,} PDFs contain {max_pages:,} pages or fewer. No files were created.")
            return

        output_parent = filedialog.askdirectory(title="Choose where to create the equalized output folder")
        if not output_parent:
            return
        output_folder = Path(output_parent) / "Equalized PDFs"
        if output_folder.exists():
            messagebox.showerror(
                "Output folder already exists",
                f"Choose another location or rename this existing folder:\n\n{output_folder}",
            )
            return

        confirmed = messagebox.askyesno(
            "Equalize PDF pages",
            f"Source PDFs: {preview.source_files:,}\nSource pages: {preview.source_pages:,}\n"
            f"Files over limit: {preview.files_over_limit:,}\nExpected output PDFs: {preview.output_files:,}\n\n"
            "Each folder will be processed independently, and the output will preserve the subfolder structure. "
            "Pages remain in alphabetical file order within each folder. The original PDFs will not be changed.",
        )
        if not confirmed:
            return

        # Equalization can take time, so it uses its own modal progress window
        # and a background worker separate from the QA scan worker.
        progress_window = EqualizationProgressWindow(self)
        result_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        def worker() -> None:
            """Background equalization worker."""
            try:
                def status_callback(stage: str, path: Path) -> None:
                    result_queue.put(("progress", f"{stage}: {path.name}"))

                output_paths = equalize_pdf_tree(
                    target,
                    output_folder,
                    max_pages,
                    status_callback=status_callback,
                )
                result_queue.put(("success", output_paths))
            except Exception as exc:
                result_queue.put(("error", exc))

        threading.Thread(target=worker, daemon=True).start()
        self.after(100, self._poll_equalization_queue, result_queue, progress_window, output_folder)

    def _poll_equalization_queue(
        self,
        result_queue: queue.Queue[tuple[str, object]],
        progress_window: "EqualizationProgressWindow",
        output_folder: Path,
    ) -> None:
        """Main-thread queue reader for equalization progress and completion."""
        terminal_result: tuple[str, object] | None = None
        while True:
            try:
                status, payload = result_queue.get_nowait()
            except queue.Empty:
                break

            if status == "progress":
                progress_window.message.set(str(payload))
            else:
                terminal_result = (status, payload)

        if terminal_result is None:
            self.after(100, self._poll_equalization_queue, result_queue, progress_window, output_folder)
            return

        progress_window.close()
        status, payload = terminal_result
        if status == "error":
            messagebox.showerror("Equalization failed", str(payload))
            return

        output_paths = payload
        if not output_paths:
            messagebox.showinfo(
                "Equalization not needed",
                f"Every PDF already contains {self.max_pages_per_pdf.get()} pages or fewer. "
                "No new files were created.",
            )
            return

        messagebox.showinfo(
            "Equalization complete",
            f"Created {len(output_paths):,} PDFs in:\n\n{output_folder}\n\n"
            "An equalization_manifest.csv file records every output page's source. The original PDFs were not changed.",
        )


class EqualizationProgressWindow(tk.Toplevel):
    """Small modal activity window shown while PDFs are being inspected and written."""

    def __init__(self, parent: PdfWorkflowApp) -> None:
        super().__init__(parent)
        # This window intentionally has no close button action; cancelling
        # equalization mid-write would require a separate safe cancellation path.
        self.title("Equalizing PDF Pages")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        self.message = tk.StringVar(value="Checking PDF page counts...")

        # Modal body: message label plus indeterminate spinner.
        frame = ttk.Frame(self, padding=20)
        frame.grid(row=0, column=0, sticky="nsew")
        ttk.Label(frame, text="Please wait", font=("Segoe UI", 11, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(frame, textvariable=self.message, width=58).grid(row=1, column=0, sticky="w", pady=(8, 10))
        self.spinner = ttk.Progressbar(frame, mode="indeterminate", length=420)
        self.spinner.grid(row=2, column=0, sticky="ew")
        self.spinner.start(12)

        self.update_idletasks()
        x = parent.winfo_rootx() + max((parent.winfo_width() - self.winfo_width()) // 2, 0)
        y = parent.winfo_rooty() + max((parent.winfo_height() - self.winfo_height()) // 2, 0)
        self.geometry(f"+{x}+{y}")

    def close(self) -> None:
        """Stop the spinner and close the modal progress window."""
        self.spinner.stop()
        self.grab_release()
        self.destroy()


class RuleBuilderDialog(tk.Toplevel):
    """Dialog for creating saved filename rules without hand-writing regex."""

    TEMPLATE_PATTERNS = {
        "Date comma description: YYYY-MM-DD, Description.pdf": r"^\d{4}-\d{2}-\d{2}, [A-Za-z0-9 _-]+\.pdf$",
        "Box/File: Client_Box1_File001.pdf": r"^[A-Za-z0-9]+_Box\d+_File\d+\.pdf$",
        "Project document date: Client_Record_YYYYMMDD.pdf": r"^[A-Za-z0-9]+_[A-Za-z0-9]+_\d{8}\.pdf$",
        "Custom regex": "",
    }

    def __init__(self, parent: PdfWorkflowApp, save_callback) -> None:
        super().__init__(parent)

        # Dialog state: the callback is PdfWorkflowApp._save_new_rule.
        self.parent = parent
        self.save_callback = save_callback
        self.title("Make a New Filename Rule")
        self.geometry("640x360")
        self.minsize(560, 320)
        self.transient(parent)
        self.grab_set()

        self.rule_name = tk.StringVar()
        self.template_name = tk.StringVar(value=next(iter(self.TEMPLATE_PATTERNS)))
        self.pattern = tk.StringVar(value=self.TEMPLATE_PATTERNS[self.template_name.get()])
        self.example_text = tk.StringVar(value="Example: 2026-05-21, Client Record 001.pdf")

        self._build_layout()
        self._center_on_parent()

    def _build_layout(self) -> None:
        """Create the filename-rule form: name, template, regex, example, actions."""
        self.columnconfigure(0, weight=1)

        frame = ttk.Frame(self, padding=16)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Rule name").grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(frame, textvariable=self.rule_name).grid(row=0, column=1, sticky="ew")

        ttk.Label(frame, text="Template").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=(12, 0))
        template_menu = ttk.Combobox(
            frame,
            textvariable=self.template_name,
            values=list(self.TEMPLATE_PATTERNS),
            state="readonly",
        )
        template_menu.grid(row=1, column=1, sticky="ew", pady=(12, 0))
        template_menu.bind("<<ComboboxSelected>>", self._apply_template)

        ttk.Label(frame, text="Filename rule").grid(row=2, column=0, sticky="nw", padx=(0, 10), pady=(12, 0))
        pattern_entry = ttk.Entry(frame, textvariable=self.pattern)
        pattern_entry.grid(row=2, column=1, sticky="ew", pady=(12, 0))

        ttk.Label(frame, textvariable=self.example_text).grid(row=3, column=1, sticky="w", pady=(8, 0))

        explanation = (
            "The rule is saved as a regular expression. Templates cover common formats, "
            "and the rule field remains editable for customer-specific naming conventions."
        )
        ttk.Label(frame, text=explanation, wraplength=500).grid(row=4, column=0, columnspan=2, sticky="ew", pady=(18, 0))

        actions = ttk.Frame(frame)
        actions.grid(row=5, column=0, columnspan=2, sticky="e", pady=(24, 0))
        ttk.Button(actions, text="Cancel", command=self.destroy).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(actions, text="Save Rule", command=self._save_rule).grid(row=0, column=1)

    def _apply_template(self, _event: tk.Event) -> None:
        """Template dropdown: fill the regex box and example text."""
        selected_template = self.template_name.get()
        self.pattern.set(self.TEMPLATE_PATTERNS[selected_template])
        examples = {
            "Date comma description: YYYY-MM-DD, Description.pdf": "Example: 2026-05-21, Client Record 001.pdf",
            "Box/File: Client_Box1_File001.pdf": "Example: Client_Box1_File001.pdf",
            "Project document date: Client_Record_YYYYMMDD.pdf": "Example: Client_Record_20260521.pdf",
            "Custom regex": "Enter a custom regular expression.",
        }
        self.example_text.set(examples[selected_template])

    def _save_rule(self) -> None:
        """Save Rule button: validate name and regex before calling back to the app."""
        rule_name = self.rule_name.get().strip()
        pattern = self.pattern.get().strip()

        if not rule_name:
            messagebox.showerror("Invalid rule name", "Rule name cannot be blank.", parent=self)
            return
        if not pattern:
            messagebox.showerror("Invalid filename rule", "Filename rule cannot be blank.", parent=self)
            return

        try:
            validate_filename_pattern(pattern)
        except re.error as exc:
            messagebox.showerror("Invalid filename rule", f"The rule is not valid regex:\n{exc}", parent=self)
            return

        self.save_callback(rule_name, pattern)
        self.destroy()

    def _center_on_parent(self) -> None:
        """Position the dialog over the main app window."""
        self.update_idletasks()
        parent_x = self.parent.winfo_rootx()
        parent_y = self.parent.winfo_rooty()
        parent_width = self.parent.winfo_width()
        parent_height = self.parent.winfo_height()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent_x + max((parent_width - width) // 2, 0)
        y = parent_y + max((parent_height - height) // 2, 0)
        self.geometry(f"+{x}+{y}")


class PageSizesDialog(tk.Toplevel):
    """Manage custom regular-page-size presets."""

    def __init__(self, parent: PdfWorkflowApp) -> None:
        super().__init__(parent)

        # Dialog state: custom sizes are stored on the parent app and persisted
        # through save_custom_page_sizes().
        self.parent = parent
        self.title("Page Sizes")
        self.geometry("620x420")
        self.minsize(540, 360)
        self.transient(parent)
        self.grab_set()

        self.name = tk.StringVar()
        self.width = tk.StringVar()
        self.height = tk.StringVar()

        self._build_layout()
        self._populate_table()
        self._center_on_parent()

    def _build_layout(self) -> None:
        """Create the Page Sizes table, edit fields, and action buttons."""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        frame = ttk.Frame(self, padding=14)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        self.table = ttk.Treeview(frame, columns=("name", "width", "height"), show="headings", height=8)
        self.table.heading("name", text="Preset")
        self.table.heading("width", text="Width (in)")
        self.table.heading("height", text="Height (in)")
        self.table.column("name", width=260, minwidth=160)
        self.table.column("width", width=100, minwidth=80, anchor="e")
        self.table.column("height", width=100, minwidth=80, anchor="e")
        self.table.grid(row=0, column=0, sticky="nsew")
        self.table.bind("<<TreeviewSelect>>", self._load_selected_size)

        form = ttk.Frame(frame)
        form.grid(row=1, column=0, sticky="ew", pady=(14, 0))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)
        form.columnconfigure(5, weight=1)

        ttk.Label(form, text="Name").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(form, textvariable=self.name).grid(row=0, column=1, sticky="ew", padx=(0, 10))
        ttk.Label(form, text="Width").grid(row=0, column=2, sticky="w", padx=(0, 6))
        ttk.Entry(form, textvariable=self.width, width=10).grid(row=0, column=3, sticky="ew", padx=(0, 10))
        ttk.Label(form, text="Height").grid(row=0, column=4, sticky="w", padx=(0, 6))
        ttk.Entry(form, textvariable=self.height, width=10).grid(row=0, column=5, sticky="ew")

        actions = ttk.Frame(frame)
        actions.grid(row=2, column=0, sticky="e", pady=(14, 0))
        ttk.Button(actions, text="Save Preset", command=self._save_size).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(actions, text="Delete Preset", command=self._delete_size).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(actions, text="Close", command=self.destroy).grid(row=0, column=2)

    def _populate_table(self) -> None:
        """Refresh the table of saved custom page-size presets."""
        for item_id in self.table.get_children():
            self.table.delete(item_id)

        for name, size in {**self.parent.custom_page_sizes}.items():
            self.table.insert("", "end", values=(name, f"{size.width:.2f}", f"{size.height:.2f}"))

    def _load_selected_size(self, _event: tk.Event) -> None:
        """Selecting a table row loads it into the edit fields."""
        selected = self.table.selection()
        if not selected:
            return
        name, width, height = self.table.item(selected[0], "values")
        self.name.set(name)
        self.width.set(width)
        self.height.set(height)

    def _save_size(self) -> None:
        """Save Preset button: validate and persist one custom page size."""
        name = self.name.get().strip()
        if not name:
            messagebox.showerror("Invalid page size", "Preset name cannot be blank.", parent=self)
            return
        if name in STANDARD_PAGE_SIZES:
            messagebox.showerror("Built-in page size", "Built-in page sizes cannot be overwritten.", parent=self)
            return

        try:
            width = float(self.width.get())
            height = float(self.height.get())
        except ValueError:
            messagebox.showerror("Invalid page size", "Width and height must be numbers.", parent=self)
            return

        if width <= 0 or height <= 0:
            messagebox.showerror("Invalid page size", "Width and height must be greater than zero.", parent=self)
            return

        self.parent.custom_page_sizes[name] = PageSize(width, height)
        save_custom_page_sizes(self.parent.custom_page_sizes)
        self.parent._refresh_page_sizes(select_name=name)
        self._populate_table()

    def _delete_size(self) -> None:
        """Delete Preset button: remove one custom page-size preset."""
        name = self.name.get().strip()
        if not name or name not in self.parent.custom_page_sizes:
            messagebox.showerror("Custom preset not selected", "Choose a custom page size preset to delete.", parent=self)
            return

        confirmed = messagebox.askyesno("Delete page size", f"Delete this page size preset?\n\n{name}", parent=self)
        if not confirmed:
            return

        del self.parent.custom_page_sizes[name]
        save_custom_page_sizes(self.parent.custom_page_sizes)
        self.parent._refresh_page_sizes(select_name=STANDARD_SCANNER_BED_LABEL)
        self.name.set("")
        self.width.set("")
        self.height.set("")
        self._populate_table()

    def _center_on_parent(self) -> None:
        """Position the dialog over the main app window."""
        self.update_idletasks()
        parent_x = self.parent.winfo_rootx()
        parent_y = self.parent.winfo_rooty()
        parent_width = self.parent.winfo_width()
        parent_height = self.parent.winfo_height()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent_x + max((parent_width - width) // 2, 0)
        y = parent_y + max((parent_height - height) // 2, 0)
        self.geometry(f"+{x}+{y}")


class SummaryFilesWindow(tk.Toplevel):
    """Shows files matching a clicked summary metric."""

    def __init__(self, parent: PdfWorkflowApp, title: str, rows: list[tuple[str, str, str, Path]]) -> None:
        super().__init__(parent)

        # This popup is used by clickable Summary rows such as Files with Warnings.
        self.parent = parent
        self.title(title)
        self.geometry("760x460")
        self.minsize(620, 360)
        self.transient(parent)
        self.paths_by_row: dict[str, Path] = {}
        
        self._build_layout(title, rows)
        self._center_on_parent()

    def _build_layout(self, title: str, rows: list[tuple[str, str, str, Path]]) -> None:
        """Create the Summary detail table and right-click menu."""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = ttk.Frame(self, padding=(14, 14, 14, 8))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text=title, font=("Segoe UI", 12, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(header, text=f"{len(rows):,} matching files").grid(row=1, column=0, sticky="w", pady=(4, 0))

        frame = ttk.Frame(self, padding=(14, 0, 14, 12))
        frame.grid(row=1, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        table = ttk.Treeview(frame, columns=("file", "folder", "details"), show="headings")
        table.heading("file", text="File")
        table.heading("folder", text="Folder")
        table.heading("details", text="Details")
        table.column("file", width=220, minwidth=160)
        table.column("folder", width=140, minwidth=100)
        table.column("details", width=340, minwidth=220, stretch=True)

        for file_name, folder, detail, file_path in rows:
            row_id = table.insert("", "end", values=(file_name, folder, detail))
            self.paths_by_row[row_id] = file_path

        self.table = table
        table.bind("<Button-3>", self._show_context_menu)
        self.context_menu = tk.Menu(self, tearoff=False)
        self.context_menu.add_command(label="Open File", command=self._open_selected_file)
        self.context_menu.add_command(label="Open Containing Folder", command=self._open_selected_folder)

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        actions = ttk.Frame(self, padding=(14, 0, 14, 14))
        actions.grid(row=2, column=0, sticky="e")
        ttk.Button(actions, text="Close", command=self.destroy).grid(row=0, column=0)

    def _show_context_menu(self, event: tk.Event) -> None:
        """Summary detail right-click menu."""
        row_id = self.table.identify_row(event.y)
        if not row_id:
            return
        self.table.selection_set(row_id)
        self.table.focus(row_id)
        self.context_menu.tk_popup(event.x_root, event.y_root)

    def _selected_path(self) -> Path | None:
        """Return source path for the selected Summary detail row."""
        selected = self.table.selection()
        return self.paths_by_row.get(selected[0]) if selected else None

    def _open_selected_file(self) -> None:
        """Summary detail right-click Open File."""
        path = self._selected_path()
        if path:
            os.startfile(path)

    def _open_selected_folder(self) -> None:
        """Summary detail right-click Open Containing Folder."""
        path = self._selected_path()
        if path:
            os.startfile(path.parent)

    def _center_on_parent(self) -> None:
        """Position the popup over the main app window."""
        self.update_idletasks()
        parent_x = self.parent.winfo_rootx()
        parent_y = self.parent.winfo_rooty()
        parent_width = self.parent.winfo_width()
        parent_height = self.parent.winfo_height()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent_x + max((parent_width - width) // 2, 0)
        y = parent_y + max((parent_height - height) // 2, 0)
        self.geometry(f"+{x}+{y}")


class MetadataWindow(tk.Toplevel):
    """Read-only PDF details viewer opened from the results table."""

    def __init__(self, parent: PdfWorkflowApp, inspection: PdfInspection, metadata_rows: list[tuple[str, str]]) -> None:
        super().__init__(parent)

        # MetadataWindow is opened from Report rows and File Structure PDF rows.
        self.parent = parent
        self.title(f"PDF Details - {inspection.file_name}")
        self.geometry("760x560")
        self.minsize(620, 420)
        self.transient(parent)

        self._build_layout(inspection, metadata_rows)
        self._center_on_parent()

    def _build_layout(self, inspection: PdfInspection, metadata_rows: list[tuple[str, str]]) -> None:
        """Create the Details window with metadata and QA tabs."""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Header: filename and full source path.
        header = ttk.Frame(self, padding=(14, 14, 14, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=inspection.file_name, font=("Segoe UI", 12, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(header, text=str(inspection.file_path), wraplength=700).grid(row=1, column=0, sticky="w", pady=(4, 0))

        # Notebook tabs: raw PDF metadata and app-generated QA details.
        notebook = ttk.Notebook(self)
        notebook.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 12))

        metadata_frame = ttk.Frame(notebook, padding=10)
        qa_frame = ttk.Frame(notebook, padding=10)
        notebook.add(metadata_frame, text="Document Metadata")
        notebook.add(qa_frame, text="QA Details")

        self._build_metadata_table(metadata_frame, metadata_rows)
        self._build_qa_table(qa_frame, inspection)

        actions = ttk.Frame(self, padding=(14, 0, 14, 14))
        actions.grid(row=2, column=0, sticky="e")
        ttk.Button(actions, text="Close", command=self.destroy).grid(row=0, column=0)

    def _build_metadata_table(self, parent: ttk.Frame, rows: list[tuple[str, str]]) -> None:
        """Document Metadata tab: rows returned by pdf_metadata.read_pdf_metadata."""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        table = ttk.Treeview(parent, columns=("field", "value"), show="headings")
        table.heading("field", text="Field")
        table.heading("value", text="Value")
        table.column("field", width=180, minwidth=120)
        table.column("value", width=480, minwidth=240, stretch=True)

        for field, value in rows:
            table.insert("", "end", values=(field, value))

        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

    def _build_qa_table(self, parent: ttk.Frame, inspection: PdfInspection) -> None:
        """QA Details tab: app-calculated page counts, page sizes, OCR, warnings."""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        rows = [
            ("Page count", inspection.page_count if inspection.page_count is not None else ""),
            ("Letter pages", inspection.letter_pages),
            ("Legal pages", inspection.legal_pages),
            ("Large-format pages", inspection.large_format_pages),
            ("Large page numbers", inspection.large_page_numbers_label),
            ("Oversized pages", inspection.oversized_pages),
            ("Other page sizes", inspection.other_page_sizes),
            ("Cropped pages", inspection.cropped_pages),
            ("Largest page size", inspection.largest_page_size_label),
            ("QA mode", inspection.ocr_check_mode),
            ("OCR check status", inspection.ocr_check_status_label),
            ("Searchable text", _format_searchable_text(inspection)),
            ("Pages with text", inspection.pages_with_text),
            ("Pages without text", inspection.pages_without_text),
            ("Non-OCR page numbers", inspection.non_ocr_page_numbers_label),
        ]
        if ENABLE_NAME_CHECKS:
            rows.extend([
                ("Expected client name", inspection.expected_client_name),
                ("Client name found", _format_optional_bool(inspection.client_name_found)),
                ("Project profile issues", inspection.project_profile_issues_label),
            ])

        table = ttk.Treeview(parent, columns=("field", "value"), show="headings")
        table.heading("field", text="Field")
        table.heading("value", text="Value")
        table.column("field", width=180, minwidth=120)
        table.column("value", width=480, minwidth=240, stretch=True)

        for field, value in rows:
            table.insert("", "end", values=(field, value))

        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

    def _center_on_parent(self) -> None:
        """Position the Details window over the main app window."""
        self.update_idletasks()
        parent_x = self.parent.winfo_rootx()
        parent_y = self.parent.winfo_rooty()
        parent_width = self.parent.winfo_width()
        parent_height = self.parent.winfo_height()
        width = self.winfo_width()
        height = self.winfo_height()
        x = parent_x + max((parent_width - width) // 2, 0)
        y = parent_y + max((parent_height - height) // 2, 0)
        self.geometry(f"+{x}+{y}")


def _ancestor_folders(file_path: Path, root_path: Path) -> list[Path]:
    """Return root plus every parent folder between root_path and file_path."""
    folders = [root_path]
    try:
        relative_parent = file_path.parent.relative_to(root_path)
    except ValueError:
        return folders

    current = root_path
    for part in relative_parent.parts:
        current = current / part
        folders.append(current)
    return folders


def _structure_child_positions(entries: list[dict[str, object]], root_path: Path) -> dict[Path, tuple[int, int]]:
    """Return each File Structure node's sibling position for tree guide lines."""
    children_by_parent: dict[Path, set[Path]] = {}
    root_path = root_path.resolve()

    for entry in entries:
        file_path = entry["path"].resolve()

        # Register each folder in the path so empty intermediate folders can draw
        # the correct connector lines before file rows are inserted.
        previous_folder = root_path
        for folder_path in _ancestor_folders(file_path, root_path)[1:]:
            children_by_parent.setdefault(previous_folder, set()).add(folder_path.resolve())
            previous_folder = folder_path.resolve()

        children_by_parent.setdefault(file_path.parent.resolve(), set()).add(file_path)

    positions: dict[Path, tuple[int, int]] = {}
    for children in children_by_parent.values():
        ordered_children = sorted(children, key=lambda path: (path.is_file(), str(path).lower()))
        total = len(ordered_children)
        for index, child_path in enumerate(ordered_children):
            positions[child_path.resolve()] = (index, total)
    return positions


def _structure_row_label(
    path: Path,
    root_path: Path,
    kind: str,
    name: str,
    child_positions: dict[Path, tuple[int, int]],
) -> str:
    """Build the File Structure name text with icon and connector lines."""
    prefix = _structure_tree_prefix(path, root_path, child_positions)
    return f"{prefix}{_structure_icon(kind)} {name}"


def _structure_tree_prefix(
    path: Path,
    root_path: Path,
    child_positions: dict[Path, tuple[int, int]],
) -> str:
    """Return text guide lines such as '|', branch, and last-child markers."""
    path = path.resolve()
    root_path = root_path.resolve()
    if path == root_path:
        return ""

    try:
        relative_parent = path.parent.relative_to(root_path)
    except ValueError:
        return ""

    prefix_parts: list[str] = []
    current = root_path
    for part in relative_parent.parts:
        current = (current / part).resolve()
        index, total = child_positions.get(current, (0, 1))
        prefix_parts.append("\u2502  " if index < total - 1 else "   ")

    index, total = child_positions.get(path, (0, 1))
    connector = "\u2514\u2500 " if index == total - 1 else "\u251c\u2500 "
    return "".join(prefix_parts) + connector


def _folder_display_name(path: Path) -> str:
    """Show a readable folder name, falling back to the full path for drive roots."""
    return path.name or str(path)


def _structure_icon(kind: str) -> str:
    """Return the visual icon prefix used in the File Structure tree."""
    icons = {
        "folder": "\U0001F4C1",
        "pdf": "\U0001F4C4",
        "photo": "\U0001F5BC",
        "photo_back": "\U0001F5BC",
        "other": "\U0001F4CE",
    }
    return icons.get(kind, "\U0001F4CE")


def _structure_count_label(documents: int, maps: int, photos: int) -> str:
    """Format nonzero production counts for the File Structure Counts column."""
    parts = []
    if documents:
        parts.append(f"Docs {documents:,}")
    if maps:
        parts.append(f"Maps {maps:,}")
    if photos:
        parts.append(f"Photos {photos:,}")
    return " | ".join(parts)


def _structure_warning_count_label(warning_count: int) -> str:
    """Format a folder's rolled-up warning count for the File Structure tree."""
    if warning_count == 0:
        return ""
    if warning_count == 1:
        return "1 warning item"
    return f"{warning_count:,} warning items"


def _format_bool(value: bool) -> str:
    """Convert booleans into user-facing Yes/No text."""
    return "Yes" if value else "No"


def _resource_path(relative_path: str) -> Path:
    """Find bundled assets both when running from source and from PyInstaller."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relative_path


def _format_optional_bool(value: bool | None) -> str:
    """Convert optional booleans into Yes/No/Unknown text."""
    if value is None:
        return "Unknown"
    return _format_bool(value)


def _format_searchable_text(inspection: PdfInspection) -> str:
    """Show OCR/searchability honestly based on the selected QA mode."""
    if inspection.searchable_text is None:
        if inspection.ocr_check_mode == QA_MODE_FAST:
            return "Not checked"
        return "Unknown"
    if inspection.ocr_check_mode == QA_MODE_STANDARD and not inspection.ocr_check_complete:
        return "Likely yes" if inspection.searchable_text else "Likely no"
    return _format_bool(inspection.searchable_text)


def _qa_mode_description(qa_mode: str) -> str:
    """Pre-scan dialog help text for the selected QA mode."""
    if qa_mode == QA_MODE_FAST:
        return "Fast Count Only skips OCR and duplicate-content checks. Use it when you only need counts, page sizes, maps, photos, and page-limit warnings."
    if qa_mode == QA_MODE_STANDARD:
        return "Standard QA samples a few pages for a quick searchable-text estimate and still checks duplicate PDF content."
    if qa_mode == QA_MODE_DEEP:
        return "Deep OCR Check inspects every page for searchable text and reports exact non-OCR page numbers."
    return "Runs the selected QA checks."


def _regular_document_pages(inspection: PdfInspection) -> int:
    """Documents are PDF pages that are not classified as Maps."""
    page_count = inspection.page_count or 0
    return max(page_count - inspection.large_format_pages, 0)


def _inspection_has_warning(inspection: PdfInspection) -> bool:
    """Return whether this PDF should count toward Files with Warnings."""
    return bool(_release_warning_messages(inspection))


def _release_warning_messages(inspection: PdfInspection) -> list[str]:
    """Return actionable warnings enabled for the current release."""
    warnings: list[str] = []
    if not inspection.can_open:
        warnings.append("PDF could not be opened")
    if inspection.pages_without_text:
        warnings.append(f"Non-OCR pages: {inspection.non_ocr_page_numbers_label}")
    elif inspection.searchable_text is False:
        warnings.append("No searchable text found in sampled OCR check")
    if inspection.duplicate_content:
        warnings.append("File content matches another PDF")
    if inspection.exceeds_page_limit:
        warnings.append(f"Page count exceeds limit: {inspection.page_count:,} pages")
    if ENABLE_NAME_CHECKS:
        if not inspection.filename_valid:
            warnings.append("Filename does not match selected rule")
        if inspection.duplicate_name:
            warnings.append("Filename appears more than once")
        warnings.extend(inspection.project_profile_issues)
    return warnings


def _summary_detail_for_inspection(action_key: str, inspection: PdfInspection) -> str:
    """Return the detail text for one Summary popup row."""
    if action_key == "all_warnings":
        return "; ".join(_release_warning_messages(inspection))
    if action_key == "over_page_limit" and inspection.exceeds_page_limit:
        return f"Page count: {inspection.page_count:,}"
    if action_key == "large_pages" and inspection.large_format_pages:
        return f"Large pages: {inspection.large_page_numbers_label}"
    if action_key == "non_ocr" and inspection.pages_without_text:
        return f"Non-OCR pages: {inspection.non_ocr_page_numbers_label}"
    if action_key == "invalid_names" and not inspection.filename_valid:
        return "Filename does not match selected rule"
    if action_key == "duplicate_names" and inspection.duplicate_name:
        return "Filename appears more than once"
    if action_key == "duplicate_contents" and inspection.duplicate_content:
        return "File content matches another PDF"
    if action_key == "profile_warnings" and inspection.project_profile_issues:
        return inspection.project_profile_issues_label
    return ""


def main() -> int:
    """Entry point used by gui.py at the project root and packaged executable."""
    app = PdfWorkflowApp()
    app.mainloop()
    return 0
