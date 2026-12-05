"""El lienzo del Launchpad: todo se dibuja con cairo en un Gtk.DrawingArea.

Como en catadock/dock.py, las animaciones (apertura, cambio de página,
reacomodo de iconos y carpetas) avanzan con el reloj de cuadros de GTK y el
tick se detiene cuando ya no queda nada en movimiento.
"""

import math
import time
import unicodedata

import cairo
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, PangoCairo

from catadock.util import APP_TARGET, DOCK_ZONE, launch, rounded

from . import background, defaults, uninstall
from .layout import COLS, PER_PAGE, VERSION, Folder, Layout

FCOLS, FROWS = 5, 3            # cuadrícula de una carpeta abierta
F_PER_PAGE = FCOLS * FROWS
LABEL_GAP = 7                  # entre el icono y su nombre
LABEL_H = 18
APPEAR_TIME = 0.22             # apertura y cierre
FOLDER_TIME = 0.2
DRAG_START = 6
MERGE_DWELL = 0.3              # segundos sobre un icono para crear carpeta
MERGE_RADIUS = 0.4             # zona central del icono que crea carpeta (fracción)
REORDER_DWELL = 0.25           # segundos quieto entre iconos para reacomodar
EDGE_DWELL = 0.6               # segundos junto al borde para cambiar de página
EDGE = 0.04                    # ancho del borde, en fracción de pantalla
SWIPE_GAIN = 10.0              # GTK divide por 10 el desplazamiento del touchpad
SWIPE_END = 0.15               # cuánto deslizar para pasar de página
SWIPE_IDLE_MS = 160            # fin del gesto si no llega el evento de parada
WHEEL_COOLDOWN = 0.3
PANEL_PAD = 24
GAP = object()                 # hueco donde caerá el icono arrastrado
# Modo de edición (mantener apretado un icono): los iconos se mueven y las apps
# que se pueden desinstalar muestran una ✕. Se redibuja a ~30 cuadros por
# segundo, no a 60, para no cargar la Intel HD 6000.
HOLD_TIME_MS = 700
JIGGLE_DEG = 1.6
JIGGLE_HZ = 3.2
JIGGLE_FRAME_MS = 33
JIGGLE_STEPS = 9               # ángulos precalculados (impar: incluye el 0)


def _fold(text):
    """Minúsculas y sin tildes, para buscar."""
    text = unicodedata.normalize("NFKD", text or "").casefold()
    return "".join(c for c in text if not unicodedata.combining(c))


def _same(a, b):
    return a is b or (isinstance(a, str) and a == b)


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class Drag:
    def __init__(self, entry, folder=None):
        self.entry = entry
        self.folder = folder          # carpeta de origen, si salió de una
        self.in_folder = folder is not None
        self.x = self.y = 0.0


class Grid(Gtk.DrawingArea):
    def __init__(self, on_close, on_folder):
        super().__init__()
        self.on_close = on_close      # pide ocultar el Launchpad
        self.on_folder = on_folder    # avisa que se abrió/cerró una carpeta
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.connect("draw", self._draw)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("button-press-event", self._on_press)
        self.connect("button-release-event", self._on_release)
        self.connect("scroll-event", self._on_scroll)
        # Arrastre real (GTK DnD) para pasar una app al dock, que es otro proceso.
        self._dnd_app = None
        self.connect("drag-begin", self._on_dnd_begin)
        self.connect("drag-data-get", self._on_dnd_data_get)
        self.connect("drag-end", self._on_dnd_end)

        self.layout = Layout()
        self._loaded = False
        self.infos = {}               # id -> Gio.DesktopAppInfo
        self.search_text = {}         # id -> texto normalizado para buscar
        self.icons = {}               # id -> cairo.ImageSurface
        self.icon_size = 0
        self.labels = {}              # (texto, ancho) -> cairo.ImageSurface
        self.bg = None
        self.bg_key = None

        self.query = ""
        self.results = []
        self.sel = 0
        self.page = 0                 # página destino
        self.pos = 0.0                # posición actual, en páginas
        self.swipe = 0.0              # desplazamiento en curso del gesto
        self.swiping = False
        self._swipe_end_id = None
        self._wheel_at = 0.0
        self.appear = 0.0
        self.appear_target = 0.0
        self._after_hide = None
        self.open_folder = None
        self.folder_t = 0.0
        self.folder_page = 0
        self.folder_pos = 0.0
        self.closing_folder = None    # carpeta que se está cerrando (para dibujarla)

        self.press = None             # (entrada, x, y, en_carpeta) o (None, x, y, ...)
        self.drag = None
        self.drop_index = None
        self.merge_target = None
        self.merge_since = 0.0
        self.pending_index = None     # reacomodo que espera REORDER_DWELL
        self.pending_since = 0.0
        self.edge_since = None
        self._menu = None
        self.cur = {}                 # clave -> [x, y] animados
        self.targets = {}
        self._tick_id = None
        self._last = None
        self.jiggle = False
        self._jiggle_id = None
        self._hold_id = None
        self._held = False            # esta pulsación activó el modo de edición
        self.removable = {}           # app_id -> ("rpm" | "flatpak", nombre)
        self._close_hits = []         # (x, y, radio, app_id) de las ✕ dibujadas
        self._rot_cache = {}          # (icono, ángulo, tamaño) -> (superficie, margen)

        self.reload_apps()
        Gtk.IconTheme.get_default().connect("changed", self._on_theme_changed)
        self._monitor = Gio.AppInfoMonitor.get()
        self._monitor.connect("changed", lambda *_a: GLib.timeout_add(500, self._reload_once))

    # --- Apps -------------------------------------------------------------
    def reload_apps(self):
        infos = {}
        for info in Gio.AppInfo.get_all():
            if isinstance(info, Gio.DesktopAppInfo) and info.should_show() and info.get_id():
                infos[info.get_id()] = info
        self.infos = infos
        self.search_text = {}
        for app_id, info in infos.items():
            parts = [info.get_name() or "", info.get_generic_name() or "",
                     info.get_executable() or "", app_id.removesuffix(".desktop")]
            parts += info.get_keywords() or []
            self.search_text[app_id] = (_fold(info.get_name()), _fold(" ".join(parts)))
        order = sorted(infos, key=lambda a: _fold(infos[a].get_name()))
        loaded = True
        if not self._loaded:
            loaded = self.layout.load()
            if not loaded or self.layout.version < VERSION:
                self._apply_defaults()
                loaded = False
            self._loaded = True
        if self.layout.sync(order) or not loaded:
            self.layout.save()
        self.icons = {k: v for k, v in self.icons.items() if k in infos}
        if self.query:
            self.set_query(self.query)
        self.page = min(self.page, self.n_pages() - 1)
        self.queue_draw()

    def _apply_defaults(self):
        """Orden de fábrica, como un Mac recién instalado (ver defaults.py)."""
        apps = {a: (self.search_text[a][0], self.categories(a)) for a in self.infos}
        pages, hidden = defaults.build(apps)
        self.layout.reset(pages, hidden)

    def reset_layout(self):
        self.close_folder()
        self._apply_defaults()
        self.layout.save()
        self.labels = {}
        self.page = 0
        self.cur = {}
        if self.query:
            self.set_query(self.query)
        self.animate()

    def hide_app(self, app_id):
        self.layout.hide(app_id)
        self.layout.save()
        if self.open_folder is not None and self.layout.find(self.open_folder) is None:
            self.close_folder()       # la carpeta quedó con una app y se deshizo
        self.page = min(self.page, self.n_pages() - 1)
        self.animate()

    def unhide_app(self, app_id):
        self.layout.unhide(app_id)
        self.layout.save()
        self.animate()

    def unhide_all(self):
        for app_id in sorted(self.layout.hidden, key=lambda a: _fold(self.name_of(a))):
            self.layout.unhide(app_id)
        self.layout.save()
        self.animate()

    def _reload_once(self):
        if self.drag is None:
            self.reload_apps()
        return False

    def categories(self, app_id):
        info = self.infos.get(app_id)
        cats = info.get_categories() if info else None
        return [c for c in (cats or "").split(";") if c]

    def name_of(self, entry):
        if isinstance(entry, Folder):
            return entry.name
        info = self.infos.get(entry)
        return info.get_name() if info else entry

    def _on_theme_changed(self, *_a):
        self.icons = {}
        self.queue_draw()

    def icon(self, app_id):
        surf = self.icons.get(app_id)
        if surf is None and app_id in self.infos and self.icon_size:
            surf = self._load_icon(self.infos[app_id])
            self.icons[app_id] = surf
        return surf

    def _load_icon(self, info):
        scale = self.get_scale_factor()
        pixbuf = self._load_pixbuf(info, self.icon_size, scale)
        if pixbuf is None:
            return None
        return Gdk.cairo_surface_create_from_pixbuf(pixbuf, scale, None)

    def _load_pixbuf(self, info, size, scale):
        theme = Gtk.IconTheme.get_default()
        flags = Gtk.IconLookupFlags.FORCE_SIZE
        pixbuf = None
        if info.get_icon() is not None:
            try:
                found = theme.lookup_by_gicon_for_scale(info.get_icon(), size, scale, flags)
                if found is not None:
                    pixbuf = found.load_icon()
            except GLib.Error:
                pixbuf = None
        if pixbuf is None:
            try:
                pixbuf = theme.load_icon_for_scale("application-x-executable",
                                                   size, scale, flags)
            except GLib.Error:
                return None
        return pixbuf

    def preload(self):
        """Carga los iconos en segundo plano para que la apertura sea inmediata."""
        pending = [a for a in self.layout.all_apps() if a not in self.icons]

        def step():
            for _ in range(8):
                if not pending:
                    return False
                self.icon(pending.pop(0))
            return True

        GLib.idle_add(step, priority=GLib.PRIORITY_LOW)

    # --- Búsqueda ---------------------------------------------------------
    def set_query(self, text):
        if text:
            self.set_jiggle(False)
        self.query = text.strip()
        if self.open_folder is not None:
            self.close_folder()
        q = _fold(self.query)
        if not q:
            self.results = []
        else:
            scored = []
            for app_id in self.layout.all_apps() + sorted(self.layout.hidden):
                name, hay = self.search_text.get(app_id, ("", ""))
                if name.startswith(q):
                    rank = 0
                elif any(w.startswith(q) for w in name.split()):
                    rank = 1
                elif q in name:
                    rank = 2
                elif q in hay:
                    rank = 3
                else:
                    continue
                scored.append((rank, name, app_id))
            self.results = [a for _r, _n, a in sorted(scored)]
        self.sel = 0
        self.page = 0
        self.pos = 0.0
        self.cur = {}
        self.queue_draw()

    def move_selection(self, delta):
        if self.results:
            self.sel = max(0, min(len(self.results) - 1, self.sel + delta))
            self.go_page(self.sel // PER_PAGE)
            self.queue_draw()

    def activate_selection(self):
        if self.results:
            self.launch(self.results[self.sel])

    # --- Mostrar / ocultar ------------------------------------------------
    def appear_to(self, target, then=None):
        self.appear_target = target
        self._after_hide = then
        self.animate()

    def reset(self):
        """Estado al abrir: sin búsqueda, sin carpeta, en la última página vista."""
        self.drag = self.press = None
        self.open_folder = self.closing_folder = None
        self.folder_t = 0.0
        self.swipe = 0.0
        self.page = min(self.page, self.n_pages() - 1)
        self.pos = float(self.page)
        self.cur = {}
        self.set_jiggle(False)

    # --- Modo de edición ----------------------------------------------------
    def set_jiggle(self, on):
        if on == self.jiggle:
            return
        self.jiggle = on
        self._close_hits = []
        self._rot_cache = {}
        if self._jiggle_id:
            GLib.source_remove(self._jiggle_id)
            self._jiggle_id = None
        if on:
            self._jiggle_id = GLib.timeout_add(JIGGLE_FRAME_MS, self._jiggle_frame)
            uninstall.find_removable(dict(self.infos), self._got_removable)
        self.queue_draw()

    def _jiggle_frame(self):
        self.queue_draw()
        return True

    def _got_removable(self, removable):
        self.removable = removable
        self.queue_draw()

    def _cancel_hold(self):
        if self._hold_id:
            GLib.source_remove(self._hold_id)
            self._hold_id = None

    def _on_hold(self):
        self._hold_id = None
        if self.drag is None and not self.swiping and not self.query:
            self._held = True
            self.set_jiggle(True)
        return False

    def _close_hit(self, x, y):
        for cx, cy, r, app_id in self._close_hits:
            if (x - cx) ** 2 + (y - cy) ** 2 <= (r + 4) ** 2:
                return app_id
        return None

    def _uninstall(self, app_id):
        how = self.removable.get(app_id)
        if how is None:
            return
        name = self.name_of(app_id)
        self.set_jiggle(False)
        self.on_close()
        uninstall.uninstall(name, how)

    def launch(self, app_id):
        info = self.infos.get(app_id)
        if info is not None and launch(info):
            self.on_close()

    # --- Geometría --------------------------------------------------------
    def prepare(self, width, height):
        """Antes de mostrarse: iconos y fondo para el tamaño del monitor."""
        g = self.geometry(width, height)
        self.icon_size = g["icon"]
        self.preload()
        self._background(g)

    def geometry(self, W=None, H=None):
        if W is None:
            W, H = self.get_allocated_width(), self.get_allocated_height()
        top = max(100.0, H * 0.14)
        bottom = H - max(130.0, H * 0.14)     # deja lugar a los puntos y al dock
        side = W * 0.10
        cell_w = (W - 2 * side) / COLS
        cell_h = (bottom - top) / (PER_PAGE // COLS)
        icon = int(min(cell_w * 0.62, cell_h - LABEL_GAP - LABEL_H - 10, 112)) // 2 * 2
        return dict(W=W, H=H, top=top, bottom=bottom, side=side, cw=cell_w, ch=cell_h,
                    icon=max(32, icon), dots_y=bottom + (H - bottom) * 0.22)

    def _cell(self, g, idx, ox=0.0, oy=0.0, cols=COLS, cw=None, ch=None):
        """Esquina superior izquierda del icono de la celda idx."""
        cw, ch = cw or g["cw"], ch or g["ch"]
        col, row = idx % cols, idx // cols
        block = g["icon"] + LABEL_GAP + LABEL_H
        return (ox + (col + 0.5) * cw - g["icon"] / 2,
                oy + row * ch + (ch - block) / 2)

    def panel_rect(self, g, folder):
        n = len(folder.apps) + (1 if self._dragging_in(folder) and
                                 self.drag.entry not in folder.apps else 0)
        rows = max(1, min(FROWS, math.ceil(n / FCOLS)))
        pages = math.ceil(n / F_PER_PAGE)
        w = FCOLS * g["cw"] + 2 * PANEL_PAD
        h = rows * g["ch"] + 2 * PANEL_PAD + (22 if pages > 1 else 0)
        cy = (g["top"] + g["bottom"]) / 2 + 20
        return (g["W"] - w) / 2, cy - h / 2, w, h

    def title_rect(self):
        """Dónde va el nombre de la carpeta abierta (para la ventana)."""
        folder = self.open_folder
        if folder is None:
            return None
        g = self.geometry()
        x, y, w, _h = self.panel_rect(g, folder)
        return int(x), int(y - 64), int(w), 44

    def n_pages(self):
        if self.query:
            return max(1, math.ceil(len(self.results) / PER_PAGE))
        n = len(self.layout.pages)
        if self.drag is not None and not self.drag.in_folder:
            n += 1                    # una página vacía al final para soltar
        return max(1, n)

    def page_entries(self, p):
        """Lo que se ve en la página p (con el hueco del arrastre)."""
        if self.query:
            return self.results[p * PER_PAGE:(p + 1) * PER_PAGE]
        src = self.layout.pages[p] if p < len(self.layout.pages) else []
        d = self.drag
        out = list(src)
        if d is not None and not d.in_folder:
            out = [e for e in src if not _same(e, d.entry)]
            if p == self.page and self.drop_index is not None:
                out.insert(min(self.drop_index, len(out)), GAP)
        return out[:PER_PAGE]

    def folder_entries(self, folder):
        apps = list(folder.apps)
        if self._dragging_in(folder):
            apps = [a for a in apps if a != self.drag.entry]
            if self.drop_index is not None:
                apps.insert(min(self.drop_index, len(apps)), GAP)
        return apps

    def _dragging_in(self, folder):
        return self.drag is not None and self.drag.in_folder and self.drag.folder is folder

    def _compute_targets(self, g):
        """Posición de reposo de cada icono, relativa al origen de su página."""
        t = {}
        for p in range(self.n_pages()):
            for i, e in enumerate(self.page_entries(p)):
                if e is not GAP:
                    x, y = self._cell(g, i, g["side"], g["top"])
                    t[e if isinstance(e, Folder) else ("app", e)] = (p, x, y)
        folder = self.open_folder or self.closing_folder
        if folder is not None:
            px, py, _w, _h = self.panel_rect(g, folder)
            for i, e in enumerate(self.folder_entries(folder)):
                if e is GAP:
                    continue
                fp, fi = divmod(i, F_PER_PAGE)
                x, y = self._cell(g, fi, px + PANEL_PAD, py + PANEL_PAD, cols=FCOLS)
                t[("folder", e)] = (fp, x, y)
        self.targets = t

    def _pos_of(self, key):
        """Posición animada (página, x, y) de una clave."""
        tgt = self.targets.get(key)
        if tgt is None:
            return None
        cur = self.cur.get(key)
        if cur is None or cur[0] != tgt[0]:
            self.cur[key] = cur = list(tgt)
        return cur

    def _hit_main(self, g, x, y):
        """Entrada de la página actual bajo (x, y), o None."""
        ox = (self.page - self.pos) * g["W"]
        for i, e in enumerate(self.page_entries(self.page)):
            if e is GAP:
                continue
            ix, iy = self._cell(g, i, g["side"] + ox, g["top"])
            if (ix - 12 <= x <= ix + g["icon"] + 12
                    and iy - 8 <= y <= iy + g["icon"] + LABEL_GAP + LABEL_H + 4):
                return e
        return None

    def _hit_folder(self, g, x, y):
        folder = self.open_folder
        px, py, pw, _ph = self.panel_rect(g, folder)
        ox = (self.folder_page - self.folder_pos) * pw
        for i, e in enumerate(self.folder_entries(folder)):
            fp, fi = divmod(i, F_PER_PAGE)
            if e is GAP or fp != self.folder_page:
                continue
            ix, iy = self._cell(g, fi, px + PANEL_PAD + ox, py + PANEL_PAD, cols=FCOLS)
            if (ix - 12 <= x <= ix + g["icon"] + 12
                    and iy - 8 <= y <= iy + g["icon"] + LABEL_GAP + LABEL_H + 4):
                return e
        return None

    def _cell_index(self, g, x, y, ox, oy, cols, rows, cw, ch):
        col, row = int((x - ox) // cw), int((y - oy) // ch)
        if not (0 <= col < cols) or row < 0:
            return None
        return min(row, rows - 1) * cols + col

    def _dot_at(self, g, x, y, n, cx, cy):
        x0 = cx - (n - 1) * 9
        for i in range(n):
            if abs(x - (x0 + i * 18)) <= 9 and abs(y - cy) <= 10:
                return i
        return None

    # --- Páginas ----------------------------------------------------------
    def go_page(self, p):
        if self.open_folder is not None:
            n = math.ceil(len(self.open_folder.apps) / F_PER_PAGE)
            self.folder_page = max(0, min(n - 1, p))
        else:
            self.page = max(0, min(self.n_pages() - 1, p))
        self.animate()

    def page_step(self, delta):
        cur = self.folder_page if self.open_folder is not None else self.page
        self.go_page(cur + delta)

    def _on_scroll(self, _w, event):
        if self.drag is not None:
            return True
        now = time.monotonic()
        ok, dx, dy = event.get_scroll_deltas()
        if not ok:
            d = event.direction
            step = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.LEFT: -1,
                    Gdk.ScrollDirection.DOWN: 1, Gdk.ScrollDirection.RIGHT: 1}.get(d, 0)
            if step and now - self._wheel_at > WHEEL_COOLDOWN:
                self._wheel_at = now
                self.page_step(step)
            return True
        dev = event.get_source_device()
        src = dev.get_source() if dev is not None else None
        is_wheel = (src == Gdk.InputSource.MOUSE or
                    (not self.swiping and (dx, dy) != (0, 0) and
                     all(abs(v) >= 1 and float(v).is_integer() for v in (dx, dy) if v)))
        if is_wheel:
            step = dy or dx
            if step and now - self._wheel_at > WHEEL_COOLDOWN:
                self._wheel_at = now
                self.page_step(1 if step > 0 else -1)
            return True
        if event.is_scroll_stop_event():
            self._end_swipe()
            return True
        delta = dx if abs(dx) >= abs(dy) else dy
        width = self.get_allocated_width() or 1
        if self.open_folder is not None:
            width = self.panel_rect(self.geometry(), self.open_folder)[2]
        self.swiping = True
        self.swipe += delta * SWIPE_GAIN / width
        if self._swipe_end_id is not None:
            GLib.source_remove(self._swipe_end_id)
        self._swipe_end_id = GLib.timeout_add(SWIPE_IDLE_MS, self._end_swipe)
        self.animate()
        return True

    def _end_swipe(self):
        if self._swipe_end_id is not None:
            GLib.source_remove(self._swipe_end_id)
            self._swipe_end_id = None
        if self.swiping:
            s, self.swipe, self.swiping = self.swipe, 0.0, False
            if s > SWIPE_END:
                self.page_step(1)
            elif s < -SWIPE_END:
                self.page_step(-1)
            self.animate()
        return False

    def _rubber(self, pos, n):
        """Resistencia al pasar del primer o del último elemento."""
        if pos < 0:
            return pos * 0.3
        if pos > n - 1:
            return n - 1 + (pos - (n - 1)) * 0.3
        return pos

    # --- Carpetas ---------------------------------------------------------
    def open(self, folder):
        self.open_folder = folder
        self.closing_folder = None
        self.folder_page = 0
        self.folder_pos = 0.0
        self.animate()
        self.on_folder(folder)

    def close_folder(self):
        if self.open_folder is None:
            return
        self.closing_folder = self.open_folder
        self.open_folder = None
        self.layout.normalize()
        self.layout.save()
        self.animate()
        self.on_folder(None)

    def rename_folder(self, name):
        if self.open_folder is not None:
            self.open_folder.name = name.strip() or "Sin título"
            self.labels = {}
            self.queue_draw()

    # --- Animación --------------------------------------------------------
    def animate(self):
        if self._tick_id is None:
            self._last = None
            self._tick_id = self.add_tick_callback(self._tick)

    def _tick(self, _w, clock):
        now = clock.get_frame_time() / 1e6
        dt = 1 / 60 if self._last is None else min(0.05, now - self._last)
        self._last = now
        busy = False

        step = dt / APPEAR_TIME
        if self.appear < self.appear_target:
            self.appear = min(self.appear_target, self.appear + step)
        elif self.appear > self.appear_target:
            self.appear = max(self.appear_target, self.appear - step)
        if self.appear != self.appear_target:
            busy = True
        elif self.appear == 0 and self._after_hide is not None:
            cb, self._after_hide = self._after_hide, None
            cb()

        ft = 1.0 if self.open_folder is not None else 0.0
        if self.folder_t != ft:
            d = dt / FOLDER_TIME
            self.folder_t = min(ft, self.folder_t + d) if ft > self.folder_t \
                else max(ft, self.folder_t - d)
            busy = True
        elif ft == 0:
            self.closing_folder = None

        k = min(1.0, dt * 12)
        if self.open_folder is not None:
            n = max(1, math.ceil(len(self.open_folder.apps) / F_PER_PAGE))
            target = self._rubber(self.folder_page + self.swipe, n)
            if self.swiping:
                self.folder_pos = target
            else:
                self.folder_pos += (target - self.folder_pos) * k
                if abs(self.folder_pos - target) < 0.001:
                    self.folder_pos = target
                else:
                    busy = True
        else:
            target = self._rubber(self.page + self.swipe, self.n_pages())
            if self.swiping:
                self.pos = target
            else:
                self.pos += (target - self.pos) * k
                if abs(self.pos - target) < 0.001:
                    self.pos = target
                else:
                    busy = True

        g = self.geometry()
        self._compute_targets(g)
        for key, (p, x, y) in self.targets.items():
            cur = self.cur.get(key)
            if cur is None or cur[0] != p:
                self.cur[key] = [p, x, y]
                continue
            cur[1] += (x - cur[1]) * k
            cur[2] += (y - cur[2]) * k
            if abs(cur[1] - x) > 0.3 or abs(cur[2] - y) > 0.3:
                busy = True
            else:
                cur[1], cur[2] = x, y

        if self.drag is not None:
            self._drag_timers(g, time.monotonic())
            busy = True
        self.queue_draw()
        if not busy and not self.swiping:
            self._tick_id = None
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    # --- Mouse ------------------------------------------------------------
    def _on_press(self, _w, event):
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3 and self.drag is None:
            self._context_menu(event)
            return True
        if event.type != Gdk.EventType.BUTTON_PRESS or event.button != 1:
            return True
        if self.jiggle:
            app_id = self._close_hit(event.x, event.y)
            if app_id is not None:
                self._uninstall(app_id)
                return True
        g = self.geometry()
        if self.open_folder is not None:
            px, py, pw, ph = self.panel_rect(g, self.open_folder)
            inside = px <= event.x <= px + pw and py <= event.y <= py + ph
            entry = self._hit_folder(g, event.x, event.y) if inside else None
            self.press = (entry, event.x, event.y, inside)
        else:
            self.press = (self._hit_main(g, event.x, event.y), event.x, event.y, False)
        self._held = False
        if self.press[0] is not None and not self.jiggle and not self.query:
            self._hold_id = GLib.timeout_add(HOLD_TIME_MS, self._on_hold)
        self.queue_draw()
        return True

    def _on_motion(self, _w, event):
        if self.press is None:
            return True
        entry, px, py, in_folder = self.press
        if self.drag is None:
            moved = math.hypot(event.x - px, event.y - py) > DRAG_START
            if not moved:
                return True
            self._cancel_hold()
            if entry is None:
                # Arrastrar el fondo con el mouse también pasa de página.
                width = self.get_allocated_width() or 1
                if self.open_folder is not None:
                    width = self.panel_rect(self.geometry(), self.open_folder)[2]
                self.swiping = True
                self.swipe = -(event.x - px) / width
                self.animate()
                return True
            if self.query:
                return True
            self._start_drag(entry, in_folder)
        if (isinstance(self.drag.entry, str) and not self.query
                and event.y >= self.get_allocated_height() - DOCK_ZONE):
            self._handoff_to_dock(event)
            return True
        self.drag.x, self.drag.y = event.x, event.y
        self._update_drop(self.geometry(), time.monotonic())
        self.animate()
        return True

    def _on_release(self, _w, event):
        if event.button != 1 or self.press is None:
            return True
        entry, px, py, inside = self.press
        self.press = None
        self._cancel_hold()
        g = self.geometry()
        if self._held and self.drag is None:
            # Soltar después de mantener apretado: solo entra al modo de edición.
            self._held = False
            self.queue_draw()
            return True
        if self.drag is not None:
            self._drop()
        elif self.swiping:
            self._end_swipe()
        elif self.open_folder is not None:
            if not inside:
                self.close_folder()
            elif entry is not None and self._hit_folder(g, event.x, event.y) == entry:
                if not self.jiggle:
                    self.launch(entry)
            else:
                n = math.ceil(len(self.open_folder.apps) / F_PER_PAGE)
                x, y, w, h = self.panel_rect(g, self.open_folder)
                dot = self._dot_at(g, event.x, event.y, n, x + w / 2, y + h - 18)
                if dot is not None:
                    self.go_page(dot)
        elif entry is not None and _same(self._hit_main(g, event.x, event.y), entry):
            if isinstance(entry, Folder):
                self.open(entry)
            elif not self.jiggle:
                self.launch(entry)
        else:
            dot = self._dot_at(g, event.x, event.y, self.n_pages(), g["W"] / 2, g["dots_y"])
            if dot is not None and self.n_pages() > 1:
                self.go_page(dot)
            elif entry is None and self.jiggle:
                self.set_jiggle(False)    # clic en el fondo: sale del modo de edición
            elif entry is None:
                self.on_close()
        self.queue_draw()
        return True

    # --- Menú contextual -----------------------------------------------------
    def _context_menu(self, event):
        self._cancel_hold()
        self.press = None
        g = self.geometry()
        if self.open_folder is not None:
            px, py, pw, ph = self.panel_rect(g, self.open_folder)
            if not (px <= event.x <= px + pw and py <= event.y <= py + ph):
                self.close_folder()
                return
            entry = self._hit_folder(g, event.x, event.y)
        else:
            entry = self._hit_main(g, event.x, event.y)

        menu = Gtk.Menu()

        def add(label, cb=None, into=menu):
            item = Gtk.MenuItem(label=label)
            if cb is not None:
                item.connect("activate", lambda *_a: cb())
            into.append(item)
            return item

        if isinstance(entry, Folder):
            add("Abrir", lambda: self.open(entry))
        elif entry is not None:
            add("Abrir", lambda: self.launch(entry))
            menu.append(Gtk.SeparatorMenuItem())
            if entry in self.layout.hidden:
                add("Mostrar en el Launchpad", lambda: self.unhide_app(entry))
            else:
                add("Ocultar del Launchpad", lambda: self.hide_app(entry))
        else:
            hidden = sorted(self.layout.hidden, key=lambda a: _fold(self.name_of(a)))
            item = add(f"Apps ocultas ({len(hidden)})")
            if hidden:
                sub = Gtk.Menu()
                for app_id in hidden:
                    add(self.name_of(app_id), lambda a=app_id: self.unhide_app(a), into=sub)
                sub.append(Gtk.SeparatorMenuItem())
                add("Mostrar todas", self.unhide_all, into=sub)
                item.set_submenu(sub)
            else:
                item.set_sensitive(False)
            menu.append(Gtk.SeparatorMenuItem())
            reset = add("Restablecer orden")
            sub = Gtk.Menu()
            add("Restablecer: se pierden las carpetas y el orden actual",
                self.reset_layout, into=sub)
            reset.set_submenu(sub)
        menu.show_all()
        menu.attach_to_widget(self, None)
        self._menu = menu             # que no lo recoja el recolector mientras se ve
        menu.popup_at_pointer(event)
        self.queue_draw()

    # --- Arrastrar --------------------------------------------------------
    def _start_drag(self, entry, in_folder):
        self.drag = Drag(entry, self.open_folder if in_folder else None)
        if in_folder:
            self.drop_index = self.open_folder.apps.index(entry)
        else:
            pos = self.layout.find(entry)
            self.drop_index = pos[1] if pos and pos[0] == self.page else None
        self.merge_target = None
        self.pending_index = None
        self.edge_since = None

    def _update_drop(self, g, now):
        d = self.drag
        if d.in_folder:
            folder = d.folder
            px, py, pw, ph = self.panel_rect(g, folder)
            if not (px - 30 <= d.x <= px + pw + 30 and py - 30 <= d.y <= py + ph + 30):
                # Sacar la app de la carpeta: la carpeta se cierra.
                folder.apps.remove(d.entry)
                d.in_folder = False
                self.drop_index = None
                self.close_folder()
                self._update_drop(g, now)
                return
            rows = max(1, math.ceil((len(folder.apps)) / FCOLS))
            idx = self._cell_index(g, d.x, d.y, px + PANEL_PAD, py + PANEL_PAD,
                                   FCOLS, min(FROWS, rows), g["cw"], g["ch"])
            if idx is not None:
                self.drop_index = min(self.folder_page * F_PER_PAGE + idx, len(folder.apps) - 1)
            return
        idx = self._cell_index(g, d.x, d.y, g["side"], g["top"], COLS,
                               PER_PAGE // COLS, g["cw"], g["ch"])
        if idx is None or not (g["top"] <= d.y <= g["bottom"]):
            self.merge_target = None
            self.pending_index = None
            return
        arr = self.page_entries(self.page)
        target = arr[idx] if idx < len(arr) else None
        # Centro de un icono: preparar la carpeta, sin mover nada. Antes el
        # hueco se corría a esa celda apenas entraba el cursor y el icono de
        # destino se escapaba, así que nunca se llegaba a crear la carpeta.
        if target is not None and target is not GAP and isinstance(d.entry, str):
            ix, iy = self._cell(g, idx, g["side"], g["top"])
            c = g["icon"] / 2
            if math.hypot(d.x - (ix + c), d.y - (iy + c)) < g["icon"] * MERGE_RADIUS:
                if self.merge_target is not target:
                    self.merge_target, self.merge_since = target, now
                self.pending_index = None
                return
        self.merge_target = None
        # Entre iconos: reacomodar solo si el cursor se queda quieto un momento.
        n = len([e for e in arr if e is not GAP])
        want = min(idx, n)
        if want == self.drop_index:
            self.pending_index = None
        elif want != self.pending_index:
            self.pending_index, self.pending_since = want, now

    def _drag_timers(self, g, now):
        d = self.drag
        if d.in_folder:
            return
        if self.pending_index is not None and now - self.pending_since >= REORDER_DWELL:
            self.drop_index, self.pending_index = self.pending_index, None
        edge = g["W"] * EDGE
        direction = -1 if d.x < edge else (1 if d.x > g["W"] - edge else 0)
        if direction == 0:
            self.edge_since = None
            return
        if self.edge_since is None:
            self.edge_since = now
        elif now - self.edge_since >= EDGE_DWELL:
            self.edge_since = now
            new = max(0, min(self.n_pages() - 1, self.page + direction))
            if new != self.page:
                self.page = new
                self.merge_target = None
                self.pending_index = None
                self.drop_index = len([e for e in self.page_entries(new) if e is not GAP])

    def merging(self):
        return (self.merge_target is not None and self.drag is not None
                and time.monotonic() - self.merge_since >= MERGE_DWELL)

    def _drop(self):
        merge = self.merging()
        if not merge and self.pending_index is not None:
            self.drop_index = self.pending_index      # soltó donde está el cursor
        d, self.drag = self.drag, None
        if d.in_folder:
            folder = d.folder
            folder.apps.remove(d.entry)
            folder.apps.insert(min(self.drop_index or 0, len(folder.apps)), d.entry)
        else:
            merged = None
            if merge:
                merged = self.layout.merge(d.entry, self.merge_target, self.categories)
            if merged is None:
                self.layout.remove(d.entry)
                idx = self.drop_index
                if idx is None:
                    idx = len(self.layout.pages[self.page]) \
                        if self.page < len(self.layout.pages) else 0
                self.layout.insert(self.page, idx, d.entry)
            self.layout.normalize()
        self.layout.save()
        self.merge_target = None
        self.pending_index = None
        self.drop_index = None
        self.edge_since = None
        self.page = min(self.page, self.n_pages() - 1)
        self.animate()

    def cancel_drag(self):
        d, self.drag = self.drag, None
        self.press = None
        if d is not None and d.folder is not None and not d.in_folder:
            d.folder.apps.append(d.entry)     # vuelve a su carpeta
        self.merge_target = self.drop_index = self.pending_index = None
        self.page = min(self.page, self.n_pages() - 1)
        self.animate()

    # --- Pasar una app al dock ----------------------------------------------
    def _handoff_to_dock(self, event):
        """El icono llegó a la franja del dock: el arrastre interno se convierte
        en uno de GTK, que el compositor dibuja encima del dock y que CataDock
        acepta para fijar la app. La cuadrícula queda como estaba."""
        app_id = self.drag.entry
        self.cancel_drag()
        self._dnd_app = app_id
        targets = Gtk.TargetList.new([])
        targets.add(Gdk.atom_intern(APP_TARGET, False), Gtk.TargetFlags.OTHER_APP, 0)
        self.drag_begin_with_coordinates(targets, Gdk.DragAction.COPY, 1, event,
                                         int(event.x), int(event.y))

    def _on_dnd_begin(self, _w, ctx):
        info = self.infos.get(self._dnd_app)
        size = self.geometry()["icon"]
        pixbuf = self._load_pixbuf(info, size, 1) if info is not None else None
        if pixbuf is not None:
            Gtk.drag_set_icon_pixbuf(ctx, pixbuf, size // 2, size // 2)

    def _on_dnd_data_get(self, _w, _ctx, data, _info, _time):
        if self._dnd_app:
            data.set(Gdk.atom_intern(APP_TARGET, False), 8, self._dnd_app.encode())

    def _on_dnd_end(self, _w, _ctx):
        self._dnd_app = None
        self.press = None
        self.queue_draw()

    # --- Dibujo -----------------------------------------------------------
    def _background(self, g):
        scale = self.get_scale_factor()
        key = (g["W"], g["H"], scale)
        if self.bg_key != key and g["W"] > 0 and g["H"] > 0:
            self.bg = background.load(g["W"] * scale, g["H"] * scale)
            self.bg.set_device_scale(scale, scale)
            self.bg_key = key
        return self.bg

    def _label(self, text, width):
        scale = self.get_scale_factor()
        key = (text, int(width), scale)
        surf = self.labels.get(key)
        if surf is not None:
            return surf
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(width) * scale, LABEL_H * scale)
        surf.set_device_scale(scale, scale)
        cr = cairo.Context(surf)
        lay = PangoCairo.create_layout(cr)
        font = Pango.FontDescription.from_string("Inter, Cantarell, sans-serif")
        font.set_absolute_size(13 * Pango.SCALE)
        lay.set_font_description(font)
        lay.set_text(text, -1)
        lay.set_width(int(width) * Pango.SCALE)
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_alignment(Pango.Alignment.CENTER)
        lay.set_single_paragraph_mode(True)
        for dx, dy, a in ((0, 1, 0.55), (0, 0, 1.0)):
            cr.move_to(dx, 1 + dy)
            if a < 1:
                cr.set_source_rgba(0, 0, 0, a)
            else:
                cr.set_source_rgba(1, 1, 1, 1)
            PangoCairo.show_layout(cr, lay)
        if len(self.labels) > 600:
            self.labels = {}
        self.labels[key] = surf
        return surf

    def _paint_surface(self, cr, surf, x, y, size, alpha=1.0, dark=0.0, fast=False):
        if surf is None:
            return
        sw = surf.get_width() / self.get_scale_factor()
        cr.save()
        cr.translate(x, y)
        k = size / sw
        cr.scale(k, k)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR if fast else cairo.FILTER_GOOD)
        cr.paint_with_alpha(alpha)
        if dark:
            cr.set_source_rgba(0, 0, 0, dark)
            cr.mask_surface(surf, 0, 0)
        cr.restore()

    def _draw_folder_icon(self, cr, folder, x, y, size, alpha=1.0):
        inner = size * 0.86
        ox, oy = x + (size - inner) / 2, y + (size - inner) / 2
        rounded(cr, ox, oy, inner, inner, inner * 0.22)
        cr.set_source_rgba(1, 1, 1, 0.26 * alpha)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.18 * alpha)
        cr.set_line_width(1)
        cr.stroke()
        pad = inner * 0.12
        mini = (inner - 2 * pad) / 3
        for i, app in enumerate(folder.apps[:9]):
            r, c = divmod(i, 3)
            m = mini * 0.84
            self._paint_surface(cr, self.icon(app), ox + pad + c * mini + (mini - m) / 2,
                                oy + pad + r * mini + (mini - m) / 2, m, alpha)

    def _draw_entry(self, cr, g, entry, x, y, alpha=1.0, label=True, dark=0.0, wobble=True):
        size = g["icon"]
        wobble = wobble and self.jiggle
        if wobble:
            # Cada icono oscila con su propia fase. Los iconos girados se
            # calculan una vez por ángulo (JIGGLE_STEPS) y luego solo se copian:
            # girarlos en cada cuadro le costaba ~7 ms a la CPU.
            key = entry if not isinstance(entry, Folder) else ("folder", entry.name,
                                                                  tuple(entry.apps[:9]))
            phase = (hash(key) % 97) / 97
            wave = math.sin(2 * math.pi * (time.monotonic() * JIGGLE_HZ + phase))
            half = JIGGLE_STEPS // 2
            surf, pad = self._rotated(entry, key, round(wave * half), size)
            cr.set_source_surface(surf, x - pad, y - pad)
            cr.paint_with_alpha(alpha)
            if dark:
                cr.set_source_rgba(0, 0, 0, dark)
                cr.mask_surface(surf, x - pad, y - pad)
        elif isinstance(entry, Folder):
            self._draw_folder_icon(cr, entry, x, y, size, alpha)
        else:
            self._paint_surface(cr, self.icon(entry), x, y, size, alpha, dark)
        if label:
            lw = g["cw"] - 8
            lbl = self._label(self.name_of(entry), lw)
            cr.set_source_surface(lbl, x + size / 2 - lw / 2, y + size + LABEL_GAP)
            cr.paint_with_alpha(alpha)
        if wobble and not isinstance(entry, Folder) and entry in self.removable and alpha > 0.5:
            r = max(10.0, size * 0.12)
            bx, by = x + size * 0.10, y + size * 0.10
            cr.arc(bx, by, r, 0, 2 * math.pi)
            cr.set_source_rgba(0.30, 0.30, 0.32, 0.95)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.85)
            cr.set_line_width(1.2)
            cr.stroke()
            k = r * 0.40
            cr.move_to(bx - k, by - k)
            cr.line_to(bx + k, by + k)
            cr.move_to(bx + k, by - k)
            cr.line_to(bx - k, by + k)
            cr.set_line_width(max(1.6, r * 0.18))
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.stroke()
            dx, dy = cr.user_to_device(bx, by)
            self._close_hits.append((dx, dy, r, entry))

    def _rotated(self, entry, key, step, size):
        """(superficie, margen): el icono girado step * JIGGLE_DEG / (JIGGLE_STEPS // 2)."""
        cache_key = (key, step, size)
        found = self._rot_cache.get(cache_key)
        if found is not None:
            return found
        scale = self.get_scale_factor()
        pad = int(size * 0.06) + 2
        full = size + 2 * pad
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, full * scale, full * scale)
        surf.set_device_scale(scale, scale)
        cr = cairo.Context(surf)
        cr.translate(full / 2, full / 2)
        cr.rotate(math.radians(JIGGLE_DEG) * step / (JIGGLE_STEPS // 2))
        cr.translate(-full / 2, -full / 2)
        if isinstance(entry, Folder):
            self._draw_folder_icon(cr, entry, pad, pad, size)
        else:
            self._paint_surface(cr, self.icon(entry), pad, pad, size)
        self._rot_cache[cache_key] = (surf, pad)
        return surf, pad

    def _draw_dots(self, cr, n, current, cx, cy, alpha):
        if n <= 1:
            return
        x0 = cx - (n - 1) * 9
        for i in range(n):
            a = 0.95 if i == current else 0.35
            cr.set_source_rgba(1, 1, 1, a * alpha)
            cr.arc(x0 + i * 18, cy, 3.5, 0, 2 * math.pi)
            cr.fill()

    def _draw(self, _w, cr):
        g = self.geometry()
        if g["icon"] != self.icon_size:
            self.icon_size = g["icon"]
            self.icons = {}
            self.preload()
        self._compute_targets(g)
        t = _ease(self.appear) if self.appear_target else 1 - _ease(1 - self.appear)

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        self._close_hits = []
        bg = self._background(g)
        if bg is not None:
            cr.set_source_surface(bg, 0, 0)
            cr.paint_with_alpha(t)

        # Apertura: la cuadrícula llega desde una escala 1.1 con fundido.
        zoom = t < 1
        if zoom:
            cr.push_group()
            s = 1.1 - 0.1 * t
            cr.translate(g["W"] / 2, g["H"] / 2)
            cr.scale(s, s)
            cr.translate(-g["W"] / 2, -g["H"] / 2)

        ft = _ease(self.folder_t)
        main_alpha = 1 - 0.9 * ft
        dragged = self.drag.entry if self.drag is not None else None
        merge = self.merge_target if self.merging() else None
        pressed = self.press[0] if self.press is not None and self.drag is None else None
        p0 = int(math.floor(self.pos))
        for p in (p0, p0 + 1):
            if not 0 <= p < self.n_pages():
                continue
            ox = (p - self.pos) * g["W"]
            if abs(ox) >= g["W"]:
                continue
            for i, e in enumerate(self.page_entries(p)):
                if e is GAP:
                    continue
                key = e if isinstance(e, Folder) else ("app", e)
                cur = self._pos_of(key)
                x, y = (cur[1], cur[2]) if cur else self._cell(g, i, g["side"], g["top"])
                x += ox
                if e is merge:
                    pad = g["icon"] * 0.12
                    rounded(cr, x - pad, y - pad, g["icon"] + 2 * pad, g["icon"] + 2 * pad,
                            g["icon"] * 0.26)
                    cr.set_source_rgba(1, 1, 1, 0.3 * main_alpha)
                    cr.fill()
                if self.query and p * PER_PAGE + i == self.sel:
                    pad = 10
                    rounded(cr, x - pad, y - pad, g["icon"] + 2 * pad,
                            g["icon"] + LABEL_GAP + LABEL_H + 2 * pad, 12)
                    cr.set_source_rgba(1, 1, 1, 0.22)
                    cr.fill()
                closing = self.closing_folder if self.open_folder is None else self.open_folder
                a = main_alpha if e is not closing else main_alpha * (1 - ft)
                dark = 0.35 if pressed is not None and _same(e, pressed) else 0.0
                self._draw_entry(cr, g, e, x, y, a, dark=dark)
        if self.query and not self.results:
            self._draw_message(cr, g, "Sin resultados")
        n = self.n_pages()
        self._draw_dots(cr, n, self.page, g["W"] / 2, g["dots_y"], main_alpha)

        folder = self.open_folder or self.closing_folder
        if folder is not None and ft > 0:
            cr.set_source_rgba(0, 0, 0, 0.18 * ft)
            cr.paint()
            self._draw_panel(cr, g, folder, ft, pressed)

        if zoom:
            cr.pop_group_to_source()
            cr.paint_with_alpha(t)

        if self.drag is not None:
            size = g["icon"] * 1.08
            self._draw_entry(cr, g, dragged, self.drag.x - size / 2, self.drag.y - size / 2,
                             0.9, label=False, wobble=False)
        return False

    def _draw_panel(self, cr, g, folder, ft, pressed):
        x, y, w, h = self.panel_rect(g, folder)
        cr.save()
        s = 0.92 + 0.08 * ft
        cx, cy = x + w / 2, y + h / 2
        cr.translate(cx, cy)
        cr.scale(s, s)
        cr.translate(-cx, -cy)
        # Vidrio esmerilado: debajo del panel solo se ve el fondo, no la cuadrícula.
        if self.bg is not None:
            cr.save()
            rounded(cr, x, y, w, h, 26)
            cr.clip()
            cr.identity_matrix()
            cr.set_source_surface(self.bg, 0, 0)
            cr.paint_with_alpha(ft)
            cr.restore()
        rounded(cr, x, y, w, h, 26)
        cr.set_source_rgba(0.88, 0.88, 0.9, 0.36 * ft)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.2 * ft)
        cr.set_line_width(1)
        cr.stroke()
        rounded(cr, x, y, w, h, 26)
        cr.clip()
        pages = max(1, math.ceil(len(self.folder_entries(folder)) / F_PER_PAGE))
        for i, e in enumerate(self.folder_entries(folder)):
            if e is GAP:
                continue
            fp = i // F_PER_PAGE
            ox = (fp - self.folder_pos) * w
            if abs(ox) >= w:
                continue
            cur = self._pos_of(("folder", e))
            if cur is None:
                continue
            dark = 0.35 if pressed is not None and _same(e, pressed) else 0.0
            self._draw_entry(cr, g, e, cur[1] + ox, cur[2], ft, dark=dark)
        cr.reset_clip()
        self._draw_dots(cr, pages, self.folder_page, cx, y + h - 18, ft)
        cr.restore()

    def _draw_message(self, cr, g, text):
        lbl = self._label(text, 300)
        cr.set_source_surface(lbl, g["W"] / 2 - 150, (g["top"] + g["bottom"]) / 2 - LABEL_H)
        cr.paint()
