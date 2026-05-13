"""Registry adapter: deteksi & koleksi semua package manager yang tersedia."""
from __future__ import annotations

from .apt import AptManager
from .base import PackageManager
from .cargo import CargoManager
from .flatpak import FlatpakManager
from .npm import NpmManager
from .pip import PipSystemManager, PipUserManager
from .snap import SnapManager


def all_managers() -> list[PackageManager]:
    """Return instance setiap manager (tidak peduli available atau tidak).

    Caller harus filter pakai .is_available() kalau perlu.
    """
    return [
        AptManager(),
        FlatpakManager(),
        SnapManager(),
        PipUserManager(),
        PipSystemManager(),
        NpmManager(),
        CargoManager(),
    ]


def available_managers() -> list[PackageManager]:
    return [m for m in all_managers() if m.is_available()]


def manager_by_source(source: str) -> PackageManager | None:
    for m in all_managers():
        if m.source_id == source:
            return m
    return None
