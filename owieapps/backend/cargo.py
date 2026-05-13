"""cargo install adapter."""
from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path

from ..core.models import Package, UninstallOptions, UninstallPlan
from .base import PackageManager
from .runner import join_argv, run, stream, which


class CargoManager(PackageManager):
    source_id = "cargo"
    display_name = "cargo"

    def is_available(self) -> bool:
        return which("cargo") is not None

    def list_packages(self) -> list[Package]:
        # cargo install --list output format:
        # foo v1.2.3:
        #     foo
        # Kita parse text-based, tidak ada JSON resmi.
        result = run(["cargo", "install", "--list"], timeout=30)
        if not result.ok:
            return []
        out: list[Package] = []
        current: dict[str, str] | None = None
        for line in result.stdout.splitlines():
            if not line:
                continue
            if not line.startswith(" "):
                # Baris paket: 'name v1.2.3:' atau 'name v1.2.3 (path):'
                line_clean = line.rstrip(":").strip()
                parts = line_clean.split()
                if len(parts) >= 2:
                    name = parts[0]
                    version = parts[1].lstrip("v")
                    current = {"name": name, "version": version}
                    out.append(
                        Package(
                            name=name,
                            display_name=name,
                            version=version,
                            source=self.source_id,
                            summary="Rust binary (cargo install)",
                            kind="app",
                        )
                    )
        # Coba enrich pakai .crates2.json kalau ada.
        self._enrich_with_crates2(out)
        return out

    def _enrich_with_crates2(self, packages: list[Package]) -> None:
        cargo_home = os.environ.get("CARGO_HOME") or os.path.expanduser("~/.cargo")
        path = Path(cargo_home) / ".crates2.json"
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        installs = data.get("installs", {})
        # installs key format: 'name version (registry+url)'
        meta_by_name: dict[str, dict] = {}
        for key, val in installs.items():
            name = key.split()[0]
            meta_by_name[name] = val
        for pkg in packages:
            meta = meta_by_name.get(pkg.name)
            if not meta:
                continue
            bins = meta.get("bins") or []
            if bins:
                # extra adalah dict, tapi Package frozen. Kita tidak bisa update extra
                # langsung; cukup tinggalkan, ini hanya untuk debug.
                pass

    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        argv = ["cargo", "uninstall", package.name]
        return UninstallPlan(
            package=package,
            needs_root=False,
            command_preview=join_argv(argv),
        )

    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        argv = ["cargo", "uninstall", package.name]
        yield from stream(argv)
