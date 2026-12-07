"""CataPrefs: Preferencias del Sistema al estilo Catalina (cuadrícula de iconos
que abre un panel por categoría).

Funciona en las dos sesiones (CataDesk y XFCE): es una ventana GTK normal.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

APP_ID = "io.github.catadesk.CataPrefs"
