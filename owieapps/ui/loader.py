"""Background loader: scan semua package manager di thread terpisah."""
from __future__ import annotations

import threading
from collections.abc import Callable

from gi.repository import GLib

from ..backend.base import PackageManager
from ..backend.registry import available_managers
from ..core.models import Package


class PackageLoader:
    """Load paket dari semua manager async dan callback ke main thread."""

    def __init__(
        self,
        on_source_loaded: Callable[[str, list[Package]], None],
        on_finished: Callable[[], None],
        on_error: Callable[[str, str], None],
    ) -> None:
        self._on_source = on_source_loaded
        self._on_finished = on_finished
        self._on_error = on_error
        self._cancelled = False

    def start(self) -> None:
        thread = threading.Thread(target=self._run, daemon=True)
        thread.start()

    def cancel(self) -> None:
        self._cancelled = True

    def _run(self) -> None:
        managers = available_managers()
        for m in managers:
            if self._cancelled:
                return
            self._scan_one(m)
        GLib.idle_add(self._on_finished)

    def _scan_one(self, manager: PackageManager) -> None:
        try:
            pkgs = manager.list_packages()
        except Exception as exc:  # noqa: BLE001
            GLib.idle_add(self._on_error, manager.source_id, str(exc))
            return
        if self._cancelled:
            return
        GLib.idle_add(self._on_source, manager.source_id, pkgs)
