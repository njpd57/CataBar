"""Fondo del Launchpad: el fondo de pantalla desenfocado y oscurecido.

El desenfoque y el caché están en catabar/wallpaper.py, que comparten la barra y
el dock.
"""

import cairo

from catabar import wallpaper

DIM = 0.22              # oscurecido sobre el desenfoque
FALLBACK = (0x3b / 255, 0x4a / 255, 0x6b / 255)


def load(width, height):
    """cairo.ImageSurface de width×height con el fondo listo para pintar."""
    surface = wallpaper.load(width, height, dim=DIM, prefix="launchpad")
    if surface is not None:
        return surface
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(surface)
    cr.set_source_rgb(*FALLBACK)
    cr.paint()
    return surface
