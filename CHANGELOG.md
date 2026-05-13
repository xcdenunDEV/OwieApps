# Changelog

Format ini mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/),
dan project ini mengikuti [Semantic Versioning](https://semver.org/lang/id/).

## [0.1.0] - 2026-05-14

Rilis pertama.

### Added
- Sumber paket terpadu: APT (dpkg), Flatpak, Snap, pip (user/system),
  npm global, cargo
- Klasifikasi aplikasi vs library otomatis:
  - APT: dideteksi via `.desktop` file di `/usr/share/applications`
  - Flatpak: semua app
  - Snap: deteksi runtime/base vs aplikasi
  - pip user: cek `console_scripts` / `gui_scripts` entry points
  - npm/cargo: selalu app
- Analisis "Library terkait" untuk setiap aplikasi:
  - Status `safe` (aman dihapus, jadi orphan)
  - Status `shared` (masih dipakai paket lain) dengan daftar pemakainya
  - Status `unknown` (kemungkinan paket essential)
- Deep clean aman: APT purge, Flatpak `--delete-data`, Snap `--purge`,
  pip cache purge
- Dry-run dependency yang akan ikut terhapus, sebelum eksekusi
- Blacklist paket sistem kritis (bash, dpkg, libc6, kernel, dll)
- Privilege escalation via Polkit (`pkexec`)
- Riwayat uninstall di `~/.local/share/owieapps/history.json`
- Layout 3-panel resizable (sidebar / list / detail)
- Filter per sumber dan per kategori (Aplikasi/Library)
- Search realtime di header
- Toast notifications + progress dialog dengan log streaming
- Icon aplikasi kustom dan integrasi icon theme `hicolor`
- About dialog dengan tagline "Semua Apps milik Allah"

[0.1.0]: https://github.com/xcdenunDEV/OwieApps/releases/tag/v0.1.0
