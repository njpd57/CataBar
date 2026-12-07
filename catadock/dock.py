"""La ventana del dock: un solo lienzo dibujado con cairo.

Todo (fondo, iconos, puntos, etiqueta) se dibuja en un Gtk.DrawingArea y se
anima con el reloj de cuadros de GTK: así la ampliación, el rebote y el arrastre
no provocan reacomodos de widgets.
"""

import math
import os
import time

import cairo
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell, Pango, PangoCairo

from catabar import names
from catabar.backends.kwin import KWinBackend
from catabar import appearance, sounds
from catabar.wallpaper import Backdrop

from . import launchers, settings, stacks
from .badges import Badges
from .thumbnails import Thumbnailer
from .util import APP_TARGET, LAUNCHPAD_ID, hide_launchpad, launch as _launch, rounded as _rounded, \
    rounded_top as _rounded_top

ICON = 48               # tamaño de los iconos en reposo
ZOOM_SIZE = 80          # tamaño del icono bajo el puntero
ZOOM_RANGE = 3.0        # cuántos iconos de cada lado se agrandan
ITEM_PAD = 3            # espacio a cada lado de un icono
BAR_PAD_X = 6           # margen interno del fondo
BAR_PAD_TOP = 4
DOT_SPACE = 7           # espacio bajo los iconos para el punto de app abierta
BAR_H = BAR_PAD_TOP + ICON + DOT_SPACE
SEP_W = 13              # ancho del hueco del separador
LABEL_SPACE = 34        # espacio sobre los iconos ampliados para el nombre
SURFACE_H = LABEL_SPACE + (ZOOM_SIZE - ICON) + BAR_H
BOTTOM_MARGIN = 4
# La superficie llega hasta el borde de la pantalla (margen 0 de layer-shell) y
# deja BOTTOM_MARGIN vacío abajo: así, con el dock oculto, el puntero puede
# tocar el borde inferior para mostrarlo.
CANVAS_H = SURFACE_H + BOTTOM_MARGIN
HIDE_SHIFT = BAR_H + BOTTOM_MARGIN + 4   # cuánto baja el dock al ocultarse
HIDE_DELAY_MS = 350
REVEAL_STRIP = 2        # alto de la franja que muestra el dock oculto
BADGE_RED = (0.93, 0.23, 0.21)
RADIUS = 4               # esquinas de arriba: casi rectas, como en Catalina (medido)

BOUNCE_H = 20           # altura del rebote
BOUNCE_PERIOD = 0.6     # segundos por salto
BOUNCE_TIMEOUT = 10.0   # deja de rebotar si la app no abre ventana
DRAG_START = 6          # píxeles de movimiento para empezar a arrastrar
REMOVE_DIST = 70        # píxeles sobre el dock para quitar al soltar
INFO_URIS, INFO_APP = 0, 1   # tipos que acepta el dock al soltar

TRASH_DIR = os.path.expanduser("~/.local/share/Trash/files")


def _keys_for_app(info):
    """Nombres con que una app puede aparecer en las ventanas."""
    keys = set()
    app_id = (info.get_id() or "").removesuffix(".desktop").lower()
    if app_id:
        keys.add(app_id)
        keys.add(app_id.rsplit(".", 1)[-1])
    wm = info.get_startup_wm_class()
    if wm:
        keys.add(wm.lower())
    exe = info.get_executable()
    if exe:
        keys.add(os.path.basename(exe).lower())
    return keys


def _keys_for_window(w):
    keys = {k.lower() for k in (w.desktop_file, w.app_class, w.instance) if k}
    keys |= {k.rsplit(".", 1)[-1] for k in list(keys)}
    return keys


class DockItem:
    """Un icono del dock: app (fijada o abierta), ventana minimizada o papelera."""

    def __init__(self, dock, key, info=None, kind="app", window=None, folder=None):
        self.dock, self.key, self.info, self.kind = dock, key, info, kind
        self.window = window          # solo para kind == "minimized"
        self.folder = folder          # solo para kind == "stack"
        self.top_pixbuf = None        # pila: el archivo más reciente
        self.top_path = None
        self.top_stale = True         # la carpeta cambió: volver a mirar
        self.windows = []
        self.pixbuf = None
        self.scale = 1.0
        self.launching_since = None   # instante en que empezó a rebotar
        self.launch_count = 0         # ventanas que tenía al lanzarla
        self.bounce_until = None      # fin del salto en curso al detenerse
        self.rect = (0, 0, 0)         # x, y, tamaño del icono (sin rebote)
        self.slot = (0, 0)            # x inicial y ancho de su hueco

    # --- Aspecto ----------------------------------------------------------
    @property
    def is_trash(self):
        return self.kind == "trash"

    @property
    def title(self):
        if self.is_trash:
            return "Papelera"
        if self.kind == "stack":
            return stacks.folder_name(self.folder)
        if self.kind == "minimized":
            return self.window.title or (self.info.get_name() if self.info else "")
        return self.info.get_name() if self.info else self.key

    def icon_pixbuf(self):
        if self.pixbuf is None:
            self.pixbuf = self._load_icon()
        return self.pixbuf

    def _load_icon(self):
        theme = Gtk.IconTheme.get_default()
        scale = self.dock.get_scale_factor()
        flags = Gtk.IconLookupFlags.FORCE_SIZE
        names_ = []
        if self.is_trash:
            full = os.path.isdir(TRASH_DIR) and bool(os.listdir(TRASH_DIR))
            names_ = ["user-trash-full" if full else "user-trash"]
        elif self.kind == "stack":
            names_ = [stacks.folder_icon_name(self.folder), "folder"]
        elif self.info and self.info.get_icon():
            try:
                found = theme.lookup_by_gicon_for_scale(self.info.get_icon(), ZOOM_SIZE,
                                                        scale, flags)
                if found is not None:
                    return found.load_icon()
            except GLib.Error:
                pass
        for name in names_ + ["application-x-executable"]:
            try:
                return theme.load_icon_for_scale(name, ZOOM_SIZE, scale, flags)
            except GLib.Error:
                continue
        return None

    def stack_top(self):
        """Pila: icono (o miniatura) del archivo más reciente, o None."""
        # Leer la carpeta solo cuando cambia, no en cada cuadro de animación.
        if not self.top_stale:
            return self.top_pixbuf
        self.top_stale = False
        files = stacks.recent_files(self.folder)
        path = files[0] if files else None
        if path != self.top_path:
            self.top_path = path
            self.top_pixbuf = None
            gicon = stacks.gicon_for(path) if path else None
            if gicon is not None:
                theme = Gtk.IconTheme.get_default()
                try:
                    found = theme.lookup_by_gicon_for_scale(
                        gicon, ZOOM_SIZE, self.dock.get_scale_factor(),
                        Gtk.IconLookupFlags.FORCE_SIZE)
                    if found is not None:
                        self.top_pixbuf = found.load_icon()
                except GLib.Error:
                    pass
        return self.top_pixbuf

    def badge(self):
        """(número, progreso o None, urgente) que publicó la app."""
        if self.kind != "app" or self.info is None:
            return 0, None, False
        return self.dock.badges.for_keys(sorted(_keys_for_app(self.info), key=len, reverse=True))

    def accepts_files(self):
        if self.is_trash or self.kind == "stack":
            return True
        return (self.kind == "app" and self.info is not None and self.key != LAUNCHPAD_ID
                and (self.info.supports_uris() or self.info.supports_files()))

    def open_files(self, uris):
        """Soltar archivos encima: abrirlos con la app, tirarlos a la papelera
        o moverlos a la carpeta de la pila."""
        if self.is_trash:
            moved = 0
            for uri in uris:
                try:
                    Gio.File.new_for_uri(uri).trash(None)
                    moved += 1
                except GLib.Error as e:
                    print(f"no pude mover a la papelera {uri}: {e.message}")
            if moved:
                sounds.play("catadesk-trash-move")
            GLib.timeout_add(300, self.dock._refresh_trash)
        elif self.kind == "stack":
            for uri in uris:
                src = Gio.File.new_for_uri(uri)
                dst = Gio.File.new_for_path(self.folder).get_child(src.get_basename())
                try:
                    src.move(dst, Gio.FileCopyFlags.NONE, None, None, None)
                except GLib.Error as e:
                    print(f"no pude mover {uri}: {e.message}")
        elif self.accepts_files():
            hide_launchpad()
            if _launch(self.info, uris) and not self.windows:
                self.start_bounce()

    def set_windows(self, wins):
        if (self.launching_since is not None and self.bounce_until is None
                and len(wins) > self.launch_count):
            self.stop_bounce()
        self.windows = wins

    def matches(self, window):
        return self.info is not None and bool(_keys_for_app(self.info) & _keys_for_window(window))

    # --- Rebote -----------------------------------------------------------
    def start_bounce(self):
        if self.launching_since is None:
            self.launching_since = time.monotonic()
            self.launch_count = len(self.windows)
            self.bounce_until = None
            self.dock.animate()

    def stop_bounce(self):
        """Termina el salto en curso y se detiene."""
        if self.launching_since is None:
            return
        t = time.monotonic() - self.launching_since
        hops = math.ceil(t / BOUNCE_PERIOD) if t > 0 else 1
        self.bounce_until = self.launching_since + hops * BOUNCE_PERIOD

    def bounce_offset(self, now):
        if self.launching_since is None:
            return 0.0
        if self.bounce_until is None and now - self.launching_since > BOUNCE_TIMEOUT:
            self.stop_bounce()
        if self.bounce_until is not None and now >= self.bounce_until:
            self.launching_since = self.bounce_until = None
            return 0.0
        t = now - self.launching_since
        return BOUNCE_H * abs(math.sin(math.pi * t / BOUNCE_PERIOD))

    # --- Acciones ---------------------------------------------------------
    def launch(self):
        if self.key != LAUNCHPAD_ID:
            hide_launchpad()
        if self.info and _launch(self.info) and self.key != LAUNCHPAD_ID:
            # Launchpad no abre una ventana normal: no rebota.
            self.start_bounce()

    def activate_item(self):
        if self.key != LAUNCHPAD_ID:
            hide_launchpad()
        if self.is_trash:
            Gio.Subprocess.new(["thunar", "trash:///"], Gio.SubprocessFlags.NONE)
            return
        if self.kind == "stack":
            stacks.open_path(self.folder)
            return
        backend = self.dock.backend
        if self.kind == "minimized":
            backend.activate(self.window)
            return
        if not self.windows:
            self.launch()
            return
        active = backend.active
        visible = [w for w in self.windows if not w.minimized]
        if active is not None and any(w.id == active.id for w in self.windows):
            # Ya está al frente: pasar a la siguiente ventana de la app.
            ids = [w.id for w in self.windows]
            nxt = self.windows[(ids.index(active.id) + 1) % len(self.windows)]
            backend.activate(nxt)
        else:
            backend.activate((visible or self.windows)[0])

    def menu(self):
        m = Gtk.Menu()
        if self.is_trash:
            m.append(self._mi("Abrir", self.activate_item))
            m.append(self._mi("Vaciar papelera…", self.dock.empty_trash))
            return m
        if self.kind == "stack":
            m.append(self._mi("Abrir carpeta", self.activate_item))
            m.append(self._mi("Quitar del Dock", lambda: self.dock.remove_stack(self.folder)))
            return m
        backend = self.dock.backend
        if self.kind == "minimized":
            m.append(self._mi("Mostrar", self.activate_item))
            m.append(self._mi("Cerrar", lambda: backend.close_window(self.window)))
            return m
        for w in self.windows:
            m.append(self._mi(w.title or self.title, lambda w=w: backend.activate(w)))
        if self.windows:
            m.append(Gtk.SeparatorMenuItem())
        if self.info:
            m.append(self._mi("Nueva ventana", self.launch))
        chk = Gtk.CheckMenuItem(label="Mantener en el Dock")
        chk.set_active(self.dock.is_pinned(self))
        chk.connect("toggled", lambda *_a: self.dock.toggle_pin(self))
        m.append(chk)
        if self.windows:
            m.append(Gtk.SeparatorMenuItem())
            m.append(self._mi("Salir", lambda: backend.quit_app(self.windows[0])))
        return m

    @staticmethod
    def _mi(label, cb):
        item = Gtk.MenuItem(label=label)
        item.connect("activate", lambda *_a: cb())
        return item


class Dock(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="CataDock")
        self.set_name("catadock")
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        # OVERLAY: queda encima de CataLaunch (capa TOP), como el Dock sobre el Launchpad.
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self, "catadock")
        for edge in (GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT,
                     GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        self.prefs = settings.load()
        self.autohide = bool(self.prefs.get("autohide"))
        self.revealed = not self.autohide   # destino: ¿se ve el dock?
        self.shift = 0.0 if self.revealed else float(HIDE_SHIFT)
        self._hide_id = None
        self.fullscreen = False   # la ventana activa está en pantalla completa
        self._apply_exclusive()

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(-1, CANVAS_H)
        self.canvas.add_events(Gdk.EventMask.POINTER_MOTION_MASK
                               | Gdk.EventMask.BUTTON_PRESS_MASK
                               | Gdk.EventMask.BUTTON_RELEASE_MASK
                               | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.canvas.connect("draw", self._draw)
        self.backdrop = Backdrop()   # fondo desenfocado detrás del dock
        self.dark = appearance.is_dark()
        appearance.watch(self._on_appearance)
        self.canvas.connect("motion-notify-event", self._on_motion)
        self.canvas.connect("leave-notify-event", self._on_leave)
        self.canvas.connect("button-press-event", self._on_press)
        self.canvas.connect("button-release-event", self._on_release)
        self.canvas.connect("size-allocate", lambda *_a: self._update_input())
        self.add(self.canvas)
        # Soltar archivos encima de una app, la papelera o una pila, o una app
        # que se arrastra desde el Launchpad (se fija en el hueco).
        self.canvas.drag_dest_set(0, [], Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        targets = Gtk.TargetList.new([])
        targets.add_uri_targets(INFO_URIS)
        targets.add(Gdk.atom_intern(APP_TARGET, False), Gtk.TargetFlags.OTHER_APP, INFO_APP)
        self.canvas.drag_dest_set_target_list(targets)
        self.app_drop_x = None    # x del puntero con una app del Launchpad encima
        self.canvas.connect("drag-motion", self._on_drag_motion)
        self.canvas.connect("drag-leave", self._on_drag_leave)
        self.canvas.connect("drag-drop", self._on_drag_drop)
        self.canvas.connect("drag-data-received", self._on_drag_data)
        self.drop_target = None   # item bajo un archivo que se arrastra
        self._dnd_over = False

        self.pointer = None       # (x, y) mientras el mouse está sobre el dock
        self.press = None         # (item, x, y) al apretar el botón 1
        self.drag = None          # item que se está arrastrando
        self.drag_pos = (0, 0)
        self.menu_open = None
        self.bar_rect = (0, 0, 0, 0)
        self.sep_x = None
        self._tick_id = None
        self._last_tick = None
        self._input_key = None

        self.pinned = launchers.load()
        self.items = []
        self.windows = []
        self.thumbs = {}          # id de ventana -> cairo.ImageSurface
        self.thumbnailer = Thumbnailer()
        self.badges = Badges(lambda: self.canvas.queue_draw())
        self._monitors = {}       # carpeta de pila -> Gio.FileMonitor
        self._watch_settings()
        Gtk.IconTheme.get_default().connect("changed", self._on_theme_changed)
        self.backend = KWinBackend()
        self.backend.connect_windows(self._on_windows)
        self.rebuild()
        GLib.timeout_add_seconds(5, self._refresh_trash)

    # --- Contenido --------------------------------------------------------
    def _desired(self):
        """Lista (clave, DesktopAppInfo) de apps que debería mostrar el dock."""
        out = []
        for key in self.pinned:
            if key == "trash":
                continue
            try:
                info = Gio.DesktopAppInfo.new(key)
            except TypeError:
                info = None
            if info is not None:
                out.append((key, info))
        # Apps abiertas que no están fijadas, en orden de aparición.
        for w in self.windows:
            wk = _keys_for_window(w)
            if any(_keys_for_app(info) & wk for _k, info in out):
                continue
            info = names.app_info(w)
            if info is not None and all(k != info.get_id() for k, _i in out):
                out.append((info.get_id(), info))
        return out

    def rebuild(self):
        """Rehace la lista de items reutilizando los que siguen (y su animación)."""
        old = {i.key: i for i in self.items}
        items = []
        for key, info in self._desired():
            item = old.get(key)
            if item is None or item.kind != "app":
                item = DockItem(self, key, info)
            items.append(item)
        for w in self.windows:
            if not w.minimized:
                continue
            key = "min:" + w.id
            item = old.get(key)
            if item is None:
                item = DockItem(self, key, names.app_info(w), "minimized", w)
            item.window = w
            items.append(item)
        for folder in self.prefs.get("stacks", []):
            key = "stack:" + folder
            if not os.path.isdir(folder):
                continue
            items.append(old.get(key) or DockItem(self, key, kind="stack", folder=folder))
            self._watch_folder(folder)
        items.append(old.get("trash") or DockItem(self, "trash", kind="trash"))
        self.items = items
        self._assign_windows()
        self.canvas.queue_draw()
        self._update_input()

    def _assign_windows(self):
        for item in self.items:
            if item.kind == "app":
                item.set_windows([w for w in self.windows if item.matches(w)])

    def _on_windows(self, wins, active):
        # Nuestros propios menús no cuentan como ventana activa.
        if active is None or active.pid != os.getpid():
            self._set_fullscreen(bool(active and active.fullscreen))
        was_min = {w.id for w in self.windows if w.minimized}
        self.windows = wins
        alive = {w.id for w in wins}
        for wid in list(self.thumbs):
            if wid not in alive:
                del self.thumbs[wid]
        for w in wins:
            if w.minimized and w.id not in was_min:
                self.thumbnailer.capture(w.id, self._on_thumb)
        self.rebuild()

    def _on_thumb(self, window_id, surface):
        if surface is not None and any(w.id == window_id for w in self.windows):
            self.thumbs[window_id] = surface
            self.canvas.queue_draw()

    def is_pinned(self, item):
        return item.key in self.pinned

    def toggle_pin(self, item):
        if item.key in self.pinned:
            self.pinned.remove(item.key)
        else:
            pos = self.pinned.index("trash") if "trash" in self.pinned else len(self.pinned)
            self.pinned.insert(pos, item.key)
        launchers.save(self.pinned)
        GLib.idle_add(lambda: self.rebuild() and False)

    # --- Pilas y preferencias ---------------------------------------------
    def _watch_folder(self, folder):
        if folder in self._monitors:
            return
        try:
            mon = Gio.File.new_for_path(folder).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
        except GLib.Error:
            return
        mon.set_rate_limit(1000)
        mon.connect("changed", lambda *_a: self._folder_changed(folder))
        self._monitors[folder] = mon

    def _folder_changed(self, folder):
        for item in self.items:
            if item.kind == "stack" and item.folder == folder:
                item.top_stale = True
        self.canvas.queue_draw()

    def _watch_settings(self):
        """Aplica en vivo los cambios que otro programa (Preferencias del Sistema)
        haga en settings.json."""
        try:
            self._settings_mon = Gio.File.new_for_path(settings.PATH).monitor_file(
                Gio.FileMonitorFlags.NONE, None)
        except GLib.Error:
            return
        self._settings_mon.set_rate_limit(300)
        self._settings_mon.connect("changed", lambda *_a: self._settings_changed())

    def _settings_changed(self):
        new = settings.load()
        old_stacks = self.prefs.get("stacks", [])
        autohide = bool(new.get("autohide"))
        self.prefs = new
        if autohide != self.autohide:
            self.set_autohide(autohide)     # no guarda de nuevo si ya coincide (ver abajo)
        if new.get("stacks", []) != old_stacks:
            self.rebuild()

    def remove_stack(self, folder):
        self.prefs["stacks"] = [f for f in self.prefs.get("stacks", []) if f != folder]
        settings.save(self.prefs)
        self._monitors.pop(folder, None)
        GLib.idle_add(lambda: self.rebuild() and False)

    def set_autohide(self, on):
        self.autohide = on
        self.prefs["autohide"] = on
        if settings.load().get("autohide") != on:
            settings.save(self.prefs)
        self._apply_exclusive()
        self.revealed = not self.hiding or self.pointer is not None
        self.animate()

    @property
    def hiding(self):
        """¿Se esconde el dock cuando no se usa? Con la ocultación automática
        o, como en macOS, con la ventana activa en pantalla completa."""
        return self.autohide or self.fullscreen

    def _set_fullscreen(self, full):
        if full == self.fullscreen:
            return
        self.fullscreen = full
        if full:
            busy = (self.pointer is not None or self.menu_open is not None
                    or self.drag is not None or self._dnd_over)
            if not busy:
                self.revealed = False
                self.animate()
        elif not self.autohide:
            self._reveal()
        self._update_input()

    def _apply_exclusive(self):
        # Las ventanas solo se corren por el dock en reposo, no por los iconos
        # ampliados. Oculto automáticamente no reserva lugar, como en macOS.
        GtkLayerShell.set_exclusive_zone(self, 0 if self.autohide else BAR_H + BOTTOM_MARGIN)

    def _reveal(self):
        if self._hide_id:
            GLib.source_remove(self._hide_id)
            self._hide_id = None
        if not self.revealed:
            self.revealed = True
            self.animate()

    def _schedule_hide(self):
        if not self.hiding or self._hide_id:
            return
        self._hide_id = GLib.timeout_add(HIDE_DELAY_MS, self._hide_now)

    def _hide_now(self):
        self._hide_id = None
        busy = (self.pointer is not None or self.menu_open is not None
                or self.drag is not None or self._dnd_over)
        if self.hiding and not busy:
            self.revealed = False
            self.animate()
        return False

    def dock_menu(self):
        """Clic derecho en el separador o en el fondo del dock."""
        m = Gtk.Menu()
        chk = Gtk.CheckMenuItem(label="Activar ocultación automática")
        chk.set_active(self.autohide)
        chk.connect("toggled", lambda c: self.set_autohide(c.get_active()))
        m.append(chk)
        return m

    def empty_trash(self):
        Gio.Subprocess.new(["gio", "trash", "--empty"], Gio.SubprocessFlags.NONE)
        sounds.play("trash-empty")
        GLib.timeout_add(800, self._refresh_trash)

    def _refresh_trash(self):
        for item in self.items:
            if item.is_trash:
                item.pixbuf = None
        self.canvas.queue_draw()
        return True

    def _on_theme_changed(self, *_a):
        for item in self.items:
            item.pixbuf = None
        self.canvas.queue_draw()

    # --- Geometría --------------------------------------------------------
    def _sequence(self):
        """Items en orden de dibujo, con None donde va el separador."""
        apps = [i for i in self.items if i.kind == "app" and i is not self.drag]
        rest = [i for i in self.items if i.kind != "app"]
        if self.drag is not None and self._drag_inside():
            apps.insert(self._drop_index(self.drag_pos[0]), "gap")
        elif self.app_drop_x is not None:
            apps.insert(self._drop_index(self.app_drop_x), "gap")
        return apps + [None] + rest

    def _base_width(self, seq):
        return 2 * BAR_PAD_X + sum(SEP_W if i is None else ICON + 2 * ITEM_PAD for i in seq)

    def _target_scales(self, seq):
        """Escala de cada item según la distancia horizontal al puntero."""
        width = self.canvas.get_allocated_width()
        if (self.pointer is None or self.drag is not None or self.menu_open is not None
                or self.app_drop_x is not None):
            return [1.0] * len(seq)
        px = self.pointer[0]
        x = (width - self._base_width(seq)) / 2 + BAR_PAD_X
        slot = ICON + 2 * ITEM_PAD
        out = []
        for i in seq:
            if i is None:
                x += SEP_W
                out.append(1.0)
                continue
            d = abs(px - (x + slot / 2)) / slot
            f = (math.cos(math.pi * d / ZOOM_RANGE) + 1) / 2 if d < ZOOM_RANGE else 0.0
            out.append(1.0 + (ZOOM_SIZE / ICON - 1.0) * f)
            x += slot
        return out

    def _layout(self):
        """Ubica cada item según su escala actual y guarda el rectángulo del fondo."""
        width = self.canvas.get_allocated_width()
        seq = self._sequence()
        widths = []
        for i in seq:
            if i is None:
                widths.append(SEP_W)
            elif i == "gap":
                widths.append(ICON + 2 * ITEM_PAD)
            else:
                widths.append(ICON * i.scale + 2 * ITEM_PAD)
        total = 2 * BAR_PAD_X + sum(widths)
        x0 = (width - total) / 2
        self.bar_rect = (x0, SURFACE_H - BAR_H, total, BAR_H)
        bottom = SURFACE_H - DOT_SPACE
        x = x0 + BAR_PAD_X
        self.sep_x = None
        for i, w in zip(seq, widths):
            if i is None:
                self.sep_x = x + w / 2
            elif i != "gap":
                size = ICON * i.scale
                i.rect = (x + ITEM_PAD, bottom - size, size)
                i.slot = (x, w)
            x += w
        return seq

    def _item_at(self, x, y):
        bx, by, bw, _bh = self.bar_rect
        if not (bx <= x <= bx + bw):
            return None
        for item in self.items:
            if item is self.drag:
                continue
            sx, sw = item.slot
            ix, iy, size = item.rect
            if sx <= x < sx + sw and y >= iy - ITEM_PAD:
                return item
        return None

    def _drag_inside(self):
        return self.drag_pos[1] >= SURFACE_H - BAR_H - REMOVE_DIST

    def _drop_index(self, px):
        """Posición entre las apps donde caería un icono arrastrado en la x px."""
        apps = [i for i in self.items if i.kind == "app" and i is not self.drag]
        width = self.canvas.get_allocated_width()
        n = len(apps) + 1
        seq_w = 2 * BAR_PAD_X + n * (ICON + 2 * ITEM_PAD) + SEP_W + \
            (len(self.items) - len(apps) - 1) * (ICON + 2 * ITEM_PAD)
        x0 = (width - seq_w) / 2 + BAR_PAD_X
        idx = int((px - x0) // (ICON + 2 * ITEM_PAD))
        return max(0, min(idx, len(apps)))

    # --- Animación --------------------------------------------------------
    def animate(self):
        if self._tick_id is None:
            self._last_tick = None
            self._tick_id = self.canvas.add_tick_callback(self._tick)

    def _tick(self, _widget, clock):
        now = clock.get_frame_time() / 1e6
        dt = 1 / 60 if self._last_tick is None else min(0.05, now - self._last_tick)
        self._last_tick = now
        seq = self._sequence()
        busy = False
        k = min(1.0, dt * 14)
        for item, target in zip(seq, self._target_scales(seq)):
            if item is None or item == "gap":
                continue
            item.scale += (target - item.scale) * k
            if abs(item.scale - target) < 0.002:
                item.scale = target
            else:
                busy = True
        if any(i.launching_since is not None for i in self.items):
            busy = True
        target_shift = 0.0 if self.revealed else float(HIDE_SHIFT)
        if self.shift != target_shift:
            # Unos 200 ms, con frenado al final.
            self.shift += (target_shift - self.shift) * min(1.0, dt * 16)
            if abs(self.shift - target_shift) < 0.5:
                self.shift = target_shift
            else:
                busy = True
        self.canvas.queue_draw()
        self._update_input()
        if not busy and self.drag is None:
            self._tick_id = None
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def _update_input(self):
        """Solo el dock recibe clics; el resto de la superficie los deja pasar."""
        if self.get_window() is None:
            return
        self._layout()
        bx, by, bw, bh = self.bar_rect
        if self.hiding and not self.revealed and self.shift >= HIDE_SHIFT:
            # Oculto: solo una franja en el borde de la pantalla, a todo lo ancho.
            width = self.canvas.get_allocated_width()
            rect = (0, CANVAS_H - REVEAL_STRIP, width, REVEAL_STRIP)
        elif self.pointer is not None or self.drag is not None:
            top = SURFACE_H - BAR_H - (ZOOM_SIZE - ICON)
            rect = (int(bx), top + int(self.shift), int(math.ceil(bw)),
                    CANVAS_H - top - int(self.shift))
        else:
            rect = (int(bx), int(by + self.shift), int(math.ceil(bw)), int(bh))
        if self.hiding and self.revealed:
            # Hasta el borde de la pantalla: con el puntero abajo del todo el
            # dock no debe volver a esconderse.
            rect = (rect[0], rect[1], rect[2], CANVAS_H - rect[1])
        if rect != self._input_key:
            self._input_key = rect
            self.input_shape_combine_region(cairo.Region(cairo.RectangleInt(*rect)))

    def _on_appearance(self, dark):
        self.dark = dark
        self.backdrop.invalidate()
        self.canvas.queue_draw()

    # --- Dibujo -----------------------------------------------------------
    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.shift >= HIDE_SHIFT:
            return False
        self._layout()
        now = time.monotonic()
        # Al ocultarse, todo el contenido baja `shift` píxeles.
        cr.translate(0, self.shift)

        bx, by, bw, bh = self.bar_rect
        # Como en Catalina, el fondo baja hasta el borde de la pantalla (cubre
        # BOTTOM_MARGIN) y solo las esquinas de arriba son redondeadas.
        sh = bh + BOTTOM_MARGIN
        # Desenfoque "falso" (catabar/wallpaper.py): el lienzo llega al borde
        # inferior de la pantalla, y el contenido está corrido `shift` hacia abajo.
        cr.save()
        _rounded_top(cr, bx, by, bw, sh, RADIUS)
        cr.clip()
        mon_h = self.backdrop.screen_height(self.canvas)
        origin = (0, mon_h - self.canvas.get_allocated_height() + self.shift)
        self.backdrop.paint(cr, self.canvas, bx, by, bw, sh, origin)
        cr.restore()
        _rounded_top(cr, bx, by, bw, sh, RADIUS)
        if self.dark:
            cr.set_source_rgba(40 / 255, 40 / 255, 42 / 255, 0.55)
        else:
            cr.set_source_rgba(246 / 255, 246 / 255, 246 / 255, 0.50)
        cr.fill()
        # Borde fino arriba y a los lados; abajo no (toca el borde de la pantalla).
        _rounded_top(cr, bx + 0.5, by + 0.5, bw - 1, sh, RADIUS, close=False)
        cr.set_source_rgba(1, 1, 1, 0.18 if self.dark else 0.45)
        cr.set_line_width(1)
        cr.stroke()

        if self.sep_x is not None:
            cr.set_source_rgba(*((1, 1, 1, 0.25) if self.dark else (0, 0, 0, 0.20)))
            cr.rectangle(round(self.sep_x), by + 8, 1, bh - 8 - 12)
            cr.fill()

        for item in self.items:
            if item is self.drag:
                continue
            x, y, size = item.rect
            y -= item.bounce_offset(now)
            if item is self.drop_target:
                # Archivo arrastrado encima: el icono se oscurece, como en macOS.
                cr.push_group()
            if item.kind == "minimized":
                self._draw_minimized(cr, item, x, y, size)
            elif item.kind == "stack":
                self._draw_stack(cr, item, x, y, size)
            else:
                self._draw_icon(cr, item.icon_pixbuf(), x, y, size)
            if item is self.drop_target:
                pattern = cr.pop_group()
                cr.set_source(pattern)
                cr.paint()
                cr.set_source_rgba(0, 0, 0, 0.35)
                cr.mask(pattern)
            if item.kind == "app":
                self._draw_badge(cr, item, x, y, size)
            if item.kind == "app" and item.windows:
                cr.set_source_rgba(*((0.92, 0.92, 0.92, 0.85) if self.dark else (0.1, 0.1, 0.1, 0.75)))
                cr.arc(x + size / 2, SURFACE_H - 3.5, 2, 0, 2 * math.pi)
                cr.fill()

        if self.drag is not None:
            dx, dy = self.drag_pos
            y = max(0, min(dy - ICON / 2, SURFACE_H - DOT_SPACE - ICON))
            inside = self._drag_inside()
            cr.push_group()
            self._draw_icon(cr, self.drag.icon_pixbuf(), dx - ICON / 2, y, ICON)
            cr.pop_group_to_source()
            cr.paint_with_alpha(1.0 if inside else 0.55)
            if not inside and self.is_pinned(self.drag):
                self._draw_label(cr, "Quitar", dx, y)
        elif self.pointer is not None and self.menu_open is None:
            hover = self._item_at(*self.pointer)
            if hover is not None:
                x, y, size = hover.rect
                self._draw_label(cr, hover.title, x + size / 2, y)
        return False

    @staticmethod
    def _draw_icon(cr, pixbuf, x, y, size):
        if pixbuf is None:
            return
        cr.save()
        cr.translate(x, y)
        k = size / max(pixbuf.get_width(), pixbuf.get_height())
        cr.scale(k, k)
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()

    def _draw_stack(self, cr, item, x, y, size):
        """La carpeta y, encima, el archivo más reciente (como la pila de macOS)."""
        top = item.stack_top()
        if top is None:
            self._draw_icon(cr, item.icon_pixbuf(), x, y, size)
            return
        self._draw_icon(cr, item.icon_pixbuf(), x, y, size)
        t = size * 0.72
        self._draw_icon(cr, top, x + (size - t) / 2, y + size - t - size * 0.04, t)

    def _draw_badge(self, cr, item, x, y, size):
        count, progress, _urgent = item.badge()
        if progress is not None:
            # Barra de progreso sobre la parte baja del icono.
            w, h = size * 0.80, max(5.0, size * 0.11)
            px, py = x + (size - w) / 2, y + size * 0.80
            _rounded(cr, px, py, w, h, h / 2)
            cr.set_source_rgba(0.96, 0.96, 0.96, 0.92)
            cr.fill_preserve()
            cr.set_source_rgba(0, 0, 0, 0.25)
            cr.set_line_width(0.8)
            cr.stroke()
            fill = max(h, w * max(0.0, min(1.0, progress)))
            _rounded(cr, px, py, fill, h, h / 2)
            cr.set_source_rgba(0.18, 0.44, 0.86, 1)
            cr.fill()
        if count <= 0:
            return
        text = str(count) if count < 1000 else "999+"
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription.from_string("Inter, Cantarell, sans-serif Bold")
        font.set_absolute_size(max(9.0, size * 0.24) * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        tw, th = layout.get_pixel_size()
        h = max(16.0, size * 0.40)
        w = max(h, tw + h * 0.5)
        bx, by = x + size - w * 0.75, y - h * 0.20
        _rounded(cr, bx, by, w, h, h / 2)
        cr.set_source_rgb(*BADGE_RED)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(bx + (w - tw) / 2, by + (h - th) / 2)
        PangoCairo.show_layout(cr, layout)

    def _draw_minimized(self, cr, item, x, y, size):
        thumb = self.thumbs.get(item.window.id)
        if thumb is None:
            self._draw_icon(cr, item.icon_pixbuf(), x, y, size)
            return
        tw, th = thumb.get_width(), thumb.get_height()
        k = size / max(tw, th)
        w, h = tw * k, th * k
        tx, ty = x + (size - w) / 2, y + (size - h)
        cr.save()
        _rounded(cr, tx, ty, w, h, 3)
        cr.clip()
        cr.translate(tx, ty)
        cr.scale(k, k)
        cr.set_source_surface(thumb, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()
        badge = size * 0.42
        self._draw_icon(cr, item.icon_pixbuf(), x + size - badge, y + size - badge, badge)

    def _draw_label(self, cr, text, cx, icon_top):
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription.from_string("Inter, Cantarell, sans-serif")
        font.set_absolute_size(13 * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        tw, th = layout.get_pixel_size()
        w, h = tw + 22, th + 6
        width = self.canvas.get_allocated_width()
        x = max(2, min(cx - w / 2, width - w - 2))
        y = max(1, icon_top - h - 6)
        _rounded(cr, x + 0.5, y + 0.5, w - 1, h - 1, 6)
        if self.dark:
            cr.set_source_rgba(50 / 255, 50 / 255, 52 / 255, 0.95)
        else:
            cr.set_source_rgba(238 / 255, 238 / 255, 238 / 255, 0.95)
        cr.fill_preserve()
        cr.set_source_rgba(*((1, 1, 1, 0.12) if self.dark else (0, 0, 0, 0.12)))
        cr.set_line_width(1)
        cr.stroke()
        if self.dark:
            cr.set_source_rgba(0.93, 0.93, 0.93, 1)
        else:
            cr.set_source_rgba(0x1d / 255, 0x1d / 255, 0x1f / 255, 1)
        cr.move_to(x + 11, y + 3)
        PangoCairo.show_layout(cr, layout)

    # --- Mouse ------------------------------------------------------------
    def _pos(self, event):
        """Coordenadas del evento en el sistema del contenido (sin el corrimiento)."""
        return event.x, event.y - self.shift

    def _on_motion(self, _w, event):
        x, y = self._pos(event)
        if self.hiding and not self.revealed:
            # Con el dock oculto solo cuenta tocar el borde inferior.
            if event.y >= CANVAS_H - REVEAL_STRIP - 1:
                self.pointer = (x, y)
                self._reveal()
            return True
        if self.press is not None and self.drag is None:
            item, px, py = self.press
            if (item.kind == "app" and math.hypot(x - px, y - py) > DRAG_START):
                self.drag = item
        if self.drag is not None:
            self.drag_pos = (x, y)
        self.pointer = (x, y)
        self._reveal()
        self.animate()
        return True

    def _on_leave(self, _w, event):
        if self.press is not None or event.mode != Gdk.CrossingMode.NORMAL:
            return False
        self.pointer = None
        self._schedule_hide()
        self.animate()
        return False

    def _on_press(self, _w, event):
        if event.type != Gdk.EventType.BUTTON_PRESS or not self.revealed:
            return True
        x, y = self._pos(event)
        item = self._item_at(x, y)
        if item is None:
            bx, by, bw, bh = self.bar_rect
            if event.button == 3 and bx <= x <= bx + bw and y >= by:
                self._popup(None, event, self.dock_menu())
            return True
        if event.button == 1:
            self.press = (item, x, y)
        elif event.button == 2 and item.kind == "app":
            item.launch()
        elif event.button == 3:
            self._popup(item, event)
        return True

    def _on_release(self, _w, event):
        if event.button != 1 or self.press is None:
            return True
        x, y = self._pos(event)
        item = self.press[0]
        self.press = None
        if self.drag is not None:
            self._drop(x, y)
        elif self._item_at(x, y) is item:
            if item.kind == "stack":
                self._popup(item, event, stacks.menu(item.folder))
            else:
                item.activate_item()
        return True

    def _popup(self, item, event, menu=None):
        menu = menu or item.menu()
        menu.attach_to_widget(self, None)
        menu.show_all()
        self.menu_open = menu

        def closed(*_a):
            self.menu_open = None
            self.pointer = None
            self._schedule_hide()
            self.animate()

        menu.connect("deactivate", closed)
        if item is not None:
            x, y, size = item.rect
        else:
            x, y, size = event.x, self.bar_rect[1], 1
        rect = Gdk.Rectangle()
        rect.x, rect.y = int(x), int(y + self.shift)
        rect.width, rect.height = int(size), int(size)
        self.animate()
        menu.popup_at_rect(self.get_window(), rect, Gdk.Gravity.NORTH, Gdk.Gravity.SOUTH, event)

    # --- Arrastrar --------------------------------------------------------
    def _drop(self, x, y):
        item = self.drag
        self.drag_pos = (x, y)
        inside = self._drag_inside()
        idx = self._drop_index(x)
        self.drag = None
        if inside:
            self._place(item.key, idx)
            return
        if item.key in self.pinned:
            new = [k for k in self.pinned if k not in ("trash", item.key)]
            sounds.play("catadesk-poof")        # se suelta fuera: «puf»
            self._save_pinned(new)
        self.rebuild()
        self.animate()

    def _place(self, key, idx, pin=False):
        """Pone la app key en la posición idx entre las apps del dock. Queda
        fijada si ya lo estaba, si cae entre las fijadas o si pin=True (una app
        que llega desde el Launchpad)."""
        apps = [i.key for i in self.items if i.kind == "app" and i.key != key]
        n_pinned = sum(1 for k in apps if k in self.pinned)
        order = apps[:idx] + [key] + apps[idx:]
        keep = set(self.pinned)
        if key not in keep and (pin or idx <= n_pinned):
            keep.add(key)
        self._save_pinned([k for k in order if k in keep])
        self.rebuild()
        self.animate()

    def _save_pinned(self, new):
        if "trash" in self.pinned:
            new.append("trash")
        if new != self.pinned:
            self.pinned = new
            launchers.save(self.pinned)

    # --- Soltar archivos ----------------------------------------------------
    def _on_drag_motion(self, _w, ctx, x, y, time_):
        self._dnd_over = True
        self._reveal()
        y -= self.shift
        self.pointer = (x, y)
        if self._is_app_drag(ctx):
            # Una app del Launchpad: se abre un hueco donde quedará fijada.
            self.app_drop_x = x
            self.drop_target = None
            self.animate()
            Gdk.drag_status(ctx, Gdk.DragAction.COPY, time_)
            return True
        item = self._item_at(x, y)
        target = item if item is not None and item.accepts_files() else None
        if target is not self.drop_target:
            self.drop_target = target
            self.canvas.queue_draw()
        self.animate()
        if target is None:
            Gdk.drag_status(ctx, 0, time_)
        else:
            # A la papelera y a las pilas se mueve; a una app se le pasa el archivo.
            move = target.is_trash or target.kind == "stack"
            Gdk.drag_status(ctx, Gdk.DragAction.MOVE if move else Gdk.DragAction.COPY, time_)
        return True

    @staticmethod
    def _is_app_drag(ctx):
        return any(t.name() == APP_TARGET for t in ctx.list_targets())

    def _on_drag_leave(self, _w, _ctx, _time):
        # GTK también lo manda justo antes de drag-drop; el lugar donde se
        # suelta llega después con drag-data-received.
        self.app_drop_x = None
        self._dnd_over = False
        self.drop_target = None
        self.pointer = None
        self._schedule_hide()
        self.animate()

    def _on_drag_drop(self, w, ctx, _x, _y, time_):
        target = self.canvas.drag_dest_find_target(ctx, None)
        if target is not None and target.name() == APP_TARGET:
            w.drag_get_data(ctx, target, time_)
            return True
        if self.drop_target is None or target is None or target.name() == "NONE":
            Gtk.drag_finish(ctx, False, False, time_)
            return True
        w.drag_get_data(ctx, target, time_)
        return True

    def _on_drag_data(self, _w, ctx, x, _y, data, info, time_):
        if info == INFO_APP:
            self._drop_app(ctx, x, data, time_)
            return
        item = self.drop_target
        uris = [u for u in (data.get_uris() or []) if u]
        self.drop_target = None
        self._dnd_over = False
        ok = item is not None and bool(uris)
        if ok:
            item.open_files(uris)
        # delete=False: la papelera y las pilas mueven el archivo ellas mismas.
        Gtk.drag_finish(ctx, ok, False, time_)
        self.canvas.queue_draw()

    def _drop_app(self, ctx, x, data, time_):
        """Una app soltada desde el Launchpad: queda fijada donde estaba el hueco."""
        self.app_drop_x = None
        self._dnd_over = False
        raw = data.get_data()
        key = bytes(raw).decode("utf-8", "replace").strip() if raw else ""
        try:
            ok = bool(key) and Gio.DesktopAppInfo.new(key) is not None
        except TypeError:
            ok = False
        if ok:
            # _drop_index cuenta todas las apps; si esta ya estaba antes del
            # hueco, al sacarla de su lugar el hueco se corre uno.
            apps = [i.key for i in self.items if i.kind == "app"]
            idx = self._drop_index(x)
            if key in apps and apps.index(key) < idx:
                idx -= 1
            self._place(key, idx, pin=True)
        Gtk.drag_finish(ctx, ok, False, time_)
        self._schedule_hide()
