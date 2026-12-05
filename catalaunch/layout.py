"""Orden del Launchpad: páginas de apps y carpetas.

Se guarda en ~/.config/catalaunch/layout.json:

    {"version": 2,
     "pages": [["firefox.desktop", {"folder": "Utilidades", "apps": ["a.desktop", ...]}, ...],
               [...]],
     "hidden": ["rofi.desktop", ...]}

Las apps de "hidden" no se ven en la cuadrícula, pero sí en la búsqueda.
Un archivo sin "version" (o más antigua) se rehace con el orden por defecto.

En memoria, una app es su id de .desktop (str) y una carpeta es un `Folder`.
Este módulo no depende de GTK: la lista de apps instaladas llega desde afuera.
"""

import json
import os

VERSION = 2
COLS, ROWS = 7, 5
PER_PAGE = COLS * ROWS

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                          "catalaunch")
PATH = os.path.join(CONFIG_DIR, "layout.json")

# Nombre de carpeta según la categoría freedesktop de sus apps.
CATEGORY_NAMES = [
    ("Development", "Desarrollo"),
    ("Game", "Juegos"),
    ("Graphics", "Gráficos"),
    ("Office", "Oficina"),
    ("AudioVideo", "Multimedia"),
    ("Audio", "Multimedia"),
    ("Video", "Multimedia"),
    ("Network", "Internet"),
    ("Education", "Educación"),
    ("Science", "Ciencia"),
    ("Settings", "Sistema"),
    ("System", "Sistema"),
    ("Utility", "Utilidades"),
]


class Folder:
    def __init__(self, name, apps):
        self.name = name
        self.apps = list(apps)

    def __repr__(self):
        return f"Folder({self.name!r}, {self.apps!r})"


def folder_name(categories_a, categories_b=()):
    """Nombre para una carpeta nueva: primero una categoría común, si hay."""
    a, b = set(categories_a), set(categories_b)
    for cats in (a & b, a, b):
        for cat, name in CATEGORY_NAMES:
            if cat in cats:
                return name
    return "Sin título"


class Layout:
    def __init__(self, path=PATH):
        self.path = path
        self.pages = [[]]
        self.hidden = set()
        self.version = VERSION

    # --- Persistencia -----------------------------------------------------
    def load(self):
        """Lee el archivo. Devuelve False si no existe o está dañado."""
        try:
            with open(self.path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
        pages = []
        for page in data.get("pages", []) if isinstance(data, dict) else []:
            out = []
            for entry in page if isinstance(page, list) else []:
                if isinstance(entry, str):
                    out.append(entry)
                elif isinstance(entry, dict) and isinstance(entry.get("apps"), list):
                    out.append(Folder(str(entry.get("folder") or "Sin título"),
                                      [str(a) for a in entry["apps"]]))
            pages.append(out)
        self.pages = pages or [[]]
        hidden = data.get("hidden", []) if isinstance(data, dict) else []
        self.hidden = {str(a) for a in hidden} if isinstance(hidden, list) else set()
        version = data.get("version", 0) if isinstance(data, dict) else 0
        self.version = version if isinstance(version, int) else 0
        self.normalize()
        return True

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.version = VERSION
        data = {"version": VERSION,
                "pages": [[e if isinstance(e, str) else {"folder": e.name, "apps": e.apps}
                           for e in page] for page in self.pages],
                "hidden": sorted(self.hidden)}
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    # --- Consultas --------------------------------------------------------
    def all_apps(self):
        """Todos los ids, en orden, incluidas las apps dentro de carpetas."""
        out = []
        for page in self.pages:
            for e in page:
                out.extend([e] if isinstance(e, str) else e.apps)
        return out

    def find(self, entry):
        """(página, índice) de una entrada, comparando por identidad en carpetas."""
        for p, page in enumerate(self.pages):
            for i, e in enumerate(page):
                if e is entry or (isinstance(entry, str) and e == entry):
                    return p, i
        return None

    # --- Cambios ----------------------------------------------------------
    def sync(self, installed):
        """Quita las apps desinstaladas y agrega las nuevas al final.

        `installed` es la lista de ids en el orden en que deben agregarse
        (alfabético). Devuelve True si algo cambió.
        """
        present = set(installed)
        before = self._snapshot()
        for page in self.pages:
            for e in page:
                if isinstance(e, Folder):
                    e.apps = [a for a in e.apps if a in present]
            page[:] = [e for e in page
                       if (e in present if isinstance(e, str) else e.apps)]
        self.hidden &= present
        known = set(self.all_apps()) | self.hidden
        for app in installed:
            if app not in known:
                known.add(app)
                if not self.pages or len(self.pages[-1]) >= PER_PAGE:
                    self.pages.append([])
                self.pages[-1].append(app)
        self.normalize()
        return self._snapshot() != before

    def hide(self, app_id):
        """Saca una app de la cuadrícula (y de su carpeta) y la marca oculta."""
        for page in self.pages:
            for e in page:
                if isinstance(e, Folder) and app_id in e.apps:
                    e.apps.remove(app_id)
            page[:] = [e for e in page if e != app_id]
        self.hidden.add(app_id)
        self.normalize()

    def unhide(self, app_id):
        """Vuelve a mostrar una app oculta, al final de la última página."""
        if app_id not in self.hidden:
            return
        self.hidden.discard(app_id)
        if app_id not in self.all_apps():
            self.pages[-1].append(app_id)
        self.normalize()

    def reset(self, pages, hidden):
        self.pages = [list(pg) for pg in pages] or [[]]
        self.hidden = set(hidden)
        self.normalize()

    def remove(self, entry):
        """Saca una entrada de su página (sin normalizar)."""
        pos = self.find(entry)
        if pos is not None:
            del self.pages[pos[0]][pos[1]]
        return pos

    def insert(self, page, index, entry):
        while page >= len(self.pages):
            self.pages.append([])
        index = max(0, min(index, len(self.pages[page])))
        self.pages[page].insert(index, entry)
        self.normalize(keep_empty=page)

    def merge(self, entry, target, categories=None):
        """Suelta `entry` (una app) sobre `target`: crea una carpeta o la agrega.

        `categories(app_id)` da las categorías de una app, para el nombre.
        Devuelve la carpeta resultante, o None si no se puede.
        """
        if not isinstance(entry, str) or entry is target:
            return None
        pos = self.find(target)
        if pos is None:
            return None
        self.remove(entry)
        pos = self.find(target)
        if isinstance(target, Folder):
            target.apps.append(entry)
            folder = target
        else:
            cats = categories or (lambda _a: ())
            folder = Folder(folder_name(cats(target), cats(entry)), [target, entry])
            self.pages[pos[0]][pos[1]] = folder
        self.normalize()
        return folder

    def normalize(self, keep_empty=None):
        """Deshace carpetas de una app, pasa el sobrante a la página siguiente y
        borra las páginas vacías (salvo `keep_empty`, para soltar en una nueva)."""
        for page in self.pages:
            for i, e in enumerate(page):
                if isinstance(e, Folder) and len(e.apps) == 1:
                    page[i] = e.apps[0]
            page[:] = [e for e in page if not (isinstance(e, Folder) and not e.apps)]
        p = 0
        while p < len(self.pages):
            page = self.pages[p]
            if len(page) > PER_PAGE:
                extra = page[PER_PAGE:]
                del page[PER_PAGE:]
                if p + 1 == len(self.pages):
                    self.pages.append([])
                self.pages[p + 1][:0] = extra
            p += 1
        self.pages = [pg for i, pg in enumerate(self.pages) if pg or i == keep_empty] or [[]]

    def _snapshot(self):
        return ([[e if isinstance(e, str) else (e.name, tuple(e.apps)) for e in pg]
                 for pg in self.pages], sorted(self.hidden))
