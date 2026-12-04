"""Nombre amigable de la app de una ventana (portado de ~/.local/bin/app-activa)."""

from gi.repository import Gio

_index = None


def _build_index():
    idx = {}
    for info in Gio.AppInfo.get_all():
        if not isinstance(info, Gio.DesktopAppInfo):
            continue
        wmclass = info.get_startup_wm_class()
        if wmclass:
            idx.setdefault(wmclass.lower(), info)
        app_id = (info.get_id() or "").removesuffix(".desktop").lower()
        if app_id:
            idx.setdefault(app_id, info)
            idx.setdefault(app_id.rsplit(".", 1)[-1], info)
    return idx


def app_info(window):
    """Gio.DesktopAppInfo de la app de una WindowInfo, si se encuentra."""
    global _index
    if window is None:
        return None
    if window.desktop_file:
        try:
            info = Gio.DesktopAppInfo.new(window.desktop_file + ".desktop")
            if info is not None:
                return info
        except TypeError:
            pass
    if _index is None:
        _index = _build_index()
    for key in (window.app_class, window.instance, window.desktop_file):
        if key and key.lower() in _index:
            return _index[key.lower()]
    return None


def is_desktop(window):
    return window is None or window.is_desktop


def display_name(window, names):
    if is_desktop(window):
        return names.get("xfdesktop", "Escritorio")
    for key in (window.app_class, window.instance):
        if key and key.lower() in names:
            return names[key.lower()]
    info = app_info(window)
    if info is not None:
        return info.get_name()
    return window.app_class or window.title or "?"
