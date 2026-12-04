"""Configuración: data/config.toml con los valores por defecto,
sobrescritos por ~/.config/catabar/config.toml si existe."""

import os
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
USER_CONFIG = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "catabar", "config.toml")


def _merge(base, extra):
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load():
    with open(os.path.join(DATA, "config.toml"), "rb") as f:
        cfg = tomllib.load(f)
    if os.path.exists(USER_CONFIG):
        try:
            with open(USER_CONFIG, "rb") as f:
                _merge(cfg, tomllib.load(f))
        except (OSError, tomllib.TOMLDecodeError) as e:
            print(f"catabar: no pude leer {USER_CONFIG}: {e}")
    return cfg
