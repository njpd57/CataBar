"""«Usar pilas»: agrupa los archivos del escritorio por tipo, como Catalina.

Las carpetas y los discos quedan sueltos. Cada categoría con al menos un
archivo es una pila (macOS también arma pilas de un solo archivo). Una pila
abierta muestra sus archivos a continuación en la grilla (layout.py).
"""

from gi.repository import Gio

from .items import Item

# (clave, nombre) en el orden en que aparecen las pilas.
CATEGORIES = [
    ("screenshots", "Capturas de pantalla"),
    ("images", "Imágenes"),
    ("pdf", "Documentos PDF"),
    ("documents", "Documentos"),
    ("spreadsheets", "Hojas de cálculo"),
    ("presentations", "Presentaciones"),
    ("movies", "Películas"),
    ("music", "Música"),
    ("other", "Otros"),
]
NAMES = dict(CATEGORIES)

SCREENSHOT_PREFIXES = ("Captura de pantalla", "Screenshot", "Screen Shot")
SPREADSHEETS = ("application/vnd.oasis.opendocument.spreadsheet", "application/vnd.ms-excel",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "text/csv")
PRESENTATIONS = ("application/vnd.oasis.opendocument.presentation",
                 "application/vnd.ms-powerpoint",
                 "application/vnd.openxmlformats-officedocument.presentationml.presentation")
DOCUMENTS = ("application/vnd.oasis.opendocument.text", "application/msword",
             "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             "application/rtf", "text/plain")


def _is(ctype, parents):
    return any(ctype == p or Gio.content_type_is_a(ctype, p) for p in parents)


def category(item):
    """Categoría de un archivo, o None si va suelto (carpetas y discos)."""
    if item.kind != "file" or item.is_dir:
        return None
    ct = item.content_type or ""
    if ct.startswith("image/"):
        if item.name.startswith(SCREENSHOT_PREFIXES):
            return "screenshots"
        return "images"
    if ct == "application/pdf":
        return "pdf"
    if ct.startswith("video/"):
        return "movies"
    if ct.startswith("audio/"):
        return "music"
    if _is(ct, SPREADSHEETS):
        return "spreadsheets"
    if _is(ct, PRESENTATIONS):
        return "presentations"
    if _is(ct, DOCUMENTS):
        return "documents"
    return "other"


def group(items):
    """items → lista con pilas en lugar de los archivos agrupables.

    Devuelve los discos y carpetas sueltos y una pila por categoría. Los hijos
    de cada pila van del más nuevo al más viejo (como en macOS)."""
    loose, by_cat = [], {}
    for it in items:
        cat = category(it)
        if cat is None:
            loose.append(it)
        else:
            by_cat.setdefault(cat, []).append(it)
    stacks = []
    for key, name in CATEGORIES:
        files = by_cat.get(key)
        if not files:
            continue
        st = Item("stack", f"stack:{key}", name)
        st.category = key
        st.children = sorted(files, key=lambda i: i.mtime, reverse=True)
        st.mtime = st.children[0].mtime
        stacks.append(st)
    return loose + stacks
