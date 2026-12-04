"""StatusNotifierWatcher + Host (bandeja moderna, la que usan Toshy, blueman, etc.).

Si otro proceso ya es el Watcher (por ejemplo el systray del panel de XFCE),
CataBar funciona solo como Host y lee la lista de él. Si el nombre queda libre,
CataBar lo toma y pasa a ser el Watcher.
"""

import os

from gi.repository import Gio, GLib

WATCHER = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"

WATCHER_XML = """
<node>
  <interface name="org.kde.StatusNotifierWatcher">
    <method name="RegisterStatusNotifierItem"><arg name="service" type="s" direction="in"/></method>
    <method name="RegisterStatusNotifierHost"><arg name="service" type="s" direction="in"/></method>
    <property name="RegisteredStatusNotifierItems" type="as" access="read"/>
    <property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
    <property name="ProtocolVersion" type="i" access="read"/>
    <signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
    <signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal>
    <signal name="StatusNotifierHostRegistered"/>
    <signal name="StatusNotifierHostUnregistered"/>
  </interface>
</node>
"""


def split_id(item_id):
    i = item_id.find("/")
    if i <= 0:
        return item_id, "/StatusNotifierItem"
    return item_id[:i], item_id[i:]


class SniHost:
    def __init__(self, on_added, on_removed):
        self.on_added = on_added
        self.on_removed = on_removed
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.items = {}          # id -> watch id (solo en modo Watcher)
        self.known = set()       # ids mostrados
        self.is_watcher = False
        self._subs = []
        self.host_name = f"org.kde.StatusNotifierHost-{os.getpid()}"
        Gio.bus_own_name_on_connection(self.conn, self.host_name,
                                       Gio.BusNameOwnerFlags.NONE, None, None)
        node = Gio.DBusNodeInfo.new_for_xml(WATCHER_XML)
        self.conn.register_object(WATCHER_PATH, node.interfaces[0],
                                  self._on_call, self._on_get_prop, None)
        Gio.bus_own_name_on_connection(self.conn, WATCHER, Gio.BusNameOwnerFlags.NONE,
                                       self._on_acquired, self._on_lost)

    # --- Altas y bajas ----------------------------------------------------
    def _add(self, item_id):
        if item_id in self.known:
            return
        self.known.add(item_id)
        self.on_added(item_id)

    def _remove(self, item_id):
        if item_id not in self.known:
            return
        self.known.discard(item_id)
        self.on_removed(item_id)

    def _clear(self):
        for item_id in list(self.known):
            self._remove(item_id)
        for watch in self.items.values():
            Gio.bus_unwatch_name(watch)
        self.items.clear()
        for s in self._subs:
            self.conn.signal_unsubscribe(s)
        self._subs.clear()

    # --- Modo Watcher (somos dueños del nombre) ---------------------------
    def _on_acquired(self, _conn, _name):
        self._clear()
        self.is_watcher = True
        self.conn.emit_signal(None, WATCHER_PATH, WATCHER,
                              "StatusNotifierHostRegistered", None)

    def _on_call(self, conn, sender, path, iface, method, params, invocation):
        if method == "RegisterStatusNotifierItem":
            service = params.unpack()[0]
            if service.startswith("/"):
                bus, obj = sender, service
            else:
                bus, obj = service, "/StatusNotifierItem"
            item_id = bus + obj
            if item_id not in self.items:
                self.items[item_id] = Gio.bus_watch_name_on_connection(
                    self.conn, bus, Gio.BusNameWatcherFlags.NONE, None,
                    lambda *_a, i=item_id: self._item_gone(i))
                self.conn.emit_signal(None, WATCHER_PATH, WATCHER,
                                      "StatusNotifierItemRegistered",
                                      GLib.Variant("(s)", (item_id,)))
                self._add(item_id)
            invocation.return_value(None)
        elif method == "RegisterStatusNotifierHost":
            invocation.return_value(None)
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def _item_gone(self, item_id):
        watch = self.items.pop(item_id, None)
        if watch is not None:
            Gio.bus_unwatch_name(watch)
            self.conn.emit_signal(None, WATCHER_PATH, WATCHER,
                                  "StatusNotifierItemUnregistered",
                                  GLib.Variant("(s)", (item_id,)))
        self._remove(item_id)

    def _on_get_prop(self, conn, sender, path, iface, prop):
        if prop == "RegisteredStatusNotifierItems":
            return GLib.Variant("as", list(self.items))
        if prop == "IsStatusNotifierHostRegistered":
            return GLib.Variant("b", True)
        if prop == "ProtocolVersion":
            return GLib.Variant("i", 0)
        return None

    # --- Modo Host (otro es el Watcher) -----------------------------------
    def _on_lost(self, _conn, _name):
        was_watcher = self.is_watcher
        self.is_watcher = False
        if was_watcher:
            self._clear()
        for s in self._subs:
            self.conn.signal_unsubscribe(s)
        self._subs.clear()
        self._subs.append(self.conn.signal_subscribe(
            WATCHER, WATCHER, "StatusNotifierItemRegistered", WATCHER_PATH, None,
            Gio.DBusSignalFlags.NONE, lambda *a: self._add(a[5].unpack()[0])))
        self._subs.append(self.conn.signal_subscribe(
            WATCHER, WATCHER, "StatusNotifierItemUnregistered", WATCHER_PATH, None,
            Gio.DBusSignalFlags.NONE, lambda *a: self._remove(a[5].unpack()[0])))
        self.conn.call(WATCHER, WATCHER_PATH, WATCHER, "RegisterStatusNotifierHost",
                       GLib.Variant("(s)", (self.host_name,)), None,
                       Gio.DBusCallFlags.NONE, -1, None, None, None)
        self.conn.call(WATCHER, WATCHER_PATH, "org.freedesktop.DBus.Properties", "Get",
                       GLib.Variant("(ss)", (WATCHER, "RegisteredStatusNotifierItems")),
                       GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, -1, None,
                       self._got_list, None)

    def _got_list(self, conn, res, _data):
        try:
            items = conn.call_finish(res).unpack()[0]
        except GLib.Error as e:
            print(f"catabar: no pude leer la bandeja: {e.message}")
            return
        for item_id in items:
            self._add(item_id)
