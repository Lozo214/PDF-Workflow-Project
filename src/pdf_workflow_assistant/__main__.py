"""Package entry point for ``python -m pdf_workflow_assistant``.

This module delegates to the command-line interface in ``cli.py``. It is useful
when the package is installed or when tools expect the package to be executable
as a module.
"""

from .cli import main


if __name__ == "__main__":
    raise SystemExit(main())
