"""El fondo de pantalla desenfocado, compartido por CataBar, CataDock y CataLaunch.

Es un desenfoque "falso": se calcula una sola vez con la CPU y se guarda en
caché, y cada superficie pinta el recorte del fondo que le queda detrás. La
barra y el dock reservan su espacio (las ventanas no pasan por debajo), así
que detrás de ellos siempre está el fondo. No se usa el efecto blur de KWin,
que se recalcula en cada cuadro y le cuesta a la Intel HD 6000.

Se desenfoca con una pirámide de GdkPixbuf (se reduce a la mitad varias veces y
se vuelve a ampliar con filtro bilineal), que es rápido y no agrega
dependencias.
"""

import hashlib
import os
import subprocess

import gi

gi.require_version("GdkPixbuf", "2.0")

import cairo  # noqa: E402
from gi.repository import Gdk, GdkPixbuf, GLib  # noqa: E402

CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                         "catadesk")
BLUR_WIDTH = 48         # ancho de la imagen más reducida (menos = más desenfoque)


def wallpaper():
    """El fondo de XFCE, el mismo que usa session/supervisor.py para swaybg."""
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l", "-v"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].endswith("/last-image") and os.path.exists(parts[1]):
            return parts[1]
    return None


def _blur(src, width, height):
    """Recorta `src` para llenar width×height (como swaybg -m fill) y lo desenfoca."""
    sw, sh = src.get_width(), src.get_height()
    k = max(width / sw, height / sh)
    cw, ch = int(width / k), int(height / k)
    src = src.new_subpixbuf((sw - cw) // 2, (sh - ch) // 2, cw, ch)
    w, h = width, height
    pb = src.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    sizes = []
    while w > BLUR_WIDTH:
        sizes.append((w, h))
        w, h = max(1, w // 2), max(1, h // 2)
        pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    for w, h in reversed(sizes):
        pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    return pb


def load(width, height, dim=0.0, prefix="bg"):
    """cairo.ImageSurface de width×height con el fondo desenfocado (y oscurecido
    con `dim`), o None si no hay fondo o no se pudo leer.

    El resultado queda en ~/.cache/catadesk/<prefix>-<clave>.png; al cambiar el
    fondo o el tamaño se borran los anteriores con el mismo prefijo.
    """
    path = wallpaper()
    if path is None or width <= 0 or height <= 0:
        return None
    st = os.stat(path)
    key = hashlib.sha1(f"{path}:{st.st_mtime_ns}:{width}x{height}:{dim}:{BLUR_WIDTH}"
                       .encode()).hexdigest()[:16]
    cached = os.path.join(CACHE_DIR, f"{prefix}-{key}.png")
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(surface)
    try:
        img = cairo.ImageSurface.create_from_png(cached)
        if img.get_width() == width and img.get_height() == height:
            cr.set_source_surface(img, 0, 0)
            cr.paint()
            return surface
    except (cairo.Error, OSError, MemoryError):
        pass
    try:
        pb = _blur(GdkPixbuf.Pixbuf.new_from_file(path), width, height)
    except GLib.Error:
        return None
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.paint()
    if dim:
        cr.set_source_rgba(0, 0, 0, dim)
        cr.paint()
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        for old in os.listdir(CACHE_DIR):
            if old.startswith(prefix + "-") and old.endswith(".png"):
                os.unlink(os.path.join(CACHE_DIR, old))
        surface.write_to_png(cached)
    except OSError:
        pass
    return surface


class Backdrop:
    """Recorte del fondo desenfocado detrás de una superficie.

    `paint(cr, widget, x, y, w, h)` pinta el rectángulo (en coordenadas del
    widget) con el trozo de fondo que tiene detrás en la pantalla. Devuelve
    False si no hay fondo, para que quien llama use su color sólido.
    """

    def __init__(self):
        self.surface = None
        self.key = None

    def _screen(self, widget):
        display = widget.get_display()
        win = widget.get_window()
        mon = (display.get_monitor_at_window(win) if win is not None else None) \
            or display.get_primary_monitor() or display.get_monitor(0)
        return mon.get_geometry(), widget.get_scale_factor()

    def screen_height(self, widget):
        return self._screen(widget)[0].height

    def paint(self, cr, widget, x, y, w, h, origin):
        """`origin` = (ox, oy): posición del widget en la pantalla, en píxeles lógicos."""
        geo, scale = self._screen(widget)
        key = (geo.width, geo.height, scale)
        if key != self.key:
            self.key = key
            self.surface = load(geo.width * scale, geo.height * scale)
            if self.surface is not None:
                self.surface.set_device_scale(scale, scale)
        if self.surface is None:
            return False
        ox, oy = origin
        cr.save()
        cr.rectangle(x, y, w, h)
        cr.clip()
        cr.set_source_surface(self.surface, -ox, -oy)
        cr.paint()
        cr.restore()
        return True

    def invalidate(self):
        self.key = None


LOCKSCREEN = os.path.join(CACHE_DIR, "lockscreen.png")
LOCK_DIM = 0.12


# Directorio que LightDM comparte entre el usuario (escribe) y el greeter
# (grupo lightdm, lee). Lo usa catagreet para el fondo del login.
LOGIN_DIR = os.path.join("/var/lib/lightdm-data", GLib.get_user_name())
LOGIN_BG = os.path.join(LOGIN_DIR, "catadesk-login.png")


def export_lockscreen(width, height):
    """Deja el fondo desenfocado en ~/.cache/catadesk/lockscreen.png (pantalla
    de bloqueo) y en LOGIN_BG (greeter de LightDM, catagreet/)."""
    surface = load(width, height, dim=LOCK_DIM, prefix="lock")
    _export_login(surface)
    if surface is None:
        try:
            os.unlink(LOCKSCREEN)
        except OSError:
            pass
        return
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        surface.write_to_png(LOCKSCREEN + ".tmp")
        os.replace(LOCKSCREEN + ".tmp", LOCKSCREEN)
    except OSError:
        pass


def _export_login(surface):
    """Copia el fondo del login a LOGIN_BG. El archivo queda con el grupo del
    usuario, así que se deja legible para todos: el directorio ya filtra."""
    if not os.path.isdir(LOGIN_DIR):
        return
    try:
        if surface is None:
            os.unlink(LOGIN_BG)
            return
        tmp = LOGIN_BG + ".tmp"
        surface.write_to_png(tmp)
        os.chmod(tmp, 0o644)  # el directorio (770, grupo lightdm) ya limita el acceso
        os.replace(tmp, LOGIN_BG)
    except (OSError, cairo.Error):
        pass
