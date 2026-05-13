"""Cek klasifikasi app vs library + dependency lookup."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from owieapps.backend.registry import all_managers  # noqa: E402


def main() -> int:
    for m in all_managers():
        if not m.is_available():
            continue
        pkgs = m.list_packages()
        apps = [p for p in pkgs if p.kind == "app"]
        libs = [p for p in pkgs if p.kind == "library"]
        print(f"{m.source_id:<14} total={len(pkgs):<6} apps={len(apps):<5} libs={len(libs)}")
        for p in apps[:3]:
            deps = m.dependencies(p)
            print(f"  app: {p.display_name:<30} deps={len(deps)}: {', '.join(deps[:5])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
