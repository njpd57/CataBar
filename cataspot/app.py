"""Arranque de CataSpot (instancia única).

    python3 -m cataspot            arranca oculto (lo hace el supervisor de CataDesk)
    python3 -m cataspot --toggle   abre o cierra Spotlight
    python3 -m cataspot --show | --hide | --quit
    python3 -m cataspot --show --query TEXTO   abre con una búsqueda ya escrita

⌘Espacio llega como Alt+F1 (Toshy) y lo atrapa kwin/catadesk-bridge, que llama
a io.github.catadesk.Spotlight.Toggle. La lupa de CataBar llama al mismo método.
"""

import os
import signal

from gi.repository import Gdk, Gio, GLib, Gtk

APP_ID = "io.github.catadesk.CataSpot"
DBUS_PATH = "/io/github/catadesk/Spotlight"
DBUS_XML = """
<node>
  <interface name="io.github.catadesk.Spotlight">
    <method name="Toggle"/>
    <method name="Show"/>
    <method name="Hide"/>
  </interface>
</node>
"""
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CataSpot(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        self._reg = None

    def do_dbus_register(self, conn, path):
        node = Gio.DBusNodeInfo.new_for_xml(DBUS_XML)
        self._reg = conn.register_object(DBUS_PATH, node.interfaces[0], self._on_call, None, None)
        return Gtk.Application.do_dbus_register(self, conn, path)

    def do_dbus_unregister(self, conn, path):
        if self._reg:
            conn.unregister_object(self._reg)
            self._reg = None
        Gtk.Application.do_dbus_unregister(self, conn, path)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        if self.win is None and not self._setup():
            return
        {"Toggle": self.win.toggle, "Show": self.win.show_spotlight,
         "Hide": self.win.hide_spotlight}[method]()

    def _setup(self):
        display = Gdk.Display.get_default()
        if not type(display).__name__.startswith("GdkWayland"):
            print("cataspot: solo funciona en Wayland (sesión CataDesk).")
            return False
        from catabar import appearance
        self._styles = appearance.Styles("cataspot")   # con cataspot-dark.css en modo oscuro
        from .window import Spotlight
        self.win = Spotlight(self)
        self.hold()
        return True

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--quit" in args:
            self.quit()
            return 0
        if self.win is None and not self._setup():
            return 1
        if "--toggle" in args:
            self.win.toggle()
        elif "--show" in args:
            self.win.show_spotlight()
        elif "--hide" in args:
            self.win.hide_spotlight()
        if "--query" in args and args.index("--query") + 1 < len(args):
            self.win.entry.set_text(args[args.index("--query") + 1])
            self.win.entry.set_position(-1)
        return 0


def main(argv):
    app = CataSpot()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run(argv)
