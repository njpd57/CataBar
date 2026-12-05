"""Las ventanas de fondo, una por monitor (ver __init__.py)."""

import hashlib
import os
import signal

import cairo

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
    """El fondo de un monitor. En el principal lleva además los íconos
    (icons.IconLayer), y entonces acepta el teclado cuando se le hace clic."""

    def __init__(self, monitor, image, color, shared=None):
        super().__init__(title="Escritorio")
        self.monitor, self.image, self.color = monitor, image, color
        self.pixbuf = None
        self.surface = None
        self.icons = None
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
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND if shared
                                        else GtkLayerShell.KeyboardMode.NONE)
        self.area = Gtk.DrawingArea()
        self.area.set_can_focus(True)
        self.area.connect("draw", self._draw)
        overlay = Gtk.Overlay()
        overlay.add(self.area)
        self.add(overlay)
        if shared is not None:
            from .icons import IconLayer
            self.icons = IconLayer(self, self.area, overlay, shared)
        self._load()
        self.show_all()

    def set_image(self, image):
        """Cambia el fondo sin recrear la ventana (ver App.reload)."""
        self.image = image
        self._load()

    def _load(self):
        """Escala al tamaño del monitor (no al de la ventana: GTK le da antes un
        tamaño provisional, y escalar para ese tardaba otros 2 s). La imagen se
        pasa una sola vez a una superficie de cairo: convertir el pixbuf en cada
        cuadro costaba más que todo el resto del dibujo."""
        g = self.monitor.get_geometry()
        k = self.monitor.get_scale_factor()
        self.pixbuf = self.surface = None
        if self.image:
            try:
                self.pixbuf = _cover(self.image, g.width * k, g.height * k)
            except (OSError, GLib.Error) as e:
                print(f"catadesktop: no se pudo abrir {self.image}: {e}")
        if self.pixbuf is not None:
            pw, ph = self.pixbuf.get_width(), self.pixbuf.get_height()
            self.surface = cairo.ImageSurface(cairo.FORMAT_RGB24, pw, ph)
            cr = cairo.Context(self.surface)
            Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
            cr.paint()
            self.pixbuf = None
        self.area.queue_draw()

    def _draw(self, w, cr):
        if self.surface is not None:
            aw, ah = w.get_allocated_width(), w.get_allocated_height()
            sw, sh = self.surface.get_width(), self.surface.get_height()
            cr.save()
            if (aw, ah) != (sw, sh):
                cr.scale(aw / sw, ah / sh)
            cr.set_source_surface(self.surface, 0, 0)
            cr.paint()
            cr.restore()
        else:
            rgba = Gdk.RGBA()
            rgba.parse(self.color)
            cr.set_source_rgb(rgba.red, rgba.green, rgba.blue)
            cr.paint()
        if self.icons is not None:
            self.icons.draw(cr)
        return True


class App:
    def __init__(self, image, color, icons=True):
        self.image, self.color = image, color
        self.windows = []
        self.model = self.layout = self.thumbs = self.cache = None
        self.wallpaper_window = None
        if icons:
            from .items import DesktopModel
            from .layout import Layout
            from .render import IconCache
            from .thumbs import Thumbnails
            self.layout = Layout()
            self.thumbs = Thumbnails(self._thumbs_ready)
            self.cache = IconCache(self.thumbs)
            self.model = DesktopModel(self.refresh)
        self.display = Gdk.Display.get_default()
        self.display.connect("monitor-added", lambda *_: self.rebuild())
        self.display.connect("monitor-removed", lambda *_: self.rebuild())
        Gtk.IconTheme.get_default().connect("changed", lambda *_: self._icons_changed())
        self.rebuild()
        GLib.timeout_add(1500, self._refresh_overview)

    def rebuild(self):
        for w in self.windows:
            w.destroy()
        primary = self.display.get_primary_monitor() or self.display.get_monitor(0)
        self.windows = []
        for i in range(self.display.get_n_monitors()):
            mon = self.display.get_monitor(i)
            shared = self if self.model is not None and mon == primary else None
            self.windows.append(Background(mon, self.image, self.color, shared))

    def _icon_layers(self):
        return [w.icons for w in self.windows if w.icons is not None]

    def refresh(self):
        """El modelo o las preferencias cambiaron: volver a ubicar los íconos."""
        for layer in self._icon_layers():
            layer.refresh()

    def _thumbs_ready(self, uris):
        for layer in self._icon_layers():
            self.cache.forget_uris(uris, layer.all_items())
            layer.area.queue_draw()

    def _icons_changed(self):
        if self.cache is not None:
            self.cache.forget()
            self.refresh()

    def change_wallpaper(self):
        from .wallpaper import WallpaperWindow
        if self.wallpaper_window is None:
            self.wallpaper_window = WallpaperWindow(self.image, None)
            self.wallpaper_window.connect("destroy", lambda *_: setattr(self, "wallpaper_window", None))
        self.wallpaper_window.show_all()
        self.wallpaper_window.present()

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
    icons = "--sin-iconos" not in args
    args = [a for a in args if a != "--sin-iconos"]
    if "--color" in args and args.index("--color") + 1 < len(args):
        color = args[args.index("--color") + 1]
    elif args and not args[0].startswith("--"):
        image = args[0] if os.path.exists(args[0]) else None
    else:
        image = _wallpaper()       # el fondo de XFCE, como CataBar
    if not type(Gdk.Display.get_default()).__name__.startswith("GdkWayland"):
        print("catadesktop: solo funciona en Wayland (sesión CataDesk).")
        return 1
    app = App(image, color, icons)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGHUP, app.reload)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    Gtk.main()
    return 0
