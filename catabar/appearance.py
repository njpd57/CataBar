"""Modo claro / oscuro de CataDesk (y de la sesión XFCE).

La fuente de verdad es la clave estándar org.gnome.desktop.interface
color-scheme ('prefer-dark' o 'default'): la leen Firefox, las apps GTK4 y
libadwaita (por el portal) y todas las piezas de CataDesk, que la vigilan y
cambian su CSS en vivo (`Styles`).

`set_dark()` cambia además lo que no sigue esa clave:
- tema GTK: gsettings (Wayland) y xsettings de xfconf (apps X11/XWayland,
  también en XFCE);
- decoración de ventanas: KWin (Aurorae) y xfwm4;
- tema de Plank (dock de XFCE);
- fondo de pantalla, si en la configuración hay uno para cada modo.
Los nombres de cada tema están en [appearance] de data/config.toml.
"""

import os
import shutil
import subprocess

from gi.repository import Gdk, Gio, GLib, Gtk

from . import config

SCHEMA = "org.gnome.desktop.interface"
_settings = None


def settings():
    global _settings
    if _settings is None:
        _settings = Gio.Settings.new(SCHEMA)
    return _settings


def is_dark():
    return settings().get_string("color-scheme") == "prefer-dark"


def _run(*argv):
    if shutil.which(argv[0]) is None:
        return
    try:
        subprocess.run(argv, capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def set_dark(dark):
    cfg = config.load().get("appearance", {})
    mode = "dark" if dark else "light"
    s = settings()
    # El fondo va primero: las demás piezas reaccionan al cambio de color-scheme
    # (lo último) y en ese momento vuelven a leer el fondo.
    wallpaper = os.path.expanduser(cfg.get(f"{mode}_wallpaper", "") or "")
    if wallpaper and os.path.exists(wallpaper):
        _set_wallpaper(wallpaper)
    gtk = cfg.get(f"{mode}_gtk_theme")
    if gtk:
        s.set_string("gtk-theme", gtk)
        _run("xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-s", gtk)
    xfwm = cfg.get(f"{mode}_xfwm4_theme")
    if xfwm:
        _run("xfconf-query", "-c", "xfwm4", "-p", "/general/theme", "-s", xfwm)
    plank = cfg.get(f"{mode}_plank_theme")
    if plank:
        _run("dconf", "write", "/net/launchpad/plank/docks/dock1/theme", f"'{plank}'")
    deco = cfg.get(f"{mode}_kwin_decoration")
    if deco:
        # Decoración QML de CataDesk (la instala scripts/install-wayland.sh);
        # si no está, el tema Aurorae de siempre.
        pkg = f"kwin4_decoration_qml_catadesk_{mode}"
        data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        theme = pkg if os.path.isdir(os.path.join(data, "kwin/decorations", pkg)) \
            else f"__aurorae__svg__{deco}"
        _run("kwriteconfig6", "--file", "kwinrc", "--group", "org.kde.kdecoration2",
             "--key", "theme", theme)
        _kwin_reconfigure()
    s.set_string("color-scheme", "prefer-dark" if dark else "default")


def _kwin_reconfigure():
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
            "org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure", None, None,
            Gio.DBusCallFlags.NO_AUTO_START, 2000, None, None, None)
    except GLib.Error:
        pass


def _set_wallpaper(path):
    """Cambia el fondo en xfconf (todas las pantallas y espacios de XFCE). En
    CataDesk catadesktop lo vuelve a leer: el supervisor se lo pide (D-Bus → SIGHUP)."""
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    for prop in out.splitlines():
        if prop.endswith("/last-image"):
            _run("xfconf-query", "-c", "xfce4-desktop", "-p", prop, "-s", path)
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
            "io.github.catadesk.Session", "/io/github/catadesk/Session",
            "io.github.catadesk.Session", "ReloadWallpaper", None, None,
            Gio.DBusCallFlags.NO_AUTO_START, 2000, None, None, None)
    except GLib.Error:
        pass


set_wallpaper = _set_wallpaper     # «Cambiar fondo de escritorio…» de catadesktop


def watch(callback):
    """callback(dark) cada vez que cambia el modo."""
    settings().connect("changed::color-scheme", lambda *_a: callback(is_dark()))


class Styles:
    """Carga data/<nombre>.css y, en modo oscuro, data/<nombre>-dark.css encima.
    Sigue los cambios de modo en vivo."""

    def __init__(self, name, on_change=None):
        self.name = name
        self.on_change = on_change
        self.base = Gtk.CssProvider()
        self.base.load_from_path(os.path.join(config.DATA, f"{name}.css"))
        self.dark = None
        dark_path = os.path.join(config.DATA, f"{name}-dark.css")
        if os.path.exists(dark_path):
            self.dark = Gtk.CssProvider()
            self.dark.load_from_path(dark_path)
        screen = Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(
            screen, self.base, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._dark_on = False
        self.apply(is_dark())
        watch(self.apply)

    def apply(self, dark):
        screen = Gdk.Screen.get_default()
        if self.dark is not None and dark != self._dark_on:
            if dark:
                # Un punto más que APPLICATION: queda sobre el CSS claro, bajo el del usuario.
                Gtk.StyleContext.add_provider_for_screen(
                    screen, self.dark, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            else:
                Gtk.StyleContext.remove_provider_for_screen(screen, self.dark)
            self._dark_on = dark
        if self.on_change is not None:
            self.on_change(dark)
