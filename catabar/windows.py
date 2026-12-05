"""Descripción de una ventana común a los backends (Wnck en X11, KWin en Wayland)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class WindowInfo:
    id: str                 # identificador estable dentro del backend
    app_class: str          # WM_CLASS / resourceClass
    instance: str           # instancia de WM_CLASS / resourceName
    title: str
    pid: int
    desktop_file: str = ""  # id del .desktop sin la extensión, si se conoce
    minimized: bool = False
    is_desktop: bool = False  # escritorio, dock, panel: no es una "app"
    xid: int = 0            # ventana X11 (también XWayland); 0 si es Wayland nativa
    fullscreen: bool = False  # en pantalla completa (solo con KWin)
