"""Fondo desenfocado. Copia del método de catabar/wallpaper.py (el greeter no
puede importar CataBar): recortar para llenar y una pirámide de GdkPixbuf."""

import gi

gi.require_version("GdkPixbuf", "2.0")

from gi.repository import GdkPixbuf  # noqa: E402

BLUR_WIDTH = 48  # ancho de la imagen más reducida (menos = más desenfoque)


def fill(src, width, height):
    """Recorta `src` al centro para llenar width×height y lo escala."""
    sw, sh = src.get_width(), src.get_height()
    k = max(width / sw, height / sh)
    cw, ch = max(1, int(width / k)), max(1, int(height / k))
    src = src.new_subpixbuf((sw - cw) // 2, (sh - ch) // 2, cw, ch)
    return src.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)


def blur(src, width, height):
    """`src` recortado a width×height y desenfocado."""
    pb = fill(src, width, height)
    w, h = width, height
    sizes = []
    while w > BLUR_WIDTH:
        sizes.append((w, h))
        w, h = max(1, w // 2), max(1, h // 2)
        pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    for w, h in reversed(sizes):
        pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    return pb
