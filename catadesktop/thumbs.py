"""Miniaturas de los archivos del escritorio, con tumbler (las mismas de Thunar).

Se buscan en ~/.cache/thumbnails/{large,normal}/<md5 de la URI>.png (la
especificación freedesktop). Si no están y el tipo se puede miniaturizar, se le
pide a tumbler por D-Bus (org.freedesktop.thumbnails.Thumbnailer1.Queue) y,
cuando avisa con Ready, se llama a on_ready(uris) para repintar esos íconos.
Las imágenes cargadas quedan en memoria por (URI, fecha de modificación).
"""

import hashlib
import os

from gi.repository import GdkPixbuf, Gio, GLib

BUS = ("org.freedesktop.thumbnails.Thumbnailer1", "/org/freedesktop/thumbnails/Thumbnailer1",
       "org.freedesktop.thumbnails.Thumbnailer1")
CACHE = os.path.join(GLib.get_user_cache_dir(), "thumbnails")
THUMBABLE = ("image/", "video/", "application/pdf")


def _thumb_path(uri):
    md5 = hashlib.md5(uri.encode()).hexdigest()
    for flavor in ("large", "normal"):
        p = os.path.join(CACHE, flavor, md5 + ".png")
        if os.path.exists(p):
            return p
    return None


class Thumbnails:
    def __init__(self, on_ready):
        self.on_ready = on_ready
        self.cache = {}             # (uri, mtime, size) → GdkPixbuf
        self.asked = set()          # URIs ya pedidas a tumbler
        self.conn = None
        try:
            self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.conn.signal_subscribe(BUS[0], BUS[2], "Ready", BUS[1], None,
                                       Gio.DBusSignalFlags.NONE, self._ready)
        except GLib.Error as e:
            print(f"catadesktop: sin tumbler: {e.message}")

    def get(self, item, size):
        """Miniatura de `item` escalada a `size` (lado mayor), o None si no hay
        (y queda pedida a tumbler si corresponde)."""
        if item.kind != "file" or item.is_dir:
            return None
        ct = item.content_type or ""
        if not ct.startswith(THUMBABLE):
            return None
        uri = item.uri
        key = (uri, item.mtime, size)
        if key in self.cache:
            return self.cache[key]
        path = _thumb_path(uri)
        if path is not None:
            try:
                st_thumb = os.path.getmtime(path)
                if st_thumb + 1 >= item.mtime:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size)
                    self.cache[key] = pb
                    return pb
            except (OSError, GLib.Error):
                pass
        self._queue(uri, ct)
        return None

    def _queue(self, uri, ctype):
        if self.conn is None or uri in self.asked:
            return
        self.asked.add(uri)
        self.conn.call(BUS[0], BUS[1], BUS[2], "Queue",
                       GLib.Variant("(asasssu)", ([uri], [ctype], "large", "default", 0)),
                       GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 5000, None,
                       self._queued, uri)

    def _queued(self, conn, res, uri):
        try:
            conn.call_finish(res)
        except GLib.Error as e:
            print(f"catadesktop: tumbler no aceptó {uri}: {e.message}")

    def _ready(self, _conn, _sender, _path, _iface, _signal, params):
        _handle, uris = params.unpack()
        for uri in uris:
            self.asked.discard(uri)
            for k in [k for k in self.cache if k[0] == uri]:
                del self.cache[k]
        self.on_ready(set(uris))
