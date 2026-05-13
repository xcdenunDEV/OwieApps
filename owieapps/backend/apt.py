"""APT / dpkg adapter."""
from __future__ import annotations

import os
import re
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from ..core.blacklist import check_critical
from ..core.models import DependencyInfo, Package, UninstallOptions, UninstallPlan
from .base import PackageManager
from .runner import join_argv, run, stream, which, with_pkexec


class AptManager(PackageManager):
    source_id = "apt"
    display_name = "APT"

    # Cache: set paket APT yang dianggap 'app' (punya .desktop user-facing).
    # Dibangun lazy + di-refresh kalau usia > 60 detik.
    _app_pkgs_cache: set[str] | None = None
    _app_pkgs_cache_at: float = 0.0
    _app_pkgs_lock = threading.Lock()
    _APP_CACHE_TTL = 60.0

    def is_available(self) -> bool:
        return which("dpkg-query") is not None and which("apt-get") is not None

    def list_packages(self) -> list[Package]:
        # Format: name\tversion\tinstalled-size(KB)\tarch\tdescription
        # dpkg-query memakai \t sebagai separator yang aman.
        fmt = "${Package}\t${Version}\t${Installed-Size}\t${Architecture}\t${binary:Summary}\n"
        result = run(["dpkg-query", "-W", "-f", fmt])
        if not result.ok:
            return []

        # Bangun set paket yang punya .desktop file → kategori 'app'.
        # Dicache supaya analyze_dependencies bisa pakai juga.
        app_pkgs = self._cached_app_packages()

        out: list[Package] = []
        for line in result.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            name, version, size_kb, arch, summary = parts[:5]
            if not name:
                continue
            try:
                size_bytes: int | None = int(size_kb) * 1024 if size_kb.strip() else None
            except ValueError:
                size_bytes = None
            display = name if arch in {"all", "amd64"} else f"{name}:{arch}"
            kind = "app" if name in app_pkgs else "library"
            out.append(
                Package(
                    name=name,
                    display_name=display,
                    version=version,
                    source=self.source_id,
                    summary=summary,
                    size_bytes=size_bytes,
                    kind=kind,
                    extra={"arch": arch},
                )
            )
        return out

    @classmethod
    def _cached_app_packages(cls) -> set[str]:
        with cls._app_pkgs_lock:
            now = time.time()
            cache = cls._app_pkgs_cache
            if cache is not None and (now - cls._app_pkgs_cache_at) < cls._APP_CACHE_TTL:
                return cache
            cache = cls._collect_app_packages()
            cls._app_pkgs_cache = cache
            cls._app_pkgs_cache_at = now
            return cache

    @staticmethod
    def _collect_app_packages() -> set[str]:
        """Return nama paket APT yang memiliki .desktop file user-facing.

        Kita pakai dpkg -S untuk reverse-lookup file → paket.
        """
        desktop_dirs = [
            "/usr/share/applications",
            "/usr/local/share/applications",
        ]
        files: list[str] = []
        for d in desktop_dirs:
            try:
                for name in os.listdir(d):
                    if not name.endswith(".desktop"):
                        continue
                    path = os.path.join(d, name)
                    # Skip yang NoDisplay=true (utility hidden).
                    if AptManager._is_hidden_desktop(path):
                        continue
                    files.append(path)
            except OSError:
                continue
        if not files:
            return set()
        result = run(["dpkg", "-S", *files], timeout=30)
        # `dpkg -S` exit 1 kalau sebagian file tidak match. Tetap parse stdout
        # selama ada output, karena banyak .desktop manual yang tidak punya pemilik.
        if not result.stdout:
            return set()
        out: set[str] = set()
        for line in result.stdout.splitlines():
            # Format: 'pkgname: /path/to/file'
            if ":" not in line:
                continue
            pkg = line.split(":", 1)[0].strip()
            # Multi-arch entry: 'pkgname:arch'
            pkg = pkg.split(":")[0]
            if pkg:
                out.add(pkg)
        return out

    @staticmethod
    def _is_hidden_desktop(path: str) -> bool:
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("NoDisplay=") and line.split("=", 1)[1].lower() == "true":
                        return True
                    if line.startswith("Hidden=") and line.split("=", 1)[1].lower() == "true":
                        return True
        except OSError:
            return False
        return False

    def dependencies(self, package: Package) -> list[str]:
        """Return paket APT yang menjadi dependency langsung dari `package`."""
        result = run(["apt-cache", "depends", "--no-recommends", package.name], timeout=15)
        if not result.ok:
            return []
        deps: list[str] = []
        seen: set[str] = set()
        for line in result.stdout.splitlines():
            # Format: '  Depends: libfoo' atau '  Depends: <virtual>'
            line = line.strip()
            m = re.match(r"^(?:Depends|PreDepends):\s+(\S+)", line)
            if not m:
                continue
            dep = m.group(1)
            if dep.startswith("<") or dep == package.name:
                continue
            if dep not in seen:
                seen.add(dep)
                deps.append(dep)
        return deps

    def analyze_dependencies(self, package: Package):
        """Untuk tiap dependency: tentukan aman dihapus atau shared, dan siapa
        aplikasi lain yang juga memakainya.

        Strategi:
        1. Ambil daftar dep langsung dari apt-cache depends.
        2. Simulasi `apt-get -s remove --auto-remove <pkg>`. Apt menyebut paket
           mana yang ikut terhapus (Remv) — itu yang 'safe' (orphan).
        3. Untuk dep yang TIDAK masuk Remv, lib itu masih dipakai paket lain.
           Cari siapa pemakainya pakai apt-cache rdepends --installed.
        4. Filter pemakai: tampilkan hanya yang aplikasi (punya .desktop) supaya
           ringkas. Kalau tidak ada app pemakai, sebut sebagai 'system library'.
        """
        from ..core.models import DependencyInfo

        deps = self.dependencies(package)
        if not deps:
            return []

        # 1) Simulasi auto-remove untuk tahu mana yang akan ikut hilang.
        sim = run(
            ["apt-get", "-s", "remove", "--auto-remove", "--yes", package.name],
            timeout=30,
        )
        will_remove: set[str] = set()
        if sim.ok:
            for line in sim.stdout.splitlines():
                m = re.match(r"^(?:Remv|Purg)\s+(\S+)", line)
                if m:
                    will_remove.add(m.group(1))
        # Jangan masukkan paket itu sendiri.
        will_remove.discard(package.name)

        # 2) Untuk dep yang tidak akan terhapus, cari pemakai lain.
        app_pkgs = self._cached_app_packages()
        infos: list[DependencyInfo] = []
        for dep in deps:
            if dep in will_remove:
                infos.append(DependencyInfo(
                    name=dep,
                    status="safe",
                    used_by=[],
                    note="Akan ikut terhapus otomatis bila pakai 'Hapus orphan'.",
                ))
                continue
            users = self._reverse_deps_apps(dep, exclude=package.name, app_pkgs=app_pkgs)
            if users["apps"] or users["other"]:
                # Daftar tampilan: prioritaskan apps, baru tambah ringkas berapa paket sistem.
                shown = list(users["apps"])
                extra = len(users["other"])
                note_parts = []
                if extra:
                    note_parts.append(f"+{extra} paket sistem lain")
                infos.append(DependencyInfo(
                    name=dep,
                    status="shared",
                    used_by=shown,
                    note=" ".join(note_parts),
                ))
            else:
                # Tidak ada pemakai terdeteksi tapi apt-get juga tidak menandai
                # sebagai removable. Ini biasanya dependency essential / manually
                # kept. Tandai unknown supaya user tahu untuk hati-hati.
                infos.append(DependencyInfo(
                    name=dep,
                    status="unknown",
                    used_by=[],
                    note="Tidak terdeteksi pemakai langsung, tapi APT mempertahankannya.",
                ))
        return infos

    @staticmethod
    def _reverse_deps_apps(
        dep_name: str, exclude: str, app_pkgs: set[str]
    ) -> dict[str, list[str]]:
        """Return dict: {'apps': [...], 'other': [...]} - paket terinstall yang
        tergantung pada dep_name, dipisah app vs library/sistem lain.
        """
        result = run(
            ["apt-cache", "rdepends", "--installed", "--no-recommends", dep_name],
            timeout=15,
        )
        if not result.ok:
            return {"apps": [], "other": []}
        apps: list[str] = []
        other: list[str] = []
        seen: set[str] = set()
        in_reverse_section = False
        for line in result.stdout.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith("reverse depends"):
                in_reverse_section = True
                continue
            if not in_reverse_section:
                continue
            # Baris paket: '  pkgname' atau '  pkgname:arch' atau '|pkgname'
            if not line.startswith("  ") and not line.startswith(" |"):
                continue
            name = stripped.lstrip("|").strip()
            # Multi-arch suffix: 'foo:i386'
            name = name.split(":")[0]
            if not name or name == exclude or name in seen:
                continue
            seen.add(name)
            if name in app_pkgs:
                apps.append(name)
            else:
                other.append(name)
        apps.sort()
        return {"apps": apps, "other": other}

    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        plan = UninstallPlan(package=package, needs_root=True)

        warning = check_critical(package.name, self.source_id)
        if warning:
            plan.warnings.append(warning)

        action = "purge" if options.deep_clean else "remove"
        sim_argv = ["apt-get", "-s", action, "--yes", package.name]
        result = run(sim_argv, timeout=30)
        if result.ok:
            plan.will_remove = self._parse_simulate(result.stdout)
            freed = self._parse_freed(result.stdout)
            if freed is not None:
                plan.freed_bytes = freed
        else:
            plan.warnings.append(
                "Tidak bisa simulasi (apt-get -s gagal): " + result.stderr.strip().splitlines()[0]
                if result.stderr.strip()
                else "Tidak bisa simulasi penghapusan."
            )

        real_argv = self._build_uninstall_argv(package, options)
        plan.command_preview = join_argv(real_argv)
        return plan

    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        argv = self._build_uninstall_argv(package, options)
        yield from stream(with_pkexec(argv))

    def cleanup_orphans(self) -> Iterator[tuple[str, str]]:
        argv = ["apt-get", "autoremove", "--yes"]
        yield from stream(with_pkexec(argv))

    # ---- helpers ----

    def _build_uninstall_argv(self, package: Package, options: UninstallOptions) -> list[str]:
        action = "purge" if options.deep_clean else "remove"
        argv = ["apt-get", action, "--yes", "--no-install-recommends", package.name]
        if options.remove_orphans:
            # apt-get tidak punya flag combined, tapi kita bisa rangkai shell-free
            # dengan menjalankan dua proses berurutan di layer yang lebih atas.
            # Untuk kesederhanaan, autoremove dipanggil terpisah lewat cleanup_orphans.
            pass
        return argv

    @staticmethod
    def _parse_simulate(text: str) -> list[str]:
        """Ambil daftar paket dari output `apt-get -s`.

        Baris yang relevan diawali 'Remv ' atau 'Purg '.
        """
        out: list[str] = []
        for line in text.splitlines():
            m = re.match(r"^(Remv|Purg)\s+(\S+)", line)
            if m:
                out.append(m.group(2))
        return out

    @staticmethod
    def _parse_freed(text: str) -> int | None:
        """Cari baris 'After this operation, X kB disk space will be freed.'"""
        for line in text.splitlines():
            m = re.search(
                r"([\d.,]+)\s*(B|kB|MB|GB)\s+disk space will be freed",
                line,
                re.IGNORECASE,
            )
            if m:
                num = float(m.group(1).replace(",", ""))
                unit = m.group(2).lower()
                mult = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3}[unit]
                return int(num * mult)
        return None
