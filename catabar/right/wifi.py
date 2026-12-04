"""Wi‑Fi con NetworkManager (libnm). Las contraseñas las sigue pidiendo nm-applet."""

import gi

gi.require_version("NM", "1.0")
from gi.repository import GLib, Gtk, NM  # noqa: E402

from ..widgets import Item, header_item, icon_image, menu_item, run, set_icon  # noqa: E402


def _signal_icon(strength):
    if strength >= 75:
        return "network-wireless-signal-excellent-symbolic"
    if strength >= 50:
        return "network-wireless-signal-good-symbolic"
    if strength >= 25:
        return "network-wireless-signal-ok-symbolic"
    return "network-wireless-signal-weak-symbolic"


def _ssid(ap):
    raw = ap.get_ssid()
    if raw is None:
        return None
    return NM.utils_ssid_to_utf8(raw.get_data())


def _secured(ap):
    # NM_802_11_AP_FLAGS_PRIVACY = 1 (el enum empieza con dígito y no es accesible
    # con la sintaxis normal de Python).
    return bool(ap.get_wpa_flags() or ap.get_rsn_flags() or int(ap.get_flags()) & 1)


class Wifi(Item):
    def __init__(self, cfg):
        self.icon = icon_image("network-wireless-offline-symbolic")
        super().__init__(self.icon, css_class="wifi")
        self.set_menu_factory(self._build)
        self.client = NM.Client.new(None)
        self.dev = None
        self.ap = None
        self._ap_handler = None
        self.client.connect("notify::wireless-enabled", lambda *_a: self._update())
        self.client.connect("notify::primary-connection", lambda *_a: self._update())
        self.client.connect("notify::state", lambda *_a: self._update())
        self.client.connect("device-added", lambda *_a: self._find_device())
        self.client.connect("device-removed", lambda *_a: self._find_device())
        self._find_device()

    def _find_device(self):
        dev = None
        for d in self.client.get_devices():
            if isinstance(d, NM.DeviceWifi):
                dev = d
                break
        if dev is not self.dev:
            self.dev = dev
            if dev is not None:
                dev.connect("notify::active-access-point", lambda *_a: self._update())
                dev.connect("notify::state", lambda *_a: self._update())
        self._update()

    def _watch_ap(self, ap):
        if ap is self.ap:
            return
        if self.ap is not None and self._ap_handler:
            self.ap.disconnect(self._ap_handler)
        self.ap = ap
        self._ap_handler = ap.connect("notify::strength", lambda *_a: self._update()) if ap else None

    def _update(self):
        ap = self.dev.get_active_access_point() if self.dev else None
        self._watch_ap(ap)
        if self.dev is None:
            primary = self.client.get_primary_connection()
            name = "network-wired-symbolic" if primary else "network-offline-symbolic"
            tip = "Conectado por cable" if primary else "Sin conexión"
        elif not self.client.wireless_get_enabled():
            name, tip = "network-wireless-offline-symbolic", "Wi‑Fi desactivado"
        elif ap is not None:
            name, tip = _signal_icon(ap.get_strength()), f"Wi‑Fi: {_ssid(ap)}"
        elif self.dev.get_state() in (NM.DeviceState.PREPARE, NM.DeviceState.CONFIG,
                                      NM.DeviceState.NEED_AUTH, NM.DeviceState.IP_CONFIG):
            name, tip = "network-wireless-acquiring-symbolic", "Conectando…"
        else:
            name, tip = "network-wireless-disconnected-symbolic", "Wi‑Fi: sin conexión"
        theme = Gtk.IconTheme.get_default()
        if not theme.has_icon(name):
            name = "network-wireless-symbolic"
        set_icon(self.icon, name)
        self.set_tooltip_text(tip)

    # --- Acciones ---------------------------------------------------------
    def _set_enabled(self, on):
        run(["nmcli", "radio", "wifi", "on" if on else "off"])

    def _connect_to(self, ssid, ap):
        for conn in self.client.get_connections():
            s = conn.get_setting_wireless()
            if s is None or s.get_ssid() is None:
                continue
            if NM.utils_ssid_to_utf8(s.get_ssid().get_data()) == ssid:
                self.client.activate_connection_async(conn, self.dev, None, None,
                                                      self._activated, None)
                return
        self.client.add_and_activate_connection_async(
            None, self.dev, ap.get_path(), None, self._added, None)

    def _activated(self, client, res, _data):
        try:
            client.activate_connection_finish(res)
        except GLib.Error as e:
            print(f"catabar: no se pudo conectar: {e.message}")

    def _added(self, client, res, _data):
        try:
            client.add_and_activate_connection_finish(res)
        except GLib.Error as e:
            print(f"catabar: no se pudo conectar: {e.message}")

    def _disconnect(self):
        if self.dev is not None:
            self.dev.disconnect_async(None, None, None)

    # --- Menú -------------------------------------------------------------
    def _networks(self):
        best = {}
        for ap in self.dev.get_access_points():
            ssid = _ssid(ap)
            if not ssid:
                continue
            if ssid not in best or ap.get_strength() > best[ssid].get_strength():
                best[ssid] = ap
        return sorted(best.items(), key=lambda kv: -kv[1].get_strength())

    def _net_item(self, ssid, ap, current):
        item = Gtk.MenuItem()
        box = Gtk.Box(spacing=6)
        check = Gtk.Label(label="✓" if current else "")
        check.set_size_request(12, -1)
        box.pack_start(check, False, False, 0)
        box.pack_start(Gtk.Label(label=ssid, xalign=0), True, True, 0)
        if _secured(ap):
            box.pack_start(icon_image("changes-prevent-symbolic", 14), False, False, 0)
        box.pack_start(icon_image(_signal_icon(ap.get_strength()), 14), False, False, 0)
        item.add(box)
        if not current:
            item.connect("activate", lambda *_a: self._connect_to(ssid, ap))
        return item

    def _build(self):
        m = Gtk.Menu()
        if self.dev is None:
            m.append(header_item("No hay tarjeta Wi‑Fi"))
        else:
            enabled = self.client.wireless_get_enabled()
            m.append(header_item(f"Wi‑Fi: {'Activado' if enabled else 'Desactivado'}"))
            m.append(menu_item("Desactivar Wi‑Fi" if enabled else "Activar Wi‑Fi",
                               lambda: self._set_enabled(not enabled)))
            if enabled:
                self.dev.request_scan_async(None, None, None)
                m.append(Gtk.SeparatorMenuItem())
                active = self.dev.get_active_access_point()
                current = _ssid(active) if active else None
                nets = self._networks()
                if not nets:
                    m.append(header_item("Buscando redes…"))
                for ssid, ap in nets[:15]:
                    m.append(self._net_item(ssid, ap, ssid == current))
                if current:
                    m.append(Gtk.SeparatorMenuItem())
                    m.append(menu_item(f"Desconectarse de {current}", self._disconnect))
        m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item("Abrir Preferencias de Red…",
                           lambda: run("nm-connection-editor")))
        return m
