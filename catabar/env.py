"""Detecta en qué tipo de sesión corre CataBar."""

import os

from gi.repository import Gdk

IS_WAYLAND = type(Gdk.Display.get_default()).__name__.startswith("GdkWayland")
# Sesión CataDesk (KWin Wayland sin Plasma), arrancada por session/catadesk-session.
IS_CATADESK = os.environ.get("XDG_CURRENT_DESKTOP", "").lower() == "catadesk"
