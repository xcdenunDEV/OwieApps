"""Helper subprocess: jalankan command, capture output, dan stream realtime.

- `run()` untuk one-shot (list paket, dry-run): blocking, return CompletedProcess.
- `stream()` untuk uninstall: yield baris demi baris supaya UI bisa
  menampilkan progress live.
- `with_pkexec()` untuk operasi yang butuh root (apt, snap).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Optional


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def run(
    argv: list[str],
    *,
    timeout: Optional[float] = 60,
    env: Optional[dict[str, str]] = None,
) -> CommandResult:
    """Jalankan command, capture stdout+stderr, return hasilnya."""
    full_env = os.environ.copy()
    # Pastikan output stabil & non-interaktif.
    full_env.setdefault("LC_ALL", "C")
    full_env.setdefault("DEBIAN_FRONTEND", "noninteractive")
    if env:
        full_env.update(env)
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=full_env,
            check=False,
        )
        return CommandResult(proc.returncode, proc.stdout or "", proc.stderr or "")
    except FileNotFoundError as exc:
        return CommandResult(127, "", f"Command not found: {exc}")
    except subprocess.TimeoutExpired:
        return CommandResult(124, "", f"Timeout setelah {timeout}s")


def stream(
    argv: list[str],
    *,
    env: Optional[dict[str, str]] = None,
) -> Iterator[tuple[str, str]]:
    """Yield ('stdout'|'stderr'|'exit', line/code) realtime.

    Cocok dipakai dari thread UI supaya bisa append ke text view.
    """
    full_env = os.environ.copy()
    full_env.setdefault("LC_ALL", "C")
    full_env.setdefault("DEBIAN_FRONTEND", "noninteractive")
    if env:
        full_env.update(env)
    try:
        proc = subprocess.Popen(  # noqa: S603 - argv list, no shell
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=full_env,
        )
    except FileNotFoundError as exc:
        yield ("stderr", f"Command not found: {exc}")
        yield ("exit", "127")
        return

    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            yield ("stdout", line.rstrip("\n"))
    finally:
        proc.stdout.close()
        proc.wait()
        yield ("exit", str(proc.returncode))


def with_pkexec(argv: list[str]) -> list[str]:
    """Bungkus argv dengan pkexec kalau bukan root.

    pkexec akan menampilkan dialog Polkit minta password.
    """
    if os.geteuid() == 0:
        return argv
    pk = which("pkexec")
    if not pk:
        # Fallback: tidak ada pkexec, kembalikan apa adanya. Caller akan
        # dapat error permission denied yang bisa ditampilkan ke user.
        return argv
    return [pk, "--disable-internal-agent", *argv]


def join_argv(argv: Iterable[str]) -> str:
    """Format argv sebagai string yang aman ditampilkan ke user (preview)."""
    import shlex

    return " ".join(shlex.quote(a) for a in argv)
