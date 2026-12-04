"""Reloj con calendario desplegable."""

import time

from gi.repository import GLib, Gtk

from ..widgets import Item, Popup, run


class Clock(Item):
    def __init__(self, cfg):
        self.label = Gtk.Label()
        super().__init__(self.label, css_class="clock")
        self.fmt = cfg["clock"]["format"]
        self.popup = Popup(self)
        self.calendar = Gtk.Calendar()
        self.popup.content.pack_start(self.calendar, False, False, 0)
        btn = Gtk.Button(label="Preferencias de fecha y hora…")
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.connect("clicked", self._open_prefs)
        self.popup.content.pack_start(btn, False, False, 0)
        self.popup.on_open = self._on_open
        self._tick()

    def _tick(self):
        self.label.set_text(time.strftime(self.fmt))
        # Despertar justo al empezar el minuto siguiente (o el segundo, si el
        # formato muestra segundos).
        now = time.time()
        step = 1 if "%S" in self.fmt or "%T" in self.fmt else 60
        delay = step - (now % step) + 0.05
        GLib.timeout_add(int(delay * 1000), self._tick)
        return False

    def _open_prefs(self, *_a):
        self.popup.close_popup()
        if GLib.find_program_in_path("xfce4-datetime-settings"):
            run("xfce4-datetime-settings")
        else:
            run("xfce4-settings-manager")

    def _on_open(self):
        t = time.localtime()
        self.calendar.select_month(t.tm_mon - 1, t.tm_year)
        self.calendar.select_day(t.tm_mday)

    def on_click(self, event):
        if event.button == 1:
            self.popup.toggle()
            return True
        return False
