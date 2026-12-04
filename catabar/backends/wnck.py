"""Backend X11: ventanas con Wnck (sesión XFCE)."""

import os

from gi.repository import GLib, Gtk, Wnck

from ..windows import WindowInfo

DESKTOP_TYPES = (Wnck.WindowType.DESKTOP, Wnck.WindowType.DOCK)


def _ts():
    return Gtk.get_current_event_time() or GLib.get_monotonic_time() // 1000


class WnckBackend:
    def __init__(self):
        Wnck.set_client_type(Wnck.ClientType.PAGER)
        self.screen = Wnck.Screen.get_default()
        self.screen.force_update()
        self._callbacks = []
        self._active = self._wrap(self.screen.get_active_window())
        self.screen.connect("active-window-changed", self._on_changed)
        self.screen.connect("window-closed", self._on_closed)

    # --- Conversión -------------------------------------------------------
    @staticmethod
    def _wrap(w):
        if w is None:
            return None
        return WindowInfo(
            id=str(w.get_xid()),
            app_class=w.get_class_group_name() or "",
            instance=w.get_class_instance_name() or "",
            title=w.get_name() or "",
            pid=w.get_pid(),
            minimized=w.is_minimized(),
            is_desktop=w.get_window_type() in DESKTOP_TYPES,
            xid=w.get_xid(),
        )

    def _native(self, info):
        for w in self.screen.get_windows():
            if str(w.get_xid()) == info.id:
                return w
        return None

    def _normal(self):
        return [w for w in self.screen.get_windows()
                if w.get_window_type() == Wnck.WindowType.NORMAL]

    # --- Ventana activa ---------------------------------------------------
    @property
    def active(self):
        return self._active

    def connect_changed(self, cb):
        self._callbacks.append(cb)
        cb(self._active)

    def _emit(self):
        for cb in self._callbacks:
            cb(self._active)

    def _on_changed(self, screen, _prev):
        w = screen.get_active_window()
        if w is not None and w.get_pid() == os.getpid():
            return  # nuestros diálogos no cambian la barra
        info = self._wrap(w)
        if info == self._active:
            return
        self._active = info
        self._emit()

    def _on_closed(self, _screen, w):
        if self._active is not None and str(w.get_xid()) == self._active.id:
            self._active = None
            self._emit()

    # --- Consultas y acciones ---------------------------------------------
    def windows(self):
        return [self._wrap(w) for w in self._normal()]

    def _same_app(self, info):
        target = self._native(info)
        group = target.get_class_group() if target else None
        return [w for w in self._normal() if group is not None and w.get_class_group() == group]

    def hide_app(self, info):
        for w in self._same_app(info):
            w.minimize()

    def hide_others(self, info):
        same = {w.get_xid() for w in self._same_app(info)}
        for w in self._normal():
            if w.get_xid() not in same:
                w.minimize()

    def show_all(self):
        ts = _ts()
        for w in self._normal():
            if w.is_minimized():
                w.unminimize(ts)

    def quit_app(self, info):
        ts = _ts()
        for w in self._same_app(info):
            w.close(ts)

    def activate(self, info):
        w = self._native(info)
        if w is not None:
            w.activate(_ts())

    def minimize(self, info):
        w = self._native(info)
        if w is not None:
            w.minimize()
