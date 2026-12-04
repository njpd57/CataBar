"""Arranque de CataNotify (instancia única).

    python3 -m catanotify             servidor de notificaciones (lo lanza el supervisor)
    python3 -m catanotify --toggle    abre o cierra el Centro de notificaciones
    python3 -m catanotify --quit

Toma el nombre org.freedesktop.Notifications en el bus de sesión. Si otro
servidor lo tiene (por ejemplo xfce4-notifyd), lo reemplaza si ese lo permite;
si no, espera a que se libere.

El Centro también responde por D-Bus en io.github.catadesk.CataNotify
/io/github/catadesk/NotificationCenter (Toggle, Show, Hide), que usa CataBar.
"""

import os
import signal

from gi.repository import Gdk, Gio, GLib, Gtk

from . import server as srv

APP_ID = "io.github.catadesk.CataNotify"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NC_PATH = "/io/github/catadesk/NotificationCenter"
NC_XML = """
<node>
  <interface name="io.github.catadesk.NotificationCenter">
    <method name="Toggle"/>
    <method name="Show"/>
    <method name="Hide"/>
  </interface>
</node>
"""


class CataNotify(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.server = srv.Server()
        self.banners = None
        self.center = None
        self._nc_reg = None

    def do_dbus_register(self, conn, path):
        node = Gio.DBusNodeInfo.new_for_xml(NC_XML)
        self._nc_reg = conn.register_object(NC_PATH, node.interfaces[0], self._on_nc, None, None)
        return Gtk.Application.do_dbus_register(self, conn, path)

    def do_dbus_unregister(self, conn, path):
        if self._nc_reg:
            conn.unregister_object(self._nc_reg)
            self._nc_reg = None
        Gtk.Application.do_dbus_unregister(self, conn, path)

    def _on_nc(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        if self.center is None and not self._setup():
            return
        {"Toggle": self.center.toggle, "Show": self.center.open_center,
         "Hide": self.center.close_center}[method]()

    def _setup(self):
        display = Gdk.Display.get_default()
        if not type(display).__name__.startswith("GdkWayland"):
            print("catanotify: solo funciona en Wayland (sesión CataDesk).")
            return False
        from catabar import appearance
        self._styles = appearance.Styles("catanotify")   # con catanotify-dark.css en modo oscuro
        from .banners import Banners
        from .center import Center
        self.banners = Banners(self.server)
        self.center = Center(self.server, self.banners)
        self.add_window(self.center)
        self.hold()
        conn = self.get_dbus_connection()
        self.server.register(conn)
        Gio.bus_own_name_on_connection(
            conn, srv.BUS_NAME,
            Gio.BusNameOwnerFlags.REPLACE,
            lambda *_a: print("catanotify: atiendo org.freedesktop.Notifications", flush=True),
            lambda *_a: print("catanotify: otro servidor tiene org.freedesktop.Notifications;"
                              " espero a que lo suelte", flush=True))
        return True

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--quit" in args:
            self.quit()
            return 0
        if self.center is None and not self._setup():
            return 1
        if "--toggle" in args:
            self.center.toggle()
        return 0


def main(argv):
    app = CataNotify()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run(argv)
