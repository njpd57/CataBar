#!/usr/bin/env python3
"""Supervisor de la sesión CataDesk.

KWin lo ejecuta con --exit-with-session: cuando este proceso termina, KWin
termina y se vuelve a LightDM. Se encarga de:
- exportar las variables de entorno al bus y a systemd,
- copiar el tema de XFCE a gsettings (apps GTK nativas de Wayland),
- lanzar fondo, notificaciones, polkit, CataBar, CataDock, CataLaunch y
  CataSpot (ocultos)
  y el autoarranque XDG,
- reiniciar CataBar, CataDock, CataLaunch y CataSpot si se caen,
- cerrar la sesión cuando se llama a io.github.catadesk.Session.Logout,
- cambiar el fondo cuando se llama a io.github.catadesk.Session.ReloadWallpaper,
- apagar la pantalla un minuto después de bloquear la sesión.
"""

import configparser
import glob
import os
import shutil
import signal
import subprocess
import sys
import time

from gi.repository import Gio, GLib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# CATADESK_TEST=1: prueba dentro de un KWin anidado. No toca el entorno de
# systemd ni gsettings, y no lanza autoarranque, polkit ni xsettings.
TEST = os.environ.get("CATADESK_TEST") == "1"
DESKTOP = "CataDesk"
SKIP_AUTOSTART = {"catabar.desktop", "plank.desktop"}
SCREEN_OFF_AFTER_LOCK = 60   # segundos

BUS_XML = """
<node>
  <interface name="io.github.catadesk.Session">
    <method name="Logout"/>
    <method name="ReloadWallpaper"/>
  </interface>
</node>
"""


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def xfconf(channel, prop):
    try:
        return subprocess.run(["xfconf-query", "-c", channel, "-p", prop],
                              capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def wallpaper():
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l", "-v"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].endswith("/last-image") and os.path.exists(parts[1]):
            return parts[1]
    return None


class Child:
    def __init__(self, name, argv, restart=False, cwd=None):
        self.name, self.argv, self.restart, self.cwd = name, argv, restart, cwd
        self.proc = None
        self.failures = []

    def start(self):
        if shutil.which(self.argv[0]) is None and not os.path.exists(self.argv[0]):
            log(f"{self.name}: no encontrado ({self.argv[0]})")
            return
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
        if self.cwd:
            launcher.set_cwd(self.cwd)
        try:
            self.proc = launcher.spawnv(self.argv)
        except GLib.Error as e:
            log(f"{self.name}: no arrancó: {e.message}")
            return
        log(f"{self.name}: arrancado (pid {self.proc.get_identifier()})")
        self.proc.wait_async(None, self._exited)

    def _exited(self, proc, res):
        try:
            proc.wait_finish(res)
        except GLib.Error:
            pass
        status = proc.get_exit_status() if proc.get_if_exited() else -1
        log(f"{self.name}: terminó (estado {status})")
        if self.proc is not proc or not self.restart or Supervisor.stopping:
            return
        now = time.monotonic()
        self.failures = [t for t in self.failures if now - t < 60] + [now]
        if len(self.failures) > 5:
            log(f"{self.name}: se cayó más de 5 veces en un minuto; no lo reinicio")
            return
        GLib.timeout_add_seconds(1, lambda: self.start() and False)

    def stop(self):
        if self.proc is not None and self.proc.get_identifier():
            self.proc.send_signal(signal.SIGTERM)


class Supervisor:
    stopping = False

    def __init__(self):
        self.loop = GLib.MainLoop()
        self.children = []

    # --- Preparación ------------------------------------------------------
    def export_env(self):
        names = ["WAYLAND_DISPLAY", "DISPLAY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP",
                 "XDG_SESSION_TYPE", "QT_QPA_PLATFORM", "XCURSOR_THEME", "XCURSOR_SIZE",
                 "MOZ_ENABLE_WAYLAND", "ELECTRON_OZONE_PLATFORM_HINT"]
        subprocess.run(["dbus-update-activation-environment", "--systemd", *names], check=False)

    def sync_theme(self):
        """Las apps GTK nativas de Wayland leen gsettings, no xsettings."""
        pairs = [("gtk-theme", xfconf("xsettings", "/Net/ThemeName")),
                 ("icon-theme", xfconf("xsettings", "/Net/IconThemeName")),
                 ("font-name", xfconf("xsettings", "/Gtk/FontName")),
                 ("cursor-theme", xfconf("xsettings", "/Gtk/CursorThemeName"))]
        for key, value in pairs:
            if value:
                subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", key, value],
                               check=False)

    # --- Autoarranque XDG ---------------------------------------------------
    def autostart_entries(self):
        entries = {}
        dirs = ["/etc/xdg/autostart",
                os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                             "autostart")]
        for d in dirs:  # los del usuario reemplazan a los del sistema
            for path in glob.glob(os.path.join(d, "*.desktop")):
                entries[os.path.basename(path)] = path
        out = []
        for name, path in sorted(entries.items()):
            if name in SKIP_AUTOSTART:
                continue
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(path, encoding="utf-8")
                e = cp["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            if e.get("Hidden", "false").lower() == "true":
                continue
            only = [x for x in e.get("OnlyShowIn", "").split(";") if x]
            nots = [x for x in e.get("NotShowIn", "").split(";") if x]
            if (only and DESKTOP not in only) or DESKTOP in nots:
                continue
            tryexec = e.get("TryExec")
            if tryexec and shutil.which(tryexec) is None:
                continue
            if e.get("Exec"):
                out.append((name, path))
        return out

    def launch_autostart(self):
        for name, path in self.autostart_entries():
            info = Gio.DesktopAppInfo.new_from_filename(path)
            if info is None:
                continue
            try:
                info.launch([], None)
                log(f"autostart: {name}")
            except GLib.Error as e:
                log(f"autostart: {name} falló: {e.message}")

    # --- Componentes --------------------------------------------------------
    def start(self):
        if not TEST:
            self.export_env()
            self.sync_theme()
        py = sys.executable
        self.children = [
            # El fondo (catadesktop, antes swaybg): toma el de XFCE solo y es
            # una ventana "desktop" para que Overview lo muestre.
            Child("fondo", [py, "-m", "catadesktop"], restart=True, cwd=ROOT),
            # Globos y Centro de notificaciones estilo Catalina (en XFCE sigue xfce4-notifyd).
            Child("notificaciones", [py, "-m", "catanotify"], restart=True, cwd=ROOT),
            Child("polkit", ["/usr/libexec/xfce-polkit"], restart=True),
            Child("xsettings", ["xfsettingsd", "--no-daemon"], restart=True),
            Child("catabar", [py, "-m", "catabar"], restart=True, cwd=ROOT),
            Child("catadock", [py, "-m", "catadock"], restart=True, cwd=ROOT),
            Child("catalaunch", [py, "-m", "catalaunch"], restart=True, cwd=ROOT),
            Child("cataspot", [py, "-m", "cataspot"], restart=True, cwd=ROOT),
            # Capturas de pantalla (⌘⇧3/4/5).
            Child("catashot", [py, "-m", "catashot"], restart=True, cwd=ROOT),
            # Quick Look: ya cargado para que Espacio en Thunar abra al instante.
            Child("catalook", [py, "-m", "catalook"], restart=True, cwd=ROOT),
        ]
        if TEST:
            self.children = [c for c in self.children
                             if c.name not in ("polkit", "xsettings")]
        for c in self.children:
            c.start()
        if not TEST:
            GLib.timeout_add_seconds(2, lambda: self.launch_autostart() and False)

    def own_bus(self):
        node = Gio.DBusNodeInfo.new_for_xml(BUS_XML)
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        conn.register_object("/io/github/catadesk/Session", node.interfaces[0],
                             self._on_call, None, None)
        Gio.bus_own_name_on_connection(conn, "io.github.catadesk.Session",
                                       Gio.BusNameOwnerFlags.NONE, None, None)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        if method == "Logout":
            GLib.idle_add(self.quit)
        elif method == "ReloadWallpaper":
            GLib.idle_add(self.reload_wallpaper)

    def reload_wallpaper(self):
        """El fondo cambió en xfconf (lo cambia el modo oscuro): catadesktop lo
        vuelve a leer con SIGHUP, sin reiniciarse (Overview no vería una
        ventana de escritorio nueva)."""
        for c in self.children:
            if c.name == "fondo" and c.proc is not None:
                c.proc.send_signal(signal.SIGHUP)
                log(f"fondo: {wallpaper()}")
        return False

    # --- Pantalla ----------------------------------------------------------
    def watch_lock(self):
        """Apaga la pantalla SCREEN_OFF_AFTER_LOCK segundos después de bloquear,
        como el reposo de pantalla de macOS. Sin powerdevil (Plasma), KWin no lo
        hace solo. KWin la vuelve a encender con cualquier tecla o el trackpad.
        El bloqueo por inactividad (5 min) es el de KWin (kscreenlockerrc)."""
        if shutil.which("kscreen-doctor") is None:
            log("pantalla: falta kscreen-doctor; no se apaga al bloquear")
            return
        self._dpms_timer = None
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        conn.signal_subscribe(None, "org.freedesktop.ScreenSaver", "ActiveChanged",
                              "/ScreenSaver", None, Gio.DBusSignalFlags.NONE,
                              self._on_lock_changed)

    def _on_lock_changed(self, _conn, _sender, _path, _iface, _signal, params):
        active = params.unpack()[0]
        if self._dpms_timer:
            GLib.source_remove(self._dpms_timer)
            self._dpms_timer = None
        if active:
            self._dpms_timer = GLib.timeout_add_seconds(SCREEN_OFF_AFTER_LOCK, self._screen_off)

    def _screen_off(self):
        self._dpms_timer = None
        log("pantalla: apagada (sesión bloqueada)")
        subprocess.Popen(["kscreen-doctor", "--dpms", "off"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return False

    def quit(self, *_a):
        if Supervisor.stopping:
            return False
        Supervisor.stopping = True
        log("cerrando sesión")
        for c in reversed(self.children):
            c.stop()
        GLib.timeout_add(1500, self.loop.quit)
        return False

    def run(self):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.quit)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, self.quit)
        self.own_bus()
        self.start()
        if not TEST:
            self.watch_lock()
        self.loop.run()
        log("fin")


if __name__ == "__main__":
    Supervisor().run()
