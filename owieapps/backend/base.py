"""Interface dasar untuk semua package manager adapter."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator

from ..core.models import DependencyInfo, Package, UninstallOptions, UninstallPlan


class PackageManager(ABC):
    """Adapter untuk satu sumber paket (apt, flatpak, dll)."""

    source_id: str
    display_name: str

    @abstractmethod
    def is_available(self) -> bool:
        """Apakah package manager ini terinstall dan bisa dipakai."""

    @abstractmethod
    def list_packages(self) -> list[Package]:
        """List semua paket yang terinstall dari source ini."""

    @abstractmethod
    def plan_uninstall(self, package: Package, options: UninstallOptions) -> UninstallPlan:
        """Dry-run: hitung apa saja yang akan terhapus + warning."""

    @abstractmethod
    def uninstall(
        self, package: Package, options: UninstallOptions
    ) -> Iterator[tuple[str, str]]:
        """Eksekusi uninstall, yield ('stdout'|'stderr'|'exit', line)."""

    def cleanup_orphans(self) -> Iterator[tuple[str, str]]:
        """Override kalau source mendukung autoremove / unused cleanup."""
        yield ("stdout", f"{self.display_name}: tidak ada cleanup orphan tersedia.")
        yield ("exit", "0")

    def dependencies(self, package: Package) -> list[str]:
        """List nama paket lain (di source yang sama) yang dipakai oleh `package`.

        Default: kosong. Override di adapter yang punya akses ke metadata dependency.
        """
        return []

    def analyze_dependencies(self, package: Package) -> list[DependencyInfo]:
        """Analisis tiap dependency: aman dihapus atau masih dipakai paket lain.

        Default: panggil dependencies() lalu tandai semuanya 'unknown'.
        Override di adapter yang bisa hitung reverse-dependency.
        """
        return [
            DependencyInfo(name=d, status="unknown")
            for d in self.dependencies(package)
        ]
