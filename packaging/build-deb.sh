#!/usr/bin/env bash
# Build .deb package untuk OwieApps tanpa debhelper.
# Output: dist/owieapps_<version>_all.deb
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="$(grep -E '^__version__' owieapps/__init__.py | sed -E 's/.*"([^"]+)".*/\1/')"
ARCH="all"
PKG_NAME="owieapps"
DEB_NAME="${PKG_NAME}_${VERSION}_${ARCH}"
STAGE="$ROOT/dist/${DEB_NAME}"

echo "==> Build OwieApps ${VERSION} (.deb)"

# Bersihkan stage lama.
rm -rf "$STAGE"
mkdir -p "$STAGE"

# 1) Salin source Python ke /usr/lib/python3/dist-packages/owieapps
PY_DEST="$STAGE/usr/lib/python3/dist-packages/owieapps"
mkdir -p "$PY_DEST"
# Hanya source code yang diperlukan (kecuali cache dan icons besar).
rsync -a \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    "$ROOT/owieapps/" "$PY_DEST/"

# 2) Wrapper /usr/bin/owieapps
mkdir -p "$STAGE/usr/bin"
cat > "$STAGE/usr/bin/owieapps" <<'EOF'
#!/usr/bin/env python3
from owieapps.__main__ import main
import sys
sys.exit(main())
EOF
chmod 0755 "$STAGE/usr/bin/owieapps"

# 3) .desktop file
mkdir -p "$STAGE/usr/share/applications"
cp "$ROOT/packaging/io.github.owieapps.OwieApps.desktop" \
   "$STAGE/usr/share/applications/io.github.owieapps.OwieApps.desktop"

# 4) Icons (system-wide, bukan package-bundled).
for size in 256x256 512x512 scalable; do
    src="$ROOT/owieapps/icons/hicolor/$size/apps/io.github.owieapps.OwieApps.png"
    if [[ -f "$src" ]]; then
        dst="$STAGE/usr/share/icons/hicolor/$size/apps/"
        mkdir -p "$dst"
        cp "$src" "$dst"
    fi
done

# 5) Dokumen
mkdir -p "$STAGE/usr/share/doc/$PKG_NAME"
cp "$ROOT/README.md" "$STAGE/usr/share/doc/$PKG_NAME/README.md"
cp "$ROOT/CHANGELOG.md" "$STAGE/usr/share/doc/$PKG_NAME/CHANGELOG.md"
gzip -9n -c "$ROOT/CHANGELOG.md" > "$STAGE/usr/share/doc/$PKG_NAME/changelog.gz"

# Copyright file (wajib di Debian policy).
cat > "$STAGE/usr/share/doc/$PKG_NAME/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: OwieApps
Source: https://github.com/xcdenunDEV/OwieApps

Files: *
Copyright: 2026 xcdenunDEV <muhainunanwar218280048@gmail.com>
License: MIT

License: MIT
 Permission is hereby granted, free of charge, to any person obtaining a copy
 of this software and associated documentation files (the "Software"), to deal
 in the Software without restriction, including without limitation the rights
 to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 copies of the Software, and to permit persons to whom the Software is
 furnished to do so, subject to the following conditions:
 .
 The above copyright notice and this permission notice shall be included in
 all copies or substantial portions of the Software.
 .
 THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
 THE SOFTWARE.
EOF

# 6) DEBIAN/control
mkdir -p "$STAGE/DEBIAN"
INSTALLED_KB=$(du -ks "$STAGE/usr" | awk '{print $1}')
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $VERSION
Section: admin
Priority: optional
Architecture: $ARCH
Installed-Size: $INSTALLED_KB
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, policykit-1
Recommends: flatpak, snapd
Maintainer: xcdenunDEV <muhainunanwar218280048@gmail.com>
Homepage: https://github.com/xcdenunDEV/OwieApps
Description: Manajer aplikasi & library terpadu untuk Linux
 OwieApps menggabungkan APT, Flatpak, Snap, pip, npm, dan cargo dalam
 satu antarmuka GTK4 + libadwaita yang minimalis.
 .
 Memisahkan aplikasi dari library, menampilkan dependency yang aman
 dihapus vs yang masih dipakai paket lain, dan mendukung deep clean
 aman lewat purge config dan autoremove orphan.
EOF

# postinst: refresh icon cache + desktop database.
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v gtk4-update-icon-cache >/dev/null 2>&1; then
    gtk4-update-icon-cache -q -f /usr/share/icons/hicolor || true
elif command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

# postrm: refresh icon cache setelah uninstall.
cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
case "$1" in
    remove|purge)
        if command -v gtk4-update-icon-cache >/dev/null 2>&1; then
            gtk4-update-icon-cache -q -f /usr/share/icons/hicolor || true
        fi
        if command -v update-desktop-database >/dev/null 2>&1; then
            update-desktop-database -q /usr/share/applications || true
        fi
        ;;
esac
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postrm"

# 7) Build .deb
cd "$ROOT/dist"
fakeroot dpkg-deb --build --root-owner-group "$DEB_NAME"

echo
echo "==> Selesai: $ROOT/dist/${DEB_NAME}.deb"
ls -lh "$ROOT/dist/${DEB_NAME}.deb"
