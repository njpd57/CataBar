"""Batería con UPower."""

import gi

gi.require_version("UPowerGlib", "1.0")
from gi.repository import Gtk, UPowerGlib  # noqa: E402

from .. import sounds  # noqa: E402
from ..widgets import Item, header_item, icon_image, menu_item, run, set_icon  # noqa: E402

S = UPowerGlib.DeviceState


def _fmt_time(seconds):
    if seconds <= 0:
        return None
    h, m = divmod(int(seconds) // 60, 60)
    return f"{h}:{m:02d}"


class Battery(Item):
    def __init__(self, cfg):
        self.icon = icon_image("battery-missing-symbolic")
        self.pct = Gtk.Label()
        super().__init__(self.icon, css_class="battery")
        self.pct.set_no_show_all(True)
        self.box.pack_start(self.pct, False, False, 0)
        self.cfg = cfg["battery"]
        self.show_pct = bool(self.cfg.get("show_percentage", False))
        self.set_menu_factory(self._build)
        self.client = UPowerGlib.Client.new()
        self.dev = self.client.get_display_device()
        self.dev.connect("notify", lambda *_a: self._update())
        self.on_battery = self.client.get_on_battery()
        self.client.connect("notify::on-battery", self._power_changed)
        self._update()

    def _power_changed(self, *_a):
        """Al enchufar el cargador suena el «chime», como en los MacBook."""
        on_battery = self.client.get_on_battery()
        if self.on_battery and not on_battery:
            sounds.play("power-plug")
        self.on_battery = on_battery

    def _update(self):
        d = self.dev
        if not d.props.is_present:
            self.hide()
            self.set_no_show_all(True)
            return
        self.set_no_show_all(False)
        pct = d.props.percentage
        state = d.props.state
        level = int(round(pct / 10.0)) * 10
        if state == S.FULLY_CHARGED or (state == S.PENDING_CHARGE and pct >= 99):
            name = "battery-level-100-charged-symbolic"
        elif state in (S.CHARGING, S.PENDING_CHARGE):
            name = f"battery-level-{level}-charging-symbolic"
        else:
            name = f"battery-level-{level}-symbolic"
        theme = Gtk.IconTheme.get_default()
        if not theme.has_icon(name):
            name = d.props.icon_name or "battery-missing-symbolic"
        set_icon(self.icon, name)
        self.pct.set_text(f"{pct:.0f} %")
        self.pct.set_visible(self.show_pct)
        self.set_tooltip_text(f"Batería: {pct:.0f} %")
        self.show()

    def _status_text(self):
        d = self.dev
        state = d.props.state
        if state == S.FULLY_CHARGED:
            return "Completamente cargada"
        if state == S.CHARGING:
            t = _fmt_time(d.props.time_to_full)
            return f"Cargando — llena en {t}" if t else "Cargando"
        if state == S.PENDING_CHARGE:
            return "Conectada, sin cargar"
        if state == S.DISCHARGING:
            t = _fmt_time(d.props.time_to_empty)
            return f"Quedan {t}" if t else "Calculando tiempo restante…"
        return "Fuente de alimentación: batería"

    def _toggle_pct(self, item):
        self.show_pct = item.get_active()
        self._update()

    def _build(self):
        m = Gtk.Menu()
        m.append(header_item(f"Batería: {self.dev.props.percentage:.0f} %"))
        m.append(header_item(self._status_text()))
        m.append(Gtk.SeparatorMenuItem())
        chk = Gtk.CheckMenuItem(label="Mostrar porcentaje")
        chk.set_active(self.show_pct)
        chk.connect("toggled", self._toggle_pct)
        m.append(chk)
        m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item("Preferencias de energía…",
                           lambda: run("xfce4-power-manager-settings")))
        return m
