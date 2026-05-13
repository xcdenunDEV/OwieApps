"""Riwayat uninstall, disimpan di ~/.local/share/owieapps/history.json."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


def _data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    p = Path(base) / "owieapps"
    p.mkdir(parents=True, exist_ok=True)
    return p


def history_path() -> Path:
    return _data_dir() / "history.json"


@dataclass
class HistoryEntry:
    timestamp: str
    package_name: str
    source: str
    version: str
    deep_clean: bool
    success: bool
    error: Optional[str] = None
    extra: dict = field(default_factory=dict)


def append(entry: HistoryEntry) -> None:
    path = history_path()
    items: list[dict] = []
    if path.exists():
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                items = []
        except (json.JSONDecodeError, OSError):
            items = []
    items.append(asdict(entry))
    # Batasi 500 entry terakhir.
    items = items[-500:]
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load() -> list[HistoryEntry]:
    path = history_path()
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    out: list[HistoryEntry] = []
    for item in raw:
        try:
            out.append(HistoryEntry(**item))
        except TypeError:
            continue
    return out


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
