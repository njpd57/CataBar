"""La grilla de íconos del escritorio, como el Finder de Catalina.

Las celdas se cuentan desde arriba a la derecha: la columna 0 es la de más a
la derecha y cada columna se llena hacia abajo antes de pasar a la de su
izquierda. Las posiciones se guardan por nombre en
~/.config/catadesktop/layout.json, así que un ícono arrastrado vuelve a su
lugar al volver a entrar.

Preferencias (~/.config/catadesktop/settings.json):
    sort_by     None (libre), "name", "kind" o "date"; con un orden, los
                íconos se acomodan solos y arrastrar uno vuelve a "libre"
    use_stacks  agrupar por tipo (stacks.py); con pilas siempre se ordena
"""

import json
import os

from gi.repository import Gio, GLib

CELL_W, CELL_H = 100, 108
ICON = 64
TOP = 24 + 10           # bajo la barra de CataBar
RIGHT = 12
BOTTOM = 63 + 12        # sobre el dock (zona exclusiva de CataDock)
LEFT = 12

CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "catadesktop")
LAYOUT_PATH = os.path.join(CONFIG_DIR, "layout.json")
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")
SORTS = {None: "Ninguno", "name": "Nombre", "kind": "Tipo", "date": "Fecha de modificación"}


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def load_settings():
    s = _read_json(SETTINGS_PATH, {})
    s.setdefault("sort_by", None)
    s.setdefault("use_stacks", False)
    if s["sort_by"] not in SORTS:
        s["sort_by"] = None
    return s


def save_settings(s):
    _write_json(SETTINGS_PATH, s)


def sort_key(sort_by):
    """Clave de orden para una lista de Items."""
    def name(it):
        return GLib.utf8_collate_key_for_filename(it.name, -1)

    if sort_by == "kind":
        return lambda it: (it.kind != "volume", not it.is_dir and it.kind != "stack",
                           Gio.content_type_get_description(it.content_type or "")
                           if it.kind == "file" else "", name(it))
    if sort_by == "date":
        return lambda it: (it.kind != "volume", -it.mtime, name(it))
    return lambda it: (it.kind != "volume", name(it))


class Grid:
    """Geometría: celdas ↔ píxeles para un área de width×height."""

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.rows = max(1, (height - TOP - BOTTOM) // CELL_H)
        self.cols = max(1, (width - LEFT - RIGHT) // CELL_W)

    def rect(self, cell):
        """(x, y, w, h) de una celda (col, row)."""
        col, row = cell
        x = self.width - RIGHT - (col + 1) * CELL_W
        y = TOP + row * CELL_H
        return x, y, CELL_W, CELL_H

    def cell_at(self, x, y):
        """La celda más cercana al punto, dentro de la grilla."""
        col = int((self.width - RIGHT - x) // CELL_W)
        row = int((y - TOP) // CELL_H)
        return (min(max(col, 0), self.cols - 1), min(max(row, 0), self.rows - 1))

    def order(self):
        """Celdas en el orden en que se llenan: columna por columna desde la
        derecha, cada una de arriba abajo. Si no alcanzan, sigue en columnas
        imaginarias más a la izquierda (no se pierde ningún ícono)."""
        col = 0
        while True:
            for row in range(self.rows):
                yield (col, row)
            col += 1


class Layout:
    def __init__(self):
        self.positions = {k: tuple(v) for k, v in _read_json(LAYOUT_PATH, {}).items()
                          if isinstance(v, list) and len(v) == 2}
        self.settings = load_settings()
        self.open_stack = None      # clave de la pila abierta, o None
        self.cells = {}             # key → (col, row) de la última distribución

    # --- distribuir ------------------------------------------------------

    def arrange(self, items, grid):
        """Asigna una celda a cada Item visible. Devuelve [(item, cell)] en el
        orden de dibujo. Con pilas, los hijos de la abierta van a continuación."""
        sort_by = self.settings["sort_by"]
        if self.settings["use_stacks"] or sort_by:
            seq = sorted(items, key=sort_key(sort_by or "name"))
            if self.settings["use_stacks"]:
                seq = self._with_open_stack(seq)
            placed = list(zip(seq, grid.order()))
        else:
            placed = self._free(items, grid)
        self.cells = {it.key: cell for it, cell in placed}
        return placed

    def _with_open_stack(self, seq):
        out = []
        for it in seq:
            out.append(it)
            if it.kind == "stack" and it.key == self.open_stack:
                out.extend(it.children)
        return out

    def _free(self, items, grid):
        """Cada ícono en su celda guardada; los nuevos, en la primera libre."""
        taken, placed, pending = set(), [], []
        for it in items:
            cell = self.positions.get(it.key)
            if cell is not None and cell[1] < grid.rows and cell not in taken:
                taken.add(cell)
                placed.append((it, cell))
            else:
                pending.append(it)
        if pending:
            pending.sort(key=sort_key("name"))
            free = (c for c in grid.order() if c not in taken)
            for it in pending:
                cell = next(free)
                taken.add(cell)
                placed.append((it, cell))
                self.positions[it.key] = cell
            self.save()
        return placed

    # --- cambios del usuario ---------------------------------------------

    def move(self, keys, target, grid):
        """Arrastre: los íconos `keys` (el primero es el que se agarró) van a
        `target` conservando su posición relativa; si una celda está ocupada,
        toman la libre más cercana. Pasa a orden libre."""
        if self.settings["use_stacks"]:
            return False            # con pilas el escritorio siempre se ordena solo
        if self.settings["sort_by"]:
            self.positions = dict(self.cells)
            self.set_sort(None)
        anchor = self.positions.get(keys[0]) or self.cells.get(keys[0])
        if anchor is None:
            return False
        dc, dr = target[0] - anchor[0], target[1] - anchor[1]
        moving = set(keys)
        taken = {c for k, c in self.cells.items() if k not in moving}
        for k in keys:
            cur = self.positions.get(k) or self.cells.get(k)
            if cur is None:
                continue
            want = (max(0, cur[0] + dc), min(max(0, cur[1] + dr), grid.rows - 1))
            cell = self._nearest_free(want, taken, grid)
            taken.add(cell)
            self.positions[k] = cell
        self.save()
        return True

    @staticmethod
    def _nearest_free(want, taken, grid):
        if want not in taken:
            return want
        best, best_d = None, None
        for col in range(max(grid.cols, want[0] + 2)):
            for row in range(grid.rows):
                c = (col, row)
                if c in taken:
                    continue
                d = (col - want[0]) ** 2 + (row - want[1]) ** 2
                if best_d is None or d < best_d:
                    best, best_d = c, d
        return best if best is not None else next(c for c in grid.order() if c not in taken)

    def cleanup(self, items, grid):
        """«Limpiar»: acomoda los íconos en orden, sin huecos, respetando el
        orden actual (columna por columna)."""
        current = sorted(items, key=lambda it: self.cells.get(it.key, (10 ** 6, 0)))
        self.positions = {it.key: cell for it, cell in zip(current, grid.order())}
        self.save()

    def renamed(self, old, new):
        if old in self.positions:
            self.positions[new] = self.positions.pop(old)
            self.save()

    def set_sort(self, sort_by):
        self.settings["sort_by"] = sort_by
        save_settings(self.settings)

    def set_stacks(self, on):
        self.settings["use_stacks"] = bool(on)
        self.open_stack = None
        save_settings(self.settings)

    def toggle_stack(self, key):
        self.open_stack = None if self.open_stack == key else key

    def forget_missing(self, keys):
        """Quita de layout.json los archivos que ya no están (los discos se
        recuerdan aunque estén desconectados)."""
        gone = [k for k in self.positions if k not in keys and not k.startswith("vol:")]
        for k in gone:
            del self.positions[k]
        if gone:
            self.save()

    def save(self):
        _write_json(LAYOUT_PATH, {k: list(v) for k, v in self.positions.items()})
