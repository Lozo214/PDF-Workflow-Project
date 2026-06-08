from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .config import FILENAME_PRESETS, FilenamePreset, load_custom_presets, preset_names, save_custom_presets
from .formatting import format_file_size
from .filename_validator import DEFAULT_FILENAME_PATTERN, validate_filename_pattern
from .models import PdfInspection, QaResult, QaSummary, SkippedFile
from .page_size import (
    STANDARD_PAGE_SIZES,
    STANDARD_SCANNER_BED_LABEL,
    PageSize,
    load_custom_page_sizes,
    save_custom_page_sizes,
)
from .pdf_metadata import read_pdf_metadata
from .project_profiles import HERRON_PROFILE, PROJECT_PROFILES
from .workflow import run_qa, summarize


class PdfWorkflowApp(tk.Tk):
    """Desktop GUI for running the PDF workflow QA checks."""

    def __init__(self) -> None:
        super().__init__()

        self.title("PDF Workflow Assistant")
        self.geometry("1120x720")
        self.minsize(920, 600)

        self.qa_target = tk.StringVar()
        self.filename_pattern = tk.StringVar(value=DEFAULT_FILENAME_PATTERN)
        self.filename_preset = tk.StringVar(value=FILENAME_PRESETS[0].name)
        self.standard_page_size = tk.StringVar(value=STANDARD_SCANNER_BED_LABEL)
        self.project_profile = tk.StringVar(value=PROJECT_PROFILES[0])
        self.status_text = tk.StringVar(value="Choose a PDF file or folder to begin.")
        self.progress_text = tk.StringVar(value="")
        self.progress_value = tk.DoubleVar(value=0)
        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.inspections_by_row: dict[str, PdfInspection] = {}
        self.latest_inspections: list[PdfInspection] = []
        self.latest_skipped_files: list[SkippedFile] = []
        self.summary_actions: dict[str, tuple[str, str]] = {}
        self.results_drag_anchor: str | None = None
        self.custom_presets = load_custom_presets()
        self.all_presets = [*FILENAME_PRESETS, *self.custom_presets]
        self.custom_page_sizes = load_custom_page_sizes()

        self._configure_styles()
        self._build_menu()
        self._build_layout()

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#f5f7fb")
        style.configure("Panel.TFrame", background="#ffffff", relief="solid", borderwidth=1)
        style.configure("InlinePanel.TFrame", background="#ffffff", relief="flat", borderwidth=0)
        style.configure("TLabel", background="#f5f7fb", font=("Segoe UI", 10))
        style.configure("Panel.TLabel", background="#ffffff")
        style.configure("Title.TLabel", background="#f5f7fb", font=("Segoe UI", 18, "bold"))
        style.configure("Summary.TLabel", background="#ffffff", font=("Segoe UI", 10, "bold"))
        style.configure("TButton", font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
        style.configure("Treeview", rowheight=28, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def _build_menu(self) -> None:
        menu_bar = tk.Menu(self)
        options_menu = tk.Menu(menu_bar, tearoff=False)
        naming_rules_menu = tk.Menu(options_menu, tearoff=False)
        naming_rules_menu.add_command(label="Make a New Rule", command=self._open_new_rule_dialog)
        naming_rules_menu.add_command(label="Delete Selected Custom Rule", command=self._delete_current_rule)
        options_menu.add_cascade(label="File Naming Rules", menu=naming_rules_menu)
        options_menu.add_command(label="Page Sizes", command=self._open_page_sizes_dialog)
        menu_bar.add_cascade(label="Options", menu=options_menu)
        self.configure(menu=menu_bar)

    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ttk.Frame(self, padding=(18, 16, 18, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        ttk.Label(header, text="PDF Workflow Assistant", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Validate project folders, flag QA issues, and export a CSV report.",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        controls = ttk.Frame(self, style="Panel.TFrame", padding=14)
        controls.grid(row=1, column=0, sticky="ew", padx=18, pady=(8, 12))
        controls.columnconfigure(1, weight=1)

        ttk.Label(controls, text="PDF file or folder", style="Panel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(controls, textvariable=self.qa_target).grid(row=0, column=1, sticky="ew")
        target_actions = ttk.Frame(controls, style="InlinePanel.TFrame")
        target_actions.grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Button(target_actions, text="File", width=5, command=self._choose_pdf_file).grid(row=0, column=0, padx=(0, 4))
        ttk.Button(target_actions, text="Folder", width=5, command=self._choose_project_folder).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(controls, text="Count Pages Larger Than:", style="Panel.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        self.page_size_menu = ttk.Combobox(
            controls,
            textvariable=self.standard_page_size,
            values=self._page_size_names(),
            state="readonly",
        )
        self.page_size_menu.grid(row=2, column=1, sticky="ew", pady=(10, 0))

        ttk.Label(controls, text="Project profile", style="Panel.TLabel").grid(row=3, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        profile_menu = ttk.Combobox(
            controls,
            textvariable=self.project_profile,
            values=PROJECT_PROFILES,
            state="readonly",
        )
        profile_menu.grid(row=3, column=1, sticky="ew", pady=(10, 0))
        profile_menu.bind("<<ComboboxSelected>>", self._apply_project_profile)

        ttk.Label(controls, text="Filename preset", style="Panel.TLabel").grid(row=4, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        preset_menu = ttk.Combobox(
            controls,
            textvariable=self.filename_preset,
            values=[preset.name for preset in self.all_presets],
            state="readonly",
        )
        self.preset_menu = preset_menu
        preset_menu.grid(row=4, column=1, sticky="ew", pady=(10, 0))
        preset_menu.bind("<<ComboboxSelected>>", self._apply_filename_preset)

        ttk.Label(controls, text="Filename rule", style="Panel.TLabel").grid(row=5, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        ttk.Entry(controls, textvariable=self.filename_pattern).grid(row=5, column=1, sticky="ew", pady=(10, 0))

        self.run_button = ttk.Button(controls, text="Run QA Check", style="Accent.TButton", command=self._start_scan)
        self.run_button.grid(row=6, column=1, sticky="w", pady=(12, 0), ipadx=28)

        body = ttk.Frame(self, padding=(18, 0, 18, 12))
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        summary_panel = ttk.Frame(body, style="Panel.TFrame", padding=14)
        summary_panel.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        summary_panel.columnconfigure(0, weight=1)
        summary_panel.rowconfigure(1, weight=1)

        ttk.Label(summary_panel, text="Summary", style="Summary.TLabel").grid(row=0, column=0, sticky="w")
        self.summary_table = ttk.Treeview(summary_panel, columns=("metric", "value"), show="headings", height=8)
        self.summary_table.heading("metric", text="Metric")
        self.summary_table.heading("value", text="Value")
        self.summary_table.column("metric", width=170, minwidth=140)
        self.summary_table.column("value", width=90, minwidth=70, anchor="e")
        self.summary_table.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.summary_table.bind("<Double-1>", self._show_summary_details_from_double_click)
        self.summary_table.bind("<Button-3>", self._show_summary_context_menu)
        self.summary_context_menu = tk.Menu(self, tearoff=False)
        self.summary_context_menu.add_command(label="View Files", command=self._view_selected_summary_files)

        results_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        results_panel.grid(row=0, column=1, sticky="nsew")
        results_panel.columnconfigure(0, weight=1)
        results_panel.rowconfigure(1, weight=1)

        ttk.Label(results_panel, text="Report", style="Summary.TLabel").grid(row=0, column=0, sticky="w")

        columns = (
            "file_name",
            "documents",
            "maps",
            "photos",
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
        )
        self.results_table_columns = columns
        self.report_copy_columns = columns[:5]
        self.results_table = ttk.Treeview(results_panel, columns=columns, show="headings", selectmode="extended")
        headings = {
            "file_name": "File Name",
            "documents": "Documents",
            "maps": "Maps",
            "photos": "Photos",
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
        }
        widths = {
            "file_name": 240,
            "documents": 85,
            "maps": 70,
            "photos": 70,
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
        }
        for column in columns:
            self.results_table.heading(column, text=headings[column])
            self.results_table.column(
                column,
                width=widths[column],
                minwidth=60,
                stretch=column in {"file_name", "profile_warnings"},
                anchor="e" if column in {"documents", "maps", "photos", "total"} else "w",
            )

        y_scroll = ttk.Scrollbar(results_panel, orient="vertical", command=self.results_table.yview)
        x_scroll = ttk.Scrollbar(results_panel, orient="horizontal", command=self.results_table.xview)
        self.results_table.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.results_table.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.results_table.bind("<ButtonPress-1>", self._start_results_drag_selection)
        self.results_table.bind("<B1-Motion>", self._drag_select_results_rows)
        self.results_table.bind("<Button-3>", self._show_results_context_menu)
        self.results_table.bind("<Double-1>", self._show_details_from_double_click)
        self.results_table.bind("<Control-c>", self._copy_selected_results_to_clipboard)
        y_scroll.grid(row=1, column=1, sticky="ns", pady=(10, 0))
        x_scroll.grid(row=2, column=0, sticky="ew")

        self.results_context_menu = tk.Menu(self, tearoff=False)
        self.results_context_menu.add_command(label="See Details", command=self._view_selected_details)
        self.results_context_menu.add_command(label="Copy Report Columns", command=self._copy_selected_results_to_clipboard)

        status_bar = ttk.Frame(self, padding=(18, 0, 18, 14))
        status_bar.grid(row=3, column=0, sticky="ew")
        status_bar.columnconfigure(0, weight=1)
        status_bar.columnconfigure(1, weight=0)
        ttk.Label(status_bar, textvariable=self.status_text).grid(row=0, column=0, sticky="w")
        ttk.Label(status_bar, textvariable=self.progress_text).grid(row=0, column=1, padx=(10, 8), sticky="e")
        self.progress_bar = ttk.Progressbar(status_bar, variable=self.progress_value, maximum=100, mode="determinate", length=180)
        self.progress_bar.grid(row=0, column=2, sticky="e")

    def _choose_project_folder(self) -> None:
        folder = filedialog.askdirectory(title="Choose folder")
        if folder:
            self.qa_target.set(folder)

    def _choose_pdf_file(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Choose PDF file",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if file_path:
            self.qa_target.set(file_path)

    def _apply_filename_preset(self, _event: tk.Event) -> None:
        selected_name = self.filename_preset.get()
        for preset in self.all_presets:
            if preset.name == selected_name:
                self.filename_pattern.set(preset.pattern)
                return

    def _apply_project_profile(self, _event: tk.Event) -> None:
        if self.project_profile.get() == HERRON_PROFILE:
            self._select_filename_preset("Herron Project")

    def _select_filename_preset(self, preset_name: str) -> None:
        for preset in self.all_presets:
            if preset.name == preset_name:
                self.filename_preset.set(preset.name)
                self.filename_pattern.set(preset.pattern)
                return

    def _open_new_rule_dialog(self) -> None:
        RuleBuilderDialog(self, self._save_new_rule)

    def _open_page_sizes_dialog(self) -> None:
        PageSizesDialog(self)

    def _page_size_names(self) -> list[str]:
        return [*STANDARD_PAGE_SIZES.keys(), *sorted(self.custom_page_sizes.keys())]

    def _refresh_page_sizes(self, select_name: str | None = None) -> None:
        self.custom_page_sizes = load_custom_page_sizes()
        self.page_size_menu.configure(values=self._page_size_names())
        if select_name:
            self.standard_page_size.set(select_name)

    def _save_new_rule(self, preset_name: str, pattern: str) -> None:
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
        self.all_presets = [*FILENAME_PRESETS, *self.custom_presets]
        self.preset_menu.configure(values=[preset.name for preset in self.all_presets])
        self.filename_preset.set(select_name)

    def _start_scan(self) -> None:
        target_path = Path(self.qa_target.get()).expanduser()
        filename_pattern = self.filename_pattern.get().strip()
        standard_page_size = self.standard_page_size.get()
        project_profile = self.project_profile.get()

        if not target_path.exists():
            messagebox.showerror("Invalid target", "Choose an existing PDF file or folder before running the QA check.")
            return
        if target_path.is_file() and target_path.suffix.lower() != ".pdf":
            messagebox.showerror("Invalid file", "Choose a PDF file or a folder containing PDFs.")
            return
        if not filename_pattern:
            messagebox.showerror("Invalid filename rule", "The filename rule cannot be blank.")
            return

        self._clear_results()
        self.run_button.configure(state="disabled")
        self.status_text.set("Scanning PDFs...")
        self.progress_value.set(0)
        self.progress_text.set("0%")

        # Run the scan on a background thread so the tkinter event loop remains
        # responsive while large folders are being inspected.
        thread = threading.Thread(
            target=self._scan_worker,
            args=(target_path, filename_pattern, standard_page_size, project_profile),
            daemon=True,
        )
        thread.start()
        self.after(100, self._poll_result_queue)

    def _scan_worker(
        self,
        target_path: Path,
        filename_pattern: str,
        standard_page_size: str,
        project_profile: str,
    ) -> None:
        try:
            def progress_callback(current: int, total: int, path: Path) -> None:
                self.result_queue.put(("progress", (current, total, path.name)))

            qa_result = run_qa(target_path, filename_pattern, standard_page_size, progress_callback, project_profile)
            summary = summarize(qa_result)
        except Exception as exc:
            self.result_queue.put(("error", exc))
            return

        self.result_queue.put(("success", (qa_result, summary)))

    def _poll_result_queue(self) -> None:
        try:
            status, payload = self.result_queue.get_nowait()
        except queue.Empty:
            self.after(100, self._poll_result_queue)
            return

        if status == "progress":
            current, total, file_name = payload
            percent = (current / total * 100) if total else 100
            self.progress_value.set(percent)
            self.progress_text.set(f"{percent:.0f}%")
            self.status_text.set(f"Scanning {current:,} of {total:,}: {file_name}")
            self.after(100, self._poll_result_queue)
            return

        self.run_button.configure(state="normal")
        if status == "error":
            messagebox.showerror("QA check failed", str(payload))
            self.status_text.set("Scan failed.")
            self.progress_text.set("")
            self.progress_value.set(0)
            return

        qa_result, summary = payload
        self._show_results(qa_result, summary)
        self.progress_value.set(100)
        self.progress_text.set("100%")
        self.status_text.set("Scan complete. Results are shown in the app.")
        messagebox.showinfo("QA check complete", f"Scanned {summary.total_pdfs:,} PDFs.\n\nResults are shown in the app.")

    def _clear_results(self) -> None:
        for item_id in self.results_table.get_children():
            self.results_table.delete(item_id)
        for item_id in self.summary_table.get_children():
            self.summary_table.delete(item_id)
        self.inspections_by_row.clear()
        self.summary_actions.clear()
        self.latest_inspections = []
        self.latest_skipped_files = []

    def _show_results(self, qa_result: QaResult, summary: QaSummary) -> None:
        self.latest_inspections = qa_result.inspections
        self.latest_skipped_files = qa_result.skipped_files
        self._add_summary_row("Total PDFs", f"{summary.total_pdfs:,}")
        self._add_summary_row("Total Pages", f"{summary.total_pages:,}")
        self._add_summary_row("Total File Size", format_file_size(summary.total_file_size_bytes))
        self._add_summary_row("Files with Large Pages", f"{summary.files_with_large_pages:,}", "large_pages")
        self._add_summary_row("Files With Non-OCR", f"{summary.files_with_non_ocr_pages:,}", "non_ocr")
        self._add_summary_row("Invalid Names", f"{summary.invalid_filenames:,}", "invalid_names")
        self._add_summary_row("Duplicate Names", f"{summary.duplicate_filenames:,}", "duplicate_names")
        self._add_summary_row("Duplicate Contents", f"{summary.duplicate_contents:,}", "duplicate_contents")
        self._add_summary_row("Skipped Non-PDF Files", f"{summary.skipped_non_pdf_files:,}", "skipped_non_pdf")
        self._add_summary_row("Profile Warnings", f"{summary.files_with_profile_warnings:,}", "profile_warnings")

        for inspection in qa_result.inspections:
            documents = _regular_document_pages(inspection)
            maps = inspection.large_format_pages
            photos = 0
            item_id = self.results_table.insert(
                "",
                "end",
                values=(
                    inspection.file_name,
                    documents,
                    maps,
                    photos,
                    documents + maps + photos,
                    inspection.folder,
                    inspection.cropped_pages,
                    inspection.largest_page_size_label,
                    _format_bool(inspection.filename_valid),
                    _format_bool(inspection.duplicate_name),
                    _format_bool(inspection.duplicate_content),
                    _format_optional_bool(inspection.searchable_text),
                    inspection.non_ocr_page_numbers_label,
                    inspection.project_profile_issues_label,
                ),
            )
            self.inspections_by_row[item_id] = inspection

    def _add_summary_row(self, metric: str, value: str, action_key: str | None = None) -> None:
        item_id = self.summary_table.insert("", "end", values=(metric, value))
        if action_key:
            self.summary_actions[item_id] = (action_key, metric)

    def _show_summary_context_menu(self, event: tk.Event) -> None:
        row_id = self.summary_table.identify_row(event.y)
        if not row_id:
            return

        self.summary_table.selection_set(row_id)
        self.summary_table.focus(row_id)
        state = "normal" if row_id in self.summary_actions else "disabled"
        self.summary_context_menu.entryconfigure("View Files", state=state)
        self.summary_context_menu.tk_popup(event.x_root, event.y_root)

    def _show_summary_details_from_double_click(self, event: tk.Event) -> None:
        row_id = self.summary_table.identify_row(event.y)
        if not row_id or row_id not in self.summary_actions:
            return

        self.summary_table.selection_set(row_id)
        self.summary_table.focus(row_id)
        self._view_selected_summary_files()

    def _view_selected_summary_files(self) -> None:
        selected_rows = self.summary_table.selection()
        if not selected_rows:
            return

        action = self.summary_actions.get(selected_rows[0])
        if action is None:
            return

        action_key, title = action
        rows = self._summary_detail_rows(action_key)
        SummaryFilesWindow(self, title, rows)

    def _summary_detail_rows(self, action_key: str) -> list[tuple[str, str, str]]:
        rows: list[tuple[str, str, str]] = []
        if action_key == "skipped_non_pdf":
            return [
                (item.file_name, item.folder, f"{item.extension} - skipped because it is not a PDF")
                for item in self.latest_skipped_files
            ]

        for inspection in self.latest_inspections:
            detail = _summary_detail_for_inspection(action_key, inspection)
            if detail:
                rows.append((inspection.file_name, inspection.folder, detail))
        return rows

    def _start_results_drag_selection(self, event: tk.Event) -> None:
        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            self.results_drag_anchor = None
            return

        self.results_drag_anchor = row_id
        self.results_table.selection_set(row_id)
        self.results_table.focus(row_id)

    def _drag_select_results_rows(self, event: tk.Event) -> str:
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
        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            return

        if row_id not in self.results_table.selection():
            self.results_table.selection_set(row_id)
        self.results_table.focus(row_id)
        self.results_context_menu.tk_popup(event.x_root, event.y_root)

    def _show_details_from_double_click(self, event: tk.Event) -> None:
        row_id = self.results_table.identify_row(event.y)
        if not row_id:
            return

        self.results_table.selection_set(row_id)
        self.results_table.focus(row_id)
        self._view_selected_details()

    def _view_selected_details(self) -> None:
        selected_rows = self.results_table.selection()
        if not selected_rows:
            return

        inspection = self.inspections_by_row.get(selected_rows[0])
        if inspection is None:
            messagebox.showerror("Metadata unavailable", "The selected row is no longer available.")
            return

        try:
            metadata_rows = read_pdf_metadata(inspection.file_path)
        except Exception as exc:
            messagebox.showerror("Metadata unavailable", f"Could not read metadata for:\n{inspection.file_path}\n\n{exc}")
            return

        MetadataWindow(self, inspection, metadata_rows)

    def _copy_selected_results_to_clipboard(self, _event: tk.Event | None = None) -> str:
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
        for item_id in self.table.get_children():
            self.table.delete(item_id)

        for name, size in {**self.parent.custom_page_sizes}.items():
            self.table.insert("", "end", values=(name, f"{size.width:.2f}", f"{size.height:.2f}"))

    def _load_selected_size(self, _event: tk.Event) -> None:
        selected = self.table.selection()
        if not selected:
            return
        name, width, height = self.table.item(selected[0], "values")
        self.name.set(name)
        self.width.set(width)
        self.height.set(height)

    def _save_size(self) -> None:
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

    def __init__(self, parent: PdfWorkflowApp, title: str, rows: list[tuple[str, str, str]]) -> None:
        super().__init__(parent)

        self.parent = parent
        self.title(title)
        self.geometry("760x460")
        self.minsize(620, 360)
        self.transient(parent)

        self._build_layout(title, rows)
        self._center_on_parent()

    def _build_layout(self, title: str, rows: list[tuple[str, str, str]]) -> None:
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

        for file_name, folder, detail in rows:
            table.insert("", "end", values=(file_name, folder, detail))

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        actions = ttk.Frame(self, padding=(14, 0, 14, 14))
        actions.grid(row=2, column=0, sticky="e")
        ttk.Button(actions, text="Close", command=self.destroy).grid(row=0, column=0)

    def _center_on_parent(self) -> None:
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

        self.parent = parent
        self.title(f"PDF Details - {inspection.file_name}")
        self.geometry("760x560")
        self.minsize(620, 420)
        self.transient(parent)

        self._build_layout(inspection, metadata_rows)
        self._center_on_parent()

    def _build_layout(self, inspection: PdfInspection, metadata_rows: list[tuple[str, str]]) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = ttk.Frame(self, padding=(14, 14, 14, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=inspection.file_name, font=("Segoe UI", 12, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(header, text=str(inspection.file_path), wraplength=700).grid(row=1, column=0, sticky="w", pady=(4, 0))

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
            ("Searchable text", _format_optional_bool(inspection.searchable_text)),
            ("Pages with text", inspection.pages_with_text),
            ("Pages without text", inspection.pages_without_text),
            ("Non-OCR page numbers", inspection.non_ocr_page_numbers_label),
            ("Expected client name", inspection.expected_client_name),
            ("Client name found", _format_optional_bool(inspection.client_name_found)),
            ("Project profile issues", inspection.project_profile_issues_label),
        ]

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


def _format_bool(value: bool) -> str:
    return "Yes" if value else "No"


def _format_optional_bool(value: bool | None) -> str:
    if value is None:
        return "Unknown"
    return _format_bool(value)


def _regular_document_pages(inspection: PdfInspection) -> int:
    page_count = inspection.page_count or 0
    return max(page_count - inspection.large_format_pages, 0)


def _summary_detail_for_inspection(action_key: str, inspection: PdfInspection) -> str:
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
    app = PdfWorkflowApp()
    app.mainloop()
    return 0
