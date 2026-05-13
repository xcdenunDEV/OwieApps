"""GTK Application root."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from .. import __app_id__, __version__
from .window import OwieAppsWindow


class OwieAppsApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=__app_id__,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.set_resource_base_path(None)

    def do_activate(self) -> None:  # noqa: D401
        self._register_icons()
        self._load_css()
        win = self.props.active_window
        if not win:
            win = OwieAppsWindow(application=self)
        win.set_icon_name(__app_id__)
        win.present()

    def do_startup(self) -> None:  # noqa: D401
        Adw.Application.do_startup(self)
        self._setup_actions()

    def _register_icons(self) -> None:
        """Tambahkan folder icons/hicolor ke resource path icon theme."""
        from importlib.resources import files

        try:
            icons_dir = files(__package__).parent.joinpath("icons")
            display = Gdk.Display.get_default()
            if display is None:
                return
            theme = Gtk.IconTheme.get_for_display(display)
            theme.add_search_path(str(icons_dir))
        except Exception:  # noqa: BLE001
            pass

    def _load_css(self) -> None:
        provider = Gtk.CssProvider()
        from importlib.resources import files

        css_path = files(__package__).joinpath("style.css")
        provider.load_from_path(str(css_path))
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def _setup_actions(self) -> None:
        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", self._on_about)
        self.add_action(about)

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Primary>q"])

    def _on_about(self, *_args) -> None:
        about = Adw.AboutDialog(
            application_name="OwieApps",
            application_icon=__app_id__,
            developer_name="xcdenunDEV 🇮🇩",
            version=__version__,
            comments=(
                "Semua Apps milik Allah\n\n"
                "Manajer aplikasi & library terpadu untuk Linux."
            ),
            license_type=Gtk.License.MIT_X11,
            website="https://github.com/xcdenunDEV",
            issue_url="https://github.com/xcdenunDEV/OwieApps/issues",
            developers=["xcdenunDEV https://github.com/xcdenunDEV"],
            copyright="© 2026 xcdenunDEV",
        )
        about.present(self.props.active_window)
