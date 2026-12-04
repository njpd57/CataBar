"""Arranque: instancia única, CSS y la barra."""

import os
import signal
import sys
import time

from gi.repository import Gdk, Gio, GLib, Gtk

from . import appearance, config

_styles = None
from .bar import Bar

APP_ID = "io.github.catabar.CataBar"


def _load_css():
    # style.css y, en modo oscuro, style-dark.css encima (cambia en vivo).
    global _styles
    _styles = appearance.Styles("style")
    # Iconos propios (la manzana simbólica, que GTK pinta con el color del texto).
    Gtk.IconTheme.get_default().append_search_path(os.path.join(config.DATA, "icons"))
    user_css = os.path.join(os.path.dirname(config.USER_CONFIG), "style.css")
    if os.path.exists(user_css):
        up = Gtk.CssProvider()
        up.load_from_path(user_css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), up, Gtk.STYLE_PROVIDER_PRIORITY_USER)


class CataBar(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.bar = None
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_a: self.quit())
        self.add_action(quit_action)

    def do_activate(self):
        if self.bar is None:
            _load_css()
            self.bar = Bar(self, config.load())
            self.bar.show_all()
        self.hold()


def main(argv):
    replace = "--replace" in argv
    if "--quit" in argv or replace:
        probe = CataBar()
        probe.register(None)
        if probe.get_is_remote():
            probe.activate_action("quit", None)
            # Esperar a que la instancia anterior suelte el nombre en el bus.
            for _ in range(50):
                time.sleep(0.1)
                bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                owner = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                      "org.freedesktop.DBus", "NameHasOwner",
                                      GLib.Variant("(s)", (APP_ID,)), None,
                                      Gio.DBusCallFlags.NONE, -1, None).unpack()[0]
                if not owner:
                    break
        if "--quit" in argv:
            return 0
        os.chdir(config.ROOT)
        os.execv(sys.executable, [sys.executable, "-m", "catabar"])
    app = CataBar()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run([argv[0]])
