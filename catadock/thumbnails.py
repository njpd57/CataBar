"""Miniaturas de ventanas con org.kde.KWin.ScreenShot2.

KWin solo atiende CaptureWindow de programas autorizados. La sesión CataDesk
exporta KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 (ver session/catadesk-session);
sin eso las capturas fallan y el dock muestra el icono de la app.

La imagen llega en crudo por un pipe; se lee en un hilo para no trabar el dock.
"""

import os
import threading

import cairo
from gi.repository import Gio, GLib

THUMB_MAX = 200     # lado mayor de la miniatura guardada, en píxeles

# Formatos de QImage que manda KWin.
_QIMAGE_RGB32 = 4
_QIMAGE_ARGB32 = 5
_QIMAGE_ARGB32_PREMULTIPLIED = 6
_QIMAGE_RGBX8888 = 16
_QIMAGE_RGBA8888 = 17
_QIMAGE_RGBA8888_PREMULTIPLIED = 18


def _read_all(fd):
    chunks = []
    try:
        while True:
            b = os.read(fd, 1 << 16)
            if not b:
                break
            chunks.append(b)
    finally:
        os.close(fd)
    return b"".join(chunks)


def decode(data, meta):
    """Bytes crudos + metadatos de KWin → cairo.ImageSurface a tamaño real.

    También lo usa CataShot (capturas de pantalla)."""
    w, h = int(meta.get("width", 0)), int(meta.get("height", 0))
    stride, fmt = int(meta.get("stride", 0)), int(meta.get("format", 0))
    if w <= 0 or h <= 0 or stride <= 0 or len(data) < stride * h:
        return None
    if fmt in (_QIMAGE_RGB32, _QIMAGE_ARGB32, _QIMAGE_ARGB32_PREMULTIPLIED):
        # Mismo orden de bytes que cairo en little-endian.
        buf = bytearray(data)
    elif fmt in (_QIMAGE_RGBX8888, _QIMAGE_RGBA8888, _QIMAGE_RGBA8888_PREMULTIPLIED):
        # R G B A → B G R A, el orden de cairo.
        buf = bytearray(data)
        buf[0::4], buf[2::4] = buf[2::4], buf[0::4]
    else:
        print(f"catadock: formato de captura desconocido: {fmt}")
        return None
    opaque = fmt in (_QIMAGE_RGB32, _QIMAGE_RGBX8888)
    return cairo.ImageSurface.create_for_data(
        buf, cairo.FORMAT_RGB24 if opaque else cairo.FORMAT_ARGB32, w, h, stride)


def _to_surface(data, meta):
    """Bytes crudos + metadatos de KWin → cairo.ImageSurface reducida."""
    src = decode(data, meta)
    if src is None:
        return None
    w, h = src.get_width(), src.get_height()
    k = min(1.0, THUMB_MAX / max(w, h))
    tw, th = max(1, round(w * k)), max(1, round(h * k))
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, tw, th)
    cr = cairo.Context(out)
    cr.scale(tw / w, th / h)
    cr.set_source_surface(src, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint()
    return out


class Thumbnailer:
    def __init__(self):
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._warned = False

    def capture(self, window_id, callback):
        """callback(window_id, cairo.ImageSurface | None) en el hilo principal."""
        rfd, wfd = os.pipe()
        fds = Gio.UnixFDList.new()
        idx = fds.append(wfd)
        os.close(wfd)
        opts = {"include-decoration": GLib.Variant("b", True),
                "include-shadow": GLib.Variant("b", False),
                "native-resolution": GLib.Variant("b", False)}

        def done(conn, res, _d):
            try:
                meta = conn.call_with_unix_fd_list_finish(res)[0].unpack()[0]
            except GLib.Error as e:
                os.close(rfd)
                if not self._warned:
                    self._warned = True
                    print(f"catadock: KWin no dio la miniatura: {e.message}")
                callback(window_id, None)
                return

            def work():
                data = _read_all(rfd)
                GLib.idle_add(lambda: callback(window_id, _to_surface(data, meta)) and False)

            threading.Thread(target=work, daemon=True).start()

        self.conn.call_with_unix_fd_list(
            "org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2",
            "CaptureWindow", GLib.Variant("(sa{sv}h)", (window_id, opts, idx)),
            GLib.VariantType("(a{sv})"), Gio.DBusCallFlags.NONE, 5000, fds, None, done, None)
