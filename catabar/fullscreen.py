"""Pantalla completa como en macOS (solo CataDesk): al llevar el mouse al borde
de arriba bajan la barra y una barra de título con los semáforos.

- Mientras la ventana activa está en pantalla completa, una franja invisible de
  1 px (layer-shell OVERLAY) espera el mouse en el borde de arriba.
- Al llegar, la barra pasa a la capa OVERLAY (por encima de la ventana) y debajo
  aparece la tira de título: rojo cierra, el amarillo está desactivado (como en
  macOS) y el verde sale de pantalla completa.
- Al alejar el mouse vuelve todo a su lugar.

Los semáforos son los SVG de McMojave, los mismos de la decoración de KWin.
Nada se anima cuadro a cuadro (Intel HD 6000).
"""

import os

import cairo
import gi

gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Rsvg", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell, Pango, PangoCairo, Rsvg

from . import appearance

STRIP_H = 22
BTN = 16
BTN_X = 7            # margen izquierdo (TitleEdgeLeft de McMojave)
BTN_GAP = 8
DWELL_MS = 150       # cuánto hay que dejar el mouse arriba para que baje
HIDE_MS = 400

_THEMES = os.path.join(os.environ.get("XDG_DATA_HOME")
                       or os.path.expanduser("~/.local/share"), "aurorae", "themes")
_REPO_THEMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "themes", "aurorae")


def _svg(theme, name):
    for base in (_THEMES, _REPO_THEMES):
        path = os.path.join(base, theme, name + ".svg")
        if os.path.exists(path):
            try:
                return Rsvg.Handle.new_from_file(path)
            except GLib.Error:
                return None
    return None


def _render(cr, handle, element, x, y):
    """Dibuja un estado del botón (p. ej. "#hover-center") en un cuadro de 16 px."""
    if handle is None:
        return
    ok, pos = handle.get_position_sub(element)
    ok2, dim = handle.get_dimensions_sub(element)
    if not (ok and ok2) or not dim.width:
        return
    cr.save()
    cr.translate(x, y)
    s = BTN / dim.width
    cr.scale(s, s)
    cr.translate(-pos.x, -pos.y)
    handle.render_cairo_sub(cr, element)
    cr.restore()


def _layer_window(namespace, height, margin_top=0):
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_decorated(False)
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    win.set_app_paintable(True)
    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_namespace(win, namespace)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(win, edge, True)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.TOP, margin_top)
    GtkLayerShell.set_exclusive_zone(win, -1)
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
    win.set_size_request(-1, height)
    win.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                   | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                   | Gdk.EventMask.BUTTON_RELEASE_MASK)
    return win


class TitleStrip:
    """La barra de título de la ventana en pantalla completa."""

    def __init__(self, reveal, top):
        self.reveal = reveal
        self.win = _layer_window("catabar-fullscreen-title", STRIP_H, top)
        self.win.connect("draw", self._draw)
        self.win.connect("motion-notify-event", self._motion)
        self.win.connect("enter-notify-event", self._enter)
        self.win.connect("leave-notify-event", self._leave)
        self.win.connect("button-press-event", self._press)
        self.win.connect("button-release-event", self._release)
        self.title = ""
        self.hover = False          # el mouse está sobre los semáforos
        self.pressed = None         # "close" | "zoom" mientras se aprieta
        self._load_svgs()
        appearance.watch(self._on_appearance)

    def _load_svgs(self):
        theme = "McMojave" if appearance.is_dark() else "McMojave-light"
        self.svgs = {n: _svg(theme, n) for n in ("close", "minimize", "restore")}

    def _on_appearance(self, _dark):
        self._load_svgs()
        self.win.queue_draw()

    def _button_at(self, x, y):
        top = (STRIP_H - BTN) / 2
        if not (top - 2 <= y <= top + BTN + 2):
            return None
        for i, name in enumerate(("close", "minimize", "zoom")):
            bx = BTN_X + i * (BTN + BTN_GAP)
            if bx - 2 <= x <= bx + BTN + 2:
                return name
        return None

    def _in_group(self, x, y):
        return x <= BTN_X + 3 * BTN + 2 * BTN_GAP + 2 and 0 <= y <= STRIP_H

    # --- Eventos ----------------------------------------------------------
    def _enter(self, _w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR:
            self.reveal.pointer_in("strip", True)
        self._motion(_w, ev)

    def _leave(self, _w, ev):
        if ev.detail == Gdk.NotifyType.INFERIOR:
            return
        self.reveal.pointer_in("strip", False)
        if self.hover or self.pressed:
            self.hover = False
            self.pressed = None
            self.win.queue_draw()

    def _motion(self, _w, ev):
        hover = self._in_group(ev.x, ev.y)
        if hover != self.hover:
            self.hover = hover
            self.win.queue_draw()

    def _press(self, _w, ev):
        if ev.button == 1:
            name = self._button_at(ev.x, ev.y)
            if name in ("close", "zoom"):
                self.pressed = name
                self.win.queue_draw()
        return True

    def _release(self, _w, ev):
        name = self.pressed
        self.pressed = None
        self.win.queue_draw()
        if ev.button == 1 and name and self._button_at(ev.x, ev.y) == name:
            self.reveal.action(name)
        return True

    # --- Dibujo -----------------------------------------------------------
    def _draw(self, w, cr):
        width = w.get_allocated_width()
        dark = appearance.is_dark()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        grad = cairo.LinearGradient(0, 0, 0, STRIP_H)
        if dark:
            grad.add_color_stop_rgb(0, 0.239, 0.235, 0.239)
            grad.add_color_stop_rgb(1, 0.196, 0.192, 0.196)
        else:
            grad.add_color_stop_rgb(0, 0.910, 0.902, 0.910)
            grad.add_color_stop_rgb(1, 0.827, 0.820, 0.827)
        cr.set_source(grad)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        # Línea inferior.
        cr.set_source_rgb(*((0.12, 0.12, 0.12) if dark else (0.72, 0.72, 0.72)))
        cr.rectangle(0, STRIP_H - 1, width, 1)
        cr.fill()

        top = (STRIP_H - BTN) / 2
        states = {
            "close": "#pressed-center" if self.pressed == "close"
            else ("#hover-center" if self.hover else "#active-center"),
            "minimize": "#deactivated-center",
            "zoom": "#pressed-center" if self.pressed == "zoom"
            else ("#hover-center" if self.hover else "#active-center"),
        }
        files = {"close": "close", "minimize": "minimize", "zoom": "restore"}
        for i, name in enumerate(("close", "minimize", "zoom")):
            _render(cr, self.svgs.get(files[name]), states[name],
                    BTN_X + i * (BTN + BTN_GAP), top)

        # Título centrado en la pantalla.
        layout = PangoCairo.create_layout(cr)
        font = Gtk.Settings.get_default().get_property("gtk-font-name") or "Sans 10"
        layout.set_font_description(Pango.FontDescription.from_string(font))
        layout.set_text(self.title, -1)
        avail = width - 2 * (BTN_X + 3 * BTN + 2 * BTN_GAP + 12)
        layout.set_width(max(0, avail) * Pango.SCALE)
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_alignment(Pango.Alignment.CENTER)
        _ink, log = layout.get_pixel_extents()
        cr.move_to((width - max(0, avail)) / 2, (STRIP_H - log.height) / 2)
        cr.set_source_rgb(*((0.87, 0.87, 0.87) if dark else (0.30, 0.30, 0.30)))
        PangoCairo.show_layout(cr, layout)
        return True

    def set_title(self, title):
        if title != self.title:
            self.title = title
            self.win.queue_draw()


class FullscreenReveal:
    def __init__(self, bar, backend):
        self.bar = bar
        self.backend = backend
        self.active = None
        self.revealed = False
        self.inside = {"bar": False, "strip": False}
        self._dwell_id = None
        self._hide_id = None

        self.hot = _layer_window("catabar-fullscreen-edge", 1)
        self.hot.connect("draw", self._draw_clear)
        self.hot.connect("enter-notify-event", self._hot_enter)
        self.hot.connect("leave-notify-event", self._hot_leave)
        self.strip = TitleStrip(self, bar.height)

        bar.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        bar.connect("enter-notify-event", self._bar_crossing, True)
        bar.connect("leave-notify-event", self._bar_crossing, False)
        backend.connect_changed(self._on_active)

    @staticmethod
    def _draw_clear(_w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        return True

    # --- Ventana activa ---------------------------------------------------
    def _on_active(self, active):
        self.active = active
        full = bool(active and active.fullscreen)
        if full:
            self.strip.set_title(active.title)
            if not self.revealed:
                self.hot.show_all()
        else:
            self._hide()
            self.hot.hide()

    # --- Mostrar ----------------------------------------------------------
    def _hot_enter(self, _w, _ev):
        if self._dwell_id is None and not self.revealed:
            self._dwell_id = GLib.timeout_add(DWELL_MS, self._reveal)

    def _hot_leave(self, _w, _ev):
        if self._dwell_id is not None:
            GLib.source_remove(self._dwell_id)
            self._dwell_id = None

    def _reveal(self):
        self._dwell_id = None
        if self.revealed or not (self.active and self.active.fullscreen):
            return False
        self.revealed = True
        self.hot.hide()
        GtkLayerShell.set_layer(self.bar, GtkLayerShell.Layer.OVERLAY)
        self.strip.win.show_all()
        # El mouse está en el borde de arriba, o sea, sobre la barra.
        self.inside["bar"] = True
        return False

    # --- Ocultar ----------------------------------------------------------
    def _bar_crossing(self, _w, ev, entered):
        if ev.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.pointer_in("bar", entered)
        return False

    def pointer_in(self, where, inside):
        self.inside[where] = inside
        if not self.revealed:
            return
        if any(self.inside.values()):
            if self._hide_id is not None:
                GLib.source_remove(self._hide_id)
                self._hide_id = None
        elif self._hide_id is None:
            self._hide_id = GLib.timeout_add(HIDE_MS, self._maybe_hide)

    def _popup_open(self):
        """¿Hay un menú o panel de la barra abierto? Siguen visibles aunque el
        mouse salga de la barra."""
        # Los Gtk.Menu y los paneles (widgets.Popup) son ventanas POPUP.
        return any(win.get_visible() and win.get_window_type() == Gtk.WindowType.POPUP
                   for win in Gtk.Window.list_toplevels())

    def _maybe_hide(self):
        if any(self.inside.values()):
            self._hide_id = None
            return False
        if self._popup_open():
            return True          # volver a mirar en HIDE_MS
        self._hide_id = None
        self._hide()
        if self.active and self.active.fullscreen:
            self.hot.show_all()
        return False

    def _hide(self):
        if self._hide_id is not None:
            GLib.source_remove(self._hide_id)
            self._hide_id = None
        if not self.revealed:
            return
        self.revealed = False
        self.inside = {"bar": False, "strip": False}
        self.strip.win.hide()
        GtkLayerShell.set_layer(self.bar, GtkLayerShell.Layer.TOP)

    # --- Semáforos --------------------------------------------------------
    def action(self, name):
        info = self.active
        if info is None:
            return
        self._hide()
        if name == "close":
            self.backend.close_window(info)
        elif name == "zoom":
            self.backend.exit_fullscreen(info)
