"""El panel de ⌘⇧5: elegir qué capturar y las opciones.

Barra layer-shell (capa OVERLAY, teclado exclusivo) centrada abajo, sobre el
dock, como en macOS:

    ✕ | pantalla · ventana · área | Opciones ▾   Capturar

No tiene la grabación de video de macOS. Opciones guarda en
~/.config/catashot/settings.json dónde se guarda, el temporizador y si se
muestra la miniatura flotante. Esc cierra, Enter captura.
"""

import cairo
from gi.repository import Gdk, Gtk, GtkLayerShell

from . import settings

BOTTOM = 110        # sobre el dock
MODES = [("screen", "Capturar toda la pantalla"),
         ("window", "Capturar la ventana seleccionada"),
         ("area", "Capturar la parte seleccionada")]


def _icon(mode):
    """Iconos dibujados con cairo: pantalla, ventana y área punteada."""
    da = Gtk.DrawingArea()
    da.set_size_request(30, 22)

    def draw(w, cr):
        color = w.get_style_context().get_color(w.get_state_flags())
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.set_line_width(1.4)
        if mode == "screen":
            cr.rectangle(3.5, 3.5, 23, 15)
            cr.stroke()
            cr.rectangle(6, 6, 18, 10)
            cr.fill()
        elif mode == "window":
            cr.rectangle(3.5, 3.5, 23, 15)
            cr.stroke()
            cr.rectangle(8, 7, 14, 8)
            cr.fill()
        else:
            cr.set_dash([2.5, 2])
            cr.rectangle(3.5, 3.5, 23, 15)
            cr.stroke()
            cr.set_dash([])
            cr.rectangle(9.5, 7.5, 11, 7)
            cr.stroke()
        return True

    da.connect("draw", draw)
    return da


class Panel(Gtk.Window):
    def __init__(self, on_capture):
        super().__init__(title="Captura de pantalla")
        self.on_capture = on_capture        # on_capture(mode, timer)
        self.set_name("catashot-panel")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catashot-panel")
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, BOTTOM)
        GtkLayerShell.set_exclusive_zone(self, -1)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        self.connect("key-press-event", self._key)

        self.prefs = settings.load()
        self.mode = self.prefs.get("mode", "area")

        box = Gtk.Box(spacing=2)
        box.get_style_context().add_class("shot-panel")

        close = Gtk.Button(label="✕")
        close.get_style_context().add_class("shot-close")
        close.set_tooltip_text("Cerrar")
        close.connect("clicked", lambda *_: self.close_panel())
        box.pack_start(close, False, False, 0)
        box.pack_start(self._sep(), False, False, 4)

        group = None
        for mode, tip in MODES:
            b = Gtk.RadioButton.new_from_widget(group)
            group = group or b
            b.set_mode(False)       # botón, no círculo
            b.get_style_context().add_class("shot-mode")
            b.set_tooltip_text(tip)
            b.add(_icon(mode))
            b.set_active(mode == self.mode)
            b.connect("toggled", self._mode_toggled, mode)
            box.pack_start(b, False, False, 0)

        box.pack_start(self._sep(), False, False, 4)

        self.options = Gtk.Button(label="Opciones ▾")
        self.options.get_style_context().add_class("shot-options")
        self.options.connect("clicked", self._show_menu)
        box.pack_start(self.options, False, False, 0)

        capture = Gtk.Button(label="Capturar")
        capture.get_style_context().add_class("shot-capture")
        capture.connect("clicked", lambda *_: self._capture())
        box.pack_start(capture, False, False, 4)

        self.add(box)
        self.connect("draw", self._clear)

    def _sep(self):
        s = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        s.get_style_context().add_class("shot-sep")
        return s

    def _clear(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return False

    def open_panel(self):
        self.prefs = settings.load()
        self.show_all()
        self.present()

    def close_panel(self):
        self.hide()

    def _mode_toggled(self, button, mode):
        if button.get_active():
            self.mode = mode
            self.prefs["mode"] = mode
            settings.save(self.prefs)

    def _capture(self):
        self.hide()
        self.on_capture(self.mode, self.prefs["timer"])

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.close_panel()
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._capture()
            return True
        return False

    # --- Opciones --------------------------------------------------------

    def _show_menu(self, button):
        menu = Gtk.Menu()
        menu.set_name("catashot-menu")

        def header(text):
            item = Gtk.MenuItem(label=text)
            item.set_sensitive(False)
            menu.append(item)

        header("Guardar en")
        group = None
        for key, (label, _special) in settings.PLACES.items():
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = group or item
            item.set_active(self.prefs["save_to"] == key)
            item.connect("toggled", self._set, "save_to", key)
            menu.append(item)

        menu.append(Gtk.SeparatorMenuItem())
        header("Temporizador")
        group = None
        for secs, label in settings.TIMERS.items():
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = group or item
            item.set_active(self.prefs["timer"] == secs)
            item.connect("toggled", self._set, "timer", secs)
            menu.append(item)

        menu.append(Gtk.SeparatorMenuItem())
        header("Opciones")
        thumb = Gtk.CheckMenuItem(label="Mostrar miniatura flotante")
        thumb.set_active(self.prefs["thumbnail"])
        thumb.connect("toggled", lambda i: self._set(i, "thumbnail", i.get_active(),
                                                     force=True))
        menu.append(thumb)

        menu.show_all()
        menu.attach_to_widget(button, None)
        menu.popup_at_widget(button, Gdk.Gravity.NORTH_WEST, Gdk.Gravity.SOUTH_WEST, None)

    def _set(self, item, key, value, force=False):
        if force or item.get_active():
            self.prefs[key] = value
            settings.save(self.prefs)
