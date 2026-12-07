"""Apariencia: modo claro / oscuro."""

from gi.repository import Gtk

from catabar import appearance

from .common import page, row


def build():
    box = page()
    sw = Gtk.Switch()
    sw.set_active(appearance.is_dark())
    state = {"busy": False}

    def toggled(s, _p):
        if not state["busy"]:
            appearance.set_dark(s.get_active())

    def external(dark):             # cambió desde la manzana
        state["busy"] = True
        sw.set_active(dark)
        state["busy"] = False

    sw.connect("notify::active", toggled)
    appearance.watch(external)
    box.pack_start(row("Modo oscuro", sw,
                       "Cambia la barra, el dock, el Launchpad y las ventanas a la vez."),
                   False, False, 0)
    return box
