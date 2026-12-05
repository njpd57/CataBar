"""La ventana de la barra, translúcida y con espacio reservado arriba.

- X11 (XFCE): ventana tipo DOCK con _NET_WM_STRUT.
- Wayland (CataDesk/KWin): superficie layer-shell anclada arriba con zona exclusiva.
"""

from gi.repository import Gdk, GLib, Gtk

from . import env
from .wallpaper import Backdrop
from .left.app_name import AppName
from .left.global_menu import GlobalMenu
from .left.logo_menu import LogoMenu
from .right.battery import Battery
from .right.bluetooth import Bluetooth
from .right.clock import Clock
from .right.tray import Tray
from .right.volume import Volume
from .right.wifi import Wifi
from .services.appmenu import Registrar


def make_backend():
    if env.IS_WAYLAND:
        from .backends.kwin import KWinBackend
        return KWinBackend()
    from .backends.wnck import WnckBackend
    return WnckBackend()


class Bar(Gtk.ApplicationWindow):
    def __init__(self, app, cfg):
        super().__init__(application=app, title="CataBar")
        self.cfg = cfg
        self.height = int(cfg["bar"]["height"])
        self.set_name("catabar")
        self.set_decorated(False)
        self.set_resizable(False)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
        # Desenfoque "falso": se pinta el fondo desenfocado y el CSS pone encima
        # su capa translúcida (ver catabar/wallpaper.py).
        self.backdrop = Backdrop()
        self.connect("draw", self._draw_backdrop)
        # Al cambiar de modo puede cambiar el fondo de pantalla.
        from . import appearance
        appearance.watch(self._on_appearance)
        GLib.timeout_add_seconds(3, self._export_lockscreen)

        if env.IS_WAYLAND:
            self._init_layer_shell()
        else:
            self._init_x11()

        self.backend = make_backend()
        registrar = Registrar()
        wl_menus = None
        if env.IS_WAYLAND:
            from .services.wlmenus import WaylandMenus
            wl_menus = WaylandMenus()

        layout = Gtk.Box()
        layout.get_style_context().add_class("layout")
        left = Gtk.Box()
        right = Gtk.Box()
        left.pack_start(LogoMenu(cfg, self.backend), False, False, 0)
        left.pack_start(AppName(cfg, self.backend), False, False, 0)
        left.pack_start(GlobalMenu(cfg, self.backend, registrar, wl_menus), False, False, 0)
        self.volume = Volume(cfg)
        widgets = [Tray(cfg), Bluetooth(cfg), Wifi(cfg), self.volume, Battery(cfg), Clock(cfg)]
        if env.IS_WAYLAND:
            # Spotlight (cataspot) solo existe en CataDesk.
            from .right.spotlight import NotificationCenter, Spotlight
            widgets += [Spotlight(cfg), NotificationCenter(cfg)]
        for widget in widgets:
            right.pack_start(widget, False, False, 0)
        layout.pack_start(left, False, False, 0)
        layout.pack_end(right, False, False, 0)
        self.add(layout)

        # Solo para pruebas automáticas: abrir un menú o panel sin mouse.
        debug = __import__("os").environ.get("CATABAR_DEBUG_OPEN")
        if debug == "volume":
            GLib.timeout_add(2500, lambda: self.volume.popup.open_popup() and False)
        elif debug == "logo":
            GLib.timeout_add(2500, lambda: left.get_children()[0].popup_menu(
                left.get_children()[0]._menu_factory()) and False)

        if env.IS_WAYLAND:
            # El selector ⌘Tab (kwin/catadesk-switcher) lee de aquí el nombre de
            # la app de cada ventana: KWin solo le da el título.
            self.backend.connect_windows(self._write_app_names)
            # En CataDesk las teclas de volumen y brillo llegan por el bridge de KWin.
            from .keys import MediaKeys
            self.keys = MediaKeys(self.volume)
            self.backend.connect_key(self.keys.handle)
            # En pantalla completa, la barra y los semáforos bajan con el mouse.
            from .fullscreen import FullscreenReveal
            self.fullscreen = FullscreenReveal(self, self.backend)

    def _write_app_names(self, wins, _active):
        import json
        import os
        from . import names
        data = {w.id.strip("{}").lower(): names.display_name(w, self.cfg["names"]) for w in wins}
        cache = os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
        path = os.path.join(cache, "catadesk", "app-names.json")
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(path + ".tmp", path)
        except OSError:
            pass

    def _on_appearance(self, _dark):
        self.backdrop.invalidate()
        self.queue_draw()
        GLib.timeout_add_seconds(1, self._export_lockscreen)

    def _export_lockscreen(self):
        """Fondo de la pantalla de bloqueo y del login (ver catabar/wallpaper.py)."""
        from .wallpaper import export_lockscreen
        mon = Gdk.Display.get_default().get_primary_monitor() or \
            Gdk.Display.get_default().get_monitor(0)
        if mon is not None:
            g = mon.get_geometry()
            scale = mon.get_scale_factor()
            export_lockscreen(g.width * scale, g.height * scale)
        return False

    def _draw_backdrop(self, _w, cr):
        alloc = self.get_allocation()
        self.backdrop.paint(cr, self, 0, 0, alloc.width, alloc.height, (0, 0))
        return False

    # --- Wayland ------------------------------------------------------------
    def _init_layer_shell(self):
        import gi
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_namespace(self, "catabar")
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.LEFT,
                     GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.auto_exclusive_zone_enable(self)
        self.set_size_request(-1, self.height)

    # --- X11 ------------------------------------------------------------------
    def _init_x11(self):
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.stick()
        self.connect("realize", lambda *_a: self.place())
        self.connect("map-event", lambda *_a: self._apply_strut())
        display = Gdk.Display.get_default()
        display.connect("monitor-added", lambda *_a: self.place())
        display.connect("monitor-removed", lambda *_a: self.place())
        self.get_screen().connect("size-changed", lambda *_a: self.place())

    def _geometry(self):
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        return mon.get_geometry()

    def place(self):
        g = self._geometry()
        self.set_size_request(g.width, self.height)
        self.resize(g.width, self.height)
        self.move(g.x, g.y)
        if self.get_mapped():
            self._apply_strut()

    def _apply_strut(self):
        from . import x11
        g = self._geometry()
        gdk_win = self.get_window()
        if gdk_win is None:
            return False
        xid = gdk_win.get_xid()
        GLib.idle_add(lambda: x11.set_strut(xid, g.y + self.height, g.x,
                                            g.x + g.width - 1) and False)
        return False
