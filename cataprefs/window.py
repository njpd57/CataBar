"""Ventana de Preferencias del Sistema: cuadrícula de iconos y un panel por categoría."""

from gi.repository import Gtk

from .panels import PANELS


class PrefsWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Preferencias del Sistema")
        self.set_name("cataprefs")
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(640, 420)
        self.set_resizable(False)

        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("Preferencias del Sistema")
        self.back = Gtk.Button.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.BUTTON)
        self.back.set_tooltip_text("Mostrar todo")
        self.back.connect("clicked", lambda *_: self.show_panel(None))
        header.pack_start(self.back)
        self.set_titlebar(header)
        self.header = header

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.add(self.stack)
        self.stack.add_named(self._grid(), "grid")
        self._built = {}
        self.show_all()
        self.show_panel(None)

    def _grid(self):
        flow = Gtk.FlowBox()
        flow.set_valign(Gtk.Align.START)
        flow.set_max_children_per_line(4)
        flow.set_min_children_per_line(4)
        flow.set_homogeneous(True)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_activate_on_single_click(True)
        flow.get_style_context().add_class("prefs-grid")
        for pid, title, icon, _build in PANELS:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG), False, False, 0)
            box.pack_start(Gtk.Label(label=title), False, False, 0)
            box.get_style_context().add_class("prefs-icon")
            box.pid = pid
            flow.add(box)
        flow.connect("child-activated", lambda _f, child: self.show_panel(child.get_child().pid))
        return flow

    def show_panel(self, pid):
        entry = next((p for p in PANELS if p[0] == pid), None)
        if entry is None:
            self.stack.set_visible_child_name("grid")
            self.back.hide()
            self.header.set_title("Preferencias del Sistema")
            return
        pid, title, _icon, build = entry
        if pid not in self._built:
            page = build()
            page.show_all()
            self.stack.add_named(page, pid)
            self._built[pid] = page
        self.stack.set_visible_child_name(pid)
        self.back.show()
        self.header.set_title(title)
