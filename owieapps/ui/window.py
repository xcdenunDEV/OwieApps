"""Main window: layout 3-panel (sidebar / list / detail)."""
from __future__ import annotations

from collections.abc import Iterable

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from ..backend.registry import manager_by_source
from ..core.models import Package
from .detail_pane import DetailPane
from .loader import PackageLoader
from .package_row import PackageRow
from .sidebar import Sidebar
from .uninstall_dialog import UninstallDialog


SOURCE_ORDER = ["apt", "flatpak", "snap", "pip-user", "pip-system", "npm", "cargo"]
SOURCE_LABELS = {
    "apt": "APT",
    "flatpak": "Flatpak",
    "snap": "Snap",
    "pip-user": "pip (user)",
    "pip-system": "pip (system)",
    "npm": "npm",
    "cargo": "cargo",
}


class PackageItem(GObject.Object):
    """Wrapper Package supaya bisa masuk Gio.ListStore."""

    __gtype_name__ = "OwiePackageItem"

    def __init__(self, package: Package) -> None:
        super().__init__()
        self._package = package

    @property
    def package(self) -> Package:
        return self._package


class OwieAppsWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_title("OwieApps")
        self.set_default_size(1280, 780)

        self._all_packages: list[Package] = []
        self._packages_by_source: dict[str, list[Package]] = {}
        self._current_filter_source: str = "all"
        self._current_filter_kind: str = "apps"
        self._search_text: str = ""
        self._toast_overlay = Adw.ToastOverlay()
        self._build_ui()
        self._start_load()

    # ---------------- UI BUILD ----------------

    def _build_ui(self) -> None:
        # Header bar
        header = Adw.HeaderBar()
        title = Adw.WindowTitle.new("OwieApps", "Manajer aplikasi & library")
        header.set_title_widget(title)
        self._title_widget = title

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Cari paket...")
        self._search_entry.set_hexpand(True)
        self._search_entry.connect("search-changed", self._on_search_changed)
        header.pack_start(self._search_entry)

        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Refresh daftar paket")
        refresh_btn.connect("clicked", lambda *_: self._start_load())
        header.pack_end(refresh_btn)

        menu = Gio.Menu()
        menu.append("Bersihkan paket orphan (APT)", "win.cleanup_apt")
        menu.append("Bersihkan paket tidak terpakai (Flatpak)", "win.cleanup_flatpak")
        menu.append("Tentang OwieApps", "app.about")
        menu_btn = Gtk.MenuButton()
        menu_btn.set_icon_name("open-menu-symbolic")
        menu_btn.set_menu_model(menu)
        header.pack_end(menu_btn)

        self._setup_actions()

        # Sidebar
        self._sidebar = Sidebar(
            on_select=self._on_source_selected,
            on_kind_select=self._on_kind_selected,
        )

        # Package list
        self._list_store = Gio.ListStore(item_type=PackageItem)
        self._filter_model = Gtk.FilterListModel(model=self._list_store)
        self._filter = Gtk.CustomFilter.new(self._filter_func)
        self._filter_model.set_filter(self._filter)
        self._sort_model = Gtk.SortListModel(model=self._filter_model)
        self._sort_model.set_sorter(
            Gtk.CustomSorter.new(
                lambda a, b, _: (a.package.display_name.lower() > b.package.display_name.lower())
                - (a.package.display_name.lower() < b.package.display_name.lower())
            )
        )
        self._selection = Gtk.SingleSelection(model=self._sort_model)
        self._selection.connect("selection-changed", self._on_selection_changed)

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._row_setup)
        factory.connect("bind", self._row_bind)
        self._list_view = Gtk.ListView(model=self._selection, factory=factory)
        self._list_view.add_css_class("navigation-sidebar")
        self._list_view.connect("activate", self._on_row_activated)

        list_scroller = Gtk.ScrolledWindow()
        list_scroller.set_child(self._list_view)
        list_scroller.set_hexpand(True)
        list_scroller.set_vexpand(True)

        # Empty state untuk loading
        self._loading_status = Adw.StatusPage(
            icon_name="content-loading-symbolic",
            title="Memuat daftar paket...",
            description="Memindai semua sumber. Ini bisa beberapa detik.",
        )

        self._list_stack = Gtk.Stack()
        self._list_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._list_stack.add_named(self._loading_status, "loading")
        self._list_stack.add_named(list_scroller, "list")
        self._list_stack.add_named(
            Adw.StatusPage(
                icon_name="edit-find-symbolic",
                title="Tidak ada paket",
                description="Tidak ada paket yang cocok dengan filter saat ini.",
            ),
            "empty",
        )
        self._list_stack.set_visible_child_name("loading")

        # Detail pane
        self._detail = DetailPane(on_uninstall=self._on_uninstall_clicked)

        # Layout 3-panel dengan Gtk.Paned supaya bisa di-resize.
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        list_box.append(self._list_stack)

        # Wrap detail dengan box berukuran minimum supaya tidak collapse total.
        self._detail.set_size_request(280, -1)
        self._sidebar.set_size_request(180, -1)

        # Inner paned: list | detail (drag pembatas kanan).
        inner_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        inner_paned.set_start_child(list_box)
        inner_paned.set_end_child(self._detail)
        inner_paned.set_resize_start_child(True)
        inner_paned.set_resize_end_child(True)
        inner_paned.set_shrink_start_child(False)
        inner_paned.set_shrink_end_child(False)
        inner_paned.set_wide_handle(True)
        # Default: detail pane mendapat ~420 px dari awal.
        inner_paned.set_position(640)
        self._inner_paned = inner_paned

        # Outer paned: sidebar | (list+detail).
        outer_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        outer_paned.set_start_child(self._sidebar)
        outer_paned.set_end_child(inner_paned)
        outer_paned.set_resize_start_child(False)
        outer_paned.set_resize_end_child(True)
        outer_paned.set_shrink_start_child(False)
        outer_paned.set_shrink_end_child(False)
        outer_paned.set_wide_handle(True)
        outer_paned.set_position(220)
        self._outer_paned = outer_paned

        # Set posisi awal yang masuk akal setelah window punya ukuran.
        # Window default 1180; sidebar 220, detail 420 → list ~ 540.
        self.connect("notify::default-width", self._on_window_resized)

        # Toolbar view
        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.set_content(outer_paned)

        self._toast_overlay.set_child(toolbar_view)
        self.set_content(self._toast_overlay)

        # Sekarang filter sudah siap, pilih default.
        self._sidebar.select_default()
        # Atur posisi detail pane setelah window di-realize.
        GLib.idle_add(self._set_initial_paned_positions)

    def _setup_actions(self) -> None:
        a1 = Gio.SimpleAction.new("cleanup_apt", None)
        a1.connect("activate", lambda *_: self._cleanup_orphans("apt"))
        self.add_action(a1)
        a2 = Gio.SimpleAction.new("cleanup_flatpak", None)
        a2.connect("activate", lambda *_: self._cleanup_orphans("flatpak"))
        self.add_action(a2)

    def _set_initial_paned_positions(self) -> bool:
        # Pakai ukuran nyata window untuk hitung posisi.
        width = self.get_width() or self.get_default_size().width or 1180
        # Sidebar: 220 px. Detail: 38% dari ruang sisanya, minimum 360.
        sidebar_w = 220
        remaining = max(width - sidebar_w, 600)
        detail_w = max(int(remaining * 0.38), 360)
        list_w = remaining - detail_w
        self._outer_paned.set_position(sidebar_w)
        self._inner_paned.set_position(list_w)
        return False  # one-shot

    def _on_window_resized(self, *_args) -> None:
        # Saat default-width berubah (misal saat first show), pasang posisi.
        # Tidak menimpa posisi user setelah pertama kali.
        pass

    # ---------------- LOAD ----------------

    def _start_load(self) -> None:
        self._list_stack.set_visible_child_name("loading")
        self._all_packages = []
        self._packages_by_source = {}
        self._list_store.remove_all()
        self._sidebar.set_loading(True)
        self._detail.show_placeholder()

        self._loader = PackageLoader(
            on_source_loaded=self._on_source_loaded,
            on_finished=self._on_load_finished,
            on_error=self._on_load_error,
        )
        self._loader.start()

    def _on_source_loaded(self, source: str, packages: list[Package]) -> None:
        self._packages_by_source[source] = packages
        self._all_packages.extend(packages)
        for p in packages:
            self._list_store.append(PackageItem(p))
        self._sidebar.update_count(source, len(packages))
        self._update_total_count()

    def _on_load_finished(self) -> None:
        self._sidebar.set_loading(False)
        self._refresh_visibility()
        if not self._all_packages:
            self._list_stack.set_visible_child_name("empty")

    def _on_load_error(self, source: str, message: str) -> None:
        self._toast(f"Gagal memuat {source}: {message}")

    # ---------------- FILTERING ----------------

    def _filter_func(self, item: PackageItem) -> bool:
        pkg = item.package
        if self._current_filter_kind == "apps" and pkg.kind != "app":
            return False
        if self._current_filter_kind == "libs" and pkg.kind != "library":
            return False
        if self._current_filter_source != "all" and pkg.source != self._current_filter_source:
            return False
        if self._search_text:
            needle = self._search_text.lower()
            if needle not in pkg.display_name.lower() and needle not in pkg.name.lower():
                return False
        return True

    def _refresh_visibility(self) -> None:
        self._filter.changed(Gtk.FilterChange.DIFFERENT)
        n = self._sort_model.get_n_items()
        if not self._all_packages:
            self._list_stack.set_visible_child_name("loading")
        elif n == 0:
            self._list_stack.set_visible_child_name("empty")
        else:
            self._list_stack.set_visible_child_name("list")

    def _on_source_selected(self, source: str) -> None:
        self._current_filter_source = source
        self._refresh_visibility()

    def _on_kind_selected(self, kind_id: str) -> None:
        self._current_filter_kind = kind_id
        self._refresh_visibility()

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self._search_text = entry.get_text().strip()
        self._refresh_visibility()

    # ---------------- LIST ROW ----------------

    def _row_setup(self, _factory, list_item: Gtk.ListItem) -> None:
        list_item.set_child(PackageRow())

    def _row_bind(self, _factory, list_item: Gtk.ListItem) -> None:
        item: PackageItem = list_item.get_item()
        row: PackageRow = list_item.get_child()
        row.set_package(item.package)

    def _on_selection_changed(self, *_args) -> None:
        idx = self._selection.get_selected()
        if idx == Gtk.INVALID_LIST_POSITION:
            self._detail.show_placeholder()
            return
        item: PackageItem = self._sort_model.get_item(idx)
        if item is None:
            return
        self._detail.set_package(item.package)

    def _on_row_activated(self, _list_view, _position: int) -> None:
        # Activate via double-click langsung buka uninstall flow.
        idx = self._selection.get_selected()
        if idx == Gtk.INVALID_LIST_POSITION:
            return
        item: PackageItem = self._sort_model.get_item(idx)
        if item:
            self._on_uninstall_clicked(item.package)

    # ---------------- UNINSTALL ----------------

    def _on_uninstall_clicked(self, package: Package) -> None:
        manager = manager_by_source(package.source)
        if manager is None:
            self._toast(f"Adapter untuk {package.source} tidak ditemukan.")
            return
        dialog = UninstallDialog(
            manager=manager,
            package=package,
            on_finished=self._on_uninstall_finished,
        )
        dialog.present(self)

    def _on_uninstall_finished(self, package: Package, success: bool) -> None:
        if success:
            self._toast(f"'{package.display_name}' berhasil dihapus.")
            # Refresh list-nya saja untuk source ini.
            self._reload_source(package.source)
        else:
            self._toast(f"Penghapusan '{package.display_name}' gagal atau dibatalkan.")

    def _reload_source(self, source: str) -> None:
        manager = manager_by_source(source)
        if manager is None:
            return

        def work():
            try:
                pkgs = manager.list_packages()
            except Exception:  # noqa: BLE001
                pkgs = []
            GLib.idle_add(self._apply_source_reload, source, pkgs)

        import threading
        threading.Thread(target=work, daemon=True).start()

    def _apply_source_reload(self, source: str, packages: list[Package]) -> bool:
        # Hapus dari list_store yang source-nya cocok, lalu append yang baru.
        kept: list[PackageItem] = []
        n = self._list_store.get_n_items()
        for i in range(n):
            item: PackageItem = self._list_store.get_item(i)
            if item.package.source != source:
                kept.append(item)
        self._list_store.remove_all()
        for k in kept:
            self._list_store.append(k)
        for p in packages:
            self._list_store.append(PackageItem(p))
        self._packages_by_source[source] = packages
        self._all_packages = [
            p for s, lst in self._packages_by_source.items() for p in lst
        ]
        self._sidebar.update_count(source, len(packages))
        self._update_total_count()
        self._refresh_visibility()
        return False

    def _update_total_count(self) -> None:
        self._sidebar.update_count("all", len(self._all_packages))
        apps = sum(1 for p in self._all_packages if p.kind == "app")
        libs = sum(1 for p in self._all_packages if p.kind == "library")
        self._sidebar.update_kind_count("apps", apps)
        self._sidebar.update_kind_count("libs", libs)
        self._sidebar.update_kind_count("any", len(self._all_packages))
        self._title_widget.set_subtitle(
            f"{apps} aplikasi · {libs} library"
        )

    # ---------------- ORPHAN CLEANUP ----------------

    def _cleanup_orphans(self, source: str) -> None:
        manager = manager_by_source(source)
        if manager is None:
            return
        from .progress_dialog import ProgressDialog

        dlg = ProgressDialog(
            title=f"Bersihkan orphan: {manager.display_name}",
            generator_factory=lambda: manager.cleanup_orphans(),
            on_done=lambda success: self._on_cleanup_done(source, success),
        )
        dlg.present(self)

    def _on_cleanup_done(self, source: str, success: bool) -> None:
        if success:
            self._toast("Pembersihan selesai.")
            self._reload_source(source)
        else:
            self._toast("Pembersihan gagal atau dibatalkan.")

    # ---------------- UTILITY ----------------

    def _toast(self, message: str) -> None:
        toast = Adw.Toast.new(message)
        toast.set_timeout(4)
        self._toast_overlay.add_toast(toast)
