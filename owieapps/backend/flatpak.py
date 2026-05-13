"""Flatpak adapter."""
from __future__ import annotations

from collections.abc import Iterator

from ..core.models import Package, UninstallOptions, UninstallPlan
from .base import PackageManager
from .runner import join_argv, run, stream, which


class FlatpakManager(PackageManager):
    source_id = "flatpak"
    display_name = "Flatpak"

    def is_available(self) -> bool:
        return which("flatpak") is not None

    def list_packages(self) -> list[Package]:
        # Kolom: application, name, version, branch, origin, installation, size
        cols = "application,name,version,branch,origin,installation,size,description"
        result = run(
            ["flatpak", "list", "--app", f"--columns={cols}"],
            timeout=30,
        )
        if not result.ok:
            return []
        out: list[Package] = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            while len(parts) < 8:
                parts.append("")
            app_id, name, version, branch, origin, installation, size_str, desc = parts[:8]
            if not app_id:
                continue
            out.append(
                Package(
                    name=app_id,
                    display_name=name or app_id,
                    version=version or branch,
                    source=self.source_id,
                    summary=desc,
                    size_bytes=_parse_flatpak_size(size_str),
                    kind="app",
                    extra={
                        "branch": branch,
                        "origin": origin,
                        "installation": installation,
                    },
                )
            )
        return out

    def dependencies(self, package: Package) -> list[str]:
        # Flatpak app punya runtime sebagai dependency utama.
        result = run(
            ["flatpak", "info", package.name],
            timeout=10,
        )
        if not result.ok:
            return []
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.lower().startswith("runtime:"):
                runtime = line.split(":", 1)[1].strip()
                return [runtime] if runtime else []
        return []

    def analyze_dependencies(self, package: Package):
        from ..core.models import DependencyInfo

        runtimes = self.dependencies(package)
        if not runtimes:
            return []
        # Untuk tiap runtime, cari app Flatpak lain yang pakai runtime sama.
        # `flatpak list --app --columns=application,runtime` memberi kolom runtime.
        result = run(
            ["flatpak", "list", "--app", "--columns=application,name,runtime"],
            timeout=10,
        )
        users_by_runtime: dict[str, list[str]] = {}
        if result.ok:
            for line in result.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) < 3:
                    continue
                app_id, name, runtime = parts[0].strip(), parts[1].strip(), parts[2].strip()
                if not runtime or app_id == package.name:
                    continue
                users_by_runtime.setdefault(runtime, []).append(name or app_id)

        infos: list[DependencyInfo] = []
        for rt in runtimes:
            users = sorted(users_by_runtime.get(rt, []))
            if users:
                infos.append(DependencyInfo(
                    name=rt,
                    status="shared",
                    used_by=users,
                ))
            else:
                infos.append(DependencyInfo(
                    name=rt,
                    status="safe",
                    note="Tidak ada aplikasi Flatpak lain yang memakai runtime ini.",
                ))
        return infos

    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        argv = self._build_argv(package, options)
        plan = UninstallPlan(
            package=package,
            needs_root=package.extra.get("installation") == "system",
            command_preview=join_argv(argv),
            freed_bytes=package.size_bytes,
        )
        if package.extra.get("installation") == "system":
            plan.warnings.append("Aplikasi ini terinstall sistem-wide, butuh password.")
        return plan

    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        argv = self._build_argv(package, options)
        # Flatpak punya sudo prompt sendiri untuk system install via polkit.
        yield from stream(argv)

    def cleanup_orphans(self) -> Iterator[tuple[str, str]]:
        argv = ["flatpak", "uninstall", "--unused", "--assumeyes"]
        yield from stream(argv)

    def _build_argv(self, package: Package, options: UninstallOptions) -> list[str]:
        argv = ["flatpak", "uninstall", "--assumeyes"]
        if options.deep_clean:
            argv.append("--delete-data")
        installation = package.extra.get("installation")
        if installation == "system":
            argv.append("--system")
        elif installation == "user":
            argv.append("--user")
        argv.append(package.name)
        return argv


def _parse_flatpak_size(raw: str) -> int | None:
    """Parse string ukuran flatpak: '12.3 MB', '1.4 GB', '512 kB'."""
    if not raw:
        return None
    raw = raw.strip()
    parts = raw.split()
    if len(parts) < 2:
        return None
    try:
        num = float(parts[0].replace(",", "."))
    except ValueError:
        return None
    unit = parts[1].lower()
    mult_map = {
        "b": 1, "byte": 1, "bytes": 1,
        "kb": 1024, "kib": 1024,
        "mb": 1024**2, "mib": 1024**2,
        "gb": 1024**3, "gib": 1024**3,
        "tb": 1024**4, "tib": 1024**4,
    }
    mult = mult_map.get(unit)
    if mult is None:
        return None
    return int(num * mult)
