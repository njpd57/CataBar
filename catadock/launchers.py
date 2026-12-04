"""Apps fijadas en el dock: ~/.config/catadock/pinned.json.

La primera vez se importan los lanzadores de Plank en el mismo orden.
Cada entrada es un id de .desktop (p. ej. "org.mozilla.firefox.desktop") o
"trash" para la papelera.
"""

import configparser
import json
import os
import subprocess

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                          "catadock")
PINNED = os.path.join(CONFIG_DIR, "pinned.json")
PLANK = os.path.expanduser("~/.config/plank/dock1/launchers")
DEFAULT = ["thunar.desktop", "org.mozilla.firefox.desktop", "xfce4-terminal.desktop", "trash"]


def _plank_order():
    try:
        out = subprocess.run(
            ["gsettings", "get",
             "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/",
             "dock-items"], capture_output=True, text=True, timeout=5).stdout
        out = out.strip().removeprefix("@as").strip().strip("[]")
        return [x.strip(" '") for x in out.split(",") if x.strip(" '")]
    except (OSError, subprocess.TimeoutExpired):
        return []


def import_plank():
    if not os.path.isdir(PLANK):
        return []
    present = sorted(os.listdir(PLANK))
    files = [f for f in _plank_order() if f in present] or present
    out = []
    for name in files:
        path = os.path.join(PLANK, name)
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(path)
            target = cp["PlankDockItemPreferences"]["Launcher"]
        except (configparser.Error, KeyError):
            continue
        if target.startswith("docklet://trash"):
            out.append("trash")
        elif target.startswith("file://") and target.endswith(".desktop"):
            out.append(os.path.basename(target[len("file://"):]))
    return out


def load():
    try:
        with open(PINNED) as f:
            items = json.load(f)
            if isinstance(items, list):
                return [str(x) for x in items]
    except (OSError, ValueError):
        pass
    items = import_plank() or list(DEFAULT)
    save(items)
    return items


def save(items):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = PINNED + ".tmp"
    with open(tmp, "w") as f:
        json.dump(items, f, indent=2)
    os.replace(tmp, PINNED)
