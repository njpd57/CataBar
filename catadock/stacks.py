"""Pilas: una carpeta en el dock (por defecto Descargas), como en macOS.

El icono muestra el archivo más reciente sobre el de la carpeta. Al hacer clic
se abre una lista con los archivos más nuevos primero; al elegir uno se abre
con su app. Al final, "Abrir en Finder" abre la carpeta en el gestor de archivos.
"""

import os

from gi.repository import Gdk, Gio, GLib, Gtk, Pango

MAX_ITEMS = 20


def recent_files(folder):
    """Archivos visibles de la carpeta, del más nuevo al más viejo."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    out = []
    for name in names:
        if name.startswith(".") or name.endswith((".part", ".crdownload", ".tmp")):
            continue
        path = os.path.join(folder, name)
        try:
            st = os.stat(path)
        except OSError:
            continue
        out.append((max(st.st_mtime, st.st_ctime), path))
    out.sort(reverse=True)
    return [p for _t, p in out]


def gicon_for(path):
    try:
        info = Gio.File.new_for_path(path).query_info(
            "standard::icon,thumbnail::path", Gio.FileQueryInfoFlags.NONE, None)
    except GLib.Error:
        return None
    thumb = info.get_attribute_byte_string("thumbnail::path")
    if thumb and os.path.exists(thumb):
        return Gio.FileIcon.new(Gio.File.new_for_path(thumb))
    return info.get_icon()


def folder_name(folder):
    return GLib.filename_display_basename(folder)


def folder_icon_name(folder):
    special = {
        GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD): "folder-download",
        GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS): "folder-documents",
        GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES): "folder-pictures",
    }
    return special.get(folder, "folder")


def open_path(path):
    try:
        Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(),
                                           Gdk.Display.get_default().get_app_launch_context())
    except GLib.Error as e:
        print(f"no pude abrir {path}: {e.message}")


def menu(folder):
    """Gtk.Menu con los archivos más nuevos de la carpeta."""
    m = Gtk.Menu()
    m.get_style_context().add_class("catadock-stack")
    files = recent_files(folder)
    for path in files[:MAX_ITEMS]:
        item = Gtk.MenuItem()
        box = Gtk.Box(spacing=8)
        img = Gtk.Image()
        gicon = gicon_for(path)
        if gicon is not None:
            img.set_from_gicon(gicon, Gtk.IconSize.LARGE_TOOLBAR)
        img.set_pixel_size(24)
        box.pack_start(img, False, False, 0)
        label = Gtk.Label(label=os.path.basename(path), xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        label.set_max_width_chars(36)
        box.pack_start(label, True, True, 0)
        item.add(box)
        item.connect("activate", lambda _i, p=path: open_path(p))
        m.append(item)
    if not files:
        empty = Gtk.MenuItem(label="La carpeta está vacía")
        empty.set_sensitive(False)
        m.append(empty)
    m.append(Gtk.SeparatorMenuItem())
    more = Gtk.MenuItem(label="Abrir en Finder")
    more.connect("activate", lambda *_a: open_path(folder))
    m.append(more)
    return m
