"""Menú global (Archivo, Editar, Ver…) de la ventana activa.

Dos fuentes, en este orden:
1. GMenuModel exportado por la app (GtkApplication o appmenu-gtk-module),
   anunciado en propiedades X _GTK_* de la ventana.
2. dbusmenu registrado en com.canonical.AppMenu.Registrar (Qt, LibreOffice…).
3. En CataDesk, para las ventanas Wayland nativas: el dbusmenu que la app le
   anunció a KWin (appmenu-gtk-module en GTK3), visto por helpers/appmenu-watch
   (services/wlmenus.py).
Si no hay ninguna (Chrome, Firefox, Electron), no se muestra nada.
"""

import gi

gi.require_version("Dbusmenu", "0.4")
gi.require_version("DbusmenuGtk3", "0.4")
from gi.repository import Dbusmenu, DbusmenuGtk3, Gio, GLib, Gtk  # noqa: E402,F401

from .. import names, x11  # noqa: E402
from . import emulated_menu  # noqa: E402
from ..widgets import Item  # noqa: E402

GTK_PROPS = ["_GTK_UNIQUE_BUS_NAME", "_GTK_MENUBAR_OBJECT_PATH",
             "_GTK_APPLICATION_OBJECT_PATH", "_GTK_WINDOW_OBJECT_PATH",
             "_UNITY_OBJECT_PATH"]
ACTION_PREFIXES = {"app": "_GTK_APPLICATION_OBJECT_PATH",
                   "win": "_GTK_WINDOW_OBJECT_PATH",
                   "unity": "_UNITY_OBJECT_PATH"}


def _clean_label(label):
    # Quitar los mnemónicos (_Archivo → Archivo, __ → _).
    return label.replace("__", "\0").replace("_", "").replace("\0", "_")


class MenuButton(Item):
    def __init__(self, label, menu_factory):
        super().__init__(Gtk.Label(label=_clean_label(label)), css_class="menutitle")
        self.set_menu_factory(menu_factory)


# Los DbusmenuGtk3.Menu nunca se liberan: libdbusmenu-gtk3 no desconecta las
# señales de su Client, y cuando la app sale del bus (o cambia su layout)
# llama a root_changed() sobre el menú ya liberado: segfault de toda la barra.
# Mismo problema que en right/tray.py. Se guardan por (servicio, ruta).
_DBUSMENUS = {}


class GlobalMenu(Gtk.Box):
    def __init__(self, cfg, backend, registrar, wl_menus=None):
        super().__init__(spacing=0)
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.registrar = registrar
        self.wl_menus = wl_menus
        self.xid = None
        self.uuid = None
        self._window = None
        self._token = 0
        self._model = None
        self._model_handlers = []
        self._dm = None
        self._dm_sig = None
        registrar.connect_changed(self._on_registrar)
        if wl_menus is not None:
            wl_menus.connect_changed(self._on_wl_menu)
        backend.connect_changed(self._on_active)

    # --- Cambio de ventana -----------------------------------------------
    def _on_active(self, window):
        self._token += 1
        token = self._token
        self._clear()
        self.uuid = None
        self._window = window
        if window is None or names.is_desktop(window):
            self.xid = None
            return
        if not window.xid:
            # Wayland nativa: sin propiedades X; el menú lo cuenta KWin.
            self.xid = None
            self.uuid = getattr(window, "id", None)
            self._try_wayland()
            return
        self.xid = window.xid
        x11.read_string_props(self.xid, GTK_PROPS,
                              lambda props: self._got_props(token, props))

    def _on_registrar(self, xid):
        if xid == self.xid and self._model is None:
            self._clear()
            self._try_dbusmenu()

    def _got_props(self, token, props):
        if token != self._token:
            return  # la ventana activa ya cambió
        bus = props.get("_GTK_UNIQUE_BUS_NAME")
        menubar = props.get("_GTK_MENUBAR_OBJECT_PATH")
        if bus and menubar:
            self._load_gmenu(bus, menubar, props)
        else:
            self._try_dbusmenu()

    def _clear(self):
        for child in self.get_children():
            self.remove(child)
            child.destroy()
        for model, h in self._model_handlers:
            model.disconnect(h)
        self._model_handlers.clear()
        self._model = None
        self._dm = None
        self._dm_sig = None
        for prefix in ACTION_PREFIXES:
            self.insert_action_group(prefix, None)

    # --- GMenuModel -------------------------------------------------------
    def _load_gmenu(self, bus, menubar, props):
        for prefix, prop in ACTION_PREFIXES.items():
            path = props.get(prop)
            if path:
                self.insert_action_group(prefix, Gio.DBusActionGroup.get(self.conn, bus, path))
        self._model = Gio.DBusMenuModel.get(self.conn, bus, menubar)
        self._watch_model(self._model)
        self._rebuild_gmenu()

    def _watch_model(self, model):
        h = model.connect("items-changed", lambda *_a: GLib.idle_add(self._rebuild_once))
        self._model_handlers.append((model, h))

    def _rebuild_once(self):
        if self._model is not None:
            self._rebuild_gmenu()
        return False

    def _top_items(self, model, out, depth=0):
        for i in range(model.get_n_items()):
            section = model.get_item_link(i, Gio.MENU_LINK_SECTION)
            if section is not None and depth < 3:
                if not any(m is section for m, _h in self._model_handlers):
                    self._watch_model(section)
                self._top_items(section, out, depth + 1)
                continue
            label = model.get_item_attribute_value(i, Gio.MENU_ATTRIBUTE_LABEL,
                                                   GLib.VariantType("s"))
            sub = model.get_item_link(i, Gio.MENU_LINK_SUBMENU)
            if label is not None and sub is not None:
                out.append((label.unpack(), sub))

    def _rebuild_gmenu(self):
        for child in self.get_children():
            self.remove(child)
            child.destroy()
        tops = []
        self._top_items(self._model, tops)
        for label, sub in tops:
            # Se crea el menú de antemano para que el modelo remoto ya esté
            # cargado cuando el usuario haga clic.
            menu = Gtk.Menu.new_from_model(sub)
            btn = MenuButton(label, lambda m=menu: m)
            menu.attach_to_widget(btn, None)
            self.pack_start(btn, False, False, 0)
        self.show_all()

    # --- dbusmenu (registrar o KWin) --------------------------------------
    def _on_wl_menu(self, uuid):
        if self.uuid and uuid == self.uuid.strip("{}"):
            self._clear()
            self._try_wayland()

    def _try_wayland(self):
        found = self.wl_menus.lookup(self.uuid) if self.wl_menus and self.uuid else None
        if found:
            self._show_dbusmenu(*found)
        else:
            self._try_emulated()

    def _try_dbusmenu(self):
        found = self.registrar.lookup(self.xid) if self.xid else None
        if found:
            self._show_dbusmenu(*found)
        else:
            self._try_emulated()

    def _try_emulated(self):
        spec = emulated_menu.spec_for(self._window)
        if spec is None or not emulated_menu.available():
            return
        for title, items in spec:
            self.pack_start(MenuButton(title, lambda i=items: emulated_menu.build_menu(i)),
                            False, False, 0)
        self.show_all()

    def _show_dbusmenu(self, service, path):
        # Los Menu nunca se liberan (ver _DBUSMENUS): se reutiliza el de la
        # misma app en vez de crear uno nuevo en cada cambio de ventana.
        key = (service, path)
        self._dm = _DBUSMENUS.get(key)
        if self._dm is None:
            self._dm = _DBUSMENUS[key] = DbusmenuGtk3.Menu.new(service, path)
            client = self._dm.get_client()
            client.connect("layout-updated", lambda *_a: self._rebuild_dbusmenu(client))
            client.connect("root-changed", lambda *_a: self._rebuild_dbusmenu(client))
        self._dm_sig = None
        self._rebuild_dbusmenu(self._dm.get_client())

    def _rebuild_dbusmenu(self, client):
        if self._dm is None or self._dm.get_client() is not client:
            return
        root = client.get_root()
        tops = self._dbus_tops(root)
        # Las apps mandan LayoutUpdated a cada rato (xfce4-terminal, cuatro
        # veces al abrir un menú). Si arriba no cambió nada, no se tocan los
        # botones: rehacerlos destruía el botón del menú abierto y quedaba
        # una burbuja vacía.
        sig = [(n.get_id(), label) for n, label in tops]
        if sig == self._dm_sig and self.get_children():
            return
        self._dm_sig = sig
        for child in self.get_children():
            self.remove(child)
            child.destroy()
        if not tops:
            # La app anuncia un menú vacío (Firefox): usar el emulado si hay.
            self._try_emulated()
            return
        for node, label in tops:
            btn = MenuButton(label, None)
            btn.set_menu_factory(lambda b=btn, i=node.get_id(): self._dbus_open(client, i, b))
            self.pack_start(btn, False, False, 0)
        self.show_all()

    @staticmethod
    def _dbus_tops(root):
        if root is None:
            return []
        tops = []
        for node in root.get_children():
            if not node.property_get_bool("visible") and node.property_exist("visible"):
                continue
            # Sin etiqueta propia libdbusmenu devuelve «Label Empty»; y arriba
            # solo van menús (appmenu-gtk-module exporta también un ítem suelto
            # sin nada en Thunar).
            if not node.property_exist("label"):
                continue
            label = node.property_get("label") or ""
            if not label or (node.property_get("children-display") != "submenu"
                             and not node.get_children()):
                continue
            tops.append((node, label))
        return tops

    def _dbus_open(self, client, node_id, btn):
        """Pide el submenú a la app y lo abre cuando ya tiene ítems.

        Muchas apps (xfce4-terminal) llenan el menú de forma asíncrona tras
        AboutToShow: abrirlo de inmediato mostraba un menú vacío."""
        root = client.get_root()
        node = root.find_id(node_id) if root is not None else None
        if node is None:
            return None
        menu = client.menuitem_get_submenu(node)
        if menu is not None and menu.get_children():
            self._dbus_prepare(menu)
            node.send_about_to_show(None, None)   # refresca para la próxima vez
            return menu
        tries = [0]

        def poll():
            m = client.menuitem_get_submenu(node)
            tries[0] += 1
            if m is not None and m.get_children():
                self._dbus_prepare(m)
                btn.popup_menu(m)
                return False
            return tries[0] < 25   # ~0,5 s

        node.send_about_to_show(None, None)
        GLib.timeout_add(20, poll)
        return None

    @staticmethod
    def _dbus_prepare(menu):
        if menu.get_attach_widget() is not None:
            menu.detach()
