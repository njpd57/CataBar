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

_EDIT_BASIC = [
    ("Deshacer", "ctrl+z"), ("Rehacer", "ctrl+shift+z"), SEP,
    ("Cortar", "ctrl+x"), ("Copiar", "ctrl+c"), ("Pegar", "ctrl+v"),
    ("Seleccionar todo", "ctrl+a"), SEP, ("Buscar…", "ctrl+f")]
_ZOOM = [("Acercar", "ctrl+plus"), ("Alejar", "ctrl+minus"), ("Tamaño real", "ctrl+0")]

CHROME = [
    ("Archivo", [
        ("Nueva pestaña", "ctrl+t"), ("Nueva ventana", "ctrl+n"),
        ("Nueva ventana de incógnito", "ctrl+shift+n"), SEP,
        ("Abrir ubicación…", "ctrl+l"), ("Abrir archivo…", "ctrl+o"), SEP,
        ("Cerrar pestaña", "ctrl+w"), ("Cerrar ventana", "ctrl+shift+w"), SEP,
        ("Guardar página como…", "ctrl+s"), ("Imprimir…", "ctrl+p"), SEP,
        ("Salir", "ctrl+shift+q")]),
    ("Editar", _EDIT_BASIC + [("Buscar siguiente", "ctrl+g"),
                              ("Buscar anterior", "ctrl+shift+g")]),
    ("Ver", [("Recargar", "ctrl+r"), ("Recargar sin caché", "ctrl+shift+r"),
             ("Detener", "esc"), SEP] + _ZOOM + [SEP,
             ("Pantalla completa", "f11"), ("Código fuente", "ctrl+u"),
             ("Herramientas para desarrolladores", "f12")]),
    ("Historial", [
        ("Atrás", "alt+left"), ("Adelante", "alt+right"),
        ("Página de inicio", "alt+home"), SEP,
        ("Reabrir pestaña cerrada", "ctrl+shift+t"),
        ("Historial", "ctrl+h")]),
    ("Marcadores", [
        ("Añadir esta página", "ctrl+d"),
        ("Marcar todas las pestañas…", "ctrl+shift+d"), SEP,
        ("Mostrar barra de marcadores", "ctrl+shift+b"),
        ("Administrador de marcadores", "ctrl+shift+o")]),
    ("Ventana", [
        ("Pestaña siguiente", "ctrl+tab"), ("Pestaña anterior", "ctrl+shift+tab"), SEP,
        ("Descargas", "ctrl+j"), ("Administrador de tareas", "shift+esc")]),
]

# Resto de apps Electron: solo lo que casi todas tienen.
ELECTRON = [
    ("Archivo", [("Cerrar ventana", "ctrl+w"), ("Salir", "ctrl+q")]),
    ("Editar", _EDIT_BASIC),
    ("Ver", [("Recargar", "ctrl+r"), SEP] + _ZOOM + [SEP,
             ("Pantalla completa", "f11"),
             ("Herramientas para desarrolladores", "ctrl+shift+i")]),
    ("Ventana", [("Minimizar", "ctrl+m")]),
]

VSCODE = [
    ("Archivo", [
        ("Nuevo archivo", "ctrl+n"), ("Nueva ventana", "ctrl+shift+n"), SEP,
        ("Abrir archivo…", "ctrl+o"), ("Abrir carpeta…", "ctrl+k ctrl+o"), SEP,
        ("Guardar", "ctrl+s"), ("Guardar como…", "ctrl+shift+s"), SEP,
        ("Cerrar editor", "ctrl+w"), ("Cerrar ventana", "ctrl+shift+w"),
        ("Salir", "ctrl+q")]),
    ("Editar", [
        ("Deshacer", "ctrl+z"), ("Rehacer", "ctrl+shift+z"), SEP,
        ("Cortar", "ctrl+x"), ("Copiar", "ctrl+c"), ("Pegar", "ctrl+v"), SEP,
        ("Buscar", "ctrl+f"), ("Reemplazar", "ctrl+h"),
        ("Buscar en archivos", "ctrl+shift+f"), SEP,
        ("Alternar comentario de línea", "ctrl+slash")]),
    ("Selección", [
        ("Seleccionar todo", "ctrl+a"),
        ("Expandir selección", "shift+alt+right"),
        ("Reducir selección", "shift+alt+left"), SEP,
        ("Añadir cursor arriba", "ctrl+alt+up"),
        ("Añadir cursor abajo", "ctrl+alt+down"),
        ("Seleccionar todas las apariciones", "ctrl+shift+l")]),
    ("Ver", [
        ("Paleta de comandos…", "ctrl+shift+p"), SEP,
        ("Explorador", "ctrl+shift+e"), ("Buscar", "ctrl+shift+f"),
        ("Control de código fuente", "ctrl+shift+g"), ("Ejecutar", "ctrl+shift+d"),
        ("Extensiones", "ctrl+shift+x"), SEP,
        ("Barra lateral", "ctrl+b"), ("Terminal", "ctrl+grave"),
        ("Problemas", "ctrl+shift+m"), SEP] + _ZOOM + [SEP,
        ("Pantalla completa", "f11")]),
    ("Ir", [
        ("Ir al archivo…", "ctrl+p"), ("Ir al símbolo…", "ctrl+shift+o"),
        ("Ir a la línea…", "ctrl+g"), ("Ir a la definición", "f12"), SEP,
        ("Atrás", "alt+left"), ("Adelante", "alt+right")]),
    ("Ejecutar", [
        ("Iniciar depuración", "f5"), ("Ejecutar sin depurar", "ctrl+f5"), SEP,
        ("Paso por encima", "f10"), ("Paso al interior", "f11"), SEP,
        ("Alternar punto de interrupción", "f9")]),
    ("Terminal", [("Nuevo terminal", "ctrl+shift+grave"),
                  ("Mostrar u ocultar terminal", "ctrl+grave")]),
    ("Ayuda", [("Herramientas para desarrolladores", "ctrl+shift+i")]),
]

# nombre de clase de la ventana (sin distinguir mayúsculas) → menú
APPS = [
    (("firefox",), FIREFOX),
    (("google-chrome", "chromium", "brave", "microsoft-edge", "vivaldi", "opera"), CHROME),
    (("code", "code-oss", "vscodium", "codium"), VSCODE),
    (("discord", "slack", "signal", "claude", "obsidian", "teams", "element",
      "whatsapp", "notion", "spotify", "postman", "insomnia"), ELECTRON),
]



def _matches(key, name):
    # «Code», «com.anthropic.Claude», «google-chrome-stable», «firefox-esr»…
    return key == name or key.endswith("." + name) or key.startswith(name + "-")


def spec_for(window):
    """Menú emulado para esa ventana, o None."""
    if window is None:
        return None
    keys = [(k or "").lower() for k in (window.app_class, window.instance)]
    for names, spec in APPS:
        if any(_matches(k, n) for k in keys for n in names):
            return spec
    return None


def _accel(combo):
    mods = {"ctrl": "<Control>", "shift": "<Shift>", "alt": "<Alt>"}
    keys = {"plus": "plus", "minus": "minus", "esc": "Escape", "del": "Delete",
            "tab": "Tab", "left": "Left", "right": "Right", "home": "Home",
            "up": "Up", "down": "Down"}
    if " " in combo:          # acorde (ctrl+k ctrl+o): sin atajo en la etiqueta
        return 0, 0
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
