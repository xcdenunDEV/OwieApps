"""Model data inti untuk OwieApps."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Package:
    """Representasi seragam sebuah paket dari source manapun."""

    name: str
    """ID/nama unik di package manager-nya (untuk uninstall)."""

    display_name: str
    """Nama yang tampak ramah ke user."""

    version: str
    source: str
    """Nama source: 'apt', 'flatpak', 'snap', 'pip-user', 'pip-system', 'npm', 'cargo'."""

    summary: str = ""
    size_bytes: Optional[int] = None
    installed_date: Optional[str] = None
    kind: str = "library"
    """'app' = aplikasi yang user pakai langsung, 'library' = dependency/runtime."""

    extra: dict = field(default_factory=dict)
    """Data tambahan spesifik source (path, branch, runtime, requires, dll)."""

    @property
    def uid(self) -> str:
        """ID unik lintas-source untuk dipakai di UI."""
        return f"{self.source}::{self.name}"

    def human_size(self) -> str:
        if self.size_bytes is None:
            return "—"
        size = float(self.size_bytes)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} PB"


@dataclass
class UninstallOptions:
    """Opsi tambahan saat uninstall."""

    deep_clean: bool = False
    """Buang config + cache (apt purge, flatpak --delete-data, snap --purge)."""

    remove_orphans: bool = False
    """Setelah uninstall, jalankan apt autoremove / flatpak uninstall --unused."""


@dataclass
class UninstallPlan:
    """Hasil dry-run yang ditampilkan ke user sebelum eksekusi."""

    package: Package
    will_remove: list[str] = field(default_factory=list)
    """Paket lain yang ikut terhapus (dependency)."""

    warnings: list[str] = field(default_factory=list)
    freed_bytes: Optional[int] = None
    needs_root: bool = False
    command_preview: str = ""


@dataclass
class DependencyInfo:
    """Info satu dependency lengkap dengan analisis keamanan hapus."""

    name: str
    status: str
    """'safe' = jadi orphan kalau paket terhapus.
       'shared' = masih dipakai paket lain, akan tetap ada.
       'unknown' = tidak bisa ditentukan."""

    used_by: list[str] = field(default_factory=list)
    """Daftar paket lain yang juga membutuhkan library ini (kalau diketahui)."""

    note: str = ""
