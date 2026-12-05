"""«Cambiar fondo de escritorio…»: una ventana con los fondos disponibles,
como el panel Escritorio de Preferencias del Sistema.

Muestra ~/Pictures/Fondos (los de CataDesk), ~/Pictures y
/usr/share/backgrounds; «+» elige cualquier imagen. Al elegir uno se guarda en
xfconf con catabar.appearance.set_wallpaper(), que también avisa al supervisor
para que el escritorio lo vuelva a leer (vale en XFCE y en CataDesk).
"""

import os
import threading

from gi.repository import GdkPixbuf, GLib, Gtk, Pango

THUMB_W, THUMB_H = 160, 100
EXTS = (".jpg", ".jpeg", ".png", ".webp", ".jxl", ".avif")
FOLDERS = [
    ("Fondos de CataDesk", "~/Pictures/Fondos"),
    ("Imágenes", "~/Pictures"),
    ("Fondos del sistema", "/usr/share/backgrounds"),
]


def _images(folder, depth=1):
    out = []
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
    except OSError:
        return out
    for e in entries:
        if e.name.startswith("."):
            continue
        if e.is_file() and e.name.lower().endswith(EXTS):
            out.append(e.path)
        elif e.is_dir() and depth > 0:
            out.extend(_images(e.path, depth - 1))
    return out


class WallpaperWindow(Gtk.Window):
    def __init__(self, current=None, on_set=None):
        super().__init__(title="Escritorio y salvapantallas")
        self.on_set = on_set
        self.current = current
        self.closed = False
        self.connect("destroy", lambda *_: setattr(self, "closed", True))
        self.set_default_size(720, 520)
        self.set_position(Gtk.WindowPosition.CENTER)
        hb = Gtk.HeaderBar(title="Escritorio y salvapantallas", show_close_button=True)
        add = Gtk.Button.new_from_icon_name("list-add-symbolic", Gtk.IconSize.BUTTON)
        add.set_tooltip_text("Elegir otra imagen…")
        add.connect("clicked", self._choose)
        hb.pack_start(add)
        self.set_titlebar(hb)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=16)
        self.preview = Gtk.Image()
        self.name = Gtk.Label(xalign=0)
        self.name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        top = Gtk.Box(spacing=16)
        top.pack_start(self.preview, False, False, 0)
        top.pack_start(self.name, True, True, 0)
        box.pack_start(top, False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 6)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        seen = set()
        for title, folder in FOLDERS:
            paths = [p for p in _images(os.path.expanduser(folder)) if p not in seen]
            seen.update(paths)
            if not paths:
                continue
            lbl = Gtk.Label(xalign=0)
            lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
            inner.pack_start(lbl, False, False, 4)
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, homogeneous=True,
                               column_spacing=8, row_spacing=8, max_children_per_line=8)
            flow.connect("child-activated", self._activated)
            for p in paths:
                img = Gtk.Image()
                img.set_size_request(THUMB_W, THUMB_H)
                child = Gtk.FlowBoxChild()
                child.add(img)
                child.path = p
                child.set_tooltip_text(os.path.basename(p))
                flow.add(child)
                if p == current:
                    flow.select_child(child)
            inner.pack_start(flow, False, False, 0)
            jobs = [(c.get_child(), c.path) for c in flow.get_children()]
            threading.Thread(target=self._load_thumbs, args=(jobs,), daemon=True).start()
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.add(inner)
        box.pack_start(sw, True, True, 0)
        self.add(box)
        self._show_current()

    def _load_thumbs(self, jobs):
        """En un hilo: solo decodifica. GTK se toca en el hilo principal, y la
        ventana puede haberse cerrado mientras tanto."""
        for img, path in jobs:
            if self.closed:
                return
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, THUMB_W, THUMB_H, True)
            except GLib.Error:
                continue
            GLib.idle_add(self._set_thumb, img, pb)

    def _set_thumb(self, img, pb):
        if not self.closed:
            img.set_from_pixbuf(pb)
        return False

    def _show_current(self):
        if not self.current or not os.path.exists(self.current):
            self.name.set_text("")
            return
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(self.current, 192, 120, True)
            self.preview.set_from_pixbuf(pb)
        except GLib.Error:
            pass
        self.name.set_markup(f"<b>{GLib.markup_escape_text(os.path.basename(self.current))}</b>\n"
                             f"<small>{GLib.markup_escape_text(os.path.dirname(self.current))}</small>")

    def _activated(self, _flow, child):
        self.set_wallpaper(child.path)

    def _choose(self, _btn):
        dlg = Gtk.FileChooserNative.new("Elegir fondo", self, Gtk.FileChooserAction.OPEN,
                                        "Elegir", "Cancelar")
        filt = Gtk.FileFilter()
        filt.set_name("Imágenes")
        filt.add_pixbuf_formats()
        dlg.add_filter(filt)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            self.set_wallpaper(dlg.get_filename())
        dlg.destroy()

    def set_wallpaper(self, path):
        try:
            from catabar.appearance import set_wallpaper
            set_wallpaper(path)
        except ImportError as e:
            print(f"catadesktop: no puedo guardar el fondo: {e}")
        self.current = path
        self._show_current()
        if self.on_set is not None:
            self.on_set(path)
