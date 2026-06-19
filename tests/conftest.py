"""Make the ``python/`` app package importable from the test suite.

Tests live at the repo root (kept OUT of the deployed zip, which packages only
``python/``) but import the app modules directly.  ``pyproject.toml`` also sets
``pythonpath = ["python"]``; this conftest makes the suite robust regardless of
the working directory pytest is invoked from.
"""

import sys
from pathlib import Path

PYTHON_DIR = Path(__file__).resolve().parent.parent / "python"
if str(PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(PYTHON_DIR))
