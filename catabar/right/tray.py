"""Iconos de la bandeja (StatusNotifierItem) con sus menús dbusmenu."""

import os

import gi

gi.require_version("DbusmenuGtk3", "0.4")
from gi.repository import DbusmenuGtk3, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from ..services.sni import SniHost, split_id  # noqa: E402
from ..widgets import ICON_SIZE, Item  # noqa: E402

ITEM_IFACE = "org.kde.StatusNotifierItem"

# Los DbusmenuGtk3.Menu nunca se destruyen: libdbusmenu-gtk3 no desconecta sus
# señales del Client al destruir el menú, y el Client sigue vivo (llamadas
# GetLayout pendientes, el aviso de que la app salió del bus). Esa señal
# llegaba luego a un menú liberado y la barra entera hacía segfault en
# root_changed() cada vez que se cerraba una app con icono en la bandeja.
# Se guardan aquí; son pocos y pequeños.
_RETIRED_MENUS = []


def _retire_menu(menu):
    if menu is None:
        return
    menu.popdown()
    if menu.get_attach_widget() is not None:
        menu.detach()
    _RETIRED_MENUS.append(menu)


def _pixmap_to_pixbuf(pixmaps):
    """IconPixmap es a(iiay) en ARGB32 big-endian; se elige el más cercano a 16 px."""
    best = None
    for w, h, data in pixmaps or []:
        if w <= 0 or h <= 0 or len(data) < w * h * 4:
            continue
        if best is None or abs(w - ICON_SIZE) < abs(best[0] - ICON_SIZE):
            best = (w, h, data)
    if best is None:
        return None
    w, h, data = best
    argb = bytes(data[: w * h * 4])
    rgba = bytearray(len(argb))
    rgba[0::4] = argb[1::4]
    rgba[1::4] = argb[2::4]
    rgba[2::4] = argb[3::4]
    rgba[3::4] = argb[0::4]
    pb = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(rgba)),
                                         GdkPixbuf.Colorspace.RGB, True, 8, w, h, w * 4)
    if w != ICON_SIZE:
        pb = pb.scale_simple(ICON_SIZE, ICON_SIZE, GdkPixbuf.InterpType.BILINEAR)
    return pb


class TrayIcon(Item):
    def __init__(self, conn, item_id, hidden):
        self.image = Gtk.Image()
        super().__init__(self.image, css_class="trayicon")
        self.conn = conn
        self.item_id = item_id
        self.bus, self.path = split_id(item_id)
        self.hidden_patterns = [h.lower() for h in hidden]
        self.props = {}
        self.menu = None
        self.menu_path = None
        self._sub = conn.signal_subscribe(
            self.bus, ITEM_IFACE, None, self.path, None,
            Gio.DBusSignalFlags.NONE, self._on_signal)
        self.set_no_show_all(True)
        self.refresh()

    def destroy_item(self):
        self.conn.signal_unsubscribe(self._sub)
        _retire_menu(self.menu)
        self.menu = None
        self.destroy()

    # --- Propiedades ------------------------------------------------------
    def _on_signal(self, *_args):
        self.refresh()

    def refresh(self):
        self.conn.call(self.bus, self.path, "org.freedesktop.DBus.Properties", "GetAll",
                       GLib.Variant("(s)", (ITEM_IFACE,)), GLib.VariantType("(a{sv})"),
                       Gio.DBusCallFlags.NONE, 5000, None, self._got_props, None)

    def _got_props(self, conn, res, _data):
        try:
            self.props = conn.call_finish(res).unpack()[0]
        except GLib.Error:
            return
        self._apply()

    def _is_hidden(self):
        if self.props.get("Status") == "Passive":
            return True
        keys = [str(self.props.get("Id", "")).lower(), self.item_id.lower()]
        return any(p in k for p in self.hidden_patterns for k in keys)

    def _apply(self):
        p = self.props
        name = p.get("IconName") or ""
        if p.get("Status") == "NeedsAttention" and p.get("AttentionIconName"):
            name = p["AttentionIconName"]
        theme_path = p.get("IconThemePath") or ""
        pb = None
        if name:
            if os.path.isabs(name) and os.path.exists(name):
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_size(name, ICON_SIZE, ICON_SIZE)
                except GLib.Error:
                    pb = None
            else:
                theme = Gtk.IconTheme.get_default()
                if theme_path and theme_path not in theme.get_search_path():
                    theme.append_search_path(theme_path)
                try:
                    pb = theme.load_icon(name, ICON_SIZE, Gtk.IconLookupFlags.FORCE_SIZE)
                except GLib.Error:
                    pb = None
        if pb is None:
            pb = _pixmap_to_pixbuf(p.get("IconPixmap"))
        if pb is not None:
            self.image.set_from_pixbuf(pb)
        else:
            self.image.set_from_icon_name("image-missing", Gtk.IconSize.MENU)
        tip = p.get("ToolTip")
        title = (tip[2] if tip and len(tip) > 2 and tip[2] else None) or p.get("Title")
        self.set_tooltip_text(title or None)
        menu_path = p.get("Menu")
        if menu_path and menu_path != "/" and menu_path != self.menu_path:
            self.menu_path = menu_path
            _retire_menu(self.menu)
            self.menu = DbusmenuGtk3.Menu.new(self.bus, menu_path)
        visible = not self._is_hidden()
        self.set_no_show_all(not visible)
        self.set_visible(visible)
        if visible:
            self.image.show()
            self.box.show()

    # --- Clics ------------------------------------------------------------
    def _call(self, method, event):
        self.conn.call(self.bus, self.path, ITEM_IFACE, method,
                       GLib.Variant("(ii)", (int(event.x_root), int(event.y_root))),
                       None, Gio.DBusCallFlags.NONE, -1, None, None, None)

    def on_click(self, event):
        # Como en macOS: si hay menú, cualquier clic lo abre.
        if event.button in (1, 3) and self.menu is not None:
            self.popup_menu(self.menu, event)
        elif event.button == 1:
            self._call("Activate", event)
        elif event.button == 2:
            self._call("SecondaryActivate", event)
        elif event.button == 3:
            self._call("ContextMenu", event)
        return True


class Tray(Gtk.Box):
    def __init__(self, cfg):
        super().__init__(spacing=0)
        self.hidden = cfg["tray"].get("hidden", [])
        self.icons = {}
        self.host = SniHost(self._added, self._removed)

    def _added(self, item_id):
        icon = TrayIcon(self.host.conn, item_id, self.hidden)
        self.icons[item_id] = icon
        self.pack_start(icon, False, False, 0)

    def _removed(self, item_id):
        icon = self.icons.pop(item_id, None)
        if icon is not None:
            icon.destroy_item()
