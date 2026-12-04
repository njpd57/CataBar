"""Preferencias de las capturas: ~/.config/catashot/settings.json.

Se cambian en el menú Opciones de ⌘⇧5, como en macOS.

    save_to    "desktop" (por defecto, como macOS), "documents", "pictures"
               o "clipboard"
    timer      segundos de espera antes de capturar: 0, 5 o 10
    thumbnail  mostrar la miniatura flotante abajo a la derecha
    mode       el último modo elegido en el panel: "screen", "window" o "area"
"""

import json
import os

from gi.repository import GLib

CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "catashot")
PATH = os.path.join(CONFIG_DIR, "settings.json")

PLACES = {
    "desktop": ("Escritorio", GLib.UserDirectory.DIRECTORY_DESKTOP),
    "documents": ("Documentos", GLib.UserDirectory.DIRECTORY_DOCUMENTS),
    "pictures": ("Imágenes", GLib.UserDirectory.DIRECTORY_PICTURES),
    "clipboard": ("Portapapeles", None),
}
TIMERS = {0: "Ninguno", 5: "5 segundos", 10: "10 segundos"}
DEFAULTS = {"save_to": "desktop", "timer": 0, "thumbnail": True, "mode": "area"}


def load():
    data = {}
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    if not isinstance(data, dict):
        data = {}
    for k, v in DEFAULTS.items():
        data.setdefault(k, v)
    if data["save_to"] not in PLACES:
        data["save_to"] = DEFAULTS["save_to"]
    if data["timer"] not in TIMERS:
        data["timer"] = 0
    if data["mode"] not in ("screen", "window", "area"):
        data["mode"] = "area"
    return data


def save(data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, PATH)


def folder(save_to):
    """Carpeta para guardar, o None si va al portapapeles."""
    special = PLACES[save_to][1]
    if special is None:
        return None
    d = GLib.get_user_special_dir(special)
    return d or os.path.expanduser("~")
