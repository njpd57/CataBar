"""Nombre de la app activa, en negrita, con su menú (Ocultar, Salir…)."""

from gi.repository import GLib, Gtk

from .. import env, names
from ..widgets import Item, menu_item, run


class AppName(Item):
    def __init__(self, cfg, backend):
        self.label = Gtk.Label(label="Escritorio")
        super().__init__(self.label, css_class="appname")
        self.cfg = cfg
        self.backend = backend
        self.window = None
        self.set_menu_factory(self._build)
        backend.connect_changed(self._on_active)

    def _on_active(self, window):
        self.window = None if names.is_desktop(window) else window
        self.label.set_text(names.display_name(window, self.cfg["names"]))

    def _build(self):
        m = Gtk.Menu()
        name = self.label.get_text()
        if self.window is None:
            m.append(menu_item("Abrir carpeta personal",
                               lambda: run(["thunar", GLib.get_home_dir()])))
            m.append(menu_item("Terminal", lambda: run("xfce4-terminal")))
            if not env.IS_WAYLAND:
                m.append(Gtk.SeparatorMenuItem())
                m.append(menu_item("Preferencias del escritorio…",
                                   lambda: run("xfdesktop-settings")))
            return m
        win = self.window
        info = names.app_info(win)
        if info is not None:
            m.append(menu_item(f"Nueva ventana de {name}",
                               lambda: info.launch([], None)))
            m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item(f"Ocultar {name}", lambda: self.backend.hide_app(win)))
        m.append(menu_item("Ocultar otras", lambda: self.backend.hide_others(win)))
        m.append(menu_item("Mostrar todo", self.backend.show_all))
        m.append(Gtk.SeparatorMenuItem())
        m.append(menu_item(f"Salir de {name}", lambda: self.backend.quit_app(win)))
        return m
