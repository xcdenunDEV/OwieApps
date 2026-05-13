"""Entry point untuk `python3 -m owieapps`."""
from __future__ import annotations

import sys

from .ui.app import OwieAppsApplication


def main() -> int:
    app = OwieAppsApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
