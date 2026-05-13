"""pip adapter (user & system scope)."""
from __future__ import annotations

import json
import sys
from collections.abc import Iterator

from ..core.blacklist import check_critical
from ..core.models import Package, UninstallOptions, UninstallPlan
from .base import PackageManager
from .runner import join_argv, run, stream, which, with_pkexec


class _PipBase(PackageManager):
    """Base untuk pip user dan pip system."""

    scope: str  # 'user' atau 'system'

    @property
    def source_id(self) -> str:  # type: ignore[override]
        return f"pip-{self.scope}"

    def is_available(self) -> bool:
        return which("pip3") is not None or which("pip") is not None

    def _pip_cmd(self) -> list[str]:
        # Pakai 'python3 -m pip' supaya konsisten.
        return [sys.executable, "-m", "pip"]

    def list_packages(self) -> list[Package]:
        argv = [*self._pip_cmd(), "list", "--format=json", "--disable-pip-version-check"]
        if self.scope == "user":
            argv.append("--user")
        result = run(argv, timeout=30)
        if not result.ok:
            return []
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError:
            return []
        out: list[Package] = []
        app_names = self._load_app_names()
        for item in data:
            name = item.get("name", "")
            ver = item.get("version", "")
            if not name:
                continue
            kind = "app" if name.lower() in app_names else "library"
            out.append(
                Package(
                    name=name,
                    display_name=name,
                    version=ver,
                    source=self.source_id,
                    summary=f"Python package ({self.scope})",
                    kind=kind,
                )
            )
        return out

    @staticmethod
    def _load_app_names() -> set[str]:
        """Set nama distribusi pip yang punya console_scripts atau gui_scripts."""
        names: set[str] = set()
        try:
            from importlib import metadata as md
        except ImportError:
            return names
        try:
            dists = list(md.distributions())
        except Exception:  # noqa: BLE001
            return names
        for dist in dists:
            try:
                eps = dist.entry_points
            except Exception:  # noqa: BLE001
                continue
            has_script = False
            try:
                for ep in eps:
                    group = getattr(ep, "group", "") or ""
                    if group in {"console_scripts", "gui_scripts"}:
                        has_script = True
                        break
            except Exception:  # noqa: BLE001
                continue
            if has_script:
                dn = (dist.metadata.get("Name") or "").lower()
                if dn:
                    names.add(dn)
        return names

    def dependencies(self, package: Package) -> list[str]:
        try:
            from importlib import metadata as md
            dist = md.distribution(package.name)
        except Exception:  # noqa: BLE001
            return []
        return self._extract_requires(dist.requires or [])

    @staticmethod
    def _extract_requires(reqs) -> list[str]:
        out: list[str] = []
        for r in reqs:
            # Format: 'foo (>=1.0)' atau 'foo>=1.0; extra == "dev"'
            # atau 'foo<2,>=1.5' (multi-constraint dipisah koma).
            # Skip optional extras (extra == ...).
            if "extra ==" in r or "; extra " in r:
                continue
            name_part = r.split(";", 1)[0]
            name_part = name_part.split(",", 1)[0]
            name_part = name_part.split("[", 1)[0]
            name_part = name_part.split("(", 1)[0]
            for sep in ("<=", ">=", "==", "!=", "~=", "<", ">", " "):
                if sep in name_part:
                    name_part = name_part.split(sep, 1)[0]
                    break
            name_part = name_part.strip()
            if name_part:
                out.append(name_part)
        return out

    def analyze_dependencies(self, package: Package):
        """Untuk pip, tahu siapa yang juga pakai library lewat reverse-dep map."""
        from ..core.models import DependencyInfo
        try:
            from importlib import metadata as md
        except ImportError:
            return []

        try:
            target = md.distribution(package.name)
        except Exception:  # noqa: BLE001
            return []
        own_deps = self._extract_requires(target.requires or [])
        if not own_deps:
            return []

        # Bangun reverse-dep map: dependency_name (lower) -> set(distribution_name)
        reverse: dict[str, set[str]] = {}
        try:
            dists = list(md.distributions())
        except Exception:  # noqa: BLE001
            dists = []
        # Set nama distribution app (punya entry_points scripts) — untuk highlight.
        app_names = self._load_app_names()
        for dist in dists:
            try:
                name = (dist.metadata.get("Name") or "").strip()
            except Exception:  # noqa: BLE001
                continue
            if not name:
                continue
            try:
                reqs = self._extract_requires(dist.requires or [])
            except Exception:  # noqa: BLE001
                continue
            for r in reqs:
                reverse.setdefault(r.lower(), set()).add(name)

        infos: list[DependencyInfo] = []
        target_name = (target.metadata.get("Name") or package.name).strip()
        for dep in own_deps:
            users_set = reverse.get(dep.lower(), set()) - {target_name}
            if not users_set:
                infos.append(DependencyInfo(
                    name=dep,
                    status="safe",
                    used_by=[],
                    note="Tidak ada paket lain yang menggunakannya.",
                ))
                continue
            users = sorted(users_set)
            # Pisah app vs library biar tampilannya jelas.
            apps = [u for u in users if u.lower() in app_names]
            others = [u for u in users if u.lower() not in app_names]
            shown = apps + others[: max(0, 8 - len(apps))]
            extra = len(others) - max(0, 8 - len(apps))
            note = ""
            if extra > 0:
                note = f"+{extra} library lain"
            infos.append(DependencyInfo(
                name=dep,
                status="shared",
                used_by=shown,
                note=note,
            ))
        return infos

    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        plan = UninstallPlan(
            package=package,
            needs_root=(self.scope == "system"),
        )
        warning = check_critical(package.name, self.source_id)
        if warning:
            plan.warnings.append(warning)
        argv = self._build_argv(package)
        if self.scope == "system":
            argv = with_pkexec(argv)
        plan.command_preview = join_argv(argv)
        if options.deep_clean:
            plan.warnings.append(
                "pip tidak punya 'deep clean' sungguhan. Cache pip dibersihkan terpisah."
            )
        return plan

    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        argv = self._build_argv(package)
        if self.scope == "system":
            argv = with_pkexec(argv)
        yield from stream(argv)
        if options.deep_clean:
            # Bersihkan cache pip - aman, tidak butuh root untuk user cache.
            cache_argv = [*self._pip_cmd(), "cache", "purge"]
            yield ("stdout", "")
            yield ("stdout", "Membersihkan cache pip...")
            yield from stream(cache_argv)

    def _build_argv(self, package: Package) -> list[str]:
        return [*self._pip_cmd(), "uninstall", "--yes", package.name]


class PipUserManager(_PipBase):
    scope = "user"
    display_name = "pip (user)"


class PipSystemManager(_PipBase):
    scope = "system"
    display_name = "pip (system)"

    def list_packages(self) -> list[Package]:
        # Untuk sistem, ambil tanpa --user. Tapi kalau pip system butuh root
        # (PEP 668 di Mint baru), tetap coba list dulu.
        argv = [*self._pip_cmd(), "list", "--format=json", "--disable-pip-version-check"]
        result = run(argv, timeout=30)
        if not result.ok:
            return []
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError:
            return []
        # Filter: ambil yang BUKAN --user (untuk hindari duplikasi).
        # Cara sederhana: ambil pip list --user dulu, lalu kurangi.
        user_argv = [*self._pip_cmd(), "list", "--user", "--format=json", "--disable-pip-version-check"]
        user_result = run(user_argv, timeout=30)
        user_names: set[str] = set()
        if user_result.ok:
            try:
                user_data = json.loads(user_result.stdout)
                user_names = {item.get("name", "") for item in user_data}
            except json.JSONDecodeError:
                pass
        out: list[Package] = []
        for item in data:
            name = item.get("name", "")
            if not name or name in user_names:
                continue
            ver = item.get("version", "")
            # pip-system: paket-paket di sini sebagian besar APT-managed
            # (python3-foo). Klasifikasi semua sebagai 'library' supaya tidak
            # memberikan false positive 'app'. Aplikasi sebenarnya muncul di
            # APT via .desktop file.
            out.append(
                Package(
                    name=name,
                    display_name=name,
                    version=ver,
                    source=self.source_id,
                    summary="Python package (system)",
                    kind="library",
                )
            )
        return out
