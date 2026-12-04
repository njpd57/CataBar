"""Bluetooth con BlueZ por D-Bus. El emparejamiento lo sigue haciendo blueman."""

from gi.repository import Gio, GLib, Gtk

from ..widgets import Item, header_item, icon_image, menu_item, run, set_icon

ADAPTER = "org.bluez.Adapter1"
DEVICE = "org.bluez.Device1"


class Bluetooth(Item):
    def __init__(self, cfg):
        self.icon = icon_image("bluetooth-disabled-symbolic")
        super().__init__(self.icon, css_class="bluetooth")
        self.set_menu_factory(self._build)
        self.manager = None
        GLib.idle_add(self._connect_bluez)

    def _connect_bluez(self):
        try:
            self.manager = Gio.DBusObjectManagerClient.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusObjectManagerClientFlags.NONE,
                "org.bluez", "/", None, None, None)
        except GLib.Error as e:
            print(f"catabar: BlueZ no disponible: {e.message}")
            self.hide()
            self.set_no_show_all(True)
            return False
        for sig in ("object-added", "object-removed", "interface-added",
                    "interface-removed", "interface-proxy-properties-changed"):
            self.manager.connect(sig, lambda *_a: self._update())
        self.manager.connect("notify::name-owner", lambda *_a: self._update())
        self._update()
        return False

    def _proxies(self, iface):
        if self.manager is None or self.manager.get_name_owner() is None:
            return []
        out = []
        for obj in self.manager.get_objects():
            p = obj.get_interface(iface)
            if p is not None:
                out.append(p)
        return out

    @staticmethod
    def _prop(proxy, name, default=None):
        v = proxy.get_cached_property(name)
        return v.unpack() if v is not None else default

    def _adapter(self):
        ads = self._proxies(ADAPTER)
        return ads[0] if ads else None

    def _update(self):
        ad = self._adapter()
        if ad is None:
            self.hide()
            self.set_no_show_all(True)
            return
        self.set_no_show_all(False)
        self.show()
        powered = self._prop(ad, "Powered", False)
        connected = any(self._prop(d, "Connected", False) for d in self._proxies(DEVICE))
        if not powered:
            name, tip = "bluetooth-disabled-symbolic", "Bluetooth: Desactivado"
        elif connected:
            name, tip = "bluetooth-active-symbolic", "Bluetooth: dispositivo conectado"
        else:
            name, tip = "bluetooth-active-symbolic", "Bluetooth: Activado"
        set_icon(self.icon, name)
        self.set_opacity(1.0 if connected or not powered else 0.85)
        self.set_tooltip_text(tip)

    # --- Acciones ---------------------------------------------------------
    def _set_powered(self, on):
        ad = self._adapter()
        if ad is None:
            return
        if on:
            # Si está bloqueado por rfkill, BlueZ no puede encenderlo solo.
            run(["rfkill", "unblock", "bluetooth"])
        ad.call("org.freedesktop.DBus.Properties.Set",
                GLib.Variant("(ssv)", (ADAPTER, "Powered", GLib.Variant("b", on))),
                Gio.DBusCallFlags.NONE, -1, None, self._log_error, None)

    def _device_call(self, dev, method):
        dev.call(method, None, Gio.DBusCallFlags.NONE, 30000, None,
                 self._log_error, None)

    @staticmethod
    def _log_error(proxy, res, _data):
        try:
            proxy.call_finish(res)
        except GLib.Error as e:
            print(f"catabar: Bluetooth: {e.message}")

    # --- Menú -------------------------------------------------------------
    def _build(self):
        m = Gtk.Menu()
        ad = self._adapter()
        if ad is None:
            m.append(header_item("Bluetooth no disponible"))
            return m
        powered = self._prop(ad, "Powered", False)
        m.append(header_item(f"Bluetooth: {'Activado' if powered else 'Desactivado'}"))
        m.append(menu_item("Desactivar Bluetooth" if powered else "Activar Bluetooth",
                           lambda: self._set_powered(not powered)))
        devices = [d for d in self._proxies(DEVICE) if self._prop(d, "Paired", False)]
        if powered and devices:
            m.append(Gtk.SeparatorMenuItem())
            devices.sort(key=lambda d: (not self._prop(d, "Connected", False),
                                        (self._prop(d, "Alias") or "").lower()))
            for d in devices:
                name = self._prop(d, "Alias") or self._prop(d, "Name") or "?"
                conn = self._prop(d, "Connected", False)
                item = menu_item(name, bold=conn)
                sub = Gtk.Menu()
                if conn:
                    sub.append(menu_item("Desconectar",
                                         lambda d=d: self._device_call(d, "Disconnect")))
                else:
                    sub.append(menu_item("Conectar",
                                         lambda d=d: self._device_call(d, "Connect")))
                bat = d.get_object().get_interface("org.bluez.Battery1") if hasattr(d, "get_object") else None
                if bat is not None:
                    sub.append(header_item(f"Batería: {self._prop(bat, 'Percentage', '?')} %"))
                item.set_submenu(sub)
                m.append(item)
        m.append(Gtk.SeparatorMenuItem())
        if powered:
            m.append(menu_item("Enviar archivo al dispositivo…",
                               lambda: run("blueman-sendto")))
        m.append(menu_item("Abrir Preferencias de Bluetooth…",
                           lambda: run("blueman-manager")))
        return m
