"""PDF page equalization tools.

The GUI calls this module from Options > Equalize PDF Pages. It uses ``pypdf`` to
read source PDFs, redistribute pages into page-limited output PDFs, mirror the
source folder tree, and write a manifest that traces output pages back to their
source files.
"""

from __future__ import annotations

from collections.abc import Callable
import csv
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader, PdfWriter


@dataclass(frozen=True)
class EqualizationPreview:
    """Read-only summary shown before equalization writes any files."""
    source_files: int
    source_pages: int
    files_over_limit: int
    output_files: int


def preview_equalization(root_folder: Path, max_pages: int) -> EqualizationPreview:
    """Calculate expected output without changing any files."""
    # The preview reads page counts only. It does not create folders or write PDFs.
    paths = sorted(
        (path for path in root_folder.rglob("*") if _is_source_pdf(path)),
        key=lambda path: str(path).lower(),
    )
    folder_totals: dict[Path, int] = {}
    folders_requiring_work: set[Path] = set()
    over_limit = 0
    total_pages = 0
    for path in paths:
        # Each folder is treated separately so pages from different clients or
        # sections never get mixed during equalization.
        pages = len(PdfReader(path).pages)
        total_pages += pages
        folder_totals[path.parent] = folder_totals.get(path.parent, 0) + pages
        if pages > max_pages:
            over_limit += 1
            folders_requiring_work.add(path.parent)
    output_files = sum(
        (folder_totals[folder] + max_pages - 1) // max_pages
        for folder in folders_requiring_work
    )
    return EqualizationPreview(len(paths), total_pages, over_limit, output_files)


def equalize_pdf_tree(
    root_folder: Path,
    output_root: Path,
    max_pages: int,
    status_callback: Callable[[str, Path], None] | None = None,
) -> list[Path]:
    """Equalize every folder independently while mirroring its directory tree."""
    root_folder = root_folder.resolve()

    # Find every source PDF once, excluding previously generated Equalized PDFs
    # folders to avoid reprocessing the app's own output.
    pdf_paths = sorted(
        (path for path in root_folder.rglob("*") if _is_source_pdf(path)),
        key=lambda path: str(path).lower(),
    )

    # Group by source folder. Each folder becomes its own ordered page stream.
    paths_by_folder: dict[Path, list[Path]] = {}
    for pdf_path in pdf_paths:
        paths_by_folder.setdefault(pdf_path.parent, []).append(pdf_path)

    # Output mirrors the source subfolder layout under the chosen output root.
    output_paths: list[Path] = []
    manifest_entries: list[tuple[str, str, int]] = []
    for source_folder, folder_paths in paths_by_folder.items():
        relative_folder = source_folder.relative_to(root_folder)
        destination = output_root / relative_folder
        output_paths.extend(
            equalize_pdfs(
                folder_paths,
                destination,
                max_pages,
                status_callback=status_callback,
                manifest_entries=manifest_entries,
            )
        )
    if output_paths:
        # The manifest is an audit trail: every generated page can be traced
        # back to the original PDF and original page number.
        manifest_path = output_root / "equalization_manifest.csv"
        with manifest_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["Output PDF", "Source PDF", "Source Page"])
            writer.writerows(manifest_entries)
    return output_paths


def _is_source_pdf(path: Path) -> bool:
    """Exclude generated equalization output from recursive source discovery."""
    return (
        path.is_file()
        and path.suffix.lower() == ".pdf"
        and "equalized pdfs" not in {part.lower() for part in path.parts}
    )


def equalize_pdfs(
    pdf_paths: list[Path],
    output_folder: Path,
    max_pages: int,
    progress_callback: Callable[[int, int, Path], None] | None = None,
    status_callback: Callable[[str, Path], None] | None = None,
    manifest_entries: list[tuple[str, str, int]] | None = None,
) -> list[Path]:
    """Redistribute an ordered stream of PDF pages into new, limited-size files.

    Source PDFs are only read. Output is first written to temporary files so a
    failed operation does not leave apparently complete PDFs behind.
    """
    if max_pages < 1:
        raise ValueError("The maximum page count must be at least 1.")
    if not pdf_paths:
        raise ValueError("No PDF files were found to equalize.")

    # Check all sources before creating output. If every file already meets the
    # limit, return [] so the GUI can say "not needed" and avoid creating files.
    requires_equalization = False
    for index, pdf_path in enumerate(pdf_paths, start=1):
        if status_callback:
            status_callback("Checking", pdf_path)
        if len(PdfReader(pdf_path).pages) > max_pages:
            requires_equalization = True
        if progress_callback:
            progress_callback(index, len(pdf_paths), pdf_path)

    if not requires_equalization:
        return []

    output_folder = output_folder.resolve()
    output_folder.mkdir(parents=True, exist_ok=False)
    output_paths: list[Path] = []
    writer = PdfWriter()
    output_number = 1
    pending_sources: list[tuple[str, int]] = []

    def flush_writer() -> None:
        """Write the current output PDF and reset the writer for the next chunk."""
        nonlocal writer, output_number, pending_sources
        if len(writer.pages) == 0:
            return

        final_path = output_folder / f"Equalized_{output_number:03d}.pdf"
        temporary_path = final_path.with_suffix(".pdf.part")
        try:
            # Write to .part first, then rename. That prevents a failed write from
            # leaving a file that looks complete but is actually damaged.
            with temporary_path.open("wb") as output_file:
                writer.write(output_file)
            temporary_path.replace(final_path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

        output_paths.append(final_path)
        if manifest_entries is not None:
            manifest_entries.extend((str(final_path), source, page) for source, page in pending_sources)
        output_number += 1
        writer = PdfWriter()
        pending_sources = []

    try:
        for index, pdf_path in enumerate(pdf_paths, start=1):
            if status_callback:
                status_callback("Equalizing", pdf_path)
            reader = PdfReader(pdf_path)
            for page_number, page in enumerate(reader.pages, start=1):
                # Pages flow in filename order. Once the output writer reaches
                # max_pages, it is flushed and a new output PDF starts.
                writer.add_page(page)
                pending_sources.append((str(pdf_path), page_number))
                if len(writer.pages) == max_pages:
                    flush_writer()
            if progress_callback:
                progress_callback(index, len(pdf_paths), pdf_path)
        flush_writer()
    except Exception:
        # Roll back generated output if anything fails mid-run.
        for output_path in output_paths:
            output_path.unlink(missing_ok=True)
        output_folder.rmdir()
        raise

    return output_paths
