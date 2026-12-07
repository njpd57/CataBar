"""Sonido: efectos de la interfaz y «pop» del volumen."""

from gi.repository import Gtk

from catabar import config

from .. import tomlconf
from .common import page, row


def _switch(key):
    sw = Gtk.Switch()
    sw.set_active(bool(config.load().get("sounds", {}).get(key, True)))
    sw.connect("notify::active", lambda s, _p: tomlconf.set_value("sounds", key, s.get_active()))
    return sw


def build():
    box = page()
    box.pack_start(row("Efectos de sonido de la interfaz", _switch("ui"),
                       "Papelera, obturador, quitar del dock, cargador."), False, False, 0)
    box.pack_start(row("Comentarios al cambiar el volumen", _switch("volume"),
                       "El «pop» al usar las teclas de volumen."), False, False, 0)
    return box
