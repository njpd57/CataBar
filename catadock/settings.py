"""Preferencias del dock: ~/.config/catadock/settings.json.

    autohide   ocultar y mostrar el dock automáticamente (clic derecho en el
               separador o en el fondo del dock)
    stacks     carpetas que se muestran como pila junto a la papelera
               (por defecto, Descargas)
"""

import json
import os

from gi.repository import GLib

from .launchers import CONFIG_DIR

PATH = os.path.join(CONFIG_DIR, "settings.json")


def _default_stacks():
    d = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    return [d] if d and os.path.isdir(d) else []


def load():
    data = {}
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    if not isinstance(data, dict):
        data = {}
    data.setdefault("autohide", False)
    data.setdefault("stacks", _default_stacks())
    return data


def save(data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, PATH)
