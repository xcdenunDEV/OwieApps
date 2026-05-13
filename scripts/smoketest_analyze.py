"""Cek analyze_dependencies untuk APT, pip, flatpak."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from owieapps.backend.registry import all_managers


def show(p, manager):
    infos = manager.analyze_dependencies(p)
    print(f"\n=== {p.display_name} [{p.source}] ({len(infos)} deps) ===")
    for info in infos[:10]:
        users_preview = ", ".join(info.used_by[:5])
        if len(info.used_by) > 5:
            users_preview += f", +{len(info.used_by) - 5} lagi"
        print(f"  [{info.status:<7}] {info.name:<35} -> {users_preview or '(no users listed)'}")
        if info.note:
            print(f"             note: {info.note}")


def main() -> int:
    for m in all_managers():
        if not m.is_available():
            continue
        pkgs = m.list_packages()
        apps = [p for p in pkgs if p.kind == "app"]
        if not apps:
            continue
        # Ambil 1 app untuk demo per source.
        sample = apps[0]
        # Kalau APT, coba cari yang punya banyak deps, misal cursor / brave / firefox.
        if m.source_id == "apt":
            for cand in apps:
                if cand.name in {"cursor", "brave-browser", "firefox", "code"}:
                    sample = cand
                    break
        show(sample, m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
