"""Detail pane: info paket yang dipilih + tombol uninstall."""
from __future__ import annotations

import threading
from collections.abc import Callable

from gi.repository import Adw, GLib, Gtk

from ..backend.registry import manager_by_source
from ..core.models import DependencyInfo, Package


_SOURCE_LABELS = {
    "apt": "APT (paket sistem)",
    "flatpak": "Flatpak",
    "snap": "Snap",
    "pip-user": "pip — Python (user)",
    "pip-system": "pip — Python (system)",
    "npm": "npm — Node.js global",
    "cargo": "cargo — Rust binary",
}


class DetailPane(Gtk.Box):
    def __init__(self, on_uninstall: Callable[[Package], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_size_request(320, -1)
        self._on_uninstall = on_uninstall

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

        # Placeholder
        placeholder = Adw.StatusPage(
            icon_name="info-symbolic",
            title="Pilih sebuah paket",
            description="Klik salah satu paket untuk melihat detail dan opsi penghapusan.",
        )
        self._stack.add_named(placeholder, "placeholder")

        # Detail content
        self._detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._detail_box.add_css_class("detail-pane")
        self._detail_box.set_margin_top(14)
        self._detail_box.set_margin_bottom(14)
        self._detail_box.set_margin_start(14)
        self._detail_box.set_margin_end(14)

        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._title = Gtk.Label(xalign=0)
        self._title.add_css_class("detail-name")
        self._title.set_wrap(True)
        self._title.set_hexpand(True)
        title_box.append(self._title)

        self._kind_badge = Gtk.Label()
        self._kind_badge.add_css_class("source-badge")
        self._kind_badge.set_valign(Gtk.Align.START)
        title_box.append(self._kind_badge)
        self._detail_box.append(title_box)

        self._source_lbl = Gtk.Label(xalign=0)
        self._source_lbl.add_css_class("detail-meta")
        self._detail_box.append(self._source_lbl)

        # Group: meta info
        group = Adw.PreferencesGroup()
        self._row_id = Adw.ActionRow(title="ID paket")
        self._row_id.add_css_class("property")
        group.add(self._row_id)
        self._row_version = Adw.ActionRow(title="Versi")
        group.add(self._row_version)
        self._row_size = Adw.ActionRow(title="Ukuran")
        group.add(self._row_size)
        self._row_extra = Adw.ActionRow(title="Info tambahan")
        group.add(self._row_extra)
        self._detail_box.append(group)

        self._summary_lbl = Gtk.Label(xalign=0)
        self._summary_lbl.set_wrap(True)
        self._summary_lbl.add_css_class("dim-label")
        self._detail_box.append(self._summary_lbl)

        # Section: Library terkait
        self._deps_group = Adw.PreferencesGroup()
        self._deps_group.set_title("Library terkait")
        self._deps_group.set_visible(False)
        self._deps_status_row = Adw.ActionRow()
        self._deps_status_row.set_title("Memuat...")
        self._deps_group.add(self._deps_status_row)
        self._detail_box.append(self._deps_group)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        self._detail_box.append(spacer)

        # Action buttons
        actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._uninstall_btn = Gtk.Button(label="Hapus paket")
        self._uninstall_btn.add_css_class("destructive-action")
        self._uninstall_btn.add_css_class("pill")
        self._uninstall_btn.connect("clicked", self._on_uninstall_clicked)
        actions.append(self._uninstall_btn)
        self._detail_box.append(actions)

        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._detail_box)
        scroller.set_vexpand(True)
        self._stack.add_named(scroller, "detail")

        self.append(self._stack)
        self._stack.set_visible_child_name("placeholder")
        self._current: Package | None = None
        self._deps_request_id = 0

    def show_placeholder(self) -> None:
        self._current = None
        self._stack.set_visible_child_name("placeholder")

    def set_package(self, package: Package) -> None:
        self._current = package
        self._title.set_label(package.display_name)
        self._source_lbl.set_label(_SOURCE_LABELS.get(package.source, package.source))

        # Kind badge
        for css_class in list(self._kind_badge.get_css_classes()):
            if css_class != "source-badge":
                self._kind_badge.remove_css_class(css_class)
        if package.kind == "app":
            self._kind_badge.set_label("APLIKASI")
            self._kind_badge.add_css_class("apt")  # warna accent
        else:
            self._kind_badge.set_label("LIBRARY")
            self._kind_badge.add_css_class("pip-system")

        self._row_id.set_subtitle(package.name)
        self._row_version.set_subtitle(package.version or "—")
        self._row_size.set_subtitle(package.human_size())
        extra_str = self._format_extra(package)
        self._row_extra.set_subtitle(extra_str or "—")
        self._row_extra.set_visible(bool(extra_str))
        self._summary_lbl.set_label(package.summary or "")
        self._summary_lbl.set_visible(bool(package.summary))
        self._stack.set_visible_child_name("detail")

        # Load dependencies async, hanya untuk app (atau saat user pilih library
        # dan ingin tahu library lain yang dia butuh).
        self._load_dependencies(package)

    def _load_dependencies(self, package: Package) -> None:
        # Reset section dengan rebuild group.
        parent = self._deps_group.get_parent()
        if parent is not None:
            parent.remove(self._deps_group)
        self._deps_group = Adw.PreferencesGroup()
        self._deps_group.set_title(
            "Library terkait" if package.kind == "app" else "Library yang dibutuhkan"
        )
        loading_row = Adw.ActionRow(title="Menganalisis dependency...")
        loading_row.set_subtitle("Memeriksa apakah masing-masing aman dihapus.")
        loading_row.add_css_class("dim-label")
        self._deps_group.add(loading_row)
        self._detail_box.insert_child_after(self._deps_group, self._summary_lbl)
        self._deps_group.set_visible(True)

        self._deps_request_id += 1
        request_id = self._deps_request_id

        manager = manager_by_source(package.source)
        if manager is None:
            self._set_deps_message("Adapter tidak tersedia.")
            return

        def work():
            try:
                infos = manager.analyze_dependencies(package)
            except Exception as exc:  # noqa: BLE001
                infos = None
                error = str(exc)
            else:
                error = None
            GLib.idle_add(self._apply_deps, request_id, infos, error)

        threading.Thread(target=work, daemon=True).start()

    def _apply_deps(self, request_id: int, infos, error) -> bool:
        if request_id != self._deps_request_id:
            return False
        # Rebuild group untuk hapus loading row.
        parent = self._deps_group.get_parent()
        if parent is not None:
            parent.remove(self._deps_group)
        self._deps_group = Adw.PreferencesGroup()
        package = self._current
        if package is None:
            return False

        is_app = package.kind == "app"
        self._deps_group.set_title(
            "Library terkait" if is_app else "Library yang dibutuhkan"
        )

        if error:
            row = Adw.ActionRow(title="Gagal memuat dependency")
            row.set_subtitle(error)
            self._deps_group.add(row)
        elif infos is None or not infos:
            row = Adw.ActionRow(title="(tidak ada dependency terdeteksi)")
            row.add_css_class("dim-label")
            self._deps_group.add(row)
        else:
            n_safe = sum(1 for d in infos if d.status == "safe")
            n_shared = sum(1 for d in infos if d.status == "shared")
            n_unknown = sum(1 for d in infos if d.status == "unknown")
            parts = []
            if n_safe:
                parts.append(f"{n_safe} aman dihapus")
            if n_shared:
                parts.append(f"{n_shared} dipakai bersama")
            if n_unknown:
                parts.append(f"{n_unknown} tidak diketahui")
            self._deps_group.set_description(
                "Hijau: aman dihapus (orphan, tidak dipakai paket lain). "
                "Kuning: masih dipakai aplikasi/paket lain — biarkan saja.\n"
                + " · ".join(parts)
            )

            # Sort: safe dulu (paling penting buat user), lalu shared, lalu unknown.
            order = {"safe": 0, "shared": 1, "unknown": 2}
            infos_sorted = sorted(infos, key=lambda d: (order.get(d.status, 3), d.name.lower()))
            for info in infos_sorted[:80]:
                self._deps_group.add(self._make_dep_row(info))
            if len(infos_sorted) > 80:
                row = Adw.ActionRow(title=f"...dan {len(infos_sorted) - 80} lainnya")
                row.add_css_class("dim-label")
                self._deps_group.add(row)

        self._detail_box.insert_child_after(self._deps_group, self._summary_lbl)
        self._deps_group.set_visible(True)
        return False

    def _make_dep_row(self, info: DependencyInfo) -> Adw.ExpanderRow:
        row = Adw.ExpanderRow()
        row.set_title(info.name)

        if info.status == "safe":
            icon_name = "emblem-default-symbolic"
            subtitle = "Aman dihapus — tidak dipakai paket lain"
            badge_class = "badge-safe"
        elif info.status == "shared":
            icon_name = "emblem-shared-symbolic"
            n = len(info.used_by)
            subtitle = f"Dipakai juga oleh {n} paket lain"
            if info.note:
                subtitle += f" · {info.note}"
            badge_class = "badge-shared"
        else:
            icon_name = "dialog-question-symbolic"
            subtitle = "Status tidak jelas"
            if info.note:
                subtitle += f" · {info.note}"
            badge_class = "badge-unknown"

        row.set_subtitle(subtitle)
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.add_css_class(badge_class)
        row.add_prefix(icon)

        # Daftar pemakai (collapsible). Hanya tampilkan kalau ada user.
        if info.used_by:
            for user in info.used_by[:30]:
                user_row = Adw.ActionRow()
                user_row.set_title(user)
                user_icon = Gtk.Image.new_from_icon_name("applications-system-symbolic")
                user_icon.add_css_class("dim-label")
                user_row.add_prefix(user_icon)
                row.add_row(user_row)
            if len(info.used_by) > 30:
                more = Adw.ActionRow()
                more.set_title(f"...dan {len(info.used_by) - 30} lainnya")
                more.add_css_class("dim-label")
                row.add_row(more)
        else:
            # Tidak ada child? Disable expander supaya tidak bisa di-click sia-sia.
            row.set_enable_expansion(False)
        return row

    def _set_deps_message(self, msg: str) -> None:
        parent = self._deps_group.get_parent()
        if parent is not None:
            parent.remove(self._deps_group)
        self._deps_group = Adw.PreferencesGroup()
        row = Adw.ActionRow(title=msg)
        row.add_css_class("dim-label")
        self._deps_group.add(row)
        self._detail_box.insert_child_after(self._deps_group, self._summary_lbl)
        self._deps_group.set_visible(True)

    def _format_extra(self, p: Package) -> str:
        parts: list[str] = []
        for k, v in p.extra.items():
            if v in (None, "", "-"):
                continue
            parts.append(f"{k}: {v}")
        return ", ".join(parts)

    def _on_uninstall_clicked(self, _btn) -> None:
        if self._current is not None:
            self._on_uninstall(self._current)
