"""Shared setup for the atheris harnesses."""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setup_environment() -> None:
    """Make tools/ importable, as the justfile's PYTHONPATH does."""
    tools = os.path.join(ROOT, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
