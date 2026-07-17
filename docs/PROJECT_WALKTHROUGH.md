# Project Walkthrough

## Purpose

PDF Workflow Assistant automates repetitive quality-assurance and production-counting tasks in document digitization. The packaged Windows GUI is the primary interface; a CLI remains available for CSV-oriented workflows.

## User Workflow

1. Select a supported file or project folder.
2. Choose the large-page threshold, QA mode, and maximum PDF page count.
3. Review the discovered PDF, photo, and other-file counts.
4. Run QA while the background worker reports progress.
5. Review Summary metrics, warning details, the report table, and the File Structure tab.
6. Open source files from a report row, structure row, or Summary detail window when manual review is needed.
7. Copy Documents, Maps, Photos, Photo Backs, and Total into Excel.

If cancelled, the application displays completed rows as partial results rather than discarding the scan.

## Architecture

`gui.py` owns tkinter widgets and user interaction. Long-running QA work runs on a background thread and sends progress/results through a queue so tkinter remains responsive.

The main results area uses tabs: **Report** for Excel-friendly production counts and **File Structure** for a manager-friendly folder tree. The tree uses folder/file icons, rolls up Documents/Maps/Photos counts to folders, marks folders that contain warning items, and supports right-click open actions.

`workflow.py` orchestrates file discovery, PDF inspection, duplicate checks, photo records, and aggregate summaries.

`scanner.py` recursively discovers files and excludes generated `Equalized PDFs` directories.

`pdf_analyzer.py` uses `pypdf` to record page counts, file status, physical page boxes, and OCR/searchability results according to the selected QA mode.

`page_size.py` contains scanner-fit rules for the 12 x 18 flatbed, 12-inch-wide feeder, and custom thresholds.

`duplicate_checker.py` uses SHA-256 hashes for byte-identical content detection.

`page_equalizer.py` previews and redistributes pages, writes output through temporary `.part` files, and generates a source manifest.

`models.py` defines shared dataclasses. `preferences.py` persists user settings. `features.py` controls release-level functionality.

## Counting Rules

- **Documents:** PDF pages that are not large, plus image files ending in `_back`.
- **Maps:** PDF pages larger than the selected scanner threshold.
- **Photos:** recognized image files whose stem does not end in `_back`.
- **Photo Backs:** an informational subset already included in Documents.
- **Total:** Documents + Maps + Photos.

## Warning Rules

A PDF appears once in **Files with Warnings**, even when several conditions apply. Details combine unreadable PDFs, OCR/searchability warnings, duplicate content, and page-limit violations. Large pages are classifications, not warnings. Disabled name checks do not contribute warnings.

## QA Modes

- **Fast Count Only:** skips OCR text extraction and duplicate-content hashing. This is the fastest mode for production counts, page sizes, maps, photos, and page-limit warnings.
- **Standard QA:** samples a small spread of pages for a quick searchable-text estimate and still checks duplicate PDF content.
- **Deep OCR Check:** inspects every page for extractable text and records exact non-OCR page numbers.

The mode is stored in user preferences so repeat scans keep the last selected speed/thoroughness setting.

## Equalization

PDFs in each source folder form an ordered page stream. The stream is split into numbered output PDFs within the configured limit. Recursion mirrors subfolders without mixing pages between clients or sections.

The preview reports expected work before writing. If no PDF exceeds the limit, no output is created. Otherwise, `equalization_manifest.csv` maps generated pages back to source files and page numbers.

## Engineering Concepts

**Separation of concerns:** GUI, orchestration, PDF analysis, sizing, persistence, and packaging are separate modules.

**Thread-safe UI updates:** workers communicate through queues; tkinter widgets are updated on the main thread.

**Structured results:** dataclasses carry inspection data between layers.

**Defensive file handling:** unreadable PDFs do not terminate a scan, generated folders are excluded, originals remain unchanged, and failed equalization output is cleaned up.

**Testability:** domain logic stays independent of tkinter where practical and is covered by pytest.

**Packaging:** PyInstaller creates a single Windows executable with Tcl/Tk resources and application artwork.

## Development Commands

```powershell
python -m pip install -r requirements.txt
python -m pytest
python gui.py
powershell -ExecutionPolicy Bypass -File .\scripts\package_windows.ps1
```

## Interview Explanation

> I built a Python desktop application for a real document-digitization workflow. It recursively inspects PDFs and images, classifies production counts, supports selectable scan-depth modes for speed versus OCR certainty, detects actionable QA warnings, and presents results in a responsive tkinter interface. I separated file discovery, PDF analysis, page-size rules, orchestration, persistence, and equalization into testable modules, then packaged the application for Windows workstations without Python.

## Future Work

- Integrate an OCR engine for image-only PDFs.
- Add an explicit Save Report As workflow.
- Re-enable configurable filename/client-name checks after further tuning.
- Add code signing and a formal installer.
