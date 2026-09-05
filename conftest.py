"""
Root conftest.py - AI-CAD-Engineering-Automation

Registers pytest markers and enforces test-runtime discipline.

The repository contains two distinct test categories:

CATEGORY 1 - System-Python tests
  Run under system Python (e.g. Python 3.12).
  No FreeCAD C-extensions required.
  Command: python -m pytest

CATEGORY 2 - FreeCAD-Python tests
  Require FreeCAD 1.1 bundled Python 3.11 interpreter.
  FreeCAD workbench modules (Part, TechDraw) are only available
  after 'import FreeCAD' bootstraps the FreeCAD application layer.
  These tests are marked with @pytest.mark.freecad.

  Command: python -m unittest discover -s <test_dir> -p <pattern>
  Interpreter: FreeCAD/bin/python.exe

Markers defined here:
  freecad  -- test requires FreeCAD Python 3.11 runtime
"""

import sys
import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "freecad: mark test as requiring FreeCAD 1.1 Python 3.11 runtime. "
        "Run with FreeCAD bundled Python: -m unittest discover ..."
    )


def _freecad_importable():
    """Return True only if FreeCAD module can be imported in the current interpreter."""
    try:
        import FreeCAD  # noqa: F401
        return True
    except ImportError:
        return False


# Compute once at collection time.
_FREECAD_AVAILABLE = _freecad_importable()


def pytest_collection_modifyitems(config, items):
    """
    Automatically skip tests decorated with @pytest.mark.freecad when
    FreeCAD is not importable in the current interpreter.

    This prevents misleading ABI failures (ModuleNotFoundError, NameError)
    when running the full suite under system Python.
    """
    if _FREECAD_AVAILABLE:
        return  # All tests runnable; no skipping needed.

    skip_reason = pytest.mark.skip(
        reason=(
            "FreeCAD not importable in current Python interpreter "
            "(Python {major}.{minor}). "
            "Run with FreeCAD bundled Python 3.11: "
            "FreeCAD/bin/python.exe -m unittest discover -s <sprint_test_dir> -p <pattern>"
        ).format(
            major=sys.version_info.major,
            minor=sys.version_info.minor,
        )
    )

    for item in items:
        if item.get_closest_marker("freecad"):
            item.add_marker(skip_reason)
