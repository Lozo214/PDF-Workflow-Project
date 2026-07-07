# PDF Workflow Assistant

A Windows desktop application for quality assurance and production counting in document-digitization workflows. It recursively scans project folders, inspects PDFs and image files, identifies actionable warnings, and presents an Excel-friendly report.

## Release Status

Current version: **0.2.0**

Filename and client-name validation code remains in the repository for future development, but it is disabled and hidden in this release through `features.py`.

## Features

### File discovery and counting

- Scan a single supported file or an entire folder recursively.
- Count regular PDF pages as **Documents**.
- Count pages larger than the selected scanner threshold as **Maps**.
- Count common image formats as **Photos**.
- Count image filenames ending in `_back` as **Photo Backs** and include them in the document total.
- Ignore generated `Equalized PDFs` folders during later scans.

Supported image extensions include `.img`, `.jpg`, `.jpeg`, `.png`, `.tif`, `.tiff`, `.bmp`, `.gif`, `.webp`, `.heic`, `.heif`, `.dng`, `.cr2`, `.cr3`, `.nef`, and `.arw`.

### PDF quality checks

- Open/readability checks.
- Per-page OCR/searchability checks with non-OCR page numbers.
- Duplicate-content detection using SHA-256 hashes.
- Configurable maximum pages per PDF.
- Physical page-size and crop-box inspection.
- Standard-scanner logic for a 12 x 18 flatbed plus a 12-inch-wide document feeder.

### Desktop workflow

- Pre-scan review of settings and discovered file counts.
- Responsive background scanning with progress and cancellation.
- Partial results retained when a scan is cancelled.
- Sortable and filterable report rows.
- Warning highlighting and a clickable **Files with Warnings** summary.
- Right-click actions to open source files or containing folders.
- Copy the production-count columns directly into Excel.
- Prominent totals for Documents, Maps, and Photos below the report.
- Persistent window/settings preferences and an optional activity log.

### PDF equalization

The equalizer redistributes pages so no generated PDF exceeds the configured page limit.

- Previews source files, source pages, over-limit files, and expected output files.
- Processes each source folder independently.
- Mirrors the source subfolder structure.
- Never modifies source PDFs.
- Creates no output when equalization is unnecessary.
- Writes `equalization_manifest.csv` to trace every generated page to its source PDF and page number.

## Report Counts

| Column | Meaning |
| --- | --- |
| Documents | Regular PDF pages plus image files ending in `_back` |
| Maps | PDF pages larger than the selected scanner threshold |
| Photos | Recognized image files that do not end in `_back` |
| Photo Backs | Informational count of `_back` image files; already included in Documents |
| Total | Documents + Maps + Photos |

Photo backs are not added to `Total` twice.

## Warning Rules

The release-level **Files with Warnings** count includes each affected PDF once. Its detail window lists all applicable warnings:

- PDF could not be opened.
- One or more pages appear non-OCR/searchable.
- File content duplicates another PDF.
- PDF exceeds the configured page limit.

Large pages are production classifications, not warnings.

## Running From Source

Requirements:

- Python 3.11 or later
- A Python installation with tkinter/Tcl/Tk

```powershell
python -m pip install -r requirements.txt
python gui.py
python -m pytest
```

The command-line interface remains available and writes a CSV report:

```powershell
python main.py "C:\path\to\project-folder" --output "reports\qa_report.csv"
```

## Building The Windows Application

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package_windows.ps1
```

The build creates:

```text
dist\PDF Workflow Assistant.exe
dist\PDF Workflow Assistant.zip
```

The destination computer does not need Python. Copy the ZIP, extract it, and run the executable. Because the app is not code-signed, Windows may display a SmartScreen warning.

## Project Structure

```text
assets/                         Application icon assets
docs/PROJECT_WALKTHROUGH.md     Technical and interview-oriented walkthrough
scripts/package_windows.ps1     Windows packaging script
src/pdf_workflow_assistant/
  cli.py                        Command-line interface
  features.py                   Release feature switches
  gui.py                        tkinter desktop interface
  models.py                     Shared result dataclasses
  page_equalizer.py             PDF redistribution and manifest generation
  page_size.py                  Scanner-fit and page-size logic
  pdf_analyzer.py               PDF inspection and OCR-text checks
  pdf_metadata.py               Metadata used by the details window
  preferences.py                Persistent application settings
  scanner.py                    Recursive file discovery
  workflow.py                   QA orchestration and summary creation
tests/                          pytest test suite
```

Experimental filename validation, project profiles, and spellchecking modules are retained for future releases but are not active in the packaged GUI.

## Data Safety

- QA scans read source files without modifying them.
- Equalization writes to a new output folder and leaves originals unchanged.
- Temporary equalization files use a `.part` suffix and are removed after failures.
- Application preferences are stored under `%USERPROFILE%\.pdf_workflow_assistant`.

Do not commit customer documents, legal records, or other production data. Use only synthetic files under `sample_data` for tests and demonstrations.

## Current Limitations

- OCR status is inferred from extractable PDF text; the app does not run an OCR engine.
- The GUI report is copied to Excel rather than automatically saved.
- The Windows executable is not code-signed.
- Filename/client-name checking and filename spellchecking are intentionally disabled for this release.

## Portfolio Summary

This project demonstrates Python desktop development, background processing, recursive filesystem traversal, PDF parsing, structured QA reporting, hashing, persistent settings, safe file generation, automated testing, and Windows packaging for a real operational workflow.
