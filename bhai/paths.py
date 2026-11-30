"""Resource paths that work both from source and from a frozen (PyInstaller) build."""

from __future__ import annotations

import sys
from pathlib import Path


def base_dir() -> Path:
    """Folder that holds `web/` and `fonts/`.

    From source this is the project root. In a PyInstaller build the bundled
    data lives under ``sys._MEIPASS``.
    """
    frozen_root = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parent.parent


BASE_DIR = base_dir()
WEB_DIR = BASE_DIR / "web"
FONTS_DIR = BASE_DIR / "fonts"
