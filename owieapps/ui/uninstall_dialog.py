"""Dialog konfirmasi uninstall: dry-run, opsi deep clean, dan eksekusi."""
from __future__ import annotations

import threading
from collections.abc import Callable

from gi.repository import Adw, GLib, Gtk

from ..backend.base import PackageManager
from ..core import history
from ..core.blacklist import APT_CRITICAL
from ..core.models import Package, UninstallOptions, UninstallPlan
from .progress_dialog import ProgressDialog


class UninstallDialog(Adw.Dialog):
    def __init__(
        self,
        manager: PackageManager,
        package: Package,
        on_finished: Callable[[Package, bool], None],
    ) -> None:
        super().__init__()
        self._manager = manager
        self._package = package
        self._on_finished = on_finished
        self._plan: UninstallPlan | None = None
        self._options = UninstallOptions()

        self.set_title("Hapus paket")
        self.set_content_width(560)
        self.set_content_height(560)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(False)
        toolbar.add_top_bar(header)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_bottom(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)

        # Package summary
        summary_group = Adw.PreferencesGroup(title=package.display_name)
        row = Adw.ActionRow(title="Sumber", subtitle=manager.display_name)
        summary_group.add(row)
        row = Adw.ActionRow(title="Versi", subtitle=package.version or "—")
        summary_group.add(row)
        row = Adw.ActionRow(title="Ukuran", subtitle=package.human_size())
        summary_group.add(row)
        outer.append(summary_group)

        # Options
        opt_group = Adw.PreferencesGroup(title="Opsi penghapusan")
        self._deep_row = Adw.SwitchRow()
        self._deep_row.set_title("Deep clean")
        self._deep_row.set_subtitle(
            "APT: purge config · Flatpak: hapus data · Snap: --purge · pip: cache purge"
        )
        self._deep_row.connect("notify::active", self._on_options_changed)
        opt_group.add(self._deep_row)

        self._orphan_row = Adw.SwitchRow()
        self._orphan_row.set_title("Hapus dependency orphan setelahnya")
        self._orphan_row.set_subtitle(
            "Jalankan apt autoremove / flatpak --unused setelah uninstall"
        )
        self._orphan_row.connect("notify::active", self._on_options_changed)
        opt_group.add(self._orphan_row)
        outer.append(opt_group)

        # Plan box (akan diisi dry-run)
        self._plan_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.append(self._plan_box)

        self._warning_lbl = Gtk.Label(xalign=0)
        self._warning_lbl.set_wrap(True)
        self._warning_lbl.set_visible(False)
        outer.append(self._warning_lbl)

        # Action buttons
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Batal")
        cancel.connect("clicked", lambda *_: self.close())
        btn_box.append(cancel)

        self._confirm_btn = Gtk.Button(label="Hapus")
        self._confirm_btn.add_css_class("destructive-action")
        self._confirm_btn.connect("clicked", self._on_confirm)
        btn_box.append(self._confirm_btn)
        outer.append(btn_box)

        scroller = Gtk.ScrolledWindow()
        scroller.set_child(outer)
        scroller.set_vexpand(True)
        toolbar.set_content(scroller)
        self.set_child(toolbar)

        # Initial dry-run
        self._refresh_plan()

    def _on_options_changed(self, *_args) -> None:
        self._options = UninstallOptions(
            deep_clean=self._deep_row.get_active(),
            remove_orphans=self._orphan_row.get_active(),
        )
        self._refresh_plan()

    def _refresh_plan(self) -> None:
        # Bersihkan plan_box
        while child := self._plan_box.get_first_child():
            self._plan_box.remove(child)

        loading = Gtk.Label(label="Menghitung dependency yang akan terhapus...")
        loading.set_xalign(0)
        loading.add_css_class("dim-label")
        self._plan_box.append(loading)

        opts = UninstallOptions(
            deep_clean=self._deep_row.get_active(),
            remove_orphans=self._orphan_row.get_active(),
        )

        def work():
            try:
                plan = self._manager.plan_uninstall(self._package, opts)
            except Exception as exc:  # noqa: BLE001
                plan = UninstallPlan(
                    package=self._package,
                    warnings=[f"Gagal menghitung plan: {exc}"],
                )
            GLib.idle_add(self._apply_plan, plan)

        threading.Thread(target=work, daemon=True).start()

    def _apply_plan(self, plan: UninstallPlan) -> bool:
        self._plan = plan
        while child := self._plan_box.get_first_child():
            self._plan_box.remove(child)

        # Tampilkan command preview
        if plan.command_preview:
            cmd_group = Adw.PreferencesGroup(title="Perintah yang akan dijalankan")
            cmd_row = Adw.ActionRow()
            cmd_lbl = Gtk.Label(label=plan.command_preview, xalign=0)
            cmd_lbl.add_css_class("monospace")
            cmd_lbl.set_wrap(True)
            cmd_lbl.set_selectable(True)
            cmd_row.set_child(cmd_lbl)
            cmd_group.add(cmd_row)
            self._plan_box.append(cmd_group)

        # Tampilkan paket lain yang ikut terhapus
        if plan.will_remove:
            others = [n for n in plan.will_remove if n != self._package.name]
            if others:
                impact = Adw.PreferencesGroup(
                    title=f"{len(others)} paket dependency ikut terhapus"
                )
                # Tampilkan max 8, sisanya ringkas.
                for name in others[:8]:
                    r = Adw.ActionRow(title=name)
                    impact.add(r)
                if len(others) > 8:
                    r = Adw.ActionRow(title=f"...dan {len(others) - 8} paket lainnya")
                    impact.add(r)
                self._plan_box.append(impact)

        if plan.freed_bytes:
            mb = plan.freed_bytes / (1024 * 1024)
            note = Gtk.Label(label=f"Akan membebaskan ~{mb:.1f} MB", xalign=0)
            note.add_css_class("dim-label")
            self._plan_box.append(note)

        # Warnings
        critical = self._is_critical()
        if critical or plan.warnings:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.add_css_class("danger-box" if critical else "warning-box")
            if critical:
                title = Gtk.Label(xalign=0)
                title.set_markup("<b>⚠ Paket sistem kritis</b>")
                box.append(title)
            for w in plan.warnings:
                lbl = Gtk.Label(label=w, xalign=0)
                lbl.set_wrap(True)
                box.append(lbl)
            self._warning_lbl.set_visible(False)
            self._plan_box.append(box)

        # Disable confirm kalau kritis dan user belum re-enable.
        if critical:
            self._confirm_btn.set_label("Saya paham risikonya, hapus")
            self._confirm_btn.set_sensitive(True)
        else:
            self._confirm_btn.set_label("Hapus")
            self._confirm_btn.set_sensitive(True)
        return False

    def _is_critical(self) -> bool:
        if self._package.source != "apt":
            return False
        return self._package.name.lower() in APT_CRITICAL

    def _on_confirm(self, _btn) -> None:
        if self._plan is None:
            return

        if self._is_critical():
            # Konfirmasi ekstra dengan dialog tegas.
            dlg = Adw.AlertDialog(
                heading="Hapus paket sistem kritis?",
                body=(
                    f"'{self._package.display_name}' adalah paket sistem kritis. "
                    "Menghapusnya bisa membuat sistem tidak bisa boot. "
                    "Lanjutkan dengan tanggung jawab penuh."
                ),
            )
            dlg.add_response("cancel", "Batal")
            dlg.add_response("confirm", "Tetap hapus")
            dlg.set_response_appearance("confirm", Adw.ResponseAppearance.DESTRUCTIVE)
            dlg.set_default_response("cancel")
            dlg.set_close_response("cancel")
            dlg.connect("response", self._on_critical_confirm)
            dlg.present(self)
            return

        self._start_uninstall()

    def _on_critical_confirm(self, _dlg, response: str) -> None:
        if response == "confirm":
            self._start_uninstall()

    def _start_uninstall(self) -> None:
        opts = self._options
        package = self._package
        manager = self._manager
        run_orphans = opts.remove_orphans

        def factory():
            yield from manager.uninstall(package, opts)

        progress = ProgressDialog(
            title=f"Menghapus {package.display_name}",
            generator_factory=factory,
            on_done=lambda success: self._after_uninstall(success, run_orphans),
        )
        # Tutup dialog konfirmasi dulu, lalu buka progress.
        parent = self.get_parent()
        if parent is None:
            # Coba ambil window via property (Adw.Dialog dilampirkan ke window).
            parent = self.get_root()
        self.close()
        if parent is not None:
            progress.present(parent)
        else:
            progress.present()

    def _after_uninstall(self, success: bool, run_orphans: bool) -> None:
        history.append(
            history.HistoryEntry(
                timestamp=history.now_iso(),
                package_name=self._package.name,
                source=self._package.source,
                version=self._package.version,
                deep_clean=self._options.deep_clean,
                success=success,
            )
        )
        if success and run_orphans:
            self._run_orphans_then_finish()
        else:
            self._on_finished(self._package, success)

    def _run_orphans_then_finish(self) -> None:
        manager = self._manager
        package = self._package

        def factory():
            yield from manager.cleanup_orphans()

        # Cari window untuk parent.
        parent = self.get_root()
        progress = ProgressDialog(
            title=f"Membersihkan orphan {manager.display_name}",
            generator_factory=factory,
            on_done=lambda success: self._on_finished(package, True),
        )
        if parent is not None:
            progress.present(parent)
        else:
            progress.present()
