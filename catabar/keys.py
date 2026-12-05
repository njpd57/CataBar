"""Teclas de volumen, brillo y luz del teclado en CataDesk (las reenvía el bridge de KWin)."""

import glob
import os

from gi.repository import Gio, GLib

from . import sounds
from .osd import Osd
from .right.volume import _volume_icon

STEP = 5


def _backlight():
    for path in sorted(glob.glob("/sys/class/backlight/*")):
        try:
            with open(os.path.join(path, "max_brightness")) as f:
                mx = int(f.read())
            return os.path.basename(path), mx
        except (OSError, ValueError):
            continue
    return None, 0


def _kbd_backlight():
    for path in sorted(glob.glob("/sys/class/leds/*kbd_backlight*")):
        try:
            with open(os.path.join(path, "max_brightness")) as f:
                mx = int(f.read())
            return os.path.basename(path), mx
        except (OSError, ValueError):
            continue
    return None, 0


def _read_brightness(name, subsystem="backlight"):
    try:
        with open(f"/sys/class/{subsystem}/{name}/brightness") as f:
            return int(f.read())
    except (OSError, ValueError):
        return 0


class MediaKeys:
    def __init__(self, volume):
        self.volume = volume
        self.osd = Osd()
        self.backlight, self.max_brightness = _backlight()
        self.kbd, self.max_kbd = _kbd_backlight()
        self.system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def handle(self, name):
        if name in ("volume-up", "volume-down", "volume-mute"):
            self._volume(name)
        elif name in ("brightness-up", "brightness-down"):
            self._brightness(1 if name.endswith("up") else -1)
        elif name in ("kbd-brightness-up", "kbd-brightness-down"):
            self._kbd_brightness(1 if name.endswith("up") else -1)

    def _volume(self, name):
        v = self.volume
        if name == "volume-mute":
            v.toggle_mute()
            muted = v.muted
            level = 0 if muted else v.vol
        else:
            level = v.vol + (STEP if name == "volume-up" else -STEP)
            v.set_volume(level)
            level = v.vol
            muted = False
            sounds.play("audio-volume-change")
        self.osd.show_level(_volume_icon(level, muted), level / 100.0)

    def _brightness(self, direction):
        if not self.backlight or not self.max_brightness:
            return
        cur = _read_brightness(self.backlight)
        step = max(1, self.max_brightness // 16)
        if direction > 0:
            new = min(self.max_brightness, cur + step)
        else:
            new = max(1, cur - step)  # nunca apagar del todo la pantalla
        self._set_brightness("backlight", self.backlight, new)
        self.osd.show_level("display-brightness-symbolic", new / self.max_brightness)

    def _kbd_brightness(self, direction):
        if not self.kbd or not self.max_kbd:
            return
        # 16 escalones como en macOS; a diferencia de la pantalla, sí se apaga del todo.
        level = round(_read_brightness(self.kbd, "leds") * 16 / self.max_kbd)
        level = max(0, min(16, level + direction))
        new = round(level * self.max_kbd / 16)
        self._set_brightness("leds", self.kbd, new)
        self.osd.show_level("keyboard-brightness-symbolic", new / self.max_kbd)

    def _set_brightness(self, subsystem, name, value):
        # logind permite cambiar el brillo a la sesión activa sin root.
        self.system.call("org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                         "org.freedesktop.login1.Session", "SetBrightness",
                         GLib.Variant("(ssu)", (subsystem, name, value)),
                         None, Gio.DBusCallFlags.NONE, -1, None, None, None)
