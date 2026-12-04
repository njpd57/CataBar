"""La ventana de Quick Look.

Barra propia (CSD) como la de macOS: cerrar y pantalla completa a la
izquierda, el nombre al centro y "Abrir con <app>" a la derecha.

    Espacio, Esc     cierra
    ← →              archivo anterior / siguiente (de los elegidos o, si se
                     eligió uno solo, de su carpeta)
    ↑ ↓              desplaza el texto o el PDF
    Enter            abre con la app predeterminada
    F11              pantalla completa
"""

from gi.repository import Gdk, Gio, GLib, Gtk, Pango

from . import viewers

MIN_W, MIN_H = 420, 260
SCREEN_FRACTION = 0.85
HEADER_H = 46       # alto aproximado de la barra, para calcular el tamaño


class LookWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Vista rápida")
        self.set_name("catalook")
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(560, 360)

        header = Gtk.HeaderBar()
        header.set_show_close_button(False)
        header.get_style_context().add_class("look-header")
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.set_tooltip_text("Cerrar")
        close.connect("clicked", lambda *_: self.close_look())
        full = Gtk.Button.new_from_icon_name("view-fullscreen-symbolic", Gtk.IconSize.BUTTON)
        full.set_tooltip_text("Pantalla completa")
        full.connect("clicked", lambda *_: self.toggle_fullscreen())
        for b in (close, full):
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            header.pack_start(b)
        self.title = Gtk.Label()
        self.title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.title.set_max_width_chars(48)
        self.title.get_style_context().add_class("look-title")
        header.set_custom_title(self.title)
        self.open_btn = Gtk.Button()
        self.open_btn.set_can_focus(False)
        self.open_btn.get_style_context().add_class("look-open")
        self.open_btn.connect("clicked", lambda *_: self.open_current())
        header.pack_end(self.open_btn)
        self.set_titlebar(header)

        self.connect("key-press-event", self._key)
        self.connect("delete-event", lambda *_: self.close_look() or True)
        self.connect("window-state-event", self._state)

        self.files = []         # Gio.File
        self.index = 0
        self.siblings = False   # True si la lista es la carpeta del único elegido
        self.viewer = None
        self.info = None
        self.app_info = None
        self.fullscreen_on = False

    # --- API -------------------------------------------------------------

    def same(self, files):
        return self.get_visible() and len(files) == len(self.files) and all(
            a.equal(b) for a, b in zip(files, self.files))

    def show_files(self, files):
        self.files, self.index, self.siblings = list(files), 0, False
        self._display()
        self.show_all()
        self.present()

    def close_look(self):
        if self.fullscreen_on:
            self.unfullscreen()
        self._drop_viewer()
        self.hide()

    def toggle_fullscreen(self):
        if self.fullscreen_on:
            self.unfullscreen()
        else:
            self.fullscreen()

    def open_current(self):
        gfile = self.files[self.index]
        try:
            if self.app_info is not None:
                self.app_info.launch([gfile], None)
            else:
                Gio.AppInfo.launch_default_for_uri(gfile.get_uri(), None)
        except GLib.Error as e:
            print(f"catalook: no se pudo abrir {gfile.get_path()}: {e.message}")
            return
        self.close_look()

    # --- contenido -------------------------------------------------------

    def _drop_viewer(self):
        if self.viewer is not None:
            self.viewer.stop()
            self.remove(self.viewer)
            self.viewer.destroy()
            self.viewer = None

    def _display(self):
        self._drop_viewer()
        gfile = self.files[self.index]
        try:
            self.info = viewers.query(gfile)
        except GLib.Error as e:
            print(f"catalook: {e.message}")
            return
        self.viewer = viewers.make(gfile, self.info)
        self.add(self.viewer)
        self.viewer.show_all()

        name = self.info.get_display_name()
        if len(self.files) > 1 and not self.siblings:
            name = f"{name}  ({self.index + 1} de {len(self.files)})"
        self.title.set_text(name)
        self.set_title(name)

        ctype = self.info.get_content_type() or ""
        self.app_info = None
        if self.info.get_file_type() == Gio.FileType.DIRECTORY:
            # Las carpetas, con Thunar (la predeterminada puede ser Catfish).
            self.app_info = _desktop_app("thunar.desktop")
        if self.app_info is None:
            self.app_info = Gio.AppInfo.get_default_for_type(ctype, False)
        if self.app_info is not None:
            self.open_btn.set_label(f"Abrir con {self.app_info.get_display_name()}")
            self.open_btn.show()
        else:
            self.open_btn.hide()
        if not self.fullscreen_on:
            self._resize()

    def _resize(self):
        hint = self.viewer.size_hint() or (560, 360)
        display = Gdk.Display.get_default()
        win = self.get_window()
        mon = display.get_monitor_at_window(win) if win else display.get_primary_monitor()
        if mon is None:
            mon = display.get_monitor(0)
        area = mon.get_workarea()
        max_w = int(area.width * SCREEN_FRACTION)
        max_h = int(area.height * SCREEN_FRACTION) - HEADER_H
        w, h = hint
        k = min(1.0, max_w / w, max_h / h)     # se reduce sin deformar
        w, h = max(MIN_W, int(w * k)), max(MIN_H, int(h * k))
        self.resize(w, h + HEADER_H)

    # --- navegar ---------------------------------------------------------

    def _load_siblings(self):
        """Con un solo archivo elegido, ← → recorren su carpeta."""
        current = self.files[0]
        parent = current.get_parent()
        if parent is None:
            return
        try:
            infos = [i for i in parent.enumerate_children(
                "standard::name,standard::display-name,standard::type,standard::is-hidden",
                Gio.FileQueryInfoFlags.NONE, None) if not i.get_is_hidden()]
        except GLib.Error:
            return
        infos.sort(key=viewers.sort_key)
        files = [parent.get_child(i.get_name()) for i in infos]
        for n, f in enumerate(files):
            if f.equal(current):
                self.files, self.index, self.siblings = files, n, True
                return

    def _step(self, delta):
        if len(self.files) == 1 and not self.siblings:
            self._load_siblings()
        if len(self.files) < 2:
            return
        self.index = (self.index + delta) % len(self.files)
        self._display()

    def _scroll(self, delta):
        if isinstance(self.viewer, Gtk.ScrolledWindow):
            adj = self.viewer.get_vadjustment()
            adj.set_value(adj.get_value() + delta)

    def _key(self, _w, ev):
        k = ev.keyval
        if k in (Gdk.KEY_Escape, Gdk.KEY_space):
            if k == Gdk.KEY_Escape and self.fullscreen_on:
                self.unfullscreen()
            else:
                self.close_look()
        elif k == Gdk.KEY_Left:
            self._step(-1)
        elif k == Gdk.KEY_Right:
            self._step(1)
        elif k == Gdk.KEY_Up:
            self._scroll(-60)
        elif k == Gdk.KEY_Down:
            self._scroll(60)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.open_current()
        elif k == Gdk.KEY_F11:
            self.toggle_fullscreen()
        else:
            return False
        return True

    def _state(self, _w, ev):
        self.fullscreen_on = bool(ev.new_window_state & Gdk.WindowState.FULLSCREEN)
        return False


def _desktop_app(desktop_id):
    try:
        import gi
        gi.require_version("GioUnix", "2.0")
        from gi.repository import GioUnix
        return GioUnix.DesktopAppInfo.new(desktop_id)
    except (ImportError, ValueError):
        return Gio.DesktopAppInfo.new(desktop_id)
