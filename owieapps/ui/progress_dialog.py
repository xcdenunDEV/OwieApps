"""Dialog progress untuk operasi uninstall (streaming output)."""
from __future__ import annotations

import threading
from collections.abc import Callable, Iterator

from gi.repository import Adw, GLib, Gtk


class ProgressDialog(Adw.Dialog):
    """Dialog yang menjalankan generator (yield 'stdout'/'stderr'/'exit')."""

    def __init__(
        self,
        title: str,
        generator_factory: Callable[[], Iterator[tuple[str, str]]],
        on_done: Callable[[bool], None],
    ) -> None:
        super().__init__()
        self.set_title(title)
        self.set_content_width(640)
        self.set_content_height(420)

        self._generator_factory = generator_factory
        self._on_done = on_done
        self._success = False
        self._finished = False

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(False)
        toolbar.add_top_bar(header)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_margin_top(12)
        outer.set_margin_bottom(12)
        outer.set_margin_start(12)
        outer.set_margin_end(12)

        self._status_lbl = Gtk.Label(xalign=0)
        self._status_lbl.set_label(f"Menjalankan {title}...")
        outer.append(self._status_lbl)

        self._progress = Gtk.ProgressBar()
        self._progress.set_pulse_step(0.1)
        outer.append(self._progress)

        # Log view
        self._buffer = Gtk.TextBuffer()
        self._text_view = Gtk.TextView(buffer=self._buffer)
        self._text_view.set_editable(False)
        self._text_view.set_monospace(True)
        self._text_view.add_css_class("log-view")
        self._text_view.set_cursor_visible(False)

        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._text_view)
        scroller.set_vexpand(True)
        outer.append(scroller)

        # Bottom button bar
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_halign(Gtk.Align.END)
        self._close_btn = Gtk.Button(label="Tutup")
        self._close_btn.set_sensitive(False)
        self._close_btn.connect("clicked", lambda *_: self.close())
        btn_box.append(self._close_btn)
        outer.append(btn_box)

        toolbar.set_content(outer)
        self.set_child(toolbar)

        # Pulse timer
        self._pulse_id = GLib.timeout_add(150, self._pulse)
        # Start runner
        threading.Thread(target=self._run, daemon=True).start()

    def _pulse(self) -> bool:
        if self._finished:
            return False
        self._progress.pulse()
        return True

    def _run(self) -> None:
        try:
            gen = self._generator_factory()
            for kind, line in gen:
                GLib.idle_add(self._handle_event, kind, line)
        except Exception as exc:  # noqa: BLE001
            GLib.idle_add(self._handle_event, "stderr", f"Internal error: {exc}")
            GLib.idle_add(self._handle_event, "exit", "1")

    def _handle_event(self, kind: str, line: str) -> bool:
        if kind == "exit":
            try:
                code = int(line)
            except ValueError:
                code = 1
            self._success = code == 0
            self._finished = True
            self._progress.set_fraction(1.0)
            status = "Selesai" if self._success else f"Gagal (kode {code})"
            self._status_lbl.set_label(status)
            self._close_btn.set_sensitive(True)
            self._on_done(self._success)
            return False
        if line:
            end = self._buffer.get_end_iter()
            self._buffer.insert(end, line + "\n")
            # Auto-scroll
            mark = self._buffer.get_insert()
            self._text_view.scroll_to_mark(mark, 0.0, False, 0, 1)
        return False
