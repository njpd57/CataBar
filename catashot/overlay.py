"""El selector de ⌘⇧4: arrastrar un área o, con Espacio, elegir una ventana.

Es una superficie layer-shell transparente de pantalla completa (capa OVERLAY,
teclado exclusivo), como Spotlight. No congela la pantalla: se ve lo de
siempre debajo y la captura se hace después de esconder el selector.

Para no recargar la Intel HD 6000 solo se redibuja el rectángulo que cambió
(queue_draw_area), no toda la superficie en cada movimiento.

    Arrastrar      elige el área (al soltar, captura)
    Espacio        cambia entre área y ventana
    Clic           en modo ventana, captura la ventana de debajo
    Esc            cancela
"""

import cairo
from gi.repository import Gdk, Gtk, GtkLayerShell, Pango, PangoCairo

from . import APP_ID, DBUS_PATH, IFACE, windows

FILL = (0.82, 0.82, 0.82, 0.28)     # el área elegida
BORDER = (1, 1, 1, 0.55)
WINDOW_TINT = (0.33, 0.58, 1.0, 0.32)   # la ventana bajo el puntero
LABEL_FONT = "Inter 10"
PAD = 40            # margen extra al invalidar (etiqueta junto al puntero)


def _camera_cursor(display):
    """Cursor de cámara para el modo ventana, dibujado una sola vez."""
    size = 36
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(s)
    # Cuerpo
    cr.set_line_width(1.5)
    x, y, w, h, r = 3, 10, 30, 20, 4
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()
    # Visor
    cr.move_to(12, 10)
    cr.line_to(14, 6)
    cr.line_to(22, 6)
    cr.line_to(24, 10)
    cr.set_source_rgb(0.1, 0.1, 0.1)
    cr.fill_preserve()
    cr.set_source_rgb(1, 1, 1)
    cr.stroke()
    # Lente
    cr.arc(18, 20, 6, 0, 6.2832)
    cr.set_source_rgb(1, 1, 1)
    cr.stroke()
    cr.arc(18, 20, 2.5, 0, 6.2832)
    cr.fill()
    pb = Gdk.pixbuf_get_from_surface(s, 0, 0, size, size)
    return Gdk.Cursor.new_from_pixbuf(display, pb, size // 2, size // 2)


class Selector(Gtk.Window):
    def __init__(self, on_done):
        super().__init__(title="Captura de pantalla")
        self.on_done = on_done          # on_done(kind, data, clip); kind None = cancelado
        self.set_name("catashot")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catashot")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_exclusive_zone(self, -1)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        self.connect("motion-notify-event", self._motion)
        self.connect("key-press-event", self._key)
        self.connect("realize", lambda *_: self._set_cursor())

        self.mode = "area"
        self.clip = False
        self.active = False
        self.pointer = None             # (x, y) en coordenadas de la superficie
        self.start = None               # inicio del arrastre
        self.wins = []                  # geometría de las ventanas (globales)
        self.hover = None
        self._painted = None            # rectángulo pintado la última vez
        self._cursors = {}

    # --- API -------------------------------------------------------------

    def begin(self, mode, clip):
        self.mode, self.clip = mode, clip
        self.active = True
        self.start = self.pointer = self.hover = None
        self._painted = None
        self.wins = []
        self.show_all()
        self._set_cursor()
        self.queue_draw()
        if mode == "window":
            self._ask_geometry()

    def toggle_mode(self):
        self.mode = "window" if self.mode == "area" else "area"
        self.start = None
        self._set_cursor()
        if self.mode == "window":
            self._ask_geometry()
        else:
            self.hover = None
        self._invalidate()

    def set_windows(self, wins):
        self.wins = wins
        self._update_hover()

    def finish(self, kind=None, data=None):
        if not self.active:
            return
        self.active = False
        self.hide()
        self.on_done(kind, data, self.clip)

    # --- interno ---------------------------------------------------------

    def _ask_geometry(self):
        windows.request(APP_ID, DBUS_PATH, IFACE)

    def _origin(self):
        """Origen del monitor de la superficie, para pasar a coordenadas globales."""
        win = self.get_window()
        if win is None:
            return 0, 0
        mon = Gdk.Display.get_default().get_monitor_at_window(win)
        g = mon.get_geometry()
        return g.x, g.y

    def _set_cursor(self):
        win = self.get_window()
        if win is None:
            return
        display = win.get_display()
        if self.mode not in self._cursors:
            if self.mode == "window":
                self._cursors["window"] = _camera_cursor(display)
            else:
                self._cursors["area"] = Gdk.Cursor.new_from_name(display, "crosshair")
        win.set_cursor(self._cursors[self.mode])

    def _rect(self):
        if self.start is None or self.pointer is None:
            return None
        (x0, y0), (x1, y1) = self.start, self.pointer
        return min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)

    def _hover_rect(self):
        if self.hover is None:
            return None
        ox, oy = self._origin()
        h = self.hover
        return h["x"] - ox, h["y"] - oy, h["w"], h["h"]

    def _bounds(self):
        """Lo que hay que pintar ahora: rectángulo + etiqueta junto al puntero."""
        rects = []
        if self.mode == "area":
            r = self._rect()
            if r:
                rects.append(r)
            if self.pointer:
                px, py = self.pointer
                rects.append((px - PAD, py - PAD, 3 * PAD + 60, 2 * PAD + 20))
        else:
            r = self._hover_rect()
            if r:
                rects.append(r)
        if not rects:
            return None
        x0 = min(r[0] for r in rects) - 2
        y0 = min(r[1] for r in rects) - 2
        x1 = max(r[0] + r[2] for r in rects) + 2
        y1 = max(r[1] + r[3] for r in rects) + 2
        return int(x0), int(y0), int(x1 - x0) + 1, int(y1 - y0) + 1

    def _invalidate(self):
        new = self._bounds()
        for r in (self._painted, new):
            if r:
                self.queue_draw_area(*r)
        self._painted = new

    def _update_hover(self):
        if self.mode != "window" or self.pointer is None:
            return
        ox, oy = self._origin()
        h = windows.at(self.wins, self.pointer[0] + ox, self.pointer[1] + oy)
        if h is not self.hover:
            self.hover = h
            self._invalidate()

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.active:
            return
        if self.mode == "window":
            r = self._hover_rect()
            if r:
                cr.rectangle(*r)
                cr.set_source_rgba(*WINDOW_TINT)
                cr.fill()
            return
        r = self._rect()
        if r and r[2] > 0 and r[3] > 0:
            cr.rectangle(*r)
            cr.set_source_rgba(*FILL)
            cr.fill_preserve()
            cr.set_line_width(1)
            cr.set_source_rgba(*BORDER)
            cr.stroke()
        if self.pointer:
            if r:
                text = f"{int(r[2])}\n{int(r[3])}"
            else:
                ox, oy = self._origin()
                text = f"{int(self.pointer[0] + ox)}\n{int(self.pointer[1] + oy)}"
            self._label(cr, text, self.pointer[0] + 14, self.pointer[1] + 8)

    def _label(self, cr, text, x, y):
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription.from_string(LABEL_FONT))
        layout.set_text(text, -1)
        # Sombra y texto, como los números junto a la cruz en macOS.
        cr.move_to(x + 1, y + 1)
        cr.set_source_rgba(0, 0, 0, 0.6)
        PangoCairo.show_layout(cr, layout)
        cr.move_to(x, y)
        cr.set_source_rgba(1, 1, 1, 0.95)
        PangoCairo.show_layout(cr, layout)

    def _press(self, _w, ev):
        if ev.button != 1:
            if ev.button == 3:
                self.finish()
            return True
        self.pointer = (ev.x, ev.y)
        if self.mode == "window":
            self._update_hover()
            if self.hover:
                self.finish("window", self.hover)
        else:
            self.start = (ev.x, ev.y)
        return True

    def _release(self, _w, ev):
        if ev.button != 1 or self.mode != "area" or self.start is None:
            return True
        self.pointer = (ev.x, ev.y)
        r = self._rect()
        if r and r[2] >= 4 and r[3] >= 4:
            ox, oy = self._origin()
            self.finish("area", (int(r[0] + ox), int(r[1] + oy), int(r[2]), int(r[3])))
        else:
            self.start = None
            self._invalidate()
        return True

    def _motion(self, _w, ev):
        self.pointer = (ev.x, ev.y)
        if self.mode == "window":
            self._update_hover()
        else:
            self._invalidate()
        return True

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.finish()
        elif ev.keyval == Gdk.KEY_space:
            self.toggle_mode()
        return True
