"""Menús emulados para apps que no exportan el suyo (Firefox).

Cada ítem manda a la app activa el atajo de teclado equivalente; no refleja
el estado real de la app (no se deshabilitan ítems ni hay listas dinámicas).
"""

from gi.repository import Gtk, GLib

from ..services import keysend

SEP = None
# (título, [(etiqueta, atajo) | SEP])
FIREFOX = [
    ("Archivo", [
        ("Nueva pestaña", "ctrl+t"), ("Nueva ventana", "ctrl+n"),
        ("Nueva ventana privada", "ctrl+shift+p"), SEP,
        ("Abrir ubicación…", "ctrl+l"), ("Abrir archivo…", "ctrl+o"), SEP,
        ("Cerrar pestaña", "ctrl+w"), ("Cerrar ventana", "ctrl+shift+w"), SEP,
        ("Guardar página como…", "ctrl+s"), ("Imprimir…", "ctrl+p"), SEP,
        ("Salir", "ctrl+q")]),
    ("Editar", [
        ("Deshacer", "ctrl+z"), ("Rehacer", "ctrl+shift+z"), SEP,
        ("Cortar", "ctrl+x"), ("Copiar", "ctrl+c"), ("Pegar", "ctrl+v"),
        ("Seleccionar todo", "ctrl+a"), SEP,
        ("Buscar…", "ctrl+f"), ("Buscar siguiente", "ctrl+g"),
        ("Buscar anterior", "ctrl+shift+g")]),
    ("Ver", [
        ("Recargar", "ctrl+r"), ("Recargar sin caché", "ctrl+shift+r"),
        ("Detener", "esc"), SEP,
        ("Acercar", "ctrl+plus"), ("Alejar", "ctrl+minus"),
        ("Tamaño real", "ctrl+0"), SEP,
        ("Pantalla completa", "f11"), ("Vista de lectura", "ctrl+alt+r"),
        ("Código fuente", "ctrl+u")]),
    ("Historial", [
        ("Atrás", "alt+left"), ("Adelante", "alt+right"),
        ("Página de inicio", "alt+home"), SEP,
        ("Reabrir pestaña cerrada", "ctrl+shift+t"),
        ("Reabrir ventana cerrada", "ctrl+shift+n"), SEP,
        ("Mostrar todo el historial", "ctrl+shift+h"),
        ("Borrar historial reciente…", "ctrl+shift+del")]),
    ("Marcadores", [
        ("Añadir esta página", "ctrl+d"),
        ("Marcar todas las pestañas…", "ctrl+shift+d"), SEP,
        ("Mostrar todos los marcadores", "ctrl+shift+o"),
        ("Barra lateral de marcadores", "ctrl+b")]),
    ("Herramientas", [
        ("Descargas", "ctrl+shift+y"), ("Complementos y temas", "ctrl+shift+a"),
        SEP, ("Herramientas de desarrollo", "f12"), ("Consola web", "ctrl+shift+k"),
        ("Vista adaptable", "ctrl+shift+m"), SEP,
        ("Administrador de tareas", "shift+esc")]),
    ("Ventana", [
        ("Pestaña siguiente", "ctrl+tab"), ("Pestaña anterior", "ctrl+shift+tab")]),
    ("Ayuda", [("Ayuda de Firefox", "f1")]),
]

APPS = {"firefox": FIREFOX}


def spec_for(window):
    """Menú emulado para esa ventana, o None."""
    if window is None:
        return None
    for key in (window.app_class, window.instance):
        key = (key or "").lower()
        for name, spec in APPS.items():
            if name in key:
                return spec
    return None


def _accel(combo):
    mods = {"ctrl": "<Control>", "shift": "<Shift>", "alt": "<Alt>"}
    keys = {"plus": "plus", "minus": "minus", "esc": "Escape", "del": "Delete",
            "tab": "Tab", "left": "Left", "right": "Right", "home": "Home"}
    parts = combo.split("+")
    last = keys.get(parts[-1], parts[-1])
    return Gtk.accelerator_parse("".join(mods[p] for p in parts[:-1]) + last)


def build_menu(items):
    menu = Gtk.Menu()
    for it in items:
        if it is SEP:
            menu.append(Gtk.SeparatorMenuItem())
            continue
        label, combo = it
        mi = Gtk.MenuItem(label=label)
        key, mods = _accel(combo)
        if key:
            mi.get_child().set_accel(key, mods)
        # Esperar a que el menú se cierre y el foco vuelva a la app.
        mi.connect("activate", lambda _w, c=combo: GLib.timeout_add(
            150, lambda: keysend.send(c) and False))
        menu.append(mi)
    return menu


def available():
    return keysend.available()
