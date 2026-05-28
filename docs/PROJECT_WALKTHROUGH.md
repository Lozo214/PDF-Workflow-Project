# Project Walkthrough

This project is a command-line QA assistant for folders of PDF files. A user gives it a project folder, and the tool scans every PDF it can find, checks each file for common delivery issues, prints a summary, and writes a CSV report.

## How To Explain The Project

The short version:

> I built a Python tool that automates repetitive QA checks for document-processing workflows. It recursively scans a folder of PDFs, counts pages, validates filenames, checks for duplicate names and duplicate file contents, detects whether PDFs contain searchable text, and exports a CSV report for review.

The practical business reason:

> In document archiving, manual review is slow and easy to miss. This tool makes the checks repeatable and gives the team a structured report before delivery.

## The Main Workflow

1. The user runs `python main.py "C:\path\to\project-folder"`.
2. `main.py` loads the package code from the `src` folder.
3. `cli.py` parses command-line arguments and validates the folder path.
4. `workflow.py` coordinates the scan.
5. `scanner.py` recursively finds PDF files.
6. `pdf_analyzer.py` opens each PDF with `pypdf`, counts pages, and samples text.
7. `filename_validator.py` checks whether each filename matches the expected pattern.
8. `duplicate_checker.py` checks duplicate filenames and duplicate file contents.
9. `workflow.py` builds summary counts.
10. `report_generator.py` writes the CSV report.
11. `cli.py` prints the final summary for the user.

## File Responsibilities

`main.py`

This is the beginner-friendly launcher. It adds the local `src` folder to Python's import path so the project can run before it has been installed as a package.

`src/pdf_workflow_assistant/cli.py`

This is the command-line interface. It handles user input, validates the folder, calls the workflow, writes the report, and prints the summary. It should not contain the detailed PDF-checking logic.

`src/pdf_workflow_assistant/workflow.py`

This is the orchestration layer. It decides the order of checks and combines the smaller modules into one complete QA process.

`src/pdf_workflow_assistant/scanner.py`

This module finds PDF files under a folder. It uses `Path.rglob("*")` so it can scan nested folders too.

`src/pdf_workflow_assistant/pdf_analyzer.py`

This module handles PDF-specific inspection. It uses `pypdf.PdfReader` to open PDFs, count pages, and extract text from a few sampled pages.

`src/pdf_workflow_assistant/filename_validator.py`

This module checks filenames with a regular expression. The default rule allows names like `Client_Box1_File001.pdf` and rejects spaces or copy suffixes like `Document(1).pdf`.

`src/pdf_workflow_assistant/duplicate_checker.py`

This module finds duplicates. Duplicate filenames are compared case-insensitively. Duplicate content is checked with SHA-256 hashes, which means two files with different names can still be flagged if their bytes are identical.

`src/pdf_workflow_assistant/report_generator.py`

This module writes the CSV output. It translates each `PdfInspection` object into one row.

`src/pdf_workflow_assistant/models.py`

This module defines the data structures shared by the rest of the project. `PdfInspection` represents one PDF's QA results. `QaSummary` represents the final totals.

## Concepts You Should Be Able To Discuss

Separation of concerns:

Each file has one main job. The CLI does not analyze PDFs, and the PDF analyzer does not write CSV reports. This makes the code easier to test and change.

Dataclasses:

`PdfInspection` and `QaSummary` are dataclasses. They are lightweight classes used to group related data together without writing a lot of boilerplate constructor code.

Pathlib:

The project uses `pathlib.Path` instead of plain strings for file paths. This makes path operations clearer and more reliable across operating systems.

Regular expressions:

Filename validation uses a regex pattern. The default pattern is intentionally simple, and users can pass a stricter project-specific pattern with `--filename-pattern`.

Hashing:

SHA-256 hashes are used for duplicate-content detection. If two files produce the same hash, they are almost certainly identical byte-for-byte.

Error handling:

The scanner should keep going even if one PDF is corrupted or unreadable. Instead of crashing the whole run, the tool records an issue on that file's report row.

CSV reporting:

CSV is a practical first report format because it opens in Excel and is easy to inspect, email, or process later.

## Current Limitations

- Searchability is a signal, not a full OCR quality check.
- The tool samples only the first few pages for text by default.
- The CSV report is useful but not as polished as a multi-sheet Excel report.
- There is no GUI yet.
- Password-protected or unusual PDFs may produce read errors.

## Good Interview Explanation

If someone asks how you built it:

> I started by separating the workflow into small modules: scanning files, analyzing PDFs, validating names, detecting duplicates, and writing reports. The CLI calls one workflow function, and the workflow coordinates the rest. I used dataclasses to store per-file results, pathlib for filesystem work, pypdf for PDF metadata and text extraction, SHA-256 hashes for duplicate-content detection, and csv.DictWriter for the report.

If someone asks what you would improve next:

> I would add an Excel report with separate tabs for summary, all files, and issues only. After that, I would add a simple GUI with a folder picker so non-technical users could run the checks without using the terminal.
