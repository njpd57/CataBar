"""Arranque de CataLaunch (instancia única).

    python3 -m catalaunch            arranca oculto (lo hace el supervisor de CataDesk)
    python3 -m catalaunch --toggle   abre o cierra el Launchpad
    python3 -m catalaunch --show | --hide | --quit

También por D-Bus (lo usan F4 y el pellizco, en kwin/catadesk-gestures):
io.github.catadesk.CataLaunch /io/github/catadesk/Launchpad
io.github.catadesk.Launchpad.Toggle | Show | Hide
"""

import os
import signal
import sys

from gi.repository import Gdk, Gio, GLib, Gtk

APP_ID = "io.github.catadesk.CataLaunch"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DBUS_PATH = "/io/github/catadesk/Launchpad"
DBUS_XML = """
<node>
  <interface name="io.github.catadesk.Launchpad">
    <method name="Toggle"/>
    <method name="Show"/>
    <method name="Hide"/>
  </interface>
</node>
"""


class CataLaunch(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        hide = Gio.SimpleAction.new("hide", None)
        hide.connect("activate", lambda *_a: self.win and self.win.hide_launchpad())
        self.add_action(hide)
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
        GLib.idle_add(self._do, method)

    def _do(self, method):
        if self.win is None and not self._setup():
            return False
        if method == "Toggle":
            self.win.toggle()
        elif method == "Show":
            self.win.show_launchpad()
        elif method == "Hide":
            self.win.hide_launchpad()
        return False

    def _setup(self):
        display = Gdk.Display.get_default()
        if not type(display).__name__.startswith("GdkWayland"):
            print("catalaunch: solo funciona en Wayland (sesión CataDesk). En XFCE usa rofi.")
            return False
        provider = Gtk.CssProvider()
        provider.load_from_path(os.path.join(ROOT, "data", "catalaunch.css"))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        from .window import Launchpad
        self.win = Launchpad(self)
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor is not None:
            geo = monitor.get_geometry()
            self.win.grid.prepare(geo.width, geo.height)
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
            self.win.show_launchpad()
        elif "--hide" in args:
            self.win.hide_launchpad()
        return 0


def main(argv):
    app = CataLaunch()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run(argv)
