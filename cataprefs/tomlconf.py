"""Escribe claves en ~/.config/catabar/config.toml conservando lo que ya tenga
(comentarios, orden, otras secciones). No hay tomlkit, así que se edita por líneas.

Solo se escriben valores simples: bool, número o cadena.
"""

import json
import os
import re

from catabar import config

_SECTION = re.compile(r"^\s*\[([^\[\]]+)\]\s*(#.*)?$")
_ANY_SECTION = re.compile(r"^\s*\[")


def _literal(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    return json.dumps(str(value), ensure_ascii=False)   # cadena TOML básica


def _key_re(key):
    return re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)(.*?)(\s+#.*)?\s*$")


def edit(text, section, key, value):
    """Devuelve `text` con [section] key = value puesto."""
    lines = text.splitlines()
    lit = _literal(value)
    start = None
    for i, line in enumerate(lines):
        m = _SECTION.match(line)
        if m and m.group(1).strip() == section:
            start = i
            break
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"[{section}]", f"{key} = {lit}"]
        return "\n".join(lines) + "\n"
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if _ANY_SECTION.match(lines[i]):
            end = i
            break
    kre = _key_re(key)
    for i in range(start + 1, end):
        m = kre.match(lines[i])
        if m:
            lines[i] = f"{m.group(1)}{lit}{m.group(3) or ''}"
            return "\n".join(lines) + "\n"
    last = end
    while last > start + 1 and not lines[last - 1].strip():
        last -= 1                      # la clave nueva va pegada a la última de la sección
    lines.insert(last, f"{key} = {lit}")
    return "\n".join(lines) + "\n"


def set_value(section, key, value, path=None):
    path = path or config.USER_CONFIG
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    new = edit(text, section, key, value)
    if new == text:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new)
    os.replace(tmp, path)
