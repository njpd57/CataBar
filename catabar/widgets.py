"""Piezas reutilizables: el botón de la barra, la ventana desplegable,
lanzar programas y cargar iconos."""

import os
import shlex

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

ICON_SIZE = 16


def run(cmd):
    """Lanza un programa sin esperar a que termine."""
    argv = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
    try:
        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)
    except GLib.Error as e:
        print(f"catabar: no pude ejecutar {argv}: {e.message}")


def icon_image(name_or_path, size=ICON_SIZE):
    img = Gtk.Image()
    set_icon(img, name_or_path, size)
    return img


def set_icon(img, name_or_path, size=ICON_SIZE):
    if name_or_path and os.path.isabs(name_or_path):
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_size(name_or_path, size, size)
            img.set_from_pixbuf(pb)
            return
        except GLib.Error:
            pass
    img.set_from_icon_name(name_or_path or "image-missing", Gtk.IconSize.MENU)
    img.set_pixel_size(size)


def first_icon(*names):
    """El primer nombre de icono que exista en el tema."""
    theme = Gtk.IconTheme.get_default()
    for n in names:
        if n and theme.has_icon(n):
            return n
    return names[-1]


def confirm(title, text, ok_label):
    dlg = Gtk.MessageDialog(
        message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
        text=title)
    dlg.format_secondary_text(text)
    dlg.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    dlg.add_button(ok_label, Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    dlg.set_keep_above(True)
    dlg.set_position(Gtk.WindowPosition.CENTER)
    resp = dlg.run()
    dlg.destroy()
    return resp == Gtk.ResponseType.OK


class Item(Gtk.EventBox):
    """Elemento clicable de la barra (icono y/o texto) con resaltado."""

    # Separación horizontal (px) por tipo de elemento. En GTK3 un EventBox no
    # respeta `padding` de CSS, así que se aplica como margen del contenido.
    PADDING = {"logo": (12, 13), "appname": (9, 9), "menutitle": (9, 9),
               "clock": (9, 10)}
    DEFAULT_PADDING = (7, 7)

    def __init__(self, child=None, css_class=None):
        super().__init__()
        self.set_visible_window(True)
        self.get_style_context().add_class("item")
        if css_class:
            self.get_style_context().add_class(css_class)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK
                        | Gdk.EventMask.LEAVE_NOTIFY_MASK
                        | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.box = Gtk.Box(spacing=5)
        self.box.set_valign(Gtk.Align.CENTER)
        start, end = self.PADDING.get(css_class, self.DEFAULT_PADDING)
        self.box.set_margin_start(start)
        self.box.set_margin_end(end)
        self.add(self.box)
        if child is not None:
            self.box.pack_start(child, False, False, 0)
        self.connect("enter-notify-event", lambda *a: self._hover(True))
        self.connect("leave-notify-event", lambda *a: self._hover(False))
        self.connect("button-press-event", self._on_press)
        self._menu_factory = None

    def _hover(self, on):
        ctx = self.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("hover")

    def set_open(self, on):
        ctx = self.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("open")

    # --- Menú desplegable -------------------------------------------------
    def set_menu_factory(self, factory):
        """factory() devuelve un Gtk.Menu que se muestra al hacer clic."""
        self._menu_factory = factory

    def _on_press(self, _w, event):
        if event.type != Gdk.EventType.BUTTON_PRESS:
            return True
        if self._menu_factory and event.button in (1, 3):
            menu = self._menu_factory()
            if menu is not None:
                self.popup_menu(menu, event)
            return True
        return self.on_click(event)

    def on_click(self, event):
        return False

    def popup_menu(self, menu, event=None):
        Popup.close_current()
        if menu.get_attach_widget() is None:
            menu.attach_to_widget(self, None)
        menu.get_style_context().add_class("catamenu")
        self.set_open(True)
        handler = []

        def on_hide(*_a):
            self.set_open(False)
            for h in handler:
                menu.disconnect(h)
            handler.clear()

        handler.append(menu.connect("deactivate", on_hide))
        menu.show_all()
        # Item es un EventBox con ventana propia: popup_at_widget suma dos veces
        # su x en Wayland (el popup salía a 2×x). Se ancla a la ventana
        # principal con el rectángulo del botón en sus coordenadas.
        top = self.get_toplevel()
        xy = self.translate_coordinates(top, 0, 0)
        if top.get_window() is not None and xy is not None:
            rect = Gdk.Rectangle()
            rect.x, rect.y = xy
            rect.width = self.get_allocated_width()
            rect.height = self.get_allocated_height()
            menu.popup_at_rect(top.get_window(), rect, Gdk.Gravity.SOUTH_WEST,
                               Gdk.Gravity.NORTH_WEST, event)
        else:
            menu.popup_at_widget(self, Gdk.Gravity.SOUTH_WEST,
                                 Gdk.Gravity.NORTH_WEST, event)


def menu_item(label, callback=None, sensitive=True, bold=False):
    item = Gtk.MenuItem(label=label)
    if bold:
        item.get_child().set_markup(f"<b>{GLib.markup_escape_text(label)}</b>")
    item.set_sensitive(sensitive)
    if callback:
        item.connect("activate", lambda *_a: callback())
    return item


def header_item(label):
    """Texto gris no clicable, como los títulos de los menús de macOS."""
    item = Gtk.MenuItem(label=label)
    item.set_sensitive(False)
    item.get_style_context().add_class("header")
    return item


class Popup(Gtk.Window):
    """Ventana desplegable propia (para controles como sliders o calendario),
    que se cierra al hacer clic fuera o con Escape."""

    _current = None

    def __init__(self, anchor):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.anchor = anchor
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(False)
        self.get_style_context().add_class("catapopup")
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.content.get_style_context().add_class("catapopup-content")
        self.add(self.content)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("button-press-event", self._on_press)
        self.connect("key-press-event", self._on_key)
        # En Wayland el compositor cierra el popup al hacer clic fuera.
        self.connect("unmap-event", self._on_unmap)
        self._seat = None

    @classmethod
    def close_current(cls):
        if cls._current is not None:
            cls._current.close_popup()

    def toggle(self):
        if self.get_visible():
            self.close_popup()
        else:
            self.open_popup()

    def on_open(self):
        """Se llama justo antes de mostrarse, para refrescar el contenido."""

    def open_popup(self):
        from . import env
        Popup.close_current()
        self.on_open()
        self.content.show_all()
        Popup._current = self
        self.anchor.set_open(True)
        if env.IS_WAYLAND:
            self._open_wayland()
            return
        self.show()
        self._place()
        GLib.idle_add(self._grab)

    def _open_wayland(self):
        """xdg_popup anclado al botón: con layer-shell es la única forma de que
        se vea fuera de la barra (un Gtk.Popover queda recortado)."""
        top = self.anchor.get_toplevel()
        self.set_transient_for(top)
        self.set_type_hint(Gdk.WindowTypeHint.DROPDOWN_MENU)
        self.set_attached_to(self.anchor)
        _m, w = self.get_preferred_width()
        _m, h = self.get_preferred_height()
        self.resize(w, h)
        self.realize()
        ax, ay = self.anchor.translate_coordinates(top, 0, 0)
        alloc = self.anchor.get_allocation()
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = ax, ay, alloc.width, alloc.height
        self.get_window().move_to_rect(
            rect, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST,
            Gdk.AnchorHints.FLIP | Gdk.AnchorHints.SLIDE, 0, 1)
        self.show()
        self._grab()

    def _on_unmap(self, *_a):
        if Popup._current is self:
            self.close_popup()
        return False

    def _place(self):
        top = self.anchor.get_toplevel()
        _r, ox, oy = top.get_window().get_origin()
        ax, ay = self.anchor.translate_coordinates(top, 0, 0)
        alloc = self.anchor.get_allocation()
        _m, w = self.get_preferred_width()
        _m, h = self.get_preferred_height()
        mon = self.anchor.get_display().get_monitor_at_window(top.get_window())
        geo = mon.get_geometry()
        x = ox + ax
        x = max(geo.x + 4, min(x, geo.x + geo.width - w - 4))
        y = oy + ay + alloc.height + 1
        self.move(x, y)
        self.resize(w, h)

    def _grab(self):
        if not self.get_visible():
            return False
        seat = self.get_display().get_default_seat()
        status = seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL,
                           True, None, None, None, None)
        self._seat = seat if status == Gdk.GrabStatus.SUCCESS else None
        return False

    def close_popup(self):
        if self._seat is not None:
            self._seat.ungrab()
            self._seat = None
        if Popup._current is self:
            Popup._current = None
        self.hide()
        self.anchor.set_open(False)
        if Popup._current is self:
            Popup._current = None

    def _on_press(self, _w, event):
        wx, wy = self.get_window().get_origin()[1:]
        w, h = self.get_size()
        inside = (wx <= event.x_root < wx + w) and (wy <= event.y_root < wy + h)
        if not inside:
            self.close_popup()
            return True
        return False

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close_popup()
            return True
        return False
