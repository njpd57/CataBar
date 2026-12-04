"""Fuentes de resultados de Spotlight: apps, calculadora, archivos y la web.

No dibuja nada: la ventana (cataspot/window.py) pide los resultados y los
muestra por secciones. Las apps y la calculadora responden al instante; los
archivos llegan después, desde plocate (base de datos del sistema, al día
una vez por día) más los documentos recientes de GTK, que están siempre al día.
"""

import ast
import math
import operator
import os
import unicodedata
from dataclasses import dataclass, field

from gi.repository import Gio, GLib, Gtk

HOME = os.path.expanduser("~")
MAX_APPS = 6
MAX_DOCS = 8
MAX_FOLDERS = 4
# Carpetas de la casa que no se muestran (además de las ocultas, con punto).
SKIP_DIRS = {"node_modules", "__pycache__", "site-packages", "venv", ".venv"}


def fold(text):
    """Minúsculas y sin tildes, para comparar."""
    text = unicodedata.normalize("NFKD", text or "").casefold()
    return "".join(c for c in text if not unicodedata.combining(c))


@dataclass
class Result:
    kind: str                     # app | calc | file | folder | web
    title: str
    subtitle: str = ""
    icon: Gio.Icon = None
    rank: int = 9                 # menor = mejor
    data: object = None           # AppInfo, ruta, texto a copiar o URL
    extra: dict = field(default_factory=dict)


# --- Apps -------------------------------------------------------------------
class Apps:
    def __init__(self):
        self.entries = []
        self.reload()
        self._monitor = Gio.AppInfoMonitor.get()
        self._monitor.connect("changed", lambda *_a: self.reload())

    def reload(self):
        self.entries = []
        for info in Gio.AppInfo.get_all():
            if not (isinstance(info, Gio.DesktopAppInfo) and info.should_show()):
                continue
            parts = [info.get_name() or "", info.get_generic_name() or "",
                     info.get_executable() or "",
                     (info.get_id() or "").removesuffix(".desktop")]
            parts += info.get_keywords() or []
            self.entries.append((fold(info.get_name()), fold(" ".join(parts)), info))

    def search(self, q):
        out = []
        for name, hay, info in self.entries:
            if name.startswith(q):
                rank = 0
            elif any(w.startswith(q) for w in name.split()):
                rank = 1
            elif q in name:
                rank = 2
            elif len(q) >= 2 and any(w.startswith(q) for w in hay.replace("-", " ").split()):
                rank = 3
            else:
                continue
            out.append(Result("app", info.get_name(), info.get_description() or "",
                              info.get_icon(), rank, info))
        out.sort(key=lambda r: (r.rank, fold(r.title)))
        return out[:MAX_APPS + 1]


# --- Calculadora ------------------------------------------------------------
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
        ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"sqrt": math.sqrt, "raiz": math.sqrt, "sin": math.sin, "sen": math.sin,
          "cos": math.cos, "tan": math.tan, "log": math.log10, "ln": math.log,
          "abs": abs, "round": round, "redondear": round}
_CONSTS = {"pi": math.pi, "e": math.e}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("exponente demasiado grande")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS and not node.keywords):
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("expresión no permitida")


def _format_number(x):
    if isinstance(x, float):
        if math.isnan(x) or math.isinf(x):
            raise ValueError("sin resultado")
        if x == int(x) and abs(x) < 1e15:
            x = int(x)
        else:
            text = f"{x:.10g}"
            return text.replace(".", ",")
    return f"{x:,}".replace(",", ".")    # miles con punto, como en Chile


def calculate(text):
    """Resultado de una cuenta como texto, o None si no es una cuenta."""
    expr = text.strip().rstrip("=").strip()
    if not expr or not any(c.isdigit() for c in expr):
        return None
    if not any(c in expr for c in "+-*/^%()x×÷") and "sqrt" not in expr:
        return None                     # un número solo no es una cuenta
    expr = (expr.replace("×", "*").replace("÷", "/").replace("^", "**")
            .replace("x", "*"))
    # Coma decimal: "3,5 * 2". Los miles con punto no se aceptan.
    expr = expr.replace(",", ".")
    try:
        tree = ast.parse(expr, mode="eval")
        return _format_number(_eval(tree))
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None


# --- Archivos ---------------------------------------------------------------
def _visible(path):
    rel = os.path.relpath(path, HOME)
    if rel.startswith(".."):
        return False
    parts = rel.split(os.sep)
    return not any(p.startswith(".") or p in SKIP_DIRS for p in parts)


def file_result(path, q):
    try:
        st = os.stat(path)
    except OSError:
        return None
    is_dir = os.path.isdir(path)
    name = os.path.basename(path)
    if is_dir:
        icon = Gio.ThemedIcon.new("folder")
        ctype = "inode/directory"
    else:
        ctype, _uncertain = Gio.content_type_guess(name, None)
        icon = Gio.content_type_get_icon(ctype)
    base = fold(name)
    rank = 0 if base.startswith(q) else 1 if q in base else 2
    parent = os.path.dirname(path)
    shown_parent = "~" + parent[len(HOME):] if parent.startswith(HOME) else parent
    return Result("folder" if is_dir else "file", name, shown_parent, icon, rank, path,
                  {"mtime": st.st_mtime, "size": st.st_size, "type": ctype})


def recent_files(q, limit=20):
    """Documentos recientes de GTK (siempre al día, a diferencia de plocate)."""
    out = []
    try:
        items = Gtk.RecentManager.get_default().get_items()
    except GLib.Error:
        return out
    for item in items:
        uri = item.get_uri()
        if not uri.startswith("file://"):
            continue
        name = fold(item.get_display_name())
        if q not in name:
            continue
        path = Gio.File.new_for_uri(uri).get_path()
        if path and os.path.exists(path):
            out.append(path)
        if len(out) >= limit:
            break
    return out


class Files:
    """Búsqueda en plocate, asíncrona y cancelable."""

    def __init__(self):
        self.cancellable = None
        self.available = GLib.find_program_in_path("plocate") is not None

    def cancel(self):
        if self.cancellable is not None:
            self.cancellable.cancel()
            self.cancellable = None

    def search(self, query, q, callback):
        """callback(lista de Result) con documentos y carpetas de la casa."""
        self.cancel()
        recent = recent_files(q)
        if not self.available or len(q) < 2:
            callback(self._results(recent, q))
            return
        self.cancellable = cancellable = Gio.Cancellable()
        try:
            proc = Gio.Subprocess.new(
                ["plocate", "-i", "-b", "-l", "4000", "--", query],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            callback(self._results(recent, q))
            return

        def done(p, res):
            if cancellable.is_cancelled():
                return
            try:
                _ok, out, _err = p.communicate_utf8_finish(res)
            except GLib.Error:
                out = ""
            paths = [line for line in (out or "").splitlines()
                     if line.startswith(HOME + os.sep) and _visible(line)]
            callback(self._results(recent + paths, q))

        proc.communicate_utf8_async(None, cancellable, done)

    def _results(self, paths, q):
        seen, docs, folders = set(), [], []
        for path in paths:
            if path in seen:
                continue
            seen.add(path)
            r = file_result(path, q)
            if r is None:
                continue
            (folders if r.kind == "folder" else docs).append(r)
            if len(docs) >= 60 and len(folders) >= 20:
                break
        key = lambda r: (r.rank, -r.extra["mtime"])  # noqa: E731
        docs.sort(key=key)
        folders.sort(key=key)
        return docs[:MAX_DOCS] + folders[:MAX_FOLDERS]


def web_result(query):
    url = "https://duckduckgo.com/?q=" + GLib.uri_escape_string(query, None, False)
    return Result("web", f"Buscar «{query}» en la web", "DuckDuckGo",
                  Gio.ThemedIcon.new("web-browser"), 9, url)


def calc_result(query):
    value = calculate(query)
    if value is None:
        return None
    return Result("calc", value, query.strip(), Gio.ThemedIcon.new("accessories-calculator"),
                  0, value)
