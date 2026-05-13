"""Sidebar dengan filter per source + jumlah paket."""
from __future__ import annotations

from collections.abc import Callable

from gi.repository import Gtk


SOURCE_ITEMS: list[tuple[str, str, str]] = [
    # (source_id, label, icon_name)
    ("all", "Semua paket", "view-list-symbolic"),
    ("apt", "APT", "package-x-generic-symbolic"),
    ("flatpak", "Flatpak", "application-x-addon-symbolic"),
    ("snap", "Snap", "package-x-generic-symbolic"),
    ("pip-user", "pip (user)", "text-x-script-symbolic"),
    ("pip-system", "pip (system)", "text-x-script-symbolic"),
    ("npm", "npm", "text-x-script-symbolic"),
    ("cargo", "cargo", "text-x-script-symbolic"),
]

KIND_ITEMS: list[tuple[str, str, str]] = [
    ("apps", "Aplikasi", "applications-system-symbolic"),
    ("libs", "Library", "system-run-symbolic"),
    ("any", "Semua jenis", "view-list-symbolic"),
]


class Sidebar(Gtk.Box):
    def __init__(
        self,
        on_select: Callable[[str], None],
        on_kind_select: Callable[[str], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_size_request(220, -1)
        self._on_select = on_select
        self._on_kind_select = on_kind_select
        self._rows: dict[str, _SidebarRow] = {}
        self._kind_rows: dict[str, _SidebarRow] = {}
        self._loading = True

        # ====== Group 1: Kategori (Aplikasi / Library / Semua) ======
        kind_heading = Gtk.Label(label="Kategori")
        kind_heading.add_css_class("section-heading")
        kind_heading.set_xalign(0)
        self.append(kind_heading)

        self._kind_box = Gtk.ListBox()
        self._kind_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._kind_box.add_css_class("navigation-sidebar")
        self._kind_box.connect("row-selected", self._on_kind_row_selected)
        for kid, label, icon in KIND_ITEMS:
            row = _SidebarRow(kid, label, icon)
            self._kind_rows[kid] = row
            self._kind_box.append(row)
        self.append(self._kind_box)

        # ====== Group 2: Sumber ======
        heading = Gtk.Label(label="Sumber")
        heading.add_css_class("section-heading")
        heading.set_xalign(0)
        heading.set_margin_top(8)
        self.append(heading)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_row_selected)

        for sid, label, icon in SOURCE_ITEMS:
            row = _SidebarRow(sid, label, icon)
            self._rows[sid] = row
            self._listbox.append(row)

        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._listbox)
        scroller.set_vexpand(True)
        self.append(scroller)

    def select_default(self) -> None:
        """Pilih default setelah konsumen siap menerima callback."""
        first_kind = self._kind_box.get_row_at_index(0)
        if first_kind:
            self._kind_box.select_row(first_kind)
        first = self._listbox.get_row_at_index(0)
        if first:
            self._listbox.select_row(first)

    def update_count(self, source: str, n: int) -> None:
        row = self._rows.get(source)
        if row:
            row.set_count(n)

    def update_kind_count(self, kind_id: str, n: int) -> None:
        row = self._kind_rows.get(kind_id)
        if row:
            row.set_count(n)

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        for row in self._rows.values():
            row.set_loading(loading)
        for row in self._kind_rows.values():
            row.set_loading(loading)

    def _on_row_selected(self, _box, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        if isinstance(row, _SidebarRow):
            self._on_select(row.source_id)

    def _on_kind_row_selected(self, _box, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        if isinstance(row, _SidebarRow):
            self._on_kind_select(row.source_id)


class _SidebarRow(Gtk.ListBoxRow):
    def __init__(self, source_id: str, label: str, icon_name: str) -> None:
        super().__init__()
        self.source_id = source_id
        self._count = 0

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_start(10)
        box.set_margin_end(10)
        box.set_margin_top(6)
        box.set_margin_bottom(6)

        self._icon = Gtk.Image.new_from_icon_name(icon_name)
        box.append(self._icon)

        self._label = Gtk.Label(label=label, xalign=0)
        self._label.set_hexpand(True)
        box.append(self._label)

        self._count_label = Gtk.Label(label="…")
        self._count_label.add_css_class("dim-label")
        self._count_label.add_css_class("caption")
        box.append(self._count_label)

        self.set_child(box)

    def set_count(self, n: int) -> None:
        self._count = n
        self._count_label.set_label(str(n))

    def set_loading(self, loading: bool) -> None:
        if loading and self._count == 0:
            self._count_label.set_label("…")
