"""Escritorio: fondo de pantalla para el modo claro y para el oscuro."""

import os

from gi.repository import Gtk

from catabar import appearance, config

from .. import tomlconf
from .common import page, row

FONDOS = os.path.expanduser("~/Pictures/Fondos")


def _chooser(mode):
    key = f"{mode}_wallpaper"
    current = os.path.expanduser(config.load().get("appearance", {}).get(key, "") or "")
    btn = Gtk.FileChooserButton(title="Elegir fondo", action=Gtk.FileChooserAction.OPEN)
    btn.set_width_chars(24)
    flt = Gtk.FileFilter()
    flt.set_name("Imágenes")
    flt.add_mime_type("image/*")
    btn.add_filter(flt)
    if current and os.path.exists(current):
        btn.set_filename(current)
    elif os.path.isdir(FONDOS):
        btn.set_current_folder(FONDOS)

    def chosen(b):
        path = b.get_filename()
        if not path:
            return
        tomlconf.set_value("appearance", key, path)
        if appearance.is_dark() == (mode == "dark"):
            appearance.set_wallpaper(path)

    btn.connect("file-set", chosen)

    clear = Gtk.Button(label="Quitar")

    def cleared(_b):
        btn.unselect_all()
        tomlconf.set_value("appearance", key, "")

    clear.connect("clicked", cleared)
    holder = Gtk.Box(spacing=6)
    holder.pack_start(btn, False, False, 0)
    holder.pack_start(clear, False, False, 0)
    return holder


def build():
    box = page()
    box.pack_start(row("Fondo en modo claro", _chooser("light")), False, False, 0)
    box.pack_start(row("Fondo en modo oscuro", _chooser("dark"),
                       "Sin fondo elegido, no se cambia al pasar de modo."), False, False, 0)
    return box
