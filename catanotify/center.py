"""Centro de notificaciones: panel a la derecha con "Hoy" y "Notificaciones".

Superficie layer-shell transparente de pantalla completa (capa OVERLAY): el
panel entra desde la derecha y un clic fuera de él, o Esc, lo cierra.
- Hoy: la fecha y el calendario.
- Notificaciones: "No molestar" y el historial agrupado por app (la más
  reciente primero), con ✕ por notificación, por app y "Borrar todo".
"""

import time

from gi.repository import Gdk, GLib, Gtk, GtkLayerShell, Pango

from .card import Card, app_name, header_icon
from .server import DISMISSED

WIDTH = 360
SLIDE_MS = 200
BAR_H = 24

DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


def today_text():
    t = time.localtime()
    return f"{DAYS[t.tm_wday]}, {t.tm_mday} de {MONTHS[t.tm_mon - 1]}"


class Center(Gtk.Window):
    def __init__(self, server, banners):
        super().__init__(title="Centro de notificaciones")
        self.server = server
        self.banners = banners
        self.set_name("catanotify-center")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catanotify-center")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_exclusive_zone(self, -1)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)

        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.revealer.set_transition_duration(SLIDE_MS)
        self.revealer.set_halign(Gtk.Align.END)
        self.revealer.set_margin_top(BAR_H)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.set_name("catanotify-panel")
        panel.set_size_request(WIDTH, -1)
        self.revealer.add(panel)

        # Pestañas
        switcher_box = Gtk.Box()
        switcher_box.set_halign(Gtk.Align.CENTER)
        switcher_box.get_style_context().add_class("tabs")
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        switcher = Gtk.StackSwitcher(stack=self.stack)
        switcher_box.pack_start(switcher, False, False, 0)
        panel.pack_start(switcher_box, False, False, 0)
        panel.pack_start(self.stack, True, True, 0)

        # Hoy
        today = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        today.get_style_context().add_class("today")
        self.date_label = Gtk.Label(xalign=0)
        self.date_label.get_style_context().add_class("date")
        today.pack_start(self.date_label, False, False, 0)
        cal_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        cal_card.get_style_context().add_class("widget")
        self.calendar = Gtk.Calendar()
        cal_card.pack_start(self.calendar, False, False, 0)
        today.pack_start(cal_card, False, False, 0)
        self.stack.add_titled(today, "today", "Hoy")

        # Notificaciones
        notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        dnd_row = Gtk.Box(spacing=8)
        dnd_row.get_style_context().add_class("dnd")
        moon = Gtk.Image.new_from_icon_name("weather-clear-night-symbolic", Gtk.IconSize.MENU)
        dnd_row.pack_start(moon, False, False, 0)
        dnd_label = Gtk.Label(label="No molestar", xalign=0)
        dnd_row.pack_start(dnd_label, True, True, 0)
        self.dnd_switch = Gtk.Switch()
        self.dnd_switch.set_valign(Gtk.Align.CENTER)
        self.dnd_switch.connect("notify::active", self._on_dnd)
        dnd_row.pack_end(self.dnd_switch, False, False, 0)
        notes.pack_start(dnd_row, False, False, 0)

        clear_row = Gtk.Box()
        clear_row.get_style_context().add_class("clear-row")
        self.clear_all = Gtk.Button(label="Borrar todo")
        self.clear_all.set_relief(Gtk.ReliefStyle.NONE)
        self.clear_all.connect("clicked", lambda *_a: self.server.remove_from_history())
        clear_row.pack_end(self.clear_all, False, False, 0)
        notes.pack_start(clear_row, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.list.get_style_context().add_class("list")
        scroll.add(self.list)
        notes.pack_start(scroll, True, True, 0)
        self.empty = Gtk.Label(label="No hay notificaciones")
        self.empty.get_style_context().add_class("empty")
        notes.pack_start(self.empty, False, False, 40)
        self.stack.add_titled(notes, "notifications", "Notificaciones")

        self.add(self.revealer)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_click)
        self.connect("key-press-event", self._on_key)
        server.listeners.append(self)
        self._dirty = True
        self._seen = len(server.history)
        self.show_all()
        self.hide()

    # --- Mostrar / ocultar ------------------------------------------------
    def toggle(self):
        if self.get_visible() and self.revealer.get_reveal_child():
            self.close_center()
        else:
            self.open_center()

    def open_center(self):
        self.banners.hide_all()
        self.banners.suspended = True
        self.date_label.set_text(today_text().capitalize())
        t = time.localtime()
        self.calendar.select_month(t.tm_mon - 1, t.tm_year)
        self.calendar.select_day(t.tm_mday)
        # Como en macOS: si llegó algo nuevo desde la última vez, abre en
        # Notificaciones; si no, en Hoy.
        new = len(self.server.history) > self._seen
        self.stack.set_visible_child_name("notifications" if new else "today")
        self._seen = len(self.server.history)
        if self._dirty:
            self._rebuild()
        self.show()
        GLib.idle_add(lambda: self.revealer.set_reveal_child(True) and False)

    def close_center(self):
        self.revealer.set_reveal_child(False)
        self.banners.suspended = False
        GLib.timeout_add(SLIDE_MS + 20, lambda: (not self.revealer.get_reveal_child()
                                                  and self.hide()) and False)

    def _on_click(self, _w, event):
        if event.window != self.get_window():
            return False
        a = self.revealer.get_allocation()
        if event.x < a.x:
            self.close_center()
        return False

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close_center()
            return True
        return False

    def _on_dnd(self, switch, _p):
        self.server.dnd = switch.get_active()
        if self.server.dnd:
            self.banners.hide_all()

    # --- Historial ----------------------------------------------------------
    def on_history(self):
        self._dirty = True
        if self.get_visible():
            self._rebuild()

    def on_notify(self, _n):
        pass

    def _rebuild(self):
        self._dirty = False
        for child in self.list.get_children():
            child.destroy()
        groups = {}
        for n in reversed(self.server.history):
            groups.setdefault(app_name(n), []).append(n)
        for name, items in groups.items():
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            group.get_style_context().add_class("group")
            head = Gtk.Box(spacing=6)
            head.get_style_context().add_class("group-head")
            head.pack_start(header_icon(items[0]), False, False, 0)
            label = Gtk.Label(label=name, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.get_style_context().add_class("group-name")
            head.pack_start(label, True, True, 0)
            x = Gtk.Button()
            x.add(Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))
            x.set_relief(Gtk.ReliefStyle.NONE)
            x.get_style_context().add_class("group-close")
            x.set_tooltip_text(f"Borrar las de {name}")
            x.connect("clicked", lambda _b, a=items[0].app_name: self.server.remove_from_history(app=a))
            head.pack_end(x, False, False, 0)
            group.pack_start(head, False, False, 0)
            for n in items[:20]:
                # Las acciones solo sirven mientras la app escucha (notificación viva).
                card = Card(n, self._click, self._dismiss, self._action, body_lines=4,
                            actions=n.id in self.server.live or n.resident)
                group.pack_start(card, False, False, 0)
            self.list.pack_start(group, False, False, 0)
        has = bool(self.server.history)
        self.list.show_all()
        self.empty.set_visible(not has)
        self.clear_all.set_visible(has)

    def _click(self, n):
        if any(k == "default" for k, _t in n.actions) and n.id in self.server.live:
            self.server.invoke(n, "default")
            self.close_center()
        return True

    def _dismiss(self, n):
        self.server.close(n.id, DISMISSED)
        self.server.remove_from_history(nid=n.id)

    def _action(self, n, key):
        self.server.invoke(n, key)
        self.close_center()
