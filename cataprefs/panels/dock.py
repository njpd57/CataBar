"""Dock: ocultación automática y carpetas (pilas)."""

import os

from gi.repository import Gtk

from catadock import settings

from .common import page, row


def build():
    box = page()
    prefs = settings.load()

    sw = Gtk.Switch()
    sw.set_active(bool(prefs.get("autohide")))

    def autohide(s, _p):
        data = settings.load()          # relee: el dock pudo cambiar `stacks`
        if bool(data.get("autohide")) != s.get_active():
            data["autohide"] = s.get_active()
            settings.save(data)

    sw.connect("notify::active", autohide)
    box.pack_start(row("Ocultar y mostrar el dock automáticamente", sw), False, False, 0)

    title = Gtk.Label(label="Carpetas en el dock (pilas)", xalign=0)
    box.pack_start(title, False, False, 0)
    store = Gtk.ListStore(str)
    for f in prefs.get("stacks", []):
        store.append([f])
    view = Gtk.TreeView(model=store)
    view.set_headers_visible(False)
    view.append_column(Gtk.TreeViewColumn("Carpeta", Gtk.CellRendererText(), text=0))
    scroll = Gtk.ScrolledWindow()
    scroll.set_min_content_height(120)
    scroll.set_shadow_type(Gtk.ShadowType.IN)
    scroll.add(view)
    box.pack_start(scroll, True, True, 0)

    def save_stacks():
        data = settings.load()
        data["stacks"] = [r[0] for r in store]
        settings.save(data)

    def add(_b):
        dlg = Gtk.FileChooserNative.new("Añadir carpeta", box.get_toplevel(),
                                        Gtk.FileChooserAction.SELECT_FOLDER, "Añadir", "Cancelar")
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            path = dlg.get_filename()
            if path and path not in [r[0] for r in store]:
                store.append([path])
                save_stacks()

    def remove(_b):
        model, it = view.get_selection().get_selected()
        if it is not None:
            model.remove(it)
            save_stacks()

    buttons = Gtk.Box(spacing=6)
    for label, cb in (("Añadir…", add), ("Quitar", remove)):
        b = Gtk.Button(label=label)
        b.connect("clicked", cb)
        buttons.pack_start(b, False, False, 0)
    box.pack_start(buttons, False, False, 0)
    return box
