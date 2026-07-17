"""Command-line launcher for running PDF Workflow Assistant from source.

This root-level script adds the local ``src`` folder to ``sys.path`` so a new
developer can run ``python main.py`` without first installing the package. It
then delegates to ``pdf_workflow_assistant.cli``.
"""

from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"

# Keep this beginner-friendly launcher working without requiring an editable
# package install. In a deployed package, this path setup would usually be
# handled by the installer instead.
sys.path.insert(0, str(SRC_PATH))

from pdf_workflow_assistant.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
