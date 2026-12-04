"""Lupa de Spotlight y Centro de notificaciones (solo en CataDesk)."""

from gi.repository import Gio

from ..widgets import Item, icon_image

SPOT_NAME = "io.github.catadesk.CataSpot"
SPOT_PATH = "/io/github/catadesk/Spotlight"
SPOT_IFACE = "io.github.catadesk.Spotlight"


class Spotlight(Item):
    def __init__(self, _cfg):
        super().__init__(icon_image("system-search-symbolic"), css_class="spotlight")
        self.set_tooltip_text("Spotlight")

    def on_click(self, event):
        if event.button != 1:
            return False
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
            SPOT_NAME, SPOT_PATH, SPOT_IFACE, "Toggle", None, None,
            Gio.DBusCallFlags.NONE, 2000, None, None, None)
        return True


class NotificationCenter(Item):
    """Icono del Centro de notificaciones (el último de la derecha, como en Catalina)."""

    def __init__(self, _cfg):
        super().__init__(icon_image("view-list-bullet-symbolic"), css_class="notifications")
        self.set_tooltip_text("Centro de notificaciones")

    def on_click(self, event):
        if event.button != 1:
            return False
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
            "io.github.catadesk.CataNotify", "/io/github/catadesk/NotificationCenter",
            "io.github.catadesk.NotificationCenter", "Toggle", None, None,
            Gio.DBusCallFlags.NONE, 2000, None, None, None)
        return True
