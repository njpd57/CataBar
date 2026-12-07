"""Piezas comunes de los paneles."""

from gi.repository import Gtk


def page():
    """Caja vertical con el margen común de todos los paneles."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    box.set_border_width(24)
    box.set_valign(Gtk.Align.START)
    return box


def row(label, widget, hint=None):
    """Fila «etiqueta ........ control»."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    lab = Gtk.Label(label=label, xalign=0)
    text.pack_start(lab, False, False, 0)
    if hint:
        h = Gtk.Label(label=hint, xalign=0)
        h.get_style_context().add_class("prefs-hint")
        text.pack_start(h, False, False, 0)
    box.pack_start(text, True, True, 0)
    widget.set_valign(Gtk.Align.CENTER)
    box.pack_end(widget, False, False, 0)
    return box
