"""Utilidades de dibujo y lanzamiento compartidas por CataDock y CataLaunch."""

import math

from gi.repository import Gdk, Gio, GLib


def launch(info, uris=None):
    """Abre una app (Gio.DesktopAppInfo). Devuelve True si se lanzó."""
    ctx = Gdk.Display.get_default().get_app_launch_context()
    try:
        info.launch_uris(uris or [], ctx)
        return True
    except GLib.Error as e:
        print(f"no pude abrir {info.get_id()}: {e.message}")
        return False


def rounded(cr, x, y, w, h, r):
    """Agrega al camino de cairo un rectángulo con esquinas redondeadas."""
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def rounded_top(cr, x, y, w, h, r, close=True):
    """Rectángulo con solo las esquinas de arriba redondeadas (el dock de
    Catalina, pegado al borde inferior). Con close=False el camino queda
    abierto abajo: sirve para trazar el borde sin la línea inferior."""
    r = min(r, w / 2, h)
    cr.new_sub_path()
    cr.move_to(x, y + h)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.line_to(x + w, y + h)
    if close:
        cr.close_path()


LAUNCHPAD_ID = "launchpad.desktop"

# Arrastrar una app del Launchpad al dock: arrastre GTK con este tipo, que
# lleva el id del .desktop. El Launchpad lo empieza cuando el icono entra en
# la franja de abajo de la pantalla (DOCK_ZONE píxeles), donde está el dock.
APP_TARGET = "application/x-catadesk-app-id"
DOCK_ZONE = 110


def hide_launchpad():
    """Cierra CataLaunch si está abierto (sin arrancarlo si no corre)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return
    bus.call("io.github.catadesk.CataLaunch", "/io/github/catadesk/CataLaunch",
             "org.gtk.Actions", "Activate",
             GLib.Variant("(sava{sv})", ("hide", [], {})), None,
             Gio.DBusCallFlags.NO_AUTO_START, 500, None, None, None)
