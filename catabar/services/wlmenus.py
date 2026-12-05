"""Menús globales de las ventanas Wayland nativas (solo en CataDesk).

Las apps Wayland le anuncian su menú (dbusmenu) a KWin con
org_kde_kwin_appmenu; KWin solo lo cuenta por org_kde_plasma_window_management,
un protocolo Wayland que Python no habla. helpers/appmenu-watch lo lee y
escribe una línea por cambio («menu <uuid> <servicio> <ruta>» o
«gone <uuid>»); aquí se lanza, se lee su salida y se guarda uuid → menú.

El uuid es el internalId de KWin que manda el bridge (WindowInfo.id), sin
llaves. Si el ayudante no está compilado (scripts/build-appmenu.sh), no hace
nada y las apps Wayland siguen sin menú global, como antes.
"""

import os

from gi.repository import Gio, GLib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HELPER = os.path.join(ROOT, "helpers", "appmenu-watch", "catadesk-appmenu-watch")
RESTART_S = 3
MAX_RESTARTS = 5


def clean_uuid(uuid):
    return (uuid or "").strip("{}")


class WaylandMenus:
    def __init__(self):
        self.menus = {}            # uuid → (servicio, ruta)
        self._listeners = []
        self._proc = None
        self._stream = None
        self._restarts = 0
        if os.access(HELPER, os.X_OK):
            self._start()
        else:
            print("catabar: sin menús globales para apps Wayland "
                  "(falta compilar helpers/appmenu-watch: scripts/build-appmenu.sh)")

    def connect_changed(self, cb):
        """cb(uuid) cuando una ventana Wayland gana o pierde su menú."""
        self._listeners.append(cb)

    def lookup(self, uuid):
        return self.menus.get(clean_uuid(uuid))

    def _start(self):
        try:
            self._proc = Gio.Subprocess.new([HELPER], Gio.SubprocessFlags.STDOUT_PIPE)
        except GLib.Error as e:
            print(f"catabar: no pude lanzar {HELPER}: {e.message}")
            return
        self._stream = Gio.DataInputStream.new(self._proc.get_stdout_pipe())
        self._read()
        self._proc.wait_async(None, self._exited)

    def _read(self):
        self._stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._got_line)

    def _got_line(self, stream, res):
        try:
            line, _n = stream.read_line_finish_utf8(res)
        except GLib.Error:
            return
        if line is None:
            return                          # el ayudante terminó
        self._handle(line)
        self._read()

    def _handle(self, line):
        parts = line.split()
        if len(parts) == 4 and parts[0] == "menu":
            uuid, service, path = clean_uuid(parts[1]), parts[2], parts[3]
            if self.menus.get(uuid) == (service, path):
                return
            self.menus[uuid] = (service, path)
        elif len(parts) == 2 and parts[0] == "gone":
            uuid = clean_uuid(parts[1])
            if self.menus.pop(uuid, None) is None:
                return
        else:
            return
        for cb in self._listeners:
            cb(uuid)

    def _exited(self, proc, res):
        try:
            proc.wait_finish(res)
        except GLib.Error:
            pass
        status = proc.get_exit_status() if proc.get_if_exited() else -1
        self.menus.clear()
        if status == 2:
            print("catabar: KWin no ofrece org_kde_plasma_window_management; "
                  "sin menús globales Wayland")
            return
        self._restarts += 1
        if self._restarts <= MAX_RESTARTS:
            GLib.timeout_add_seconds(RESTART_S, lambda: self._start() and False)
