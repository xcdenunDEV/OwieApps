"""Widget untuk satu baris paket di list."""
from __future__ import annotations

from gi.repository import Gtk

from ..core.models import Package


_SOURCE_LABELS = {
    "apt": "APT",
    "flatpak": "Flatpak",
    "snap": "Snap",
    "pip-user": "pip user",
    "pip-system": "pip system",
    "npm": "npm",
    "cargo": "cargo",
}


class PackageRow(Gtk.Box):
    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.add_css_class("package-row")
        self.set_margin_start(8)
        self.set_margin_end(8)

        # Icon untuk kind: applications-system untuk app, system-run untuk library.
        self._kind_icon = Gtk.Image()
        self._kind_icon.set_pixel_size(20)
        self.append(self._kind_icon)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_box.set_hexpand(True)
        self._name_lbl = Gtk.Label(xalign=0)
        self._name_lbl.add_css_class("name")
        self._name_lbl.set_ellipsize(3)  # END
        text_box.append(self._name_lbl)

        self._summary_lbl = Gtk.Label(xalign=0)
        self._summary_lbl.add_css_class("dim-label")
        self._summary_lbl.add_css_class("caption")
        self._summary_lbl.set_ellipsize(3)
        text_box.append(self._summary_lbl)

        self.append(text_box)

        self._size_lbl = Gtk.Label(xalign=1)
        self._size_lbl.add_css_class("dim-label")
        self._size_lbl.add_css_class("caption")
        self.append(self._size_lbl)

        self._badge = Gtk.Label()
        self._badge.add_css_class("source-badge")
        self.append(self._badge)

    def set_package(self, package: Package) -> None:
        self._name_lbl.set_label(package.display_name)
        summary = package.summary or package.version
        if package.version and package.summary:
            summary = f"{package.version} · {package.summary}"
        self._summary_lbl.set_label(summary)
        self._size_lbl.set_label(package.human_size())

        if package.kind == "app":
            self._kind_icon.set_from_icon_name("applications-system-symbolic")
            self._kind_icon.set_tooltip_text("Aplikasi")
            self._kind_icon.remove_css_class("dim-label")
        else:
            self._kind_icon.set_from_icon_name("system-run-symbolic")
            self._kind_icon.set_tooltip_text("Library / dependency")
            self._kind_icon.add_css_class("dim-label")

        # Reset class lalu set sesuai source.
        for css_class in list(self._badge.get_css_classes()):
            if css_class != "source-badge":
                self._badge.remove_css_class(css_class)
        self._badge.add_css_class(package.source)
        self._badge.set_label(_SOURCE_LABELS.get(package.source, package.source))
