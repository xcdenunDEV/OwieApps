"""Snap adapter."""
from __future__ import annotations

from collections.abc import Iterator

from ..core.models import Package, UninstallOptions, UninstallPlan
from .base import PackageManager
from .runner import join_argv, run, stream, which, with_pkexec


class SnapManager(PackageManager):
    source_id = "snap"
    display_name = "Snap"

    def is_available(self) -> bool:
        if which("snap") is None:
            return False
        # snap bisa terinstall tapi daemon belum jalan; cek dengan snap version.
        result = run(["snap", "version"], timeout=5)
        return result.ok

    def list_packages(self) -> list[Package]:
        result = run(["snap", "list"], timeout=15)
        if not result.ok:
            return []
        lines = result.stdout.splitlines()
        if len(lines) < 2:
            return []
        # Header: Name Version Rev Tracking Publisher Notes
        out: list[Package] = []
        for line in lines[1:]:
            parts = line.split()
            if len(parts) < 6:
                continue
            name, version, rev, tracking, publisher = parts[:5]
            notes = " ".join(parts[5:])
            kind = "library" if self._is_runtime(name, notes) else "app"
            out.append(
                Package(
                    name=name,
                    display_name=name,
                    version=version,
                    source=self.source_id,
                    summary=f"Publisher: {publisher} | Track: {tracking}",
                    kind=kind,
                    extra={"rev": rev, "tracking": tracking, "notes": notes},
                )
            )
        return out

    @staticmethod
    def _is_runtime(name: str, notes: str) -> bool:
        notes_low = notes.lower()
        if "base" in notes_low or "snapd" in notes_low or "system" in notes_low:
            return True
        runtime_prefixes = (
            "core", "bare", "snapd",
            "gnome-", "gtk-", "gtk2-", "gtk3-", "gtk4-",
            "kf5-", "kde-", "qt5-", "qt6-",
            "mesa-", "ffmpeg-", "freetype-",
        )
        if name.lower().startswith(runtime_prefixes):
            return True
        return False

    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        argv = self._build_argv(package, options)
        return UninstallPlan(
            package=package,
            needs_root=True,
            command_preview=join_argv(argv),
        )

    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        argv = self._build_argv(package, options)
        yield from stream(with_pkexec(argv))

    def _build_argv(self, package: Package, options: UninstallOptions) -> list[str]:
        argv = ["snap", "remove"]
        if options.deep_clean:
            argv.append("--purge")
        argv.append(package.name)
        return argv
