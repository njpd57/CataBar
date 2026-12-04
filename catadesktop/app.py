"""Las ventanas de fondo, una por monitor (ver __init__.py)."""

import hashlib
import os
import signal

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell

CACHE_DIR = os.path.join(GLib.get_user_cache_dir(), "catadesk")
DEFAULT_COLOR = "#3b4a6b"


def _cover(path, width, height):
    """La imagen recortada y escalada para cubrir width×height ("fill"),
    con caché en disco."""
    st = os.stat(path)
    key = hashlib.sha1(f"{path}:{st.st_mtime_ns}:{st.st_size}:{width}x{height}".encode()).hexdigest()[:16]
    cached = os.path.join(CACHE_DIR, f"desktop-{key}.png")
    if os.path.exists(cached):
        try:
            return GdkPixbuf.Pixbuf.new_from_file(cached)
        except GLib.Error:
            pass
    _fmt, iw, ih = GdkPixbuf.Pixbuf.get_file_info(path)
    k = max(width / iw, height / ih)
    sw, sh = max(width, round(iw * k)), max(height, round(ih * k))
    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, sw, sh, False)
    pb = pb.apply_embedded_orientation()
    if (pb.get_width(), pb.get_height()) != (sw, sh):
        pb = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
    x, y = (pb.get_width() - width) // 2, (pb.get_height() - height) // 2
    pb = pb.new_subpixbuf(x, y, width, height).copy()
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        for old in os.listdir(CACHE_DIR):
            if old.startswith("desktop-") and old.endswith(".png"):
                os.unlink(os.path.join(CACHE_DIR, old))
        pb.savev(cached, "png", ["compression"], ["1"])
    except (OSError, GLib.Error) as e:
        print(f"catadesktop: no se pudo guardar la caché: {e}")
    return pb


class Background(Gtk.Window):
    def __init__(self, monitor, image, color):
        super().__init__(title="Escritorio")
        self.monitor, self.image, self.color = monitor, image, color
        self.pixbuf = None
        self.set_decorated(False)
        self.set_app_paintable(True)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_monitor(self, monitor)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.BACKGROUND)
        # "desktop": KWin lo toma como ventana de escritorio (lo ve Overview).
        GtkLayerShell.set_namespace(self, "desktop")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_exclusive_zone(self, -1)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        self.connect("draw", self._draw)
        self._load()
        self.show_all()

    def set_image(self, image):
        """Cambia el fondo sin recrear la ventana (ver App.reload)."""
        self.image = image
        self._load()

    def _load(self):
        """Escala al tamaño del monitor (no al de la ventana: GTK le da antes un
        tamaño provisional, y escalar para ese tardaba otros 2 s)."""
        g = self.monitor.get_geometry()
        k = self.monitor.get_scale_factor()
        self.pixbuf = None
        if self.image:
            try:
                self.pixbuf = _cover(self.image, g.width * k, g.height * k)
            except (OSError, GLib.Error) as e:
                print(f"catadesktop: no se pudo abrir {self.image}: {e}")
        self.queue_draw()

    def _draw(self, w, cr):
        if self.pixbuf is not None:
            aw, ah = w.get_allocated_width(), w.get_allocated_height()
            pw, ph = self.pixbuf.get_width(), self.pixbuf.get_height()
            if (aw, ah) != (pw, ph):
                cr.scale(aw / pw, ah / ph)
            Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
        else:
            rgba = Gdk.RGBA()
            rgba.parse(self.color)
            cr.set_source_rgb(rgba.red, rgba.green, rgba.blue)
        cr.paint()
        return True


class App:
    def __init__(self, image, color):
        self.image, self.color = image, color
        self.windows = []
        self.display = Gdk.Display.get_default()
        self.display.connect("monitor-added", lambda *_: self.rebuild())
        self.display.connect("monitor-removed", lambda *_: self.rebuild())
        self.rebuild()
        GLib.timeout_add(1500, self._refresh_overview)

    def rebuild(self):
        for w in self.windows:
            w.destroy()
        self.windows = [Background(self.display.get_monitor(i), self.image, self.color)
                        for i in range(self.display.get_n_monitors())]

    def reload(self):
        """SIGHUP: vuelve a leer el fondo (el modo oscuro lo cambia). Se cambia
        la imagen en las mismas ventanas: una ventana de escritorio nueva no la
        vería Overview hasta recargarlo."""
        self.image = _wallpaper()
        for w in self.windows:
            w.set_image(self.image)
        print(f"catadesktop: fondo {self.image}", flush=True)
        return True

    def _refresh_overview(self):
        """Overview (Mission Control) busca la ventana de escritorio al abrirse
        la primera vez y no se entera de una que llega después: si se abrió
        antes que este fondo (o este se reinició), se vería negro. Recargar el
        efecto lo hace buscar de nuevo."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

            def call(method, args, out=None):
                return bus.call_sync("org.kde.KWin", "/Effects", "org.kde.kwin.Effects", method,
                                     args, GLib.VariantType(out) if out else None,
                                     Gio.DBusCallFlags.NONE, 3000, None)

            if call("isEffectLoaded", GLib.Variant("(s)", ("overview",)), "(b)").unpack()[0]:
                call("unloadEffect", GLib.Variant("(s)", ("overview",)))
                call("loadEffect", GLib.Variant("(s)", ("overview",)), "(b)")
        except GLib.Error as e:
            print(f"catadesktop: no se pudo recargar Overview: {e.message}")
        return False


def _wallpaper():
    try:
        from catabar.wallpaper import wallpaper
        return wallpaper()
    except ImportError:
        return None


def main(args):
    color, image = DEFAULT_COLOR, None
    if "--color" in args and args.index("--color") + 1 < len(args):
        color = args[args.index("--color") + 1]
    elif args and not args[0].startswith("--"):
        image = args[0] if os.path.exists(args[0]) else None
    else:
        image = _wallpaper()       # el fondo de XFCE, como CataBar
    if not type(Gdk.Display.get_default()).__name__.startswith("GdkWayland"):
        print("catadesktop: solo funciona en Wayland (sesión CataDesk).")
        return 1
    app = App(image, color)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGHUP, app.reload)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    Gtk.main()
    return 0
