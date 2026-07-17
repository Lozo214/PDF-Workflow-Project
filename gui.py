"""Desktop GUI launcher for running PDF Workflow Assistant from source.

This root-level script adds the local ``src`` folder to ``sys.path`` so
``python gui.py`` opens the tkinter application without an editable install. The
actual application code lives in ``pdf_workflow_assistant.gui``.
"""

from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_PATH))

from pdf_workflow_assistant.gui import main


if __name__ == "__main__":
    raise SystemExit(main())
