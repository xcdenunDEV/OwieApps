"""npm global adapter."""
from __future__ import annotations

import json
from collections.abc import Iterator

from ..core.blacklist import check_critical
from ..core.models import Package, UninstallOptions, UninstallPlan
from .base import PackageManager
from .runner import join_argv, run, stream, which


class NpmManager(PackageManager):
    source_id = "npm"
    display_name = "npm (global)"

    def is_available(self) -> bool:
        return which("npm") is not None

    def list_packages(self) -> list[Package]:
        result = run(["npm", "ls", "-g", "--json", "--depth=0"], timeout=30)
        # npm ls bisa return non-zero kalau ada peer dep warning, tapi JSON tetap valid.
        text = result.stdout or "{}"
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return []
        deps = data.get("dependencies", {}) or {}
        out: list[Package] = []
        for name, info in deps.items():
            if not isinstance(info, dict):
                continue
            ver = info.get("version", "")
            out.append(
                Package(
                    name=name,
                    display_name=name,
                    version=ver,
                    source=self.source_id,
                    summary="npm global package",
                    kind="app",
                    extra={"path": info.get("path", "")},
                )
            )
        return out

    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        argv = ["npm", "uninstall", "-g", package.name]
        plan = UninstallPlan(
            package=package,
            needs_root=False,
            command_preview=join_argv(argv),
        )
        warning = check_critical(package.name, self.source_id)
        if warning:
            plan.warnings.append(warning)
        return plan

    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        argv = ["npm", "uninstall", "-g", package.name]
        yield from stream(argv)
