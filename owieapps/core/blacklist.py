"""Daftar paket sistem yang dilindungi.

Menghapus paket-paket ini bisa membuat sistem tidak bisa boot
atau merusak dependency rantai. Aplikasi akan menampilkan
peringatan tegas dan default ke 'batal'.
"""
from __future__ import annotations

# Paket kritis APT - kalau ini hilang, sistem rusak.
APT_CRITICAL: frozenset[str] = frozenset({
    # Init & shell
    "systemd", "init", "bash", "dash", "sh",
    # Package management
    "dpkg", "apt", "apt-utils", "apt-get", "aptitude",
    "libapt-pkg6.0", "libapt-pkg-dev",
    # Core libraries
    "libc6", "libc-bin", "libstdc++6", "libgcc-s1",
    # Kernel
    "linux-image-generic", "linux-generic", "linux-headers-generic",
    # Python yang dipakai sistem
    "python3", "python3-minimal", "python3.10", "python3.11", "python3.12",
    # Polkit & sudo
    "policykit-1", "polkitd", "sudo", "pkexec",
    # Coreutils
    "coreutils", "util-linux", "findutils", "grep", "sed", "awk",
    # Mint-specific
    "mint-meta-core", "mint-meta-cinnamon", "mint-meta-mate", "mint-meta-xfce",
    "cinnamon", "cinnamon-core", "cinnamon-desktop-environment",
    # Display server
    "xorg", "xserver-xorg", "xwayland",
    # Login
    "lightdm", "gdm3", "sddm",
    # Network
    "network-manager", "systemd-resolved",
})

# Pip package yang biasanya dikelola oleh APT - jangan disentuh oleh pip.
PIP_APT_MANAGED: frozenset[str] = frozenset({
    "pip", "setuptools", "wheel", "distro-info", "PyGObject",
    "pycairo", "dbus-python", "python-apt",
})

# npm global packages yang sebaiknya tidak dihapus sembarangan.
NPM_PROTECTED: frozenset[str] = frozenset({
    "npm", "corepack",
})


def check_critical(name: str, source: str) -> str | None:
    """Return pesan warning kalau paket kritis, None kalau aman.

    Pesan akan ditampilkan di dialog konfirmasi.
    """
    name_lower = name.lower()

    if source == "apt":
        if name_lower in APT_CRITICAL:
            return (
                f"'{name}' adalah paket sistem kritis. "
                "Menghapusnya bisa membuat Linux Mint tidak bisa boot "
                "atau merusak desktop environment. Sangat tidak disarankan."
            )
        # Pattern-based check
        if name_lower.startswith(("linux-image-", "linux-headers-")):
            # Cek apakah ini kernel yang sedang berjalan dilakukan di backend.
            return None
        if name_lower in {"libc6", "libc-bin"}:
            return f"'{name}' adalah library C inti. Jangan dihapus."

    elif source in {"pip-user", "pip-system"}:
        if name in PIP_APT_MANAGED:
            return (
                f"'{name}' biasanya dikelola oleh APT (paket python3-{name.lower()}). "
                "Hapus melalui APT saja, bukan pip, untuk menghindari konflik."
            )

    elif source == "npm":
        if name_lower in NPM_PROTECTED:
            return f"'{name}' adalah komponen inti Node.js, jangan dihapus."

    return None
