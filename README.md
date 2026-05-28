# PDF Workflow Automation Assistant

A Python quality-control tool for document-processing workflows. It scans a PDF file or project folder, validates basic delivery requirements, flags common QA issues, and exports a structured CSV report.

## Why This Project Exists

Document archiving work often involves repetitive checks before files are delivered: confirming PDFs can be opened, counting pages, checking naming conventions, finding duplicates, and spotting files that may not have OCR text. This project turns those checks into a repeatable workflow.

## Current Features

- Scans a single PDF file or recursively scans a folder for PDF files
- Counts pages for readable PDFs
- Records file size and relative folder path
- Checks filenames against a configurable regular expression
- Includes GUI filename presets for common delivery naming rules
- Saves custom GUI filename rules for customer-specific projects
- Saves custom page-size presets for experimenting with large-page thresholds
- Supports project profiles, including a Herron Project profile that checks whether the client folder name appears in OCR text
- Flags possible filename misspellings for review
- Detects duplicate filenames across folders
- Detects duplicate file contents with SHA-256 hashes
- Checks whether PDFs contain extractable text
- Checks every page for extractable text and lists non-OCR page numbers
- Tracks physical page sizes, large-format pages, oversized pages, and cropped pages
- Opens a double-click or right-click PDF details viewer from the GUI results table
- Prints a command-line QA summary
- Provides a desktop GUI with folder selection, summary metrics, and a results table
- Opens summary detail lists by double-clicking or right-clicking actionable summary rows
- Counts non-PDF files found during folder scans and lists them in the report
- Exports a CSV report with one row per PDF

## Tech Stack

- Python 3.11+
- pypdf for PDF inspection
- pytest for tests

## Quick Start

Install dependencies:

```powershell
pip install -r requirements.txt
```

Run the scanner:

```powershell
python main.py "C:\path\to\project-folder"
python main.py "C:\path\to\file.pdf"
```

Run the desktop GUI:

```powershell
python gui.py
```

The GUI always writes the latest report to:

```text
reports\qa_report.csv
```

Close the CSV before running another scan so Windows can update the file.

In the GUI, choose a filename preset or edit the filename rule directly. Use `Options > File Naming Rules` to manage customer-specific naming rules. Use `Options > Page Sizes` to create custom regular-page-size presets; pages larger than the selected preset are counted as large.

Use the `Project profile` dropdown to apply extra project-specific rules. The `Herron Project` profile treats each immediate subfolder as a client folder and warns when the client folder name is not found in the PDF text.

```text
ClientA_Record_20260521.pdf
```

Write the report to a custom location:

```powershell
python main.py "C:\path\to\project-folder" --output "reports\qa_report.csv"
```

Use a custom filename rule:

```powershell
python main.py "C:\path\to\project-folder" --filename-pattern "^[A-Za-z]+_Box\d+_File\d+\.pdf$"
```

If you prefer package-style execution, install the project in editable mode first:

```powershell
pip install -e .
python -m pdf_workflow_assistant "C:\path\to\project-folder"
```

## Example Summary

```text
PDF Workflow QA Summary
-----------------------
Total PDFs scanned: 42
Total pages: 1,386
Files with errors: 2
Invalid filenames: 7
Duplicate filenames: 3
Duplicate file contents: 1
Non-searchable PDFs: 9

Report saved to: reports\qa_report.csv
```

## Report Columns

- File Name
- Folder
- Full Path
- Page Count
- File Size Bytes
- Letter Pages
- Legal Pages
- Large Format Pages
- Oversized Pages
- Other Page Sizes
- Cropped Pages
- Largest Page Size
- Mixed Page Sizes
- Can Open
- Searchable Text
- Pages With Text
- Pages Without Text
- Non-OCR Page Numbers
- Filename Valid
- Duplicate Name
- Duplicate Content
- Issues

## Portfolio Angle

This project demonstrates Python automation, filesystem traversal, PDF parsing, hashing, data validation, error handling, and report generation in a practical business workflow.

Resume bullet:

> Built a Python-based PDF workflow automation tool that scans project folders, counts pages, validates naming conventions, detects duplicate files, checks OCR/searchability status, and generates QA reports for document processing workflows.

## Next Improvements

- Excel workbook report with summary and issue tabs
- Configurable project settings file
- HTML dashboard with issue charts
- Customer/project-specific validation profiles
