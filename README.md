# OwieApps

> Semua Apps milik Allah

Manajer aplikasi & library terpadu untuk Linux Mint. Lihat dan uninstall paket dari APT, Flatpak, Snap, pip, npm, dan cargo dalam satu tempat.

Dibuat dengan Python 3 + GTK4 + libadwaita oleh [xcdenunDEV](https://github.com/xcdenunDEV) 🇮🇩

## Fitur

- **Sumber terpadu**: APT (dpkg), Flatpak, Snap, pip (user & system), npm global, cargo
- **Kategori**: pisahkan Aplikasi (yang user pakai langsung) dari Library (dependency)
- **Library terkait**: untuk setiap aplikasi, lihat dependency-nya plus status:
  - 🟢 **safe** — aman dihapus, tidak dipakai paket lain
  - 🟡 **shared** — masih dipakai aplikasi lain (daftarnya terlihat)
  - 🟠 **unknown** — kemungkinan paket essential
- **Deep clean aman**: APT purge + autoremove, Flatpak `--delete-data`, Snap `--purge`, pip cache purge
- **Dry-run**: untuk APT, lihat paket apa yang ikut terhapus sebelum eksekusi
- **Blacklist**: paket sistem kritis (bash, dpkg, libc6, kernel, dll) butuh konfirmasi tegas
- **Privilege aman**: app jalan sebagai user biasa, hanya operasi sistem minta password via `pkexec`
- **History**: catatan paket yang dihapus tersimpan di `~/.local/share/owieapps/history.json`
- **Layout fleksibel**: pembatas panel bisa di-drag bebas

## Persyaratan

- Linux dengan Python 3.10+
- GTK 4 + libadwaita
- Polkit (`pkexec`)

Di Linux Mint / Ubuntu:

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 policykit-1
```

## Instalasi

### Pakai `.deb` (Linux Mint / Ubuntu / Debian)

Download `owieapps_*.deb` dari [Releases](https://github.com/xcdenunDEV/OwieApps/releases) lalu:

```bash
sudo apt install ./owieapps_0.1.0_all.deb
```

Setelah terinstall, OwieApps muncul di menu aplikasi atau jalankan:

```bash
owieapps
```

### Jalankan dari source

```bash
git clone https://github.com/xcdenunDEV/OwieApps.git
cd OwieApps
./run.sh
```

Atau:

```bash
python3 -m owieapps
```

## Build `.deb` sendiri

```bash
sudo apt install dpkg-dev fakeroot rsync
./packaging/build-deb.sh
# Output: dist/owieapps_<version>_all.deb
```

## Struktur

```
owieapps/
├── backend/        # adapter per package manager
├── core/           # model, blacklist, history
├── ui/             # GTK4 + Adw widgets
├── icons/          # icon theme (hicolor)
└── __main__.py
```

## Lisensi

MIT — lihat file [LICENSE](LICENSE).
