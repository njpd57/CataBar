"""CataShot: capturas de pantalla estilo macOS Catalina para la sesión CataDesk.

⌘⇧3 pantalla, ⌘⇧4 área (Espacio: ventana), ⌘⇧5 panel con opciones; con
Control, al portapapeles. Toshy convierte las teclas y kwin/catadesk-bridge las
atrapa y llama a io.github.catadesk.Screenshot.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")

APP_ID = "io.github.catadesk.CataShot"
DBUS_PATH = "/io/github/catadesk/Screenshot"
IFACE = "io.github.catadesk.Screenshot"
