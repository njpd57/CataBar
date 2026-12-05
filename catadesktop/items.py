"""Lo que se muestra en el escritorio: archivos de ~/Desktop y discos montados.

DesktopModel lee la carpeta del escritorio y la vigila con Gio.FileMonitor;
cualquier cambio (una captura nueva, un archivo borrado, un renombre) vuelve a
leer la carpeta 150 ms después (agrupa ráfagas) y avisa con on_change(). Los
discos salen de Gio.VolumeMonitor: solo los que el usuario puede expulsar o
desmontar y tienen un volumen detrás (pendrives, discos externos), como el
Finder. No se muestran el disco del sistema ni los montajes de red.

Las pilas (stacks.py) se arman encima de esta lista.
"""

import os

from gi.repository import Gio, GLib

ATTRS = ",".join([
    "standard::name", "standard::display-name", "standard::type", "standard::is-hidden",
    "standard::is-backup", "standard::content-type", "standard::icon", "standard::size",
    "standard::edit-name", "time::modified", "thumbnail::path", "thumbnail::failed",
    "access::can-rename", "access::can-trash", "access::can-write",
])
RELOAD_DELAY_MS = 150


def desktop_dir():
    d = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
    return d or os.path.expanduser("~/Desktop")


class Item:
    """Un ícono del escritorio.

    kind: "file" (archivo o carpeta), "volume" (disco) o "stack" (pila).
    key: identificador estable para la grilla: el nombre del archivo, "vol:…" o
    "stack:…".
    """

    def __init__(self, kind, key, name):
        self.kind, self.key, self.name = kind, key, name
        self.gfile = None
        self.info = None
        self.mount = None
        self.content_type = ""
        self.is_dir = False
        self.mtime = 0
        self.size = 0
        self.gicon = None
        self.category = None        # pilas: la categoría del archivo
        self.children = []          # pilas: sus archivos

    def __repr__(self):
        return f"<Item {self.kind} {self.key!r}>"

    @property
    def path(self):
        return self.gfile.get_path() if self.gfile is not None else None

    @property
    def uri(self):
        return self.gfile.get_uri() if self.gfile is not None else None

    @classmethod
    def from_info(cls, folder, info):
        it = cls("file", info.get_name(), info.get_display_name())
        it.gfile = folder.get_child(info.get_name())
        it.info = info
        it.content_type = info.get_content_type() or ""
        it.is_dir = info.get_file_type() == Gio.FileType.DIRECTORY
        dt = info.get_modification_date_time()
        it.mtime = dt.to_unix() if dt is not None else 0
        it.size = info.get_size()
        it.gicon = info.get_icon()
        return it

    @classmethod
    def from_mount(cls, mount):
        root = mount.get_root()
        uuid = mount.get_uuid() or (root.get_uri() if root else mount.get_name())
        it = cls("volume", f"vol:{uuid}", mount.get_name())
        it.mount = mount
        it.gfile = root
        it.is_dir = True
        it.gicon = mount.get_icon()
        return it


def _show_mount(mount):
    """Discos que el Finder pondría en el escritorio."""
    if mount.is_shadowed() or mount.get_volume() is None:
        return False
    if not (mount.can_eject() or mount.can_unmount()):
        return False
    root = mount.get_root()
    path = root.get_path() if root is not None else None
    if path is None:                    # montajes de gvfs sin ruta local (red, MTP…)
        return False
    return path not in ("/", "/boot", "/boot/efi", "/home")


class DesktopModel:
    def __init__(self, on_change, folder=None, volumes=True):
        self.on_change = on_change
        self.folder = Gio.File.new_for_path(folder or desktop_dir())
        self.files = []
        self.volumes = []
        self._reload_id = None
        self._monitor = None
        self._vm = None
        self._watch()
        if volumes:
            self._vm = Gio.VolumeMonitor.get()
            for sig in ("mount-added", "mount-removed", "mount-changed"):
                self._vm.connect(sig, lambda *_: self._schedule())
        self.reload(notify=False)

    # --- lectura ---------------------------------------------------------

    def reload(self, notify=True):
        self._reload_id = None
        self.files = self.read_files()
        self.volumes = self.read_volumes()
        if notify:
            self.on_change()
        return False

    def read_files(self):
        out = []
        try:
            for info in self.folder.enumerate_children(ATTRS, Gio.FileQueryInfoFlags.NONE, None):
                name = info.get_name()
                if info.get_is_hidden() or info.get_is_backup() or name.startswith("."):
                    continue
                out.append(Item.from_info(self.folder, info))
        except GLib.Error as e:
            print(f"catadesktop: no se pudo leer {self.folder.get_path()}: {e.message}")
        return out

    def read_volumes(self):
        if self._vm is None:
            return []
        return [Item.from_mount(m) for m in self._vm.get_mounts() if _show_mount(m)]

    def items(self):
        """Discos primero (como el Finder, arriba a la derecha), luego archivos."""
        return self.volumes + self.files

    def find(self, key):
        for it in self.items():
            if it.key == key:
                return it
        return None

    # --- vigilancia ------------------------------------------------------

    def _watch(self):
        try:
            os.makedirs(self.folder.get_path(), exist_ok=True)
            self._monitor = self.folder.monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self._monitor.connect("changed", lambda *_: self._schedule())
        except (GLib.Error, OSError) as e:
            print(f"catadesktop: no se puede vigilar el escritorio: {e}")

    def _schedule(self):
        if self._reload_id is None:
            self._reload_id = GLib.timeout_add(RELOAD_DELAY_MS, self.reload)
