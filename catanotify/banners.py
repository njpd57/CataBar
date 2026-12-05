"""Globos de notificación arriba a la derecha, bajo la barra.

Una sola superficie layer-shell (capa OVERLAY, se ve también sobre apps en
pantalla completa) con los globos apilados, el más nuevo arriba. Cuando aparece
el primero, la superficie entera entra deslizándose desde la derecha: se anima
su margen derecho, así que el compositor solo la mueve y no se redibuja nada
(barato para la GPU). Un globo se va a los 5 s, salvo con el mouse encima; las
notificaciones críticas se quedan hasta que se cierran.
"""

import time

from gi.repository import GLib, Gtk, GtkLayerShell

from .card import Card
from .server import DISMISSED, EXPIRED

WIDTH = 344
DEFAULT_TIMEOUT = 5000
MAX_BANNERS = 4
TOP_MARGIN = 30           # bajo la barra de 24 px
RIGHT_MARGIN = 10
SLIDE_MS = 220
FADE_MS = 180



def _play(sound):
    if not sound:
        return
    try:
        from catabar import sounds
    except ImportError:
        return
    if sound.startswith("/") or sound.startswith("file://"):
        if sounds._enabled("message"):
            sounds.play_file(sound.removeprefix("file://"))
    else:
        sounds.play(sound)

class Banners(Gtk.Window):
    def __init__(self, server):
        super().__init__(title="Notificaciones")
        self.server = server
        self.set_name("catanotify-banners")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catanotify")
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.TOP, TOP_MARGIN)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, RIGHT_MARGIN)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add(self.box)
        self.items = {}           # id -> (revealer, card, timer)
        self.suspended = False    # el Centro está abierto
        server.listeners.append(self)

    # --- Eventos del servidor -------------------------------------------
    def on_notify(self, n):
        if self.server.dnd:
            return
        _play(n.sound)                 # el sonido que pidió la app, como en macOS
        if self.suspended:
            return
        if n.id in self.items:
            self._remove(n.id, animate=False)
        card = Card(n, self._click, self._dismiss, self._action)
        card.set_size_request(WIDTH, -1)
        card.get_style_context().add_class("banner")
        self.box.pack_start(card, False, False, 0)
        self.box.reorder_child(card, 0)          # el más nuevo arriba
        self.items[n.id] = [card, card, None]
        card.connect("enter-notify-event", lambda *_a: self._pause(n.id))
        card.connect("leave-notify-event", lambda *_a: self._resume(n))
        self._resume(n)
        while len(self.items) > MAX_BANNERS:
            self._remove(next(iter(self.items)), animate=False)
        card.show_all()
        if not self.get_visible():
            self._slide_in()

    def _slide_in(self):
        start = time.monotonic()
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, -(WIDTH + 40))
        self.show_all()

        def step():
            t = min(1.0, (time.monotonic() - start) * 1000 / SLIDE_MS)
            ease = 1 - (1 - t) ** 3
            margin = int(-(WIDTH + 40) + (WIDTH + 40 + RIGHT_MARGIN) * ease)
            GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, margin)
            return t < 1.0

        GLib.timeout_add(16, step)

    def on_closed(self, nid):
        self._remove(nid)

    # --- Tiempo -------------------------------------------------------------
    def _timeout(self, n):
        if n.urgency == 2 or n.timeout == 0:
            return None
        return n.timeout if n.timeout > 0 else DEFAULT_TIMEOUT

    def _pause(self, nid):
        item = self.items.get(nid)
        if item and item[2]:
            GLib.source_remove(item[2])
            item[2] = None

    def _resume(self, n):
        item = self.items.get(n.id)
        ms = self._timeout(n)
        if item is None or ms is None:
            return
        self._pause(n.id)
        item[2] = GLib.timeout_add(ms, self._expire, n)

    def _expire(self, n):
        item = self.items.get(n.id)
        if item:
            item[2] = None
        # Sale del globo; queda en el Centro. Para la app, la notificación venció.
        self.server.close(n.id, EXPIRED)
        self._remove(n.id)
        return False

    # --- Acciones -----------------------------------------------------------
    def _click(self, n):
        if any(k == "default" for k, _t in n.actions):
            self.server.invoke(n, "default")
        else:
            self.server.close(n.id, DISMISSED)
        self._remove(n.id)
        return True

    def _dismiss(self, n):
        self.server.close(n.id, DISMISSED)
        self._remove(n.id)

    def _action(self, n, key):
        self.server.invoke(n, key)
        self._remove(n.id)

    def _remove(self, nid, animate=True):
        item = self.items.pop(nid, None)
        if item is None:
            return
        card, _card, timer = item
        if timer:
            GLib.source_remove(timer)

        def gone():
            card.destroy()
            if not self.items:
                self.hide()
            self.resize(1, 1)       # que la superficie se achique
            return False

        if animate:
            self._fade(card, gone)
        else:
            gone()

    def _fade(self, widget, then):
        start = time.monotonic()

        def step():
            t = min(1.0, (time.monotonic() - start) * 1000 / FADE_MS)
            widget.set_opacity(1 - t)
            if t >= 1.0:
                then()
                return False
            return True

        GLib.timeout_add(16, step)

    def hide_all(self):
        for nid in list(self.items):
            self._remove(nid, animate=False)
