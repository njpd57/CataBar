"""CataNotify: notificaciones y Centro de notificaciones estilo macOS Catalina
para la sesión CataDesk (KWin Wayland). Reemplaza a xfce4-notifyd solo ahí."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
