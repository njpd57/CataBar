"""Sonidos del sistema de CataDesk (tema «catadesk», data/sounds/catadesk).

    from catabar import sounds
    sounds.play("trash-empty")

Busca el sonido en el tema catadesk (instalado en ~/.local/share/sounds o el
del repo), y si no está, en freedesktop. Lo reproduce con pw-play (o paplay) en
otro proceso, sin esperar. Lo usan la barra (volumen, cargador), el dock
(papelera, quitar), el escritorio (papelera), CataShot (obturador) y las
notificaciones.

Como en Preferencias del Sistema → Sonido, hay dos interruptores en
~/.config/catabar/config.toml:

    [sounds]
    ui = true        # «Reproducir efectos de sonido de la interfaz»
    volume = true    # «Reproducir comentarios al cambiar el volumen»
"""

import os
import shutil
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEMES = [
    os.path.expanduser("~/.local/share/sounds/catadesk"),
    os.path.join(ROOT, "data", "sounds", "catadesk"),
    "/usr/share/sounds/freedesktop",
]
EXTS = (".wav", ".oga", ".ogg")
VOLUME_SOUNDS = {"audio-volume-change"}

_settings = {"at": 0.0, "value": None}
_last = {}


def _enabled(name):
    """Relee la configuración como mucho cada 2 s (sin reiniciar nada)."""
    now = time.monotonic()
    if _settings["value"] is None or now - _settings["at"] > 2:
        try:
            from .config import load
            _settings["value"] = load().get("sounds", {})
        except Exception:                   # una config rota no debe dejar sin sonido
            _settings["value"] = {}
        _settings["at"] = now
    cfg = _settings["value"]
    key = "volume" if name in VOLUME_SOUNDS else "ui"
    return bool(cfg.get(key, True))


def find(name):
    for theme in THEMES:
        for sub in ("stereo", ""):
            for ext in EXTS:
                p = os.path.join(theme, sub, name + ext)
                if os.path.exists(p):
                    return p
    return None


def play_file(path):
    for cmd in ("pw-play", "paplay"):
        exe = shutil.which(cmd)
        if exe:
            try:
                subprocess.Popen([exe, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return True
            except OSError:
                continue
    return False


def play(name, force=False):
    """Reproduce el sonido `name` si su interruptor está activo. Ignora
    repeticiones del mismo sonido en menos de 60 ms (teclas mantenidas)."""
    if not force and not _enabled(name):
        return False
    now = time.monotonic()
    if now - _last.get(name, 0) < 0.06:
        return False
    _last[name] = now
    path = find(name)
    return play_file(path) if path else False
