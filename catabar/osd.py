"""Aviso flotante de volumen y brillo, como el cuadrado de macOS Catalina."""

import cairo
from gi.repository import GLib, Gtk

from .widgets import icon_image, set_icon

SEGMENTS = 16


class Osd(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.set_name("cataosd")
        self.set_decorated(False)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        import gi
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catabar-osd")
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, 140)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.get_style_context().add_class("osd-box")
        box.set_size_request(200, 200)
        self.icon = icon_image("audio-volume-high-symbolic", 72)
        self.icon.set_vexpand(True)
        box.pack_start(self.icon, True, True, 0)
        self.bar = Gtk.DrawingArea()
        self.bar.set_size_request(161, 8)
        self.bar.set_halign(Gtk.Align.CENTER)
        self.bar.connect("draw", self._draw_bar)
        box.pack_start(self.bar, False, False, 0)
        self.add(box)
        self.level = 0.0
        self._timeout = None
        # Que no reciba clics: el aviso no debe estorbar.
        self.connect("realize", lambda *_a: self.input_shape_combine_region(cairo.Region()))

    def _draw_bar(self, area, cr):
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        gap = 1
        seg_w = (w - gap * (SEGMENTS - 1)) / SEGMENTS
        lit = round(self.level * SEGMENTS)
        for i in range(SEGMENTS):
            if i < lit:
                cr.set_source_rgba(0.12, 0.12, 0.12, 0.85)
            else:
                cr.set_source_rgba(0.12, 0.12, 0.12, 0.18)
            cr.rectangle(i * (seg_w + gap), 0, seg_w, h)
            cr.fill()
        return False

    def show_level(self, icon_name, level):
        set_icon(self.icon, icon_name, 72)
        self.level = max(0.0, min(1.0, level))
        self.bar.queue_draw()
        self.show_all()
        if self._timeout:
            GLib.source_remove(self._timeout)
        self._timeout = GLib.timeout_add(1500, self._hide)

    def _hide(self):
        self._timeout = None
        self.hide()
        return False
