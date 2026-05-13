"""Cek semua modul bisa di-import (termasuk modul UI yang bergantung GTK)."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

modules = [
    "owieapps",
    "owieapps.core.models",
    "owieapps.core.blacklist",
    "owieapps.core.history",
    "owieapps.backend.runner",
    "owieapps.backend.base",
    "owieapps.backend.apt",
    "owieapps.backend.flatpak",
    "owieapps.backend.snap",
    "owieapps.backend.pip",
    "owieapps.backend.npm",
    "owieapps.backend.cargo",
    "owieapps.backend.registry",
    "owieapps.ui.app",
    "owieapps.ui.window",
    "owieapps.ui.sidebar",
    "owieapps.ui.detail_pane",
    "owieapps.ui.package_row",
    "owieapps.ui.uninstall_dialog",
    "owieapps.ui.progress_dialog",
    "owieapps.ui.loader",
]

for name in modules:
    try:
        importlib.import_module(name)
        print(f"OK  {name}")
    except Exception as exc:  # noqa: BLE001
        print(f"ERR {name}: {exc}")
        sys.exit(1)
