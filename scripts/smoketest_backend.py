"""Smoketest backend: cek setiap manager bisa list paket."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from owieapps.backend.registry import all_managers  # noqa: E402


def main() -> int:
    for m in all_managers():
        avail = m.is_available()
        marker = "OK " if avail else "—  "
        print(f"{marker}{m.source_id:<14} {m.display_name}")
        if not avail:
            continue
        try:
            pkgs = m.list_packages()
        except Exception as exc:  # noqa: BLE001
            print(f"    ERROR: {exc}")
            continue
        print(f"    {len(pkgs)} paket")
        for p in pkgs[:3]:
            print(f"      - {p.display_name} ({p.version}) [{p.human_size()}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
