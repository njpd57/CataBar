"""La miniatura flotante que aparece abajo a la derecha después de capturar.

Superficie layer-shell OVERLAY anclada abajo a la derecha, sin teclado. La
imagen (con borde y sombra) se dibuja una sola vez en una superficie de cairo;
después cada cuadro solo la copia. Entra deslizándose desde la derecha
animando el margen, como los globos de CataNotify.

    Clic                   abre la captura con la app predeterminada
    Arrastrar              suelta el archivo en otra app (o en el dock)
    Deslizar a la derecha  la descarta
    Sin tocarla            se va a los 5 s (el puntero encima la detiene)
"""

import cairo
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell

MAX_W, MAX_H = 200, 130     # tamaño máximo de la imagen
SHADOW = 14                 # margen para la sombra
BORDER = 3                  # borde blanco
MARGIN = 16                 # distancia a los bordes de la pantalla
LIFETIME_MS = 5000
DRAG_THRESHOLD = 6
SWIPE_DISMISS = 60


def _rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()


def render(surface):
    """Captura → miniatura con borde y sombra (se calcula una vez)."""
    w, h = surface.get_width(), surface.get_height()
    k = min(MAX_W / w, MAX_H / h, 1.0)
    tw, th = max(1, round(w * k)), max(1, round(h * k))
    ow, oh = tw + 2 * (BORDER + SHADOW), th + 2 * (BORDER + SHADOW)
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, ow, oh)
    cr = cairo.Context(out)
    # Sombra: capas con poca opacidad, de afuera hacia adentro.
    for i in range(SHADOW, 0, -2):
        _rounded(cr, SHADOW - i, SHADOW - i + 3, tw + 2 * BORDER + 2 * i,
                 th + 2 * BORDER + 2 * i - 3, 6 + i)
        cr.set_source_rgba(0, 0, 0, 0.022)
        cr.fill()
    _rounded(cr, SHADOW, SHADOW, tw + 2 * BORDER, th + 2 * BORDER, 5)
    cr.set_source_rgb(1, 1, 1)
    cr.fill()
    cr.save()
    _rounded(cr, SHADOW + BORDER, SHADOW + BORDER, tw, th, 3)
    cr.clip()
    cr.translate(SHADOW + BORDER, SHADOW + BORDER)
    cr.scale(tw / w, th / h)
    cr.set_source_surface(surface, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint()
    cr.restore()
    return out


class Thumbnail(Gtk.Window):
    def __init__(self, surface, path, on_gone):
        super().__init__(title="Captura de pantalla")
        self.path = path
        self.on_gone = on_gone
        self.image = render(surface)
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        self.set_size_request(self.image.get_width(), self.image.get_height())
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catashot-thumb")
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, MARGIN - SHADOW)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                        | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        self.connect("motion-notify-event", self._motion)
        self.connect("enter-notify-event", lambda *_: self._stop_timer())
        self.connect("leave-notify-event", self._leave)
        self.connect("drag-data-get", self._drag_data)
        self.connect("drag-end", lambda *_: self.dismiss(animate=False))

        self._rest = MARGIN - SHADOW        # margen derecho en reposo
        self._margin = -self.image.get_width()
        self._anim = None
        self._timer = None
        self._press_at = None
        self._swiping = False
        self._gone = False

        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, self._margin)
        self.show_all()
        self._animate_to(self._rest, then=self._start_timer)

    # --- vida ------------------------------------------------------------

    def _start_timer(self):
        self._stop_timer()
        self._timer = GLib.timeout_add(LIFETIME_MS, self._expire)

    def _stop_timer(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def _leave(self, _w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR and not self._swiping:
            self._start_timer()

    def _expire(self):
        self._timer = None
        self.dismiss()
        return False

    def dismiss(self, animate=True):
        if self._gone:
            return
        self._gone = True
        self._stop_timer()
        if animate:
            self._animate_to(-self.image.get_width(), then=self._destroy)
        else:
            self._destroy()

    def _destroy(self):
        if self._anim:
            GLib.source_remove(self._anim)
            self._anim = None
        self.destroy()
        self.on_gone(self)

    # --- animación -------------------------------------------------------

    def _set_margin(self, m):
        self._margin = m
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, int(m))

    def _animate_to(self, target, then=None, ms=240):
        if self._anim:
            GLib.source_remove(self._anim)
        start, t0 = self._margin, GLib.get_monotonic_time()

        def step():
            t = min(1.0, (GLib.get_monotonic_time() - t0) / (ms * 1000))
            e = 1 - (1 - t) ** 3            # sale rápido y frena
            self._set_margin(start + (target - start) * e)
            if t >= 1.0:
                self._anim = None
                if then:
                    then()
                return False
            return True

        self._anim = GLib.timeout_add(16, step)

    # --- dibujo y eventos ------------------------------------------------

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self.image, 0, 0)
        cr.paint()
        return True

    def _press(self, _w, ev):
        if ev.button == 1:
            self._press_at = (ev.x_root, ev.y_root, ev.x, ev.y)
            self._stop_timer()
        elif ev.button == 3:
            self.dismiss()
        return True

    def _motion(self, _w, ev):
        if self._press_at is None or self._gone:
            return True
        dx = ev.x_root - self._press_at[0]
        dy = ev.y_root - self._press_at[1]
        if self._swiping:
            self._set_margin(min(self._rest, self._rest - dx))
        elif abs(dx) > DRAG_THRESHOLD or abs(dy) > DRAG_THRESHOLD:
            if dx > 0 and abs(dy) < dx:
                self._swiping = True
            else:
                targets = Gtk.TargetList.new([])
                targets.add_uri_targets(0)
                ctx = self.drag_begin_with_coordinates(
                    targets, Gdk.DragAction.COPY | Gdk.DragAction.MOVE, 1, ev,
                    int(self._press_at[2]), int(self._press_at[3]))
                if ctx is not None:
                    pb = Gdk.pixbuf_get_from_surface(
                        self.image, SHADOW, SHADOW, self.image.get_width() - 2 * SHADOW,
                        self.image.get_height() - 2 * SHADOW)
                    if pb is not None:
                        Gtk.drag_set_icon_pixbuf(ctx, pb, pb.get_width() // 2,
                                                 pb.get_height() // 2)
                self._press_at = None
        return True

    def _release(self, _w, ev):
        if ev.button != 1 or self._press_at is None:
            return True
        dx = ev.x_root - self._press_at[0]
        self._press_at = None
        if self._swiping:
            self._swiping = False
            if dx > SWIPE_DISMISS:
                self.dismiss()
            else:
                self._animate_to(self._rest, then=self._start_timer, ms=160)
            return True
        self.dismiss(animate=False)
        try:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(self.path).get_uri(), None)
        except GLib.Error as e:
            print(f"catashot: no se pudo abrir {self.path}: {e.message}")
        return True

    def _drag_data(self, _w, _ctx, data, _info, _time):
        data.set_uris([Gio.File.new_for_path(self.path).get_uri()])
