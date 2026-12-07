"""Menú del logo: Acerca de, Preferencias, Forzar salida, energía y sesión."""

import os
import platform
import signal

from gi.repository import Gio, GLib, Gtk

from .. import appearance, config, env, names
from ..widgets import Item, confirm, icon_image, menu_item, run


def _os_name():
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.system()


def _cpu():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return " ".join(line.split(":", 1)[1].split())
    except OSError:
        pass
    return platform.processor() or "?"


def _ram():
    try:
        with open("/proc/meminfo") as f:
            kb = int(f.readline().split()[1])
        return f"{kb / 1024 / 1024:.0f} GB"
    except (OSError, ValueError, IndexError):
        return "?"


def show_about():
    win = Gtk.Window(title="Acerca de este equipo")
    win.set_resizable(False)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.set_keep_above(True)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_border_width(24)
    title = Gtk.Label()
    title.set_markup(f"<span size='x-large' weight='bold'>"
                     f"{GLib.markup_escape_text(_os_name())}</span>")
    box.pack_start(title, False, False, 0)
    grid = Gtk.Grid(column_spacing=12, row_spacing=4)
    grid.set_margin_top(12)
    rows = [("Equipo", platform.node()), ("Procesador", _cpu()),
            ("Memoria", _ram()), ("Kernel", platform.release()),
            ("Escritorio", os.environ.get("XDG_CURRENT_DESKTOP", "XFCE"))]
    for i, (k, v) in enumerate(rows):
        lk = Gtk.Label(label=k, xalign=1)
        lk.get_style_context().add_class("dim-label")
        grid.attach(lk, 0, i, 1, 1)
        grid.attach(Gtk.Label(label=v, xalign=0, selectable=True), 1, i, 1, 1)
    box.pack_start(grid, False, False, 0)
    win.add(box)
    win.show_all()


def _kill_app(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return

    def finish():
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return False

    GLib.timeout_add_seconds(3, finish)


def _force_quit_menu(cfg, backend):
    menu = Gtk.Menu()
    seen = {}
    for w in backend.windows():
        pid = w.pid
        if pid <= 0 or pid == os.getpid() or pid in seen:
            continue
        seen[pid] = names.display_name(w, cfg["names"])
    for pid, label in sorted(seen.items(), key=lambda kv: kv[1].lower()):
        def kill(pid=pid, label=label):
            if confirm(f"¿Forzar la salida de {label}?",
                       "Se perderán los cambios que no hayas guardado.",
                       "Forzar salida"):
                _kill_app(pid)
        menu.append(menu_item(label, kill))
    if not seen:
        menu.append(menu_item("No hay apps abiertas", sensitive=False))
    return menu


def _logout_catadesk():
    """En CataDesk la sesión la maneja session/supervisor.py."""
    Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
        "io.github.catadesk.Session", "/io/github/catadesk/Session",
        "io.github.catadesk.Session", "Logout", None, None,
        Gio.DBusCallFlags.NONE, -1, None, None, None)


def _lock():
    if env.IS_CATADESK:
        # KWin integra el bloqueo de pantalla (kscreenlocker).
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
            "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver",
            "Lock", None, None, Gio.DBusCallFlags.NONE, -1, None, None, None)
    else:
        run("xflock4")


def _power(action):
    if env.IS_CATADESK:
        cmds = {"reboot": ["systemctl", "reboot"], "halt": ["systemctl", "poweroff"]}
    labels = {
        "reboot": ("¿Seguro que quieres reiniciar el equipo ahora?", "Reiniciar",
                   ["xfce4-session-logout", "--reboot", "--fast"]),
        "halt": ("¿Seguro que quieres apagar el equipo ahora?", "Apagar",
                 ["xfce4-session-logout", "--halt", "--fast"]),
        "logout": (f"¿Seguro que quieres cerrar la sesión de {GLib.get_real_name()}?",
                   "Cerrar sesión", ["xfce4-session-logout", "--logout", "--fast"]),
    }
    title, ok, cmd = labels[action]
    if not confirm(title, "Las apps abiertas se cerrarán.", ok):
        return
    if env.IS_CATADESK:
        if action == "logout":
            _logout_catadesk()
        else:
            run(cmds[action])
    else:
        run(cmd)


def _open_prefs():
    """Preferencias del Sistema de CataDesk; si no está el paquete, las de XFCE."""
    if os.path.isdir(os.path.join(config.ROOT, "cataprefs")):
        run(["sh", "-c", f'cd "{config.ROOT}" && exec python3 -m cataprefs'])
    else:
        run("xfce4-settings-manager")


class LogoMenu(Item):
    def __init__(self, cfg, backend):
        super().__init__(icon_image(cfg["logo"]["icon"]), css_class="logo")
        self.cfg = cfg
        self.backend = backend
        self.set_menu_factory(self._build)

    def _build(self):
        m = Gtk.Menu()
        m.append(menu_item("Acerca de este equipo", show_about))
        m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item("Preferencias del sistema…",
                           _open_prefs))
        monitor = next((p for p in ("xfce4-taskmanager", "gnome-system-monitor")
                        if GLib.find_program_in_path(p)), None)
        if monitor:
            m.append(menu_item("Monitor del sistema…", lambda: run(monitor)))
        dark = Gtk.CheckMenuItem(label="Modo oscuro")
        dark.set_active(appearance.is_dark())
        dark.connect("toggled", lambda item: appearance.set_dark(item.get_active()))
        m.append(dark)
        m.append(Gtk.SeparatorMenuItem())
        fq = menu_item("Forzar salida")
        fq.set_submenu(_force_quit_menu(self.cfg, self.backend))
        m.append(fq)
        m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item("Suspender", lambda: run("systemctl suspend")))
        m.append(menu_item("Reiniciar…", lambda: _power("reboot")))
        m.append(menu_item("Apagar…", lambda: _power("halt")))
        m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item("Bloquear pantalla", _lock))
        m.append(menu_item(f"Cerrar sesión de {GLib.get_real_name()}…",
                           lambda: _power("logout")))
        return m
