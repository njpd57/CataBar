"""Inyecta atajos de teclado con un teclado virtual (/dev/uinput).

Lo usa el menú emulado de las apps que no exportan su menú (Firefox). Hace
falta poder escribir en /dev/uinput (grupo «input»); si no se puede, send()
devuelve False y el menú no hace nada.
"""

import time

try:
    from evdev import UInput, ecodes as e
except ImportError:   # sin python-evdev no hay menú emulado
    UInput = e = None

MODS = {"ctrl": "KEY_LEFTCTRL", "shift": "KEY_LEFTSHIFT", "alt": "KEY_LEFTALT"}
ALIASES = {"plus": "EQUAL", "minus": "MINUS", "esc": "ESC", "del": "DELETE",
           "return": "ENTER"}

_ui = None


def _device():
    global _ui
    if _ui is None and UInput is not None:
        keys = sorted({v for k, v in vars(e).items() if k.startswith("KEY_")
                       and isinstance(v, int) and 0 < v < 0x100})
        try:
            _ui = UInput({e.EV_KEY: keys}, name="catabar-keys")
            time.sleep(0.2)   # que el compositor registre el teclado nuevo
        except (OSError, PermissionError) as ex:
            print(f"catabar: sin teclado virtual ({ex})")
            return None
    return _ui


def _code(name):
    name = ALIASES.get(name, name).upper()
    return getattr(e, name if name.startswith("KEY_") else "KEY_" + name, None)


def available():
    return _device() is not None


def send(combo):
    """combo: «ctrl+shift+t», «alt+left», «f11»… o un acorde: «ctrl+k ctrl+o»."""
    ok = True
    for i, one in enumerate(combo.split()):
        if i:
            time.sleep(0.05)
        ok = _send_one(one) and ok
    return ok


def _send_one(combo):
    ui = _device()
    if ui is None:
        return False
    parts = combo.lower().split("+")
    mods = [getattr(e, MODS[p]) for p in parts[:-1]]
    key = _code(parts[-1])
    if key is None:
        return False
    for k in mods + [key]:
        ui.write(e.EV_KEY, k, 1)
    ui.syn()
    for k in [key] + mods[::-1]:
        ui.write(e.EV_KEY, k, 0)
    ui.syn()
    return True
