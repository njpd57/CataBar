"""com.canonical.AppMenu.Registrar: las apps Qt, LibreOffice, etc. registran aquí
el menú (dbusmenu) de cada ventana. Su presencia en el bus también hace que
appmenu-gtk-module oculte la barra de menú interna de las apps GTK."""

from gi.repository import Gio, GLib

NAME = "com.canonical.AppMenu.Registrar"
PATH = "/com/canonical/AppMenu/Registrar"

XML = """
<node>
  <interface name="com.canonical.AppMenu.Registrar">
    <method name="RegisterWindow">
      <arg name="windowId" type="u" direction="in"/>
      <arg name="menuObjectPath" type="o" direction="in"/>
    </method>
    <method name="UnregisterWindow">
      <arg name="windowId" type="u" direction="in"/>
    </method>
    <method name="GetMenuForWindow">
      <arg name="windowId" type="u" direction="in"/>
      <arg name="service" type="s" direction="out"/>
      <arg name="menuObjectPath" type="o" direction="out"/>
    </method>
    <method name="GetMenus">
      <arg name="menus" type="a(uso)" direction="out"/>
    </method>
    <signal name="WindowRegistered">
      <arg name="windowId" type="u"/>
      <arg name="service" type="s"/>
      <arg name="menuObjectPath" type="o"/>
    </signal>
    <signal name="WindowUnregistered">
      <arg name="windowId" type="u"/>
    </signal>
  </interface>
</node>
"""


class Registrar:
    def __init__(self):
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.windows = {}        # xid -> (service, path)
        self._watches = {}       # service -> watch id
        self._listeners = []
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        self.conn.register_object(PATH, node.interfaces[0], self._on_call, None, None)
        Gio.bus_own_name_on_connection(
            self.conn, NAME, Gio.BusNameOwnerFlags.REPLACE, None,
            lambda *_a: print("catabar: otro programa ya es el registrar de menús"))

    def connect_changed(self, cb):
        """cb(xid) se llama cuando una ventana registra o quita su menú."""
        self._listeners.append(cb)

    def lookup(self, xid):
        return self.windows.get(xid)

    def _emit(self, xid):
        for cb in self._listeners:
            cb(xid)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        if method == "RegisterWindow":
            xid, menu_path = params.unpack()
            self.windows[xid] = (sender, menu_path)
            if sender not in self._watches:
                self._watches[sender] = Gio.bus_watch_name_on_connection(
                    self.conn, sender, Gio.BusNameWatcherFlags.NONE, None,
                    lambda *_a, s=sender: self._service_gone(s))
            conn.emit_signal(None, PATH, NAME, "WindowRegistered",
                             GLib.Variant("(uso)", (xid, sender, menu_path)))
            inv.return_value(None)
            self._emit(xid)
        elif method == "UnregisterWindow":
            xid = params.unpack()[0]
            if self.windows.pop(xid, None):
                conn.emit_signal(None, PATH, NAME, "WindowUnregistered",
                                 GLib.Variant("(u)", (xid,)))
                self._emit(xid)
            inv.return_value(None)
        elif method == "GetMenuForWindow":
            xid = params.unpack()[0]
            service, menu_path = self.windows.get(xid, ("", "/"))
            inv.return_value(GLib.Variant("(so)", (service, menu_path)))
        elif method == "GetMenus":
            inv.return_value(GLib.Variant(
                "(a(uso))", ([(x, s, p) for x, (s, p) in self.windows.items()],)))
        else:
            inv.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def _service_gone(self, service):
        watch = self._watches.pop(service, None)
        if watch is not None:
            Gio.bus_unwatch_name(watch)
        for xid in [x for x, (s, _p) in self.windows.items() if s == service]:
            del self.windows[xid]
            self._emit(xid)
