"""Lo que se puede hacer con los ítems del escritorio (como en el Finder)."""

import os
import subprocess
import sys

from gi.repository import Gdk, Gio, GLib, Gtk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEW_FOLDER = "carpeta sin título"


def _ctx():
    return Gdk.Display.get_default().get_app_launch_context()


def desktop_app(desktop_id=None, filename=None):
    try:
        import gi
        gi.require_version("GioUnix", "2.0")
        from gi.repository import GioUnix
        cls = GioUnix.DesktopAppInfo
    except (ImportError, ValueError):
        cls = Gio.DesktopAppInfo
    try:
        return cls.new_from_filename(filename) if filename else cls.new(desktop_id)
    except (TypeError, GLib.Error):
        return None


def _thunar(uris):
    app = desktop_app("thunar.desktop")
    if app is not None:
        app.launch_uris(uris, _ctx())
    else:
        Gio.Subprocess.new(["thunar", *uris], Gio.SubprocessFlags.NONE)


# --- abrir ---------------------------------------------------------------

def open_items(items):
    """Doble clic: carpetas y discos en Thunar (la app por omisión de carpetas
    es Catfish), lanzadores .desktop como apps, el resto con su app."""
    folders = []
    for it in items:
        if it.kind == "stack":
            continue
        if it.is_dir:
            folders.append(it.uri)
        elif it.name.endswith(".desktop") and it.path:
            app = desktop_app(filename=it.path)
            if app is not None:
                app.launch([], _ctx())
        else:
            try:
                Gio.AppInfo.launch_default_for_uri(it.uri, _ctx())
            except GLib.Error as e:
                print(f"catadesktop: no pude abrir {it.name}: {e.message}")
    if folders:
        try:
            _thunar(folders)
        except GLib.Error as e:
            print(f"catadesktop: no pude abrir las carpetas: {e.message}")


def open_with(app, items):
    try:
        app.launch_uris([it.uri for it in items], _ctx())
    except GLib.Error as e:
        print(f"catadesktop: no pude abrir con {app.get_name()}: {e.message}")


def apps_for(items):
    """Apps que abren todos los ítems (para «Abrir con»)."""
    types = {it.content_type for it in items if it.kind == "file" and not it.is_dir}
    if not types or len(types) > 1:
        return [], None
    ctype = types.pop()
    default = Gio.AppInfo.get_default_for_type(ctype, False)
    apps = [a for a in Gio.AppInfo.get_all_for_type(ctype) if a.should_show()]
    apps.sort(key=lambda a: (default is None or not a.equal(default), a.get_name().lower()))
    return apps, default


def choose_app(parent, items):
    """«Otra…»: el selector de apps de GTK."""
    it = items[0]
    dlg = Gtk.AppChooserDialog.new(parent, Gtk.DialogFlags.MODAL, it.gfile)
    if dlg.run() == Gtk.ResponseType.OK:
        app = dlg.get_app_info()
        if app is not None:
            open_with(app, items)
    dlg.destroy()


def quick_look(items):
    paths = [it.path for it in items if it.path and it.kind == "file"]
    if not paths:
        return
    env = dict(os.environ, PYTHONPATH=ROOT)
    subprocess.Popen([sys.executable, "-m", "catalook", *paths], env=env, cwd=ROOT,
                     start_new_session=True)


def show_info(uris):
    """Las propiedades de Thunar (lo más parecido a «Obtener información»)."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    for uri in uris:
        bus.call("org.xfce.FileManager", "/org/xfce/FileManager", "org.xfce.FileManager",
                 "DisplayFileProperties", GLib.Variant("(sss)", (uri, "", "")), None,
                 Gio.DBusCallFlags.NONE, 5000, None, None, None)


# --- archivos ------------------------------------------------------------

def trash(items):
    moved = 0
    for it in items:
        if it.kind != "file":
            continue
        try:
            it.gfile.trash(None)
            moved += 1
        except GLib.Error as e:
            print(f"catadesktop: no pude mover {it.name} a la papelera: {e.message}")
    if moved:
        _sound("catadesk-trash-move")


def _sound(name):
    try:
        from catabar import sounds
        sounds.play(name)
    except ImportError:
        pass


def rename(item, new_name):
    """Devuelve el nombre final o None si no se pudo."""
    new_name = new_name.strip().replace("/", ":")
    if not new_name or new_name == item.name:
        return None
    try:
        return item.gfile.set_display_name(new_name, None).get_basename()
    except GLib.Error as e:
        _error(f"No se pudo renombrar «{item.name}»", e.message)
        return None


def unique_name(folder, base, ext=""):
    """«base», «base 2», «base 3»… que no exista en folder (Gio.File)."""
    name, n = base + ext, 2
    while folder.get_child(name).query_exists(None):
        name, n = f"{base} {n}{ext}", n + 1
    return name


def new_folder(folder):
    name = unique_name(folder, NEW_FOLDER)
    try:
        folder.get_child(name).make_directory(None)
        return name
    except GLib.Error as e:
        _error("No se pudo crear la carpeta", e.message)
        return None


def _same_fs(src, dest_dir):
    try:
        a = src.query_info("id::filesystem", Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, None)
        b = dest_dir.query_info("id::filesystem", Gio.FileQueryInfoFlags.NONE, None)
        return a.get_attribute_string("id::filesystem") == b.get_attribute_string("id::filesystem")
    except GLib.Error:
        return False


def transfer(uris, dest_dir, copy=None, done=None):
    """Mueve (o copia) uris a dest_dir, como el Finder: mismo disco → mover,
    otro disco → copiar; copy=True fuerza copia. Los nombres repetidos
    reciben « 2». Asíncrono; done(nombres) al terminar cada uno."""
    names = []
    for uri in uris:
        src = Gio.File.new_for_uri(uri)
        parent = src.get_parent()
        if parent is not None and parent.equal(dest_dir) and not copy:
            continue                          # soltar en su misma carpeta: nada
        if src.equal(dest_dir) or dest_dir.has_prefix(src):
            continue                          # una carpeta dentro de sí misma
        do_copy = copy if copy is not None else not _same_fs(src, dest_dir)
        base = src.get_basename()
        stem, ext = os.path.splitext(base)
        if dest_dir.get_child(base).query_exists(None):
            base = unique_name(dest_dir, stem if ext else base, ext)
        dst = dest_dir.get_child(base)
        names.append(base)

        def finished(f, res, *_rest, dst=dst, do_copy=do_copy):
            try:
                (f.copy_finish if do_copy else f.move_finish)(res)
            except GLib.Error as e:
                _error(f"No se pudo {'copiar' if do_copy else 'mover'} «{f.get_basename()}»",
                       e.message)
                return
            if done is not None:
                done([dst.get_basename()])

        flags = Gio.FileCopyFlags.NOFOLLOW_SYMLINKS
        # PyGObject expone las versiones con closures: sin user_data.
        method = src.copy_async if do_copy else src.move_async
        method(dst, flags, GLib.PRIORITY_DEFAULT, None, None, finished)
    return names


# --- portapapeles (el formato que usan Thunar y Nautilus) ----------------

COPIED = "x-special/gnome-copied-files"


def copy_to_clipboard(items, cut=False):
    uris = [it.uri for it in items if it.uri and it.kind != "stack"]
    if not uris:
        return
    data = ("cut" if cut else "copy") + "\n" + "\n".join(uris)
    try:
        subprocess.Popen(["wl-copy", "--type", COPIED], stdin=subprocess.PIPE,
                         start_new_session=True).communicate(data.encode(), timeout=2)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"catadesktop: no pude copiar: {e}")


def clipboard_files():
    """(uris, cortar) del portapapeles, o ([], False)."""
    for mime in (COPIED, "text/uri-list"):
        try:
            out = subprocess.run(["wl-paste", "--no-newline", "--type", mime],
                                 capture_output=True, timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            return [], False
        if out.returncode != 0 or not out.stdout:
            continue
        lines = [ln.strip() for ln in out.stdout.decode(errors="ignore").splitlines() if ln.strip()]
        cut = False
        if mime == COPIED and lines and lines[0] in ("copy", "cut"):
            cut = lines.pop(0) == "cut"
        uris = [ln for ln in lines if not ln.startswith("#") and "://" in ln]
        if uris:
            return uris, cut
    return [], False


# --- discos --------------------------------------------------------------

def eject(item, parent=None):
    mount = item.mount
    if mount is None:
        return
    op = Gtk.MountOperation.new(parent)

    def done(m, res, method):
        try:
            getattr(m, method)(res)
        except GLib.Error as e:
            _error(f"No se pudo expulsar «{item.name}»", e.message)

    if mount.can_eject():
        mount.eject_with_operation(Gio.MountUnmountFlags.NONE, op, None, done,
                                   "eject_with_operation_finish")
    else:
        mount.unmount_with_operation(Gio.MountUnmountFlags.NONE, op, None, done,
                                     "unmount_with_operation_finish")


def _error(title, detail):
    print(f"catadesktop: {title}: {detail}")
    dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING,
                            buttons=Gtk.ButtonsType.OK, text=title)
    dlg.format_secondary_text(detail)
    dlg.set_title("Escritorio")
    dlg.connect("response", lambda d, _r: d.destroy())
    dlg.show()
