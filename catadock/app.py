"""Arranque de CataDock (instancia única)."""

import os
import signal
import sys

from gi.repository import Gdk, Gio, GLib, Gtk

APP_ID = "io.github.catadesk.CataDock"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CataDock(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.dock = None
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_a: self.quit())
        self.add_action(quit_action)

    def do_activate(self):
        if self.dock is not None:
            return
        if not type(Gdk.Display.get_default()).__name__.startswith("GdkWayland"):
            print("catadock: solo funciona en Wayland (sesión CataDesk). En XFCE usa Plank.")
            return
        from catabar import appearance
        self._styles = appearance.Styles("catadock")
        from .dock import Dock
        self.dock = Dock(self)
        self.dock.show_all()
        self.hold()


def main(argv):
    app = CataDock()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run([argv[0]])
