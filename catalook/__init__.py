"""CataLook: Quick Look estilo macOS Catalina (⌘Y en Thunar).

Funciona en las dos sesiones (CataDesk y XFCE): es una ventana GTK normal.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
for _name, _ver in (("Poppler", "0.18"), ("GtkSource", "4"), ("Gst", "1.0")):
    try:
        gi.require_version(_name, _ver)
    except ValueError:
        pass    # sin esa biblioteca, ese tipo de archivo muestra solo su ficha

APP_ID = "io.github.catadesk.CataLook"
