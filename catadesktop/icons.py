"""Los íconos del escritorio sobre el fondo: selección, teclado, menús,
renombrar y arrastrar y soltar, como el Finder de Catalina.

IconLayer no tiene ventana propia: dibuja en el DrawingArea de la ventana de
fondo del monitor principal (app.Background) y escucha sus eventos. Los íconos
se pintan desde superficies en caché (render.IconCache); los cambios de
selección y el recuadro solo vuelven a dibujar los rectángulos que cambian.

Teclas (con Toshy, ⌘ llega como Ctrl):
    Enter renombrar · Espacio Vista rápida · ⌘⌫/Supr papelera · ⌘O/⌘↓ abrir
    ⌘A todo · ⌘C copiar · ⌘V pegar · ⌘I información · ⌘⇧N nueva carpeta
    flechas mover la selección · Esc deseleccionar
"""

import math

import cairo
from gi.repository import Gdk, Gio, GLib, Gtk

from . import actions, render, stacks
from .layout import CELL_H, CELL_W, SORTS, Grid

DRAG_THRESHOLD = 5
BAND_FILL = (1, 1, 1, 0.18)
BAND_LINE = (1, 1, 1, 0.55)


def _intersects(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _inside(x, y, r, pad=0):
    return r[0] - pad <= x < r[0] + r[2] + pad and r[1] - pad <= y < r[1] + r[3] + pad


def _union(rects):
    rects = [r for r in rects if r is not None]
    if not rects:
        return None
    x0 = min(r[0] for r in rects)
    y0 = min(r[1] for r in rects)
    x1 = max(r[0] + r[2] for r in rects)
    y1 = max(r[1] + r[3] for r in rects)
    return (x0, y0, x1 - x0, y1 - y0)


class Hit:
    """Un ícono ubicado: la celda y las cajas de imagen y etiqueta en
    coordenadas de la ventana."""

    def __init__(self, item, cell, rect, box, labels):
        self.item, self.cell, self.rect = item, cell, rect
        self.box, self.labels = box, labels

    def contains(self, x, y):
        return _inside(x, y, self.box, 3) or any(_inside(x, y, r, 1) for r in self.labels)

    def touches(self, band):
        return _intersects(self.box, band) or any(_intersects(r, band) for r in self.labels)


class IconLayer:
    def __init__(self, window, area, overlay, shared):
        self.window, self.area, self.overlay = window, area, overlay
        self.shared = shared                # App: model, layout, thumbs, cache
        self.hits = []
        self.grid = None
        self.selection = set()
        self.anchor = None                  # última clave tocada (Shift, flechas)
        self.focused = False
        self.band = None                    # (x0, y0, x1, y1)
        self.band_base = set()
        self.press = None                   # dict del botón apretado
        self.dragging = []                  # claves arrastradas
        self.drag_offset = (0, 0)
        self.drop_key = None
        self.entry = None                   # renombrando
        self.pending_rename = None          # nombre a renombrar cuando aparezca
        self._pruned = False

        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK)
        area.connect("button-press-event", self._on_press)
        area.connect("button-release-event", self._on_release)
        area.connect("motion-notify-event", self._on_motion)
        area.connect("size-allocate", lambda *_: self.refresh())
        window.connect("key-press-event", self._on_key)
        window.connect("focus-in-event", lambda *_: self._set_focus(True))
        window.connect("focus-out-event", lambda *_: self._set_focus(False))

        targets = Gtk.TargetList.new([])
        targets.add_uri_targets(0)
        self.targets = targets
        area.drag_dest_set(0, [], Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        area.drag_dest_add_uri_targets()
        area.connect("drag-begin", self._on_drag_begin)
        area.connect("drag-data-get", self._on_drag_get)
        area.connect("drag-end", self._on_drag_end)
        area.connect("drag-motion", self._on_drag_motion)
        area.connect("drag-leave", lambda *_: self._set_drop(None))
        area.connect("drag-drop", self._on_drag_drop)
        area.connect("drag-data-received", self._on_drag_data)

    # --- modelo → íconos ubicados -----------------------------------------

    def items(self):
        """Lo que va en el escritorio (con pilas si están activas)."""
        its = self.shared.model.items()
        if self.shared.layout.settings["use_stacks"]:
            its = stacks.group(its)
        return its

    def all_items(self):
        """Ítems y, con pilas, también sus archivos (para buscar por clave)."""
        out = []
        for it in self.items():
            out.append(it)
            out.extend(it.children)
        return out

    def refresh(self):
        # El tamaño del monitor, no el de la ventana: GTK le da antes uno
        # provisional y con ese la grilla quedaba de una fila (y se guardaba).
        g = self.window.monitor.get_geometry()
        alloc = self.area.get_allocation()
        if (alloc.width, alloc.height) != (g.width, g.height) and alloc.width > 1:
            if abs(alloc.width - g.width) > 2 or abs(alloc.height - g.height) > 2:
                return
        self.grid = Grid(g.width, g.height)
        its = self.items()
        placed = self.shared.layout.arrange(its, self.grid)
        cache = self.shared.cache
        self.hits = []
        for it, cell in placed:
            x, y, w, h = self.grid.rect(cell)
            _s, box, labels = cache.get(it, render.NORMAL)
            self.hits.append(Hit(it, cell, (x, y, w, h),
                                 (x + box[0], y + box[1], box[2], box[3]),
                                 [(x + r[0], y + r[1], r[2], r[3]) for r in labels]))
        keys = {h.item.key for h in self.hits}
        if not self._pruned and not self.shared.layout.settings["use_stacks"]:
            self._pruned = True             # una vez por arranque
            self.shared.layout.forget_missing(keys)
        self.selection &= keys
        if self.pending_rename in keys:
            name, self.pending_rename = self.pending_rename, None
            self.selection = {name}
            GLib.idle_add(self.start_rename)
        cache.prune({it.key for it in self.all_items()})
        self.area.queue_draw()

    def hit_at(self, x, y):
        for h in reversed(self.hits):
            if h.contains(x, y):
                return h
        return None

    def selected(self):
        return [h.item for h in self.hits if h.item.key in self.selection]

    def selected_files(self):
        """Los ítems seleccionados con las pilas cambiadas por sus archivos."""
        out = []
        for it in self.selected():
            out.extend(it.children if it.kind == "stack" else [it])
        return out

    # --- dibujo ----------------------------------------------------------

    def draw(self, cr):
        cache = self.shared.cache
        cx0, cy0, cx1, cy1 = cr.clip_extents()
        clip = (cx0, cy0, cx1 - cx0, cy1 - cy0)
        for h in self.hits:
            if not _intersects(h.rect, clip):
                continue
            if self.entry is not None and h.item.key in self.selection and len(self.selection) == 1:
                state = render.NORMAL           # la etiqueta la tapa el Entry
            elif h.item.key == self.drop_key:
                state = render.DROP
            elif h.item.key in self.selection:
                state = render.SELECTED if self.focused else render.SELECTED_INACTIVE
            else:
                state = render.NORMAL
            surf, _b, _l = cache.get(h.item, state)
            cr.set_source_surface(surf, h.rect[0], h.rect[1])
            cr.paint()
        if self.band is not None:
            x, y, w, h = self._band_rect()
            cr.rectangle(x + 0.5, y + 0.5, w, h)
            cr.set_source_rgba(*BAND_FILL)
            cr.fill_preserve()
            cr.set_source_rgba(*BAND_LINE)
            cr.set_line_width(1)
            cr.stroke()

    def _damage(self, rects):
        r = _union(rects)
        if r is not None:
            self.area.queue_draw_area(int(r[0]) - 2, int(r[1]) - 2, int(r[2]) + 4, int(r[3]) + 4)

    def _set_selection(self, keys):
        keys = set(keys)
        changed = keys ^ self.selection
        self.selection = keys
        self._damage([h.rect for h in self.hits if h.item.key in changed])

    def _set_focus(self, on):
        if self.focused != on:
            self.focused = on
            self._damage([h.rect for h in self.hits if h.item.key in self.selection])
        return False

    def _set_drop(self, key):
        if key != self.drop_key:
            old, self.drop_key = self.drop_key, key
            self._damage([h.rect for h in self.hits if h.item.key in (old, key)])

    def _band_rect(self):
        x0, y0, x1, y1 = self.band
        return (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))

    # --- ratón -----------------------------------------------------------

    def _on_press(self, _w, ev):
        if self.entry is not None:
            self.finish_rename(True)
        hit = self.hit_at(ev.x, ev.y)
        mods = ev.state & Gtk.accelerator_get_default_mod_mask()
        ctrl, shift = bool(mods & Gdk.ModifierType.CONTROL_MASK), bool(mods & Gdk.ModifierType.SHIFT_MASK)

        if ev.type == Gdk.EventType._2BUTTON_PRESS and ev.button == 1:
            self.press = None
            if hit is not None and hit.item.kind != "stack":
                actions.open_items(self.selected())
            return True
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True

        if ev.button == 3:
            if hit is not None:
                if hit.item.key not in self.selection:
                    self._set_selection({hit.item.key})
                self.anchor = hit.item.key
                self._item_menu(ev)
            else:
                self._set_selection(set())
                self._desktop_menu(ev)
            return True
        if ev.button != 1:
            return False

        if hit is None:
            if not (ctrl or shift):
                self._set_selection(set())
            self.band = (ev.x, ev.y, ev.x, ev.y)
            self.band_base = set(self.selection)
            return True

        key = hit.item.key
        if ctrl:
            self._set_selection(self.selection ^ {key})
        elif shift:
            self._set_selection(self.selection | {key})
        elif key not in self.selection:
            self._set_selection({key})
        self.anchor = key
        self.press = {"x": ev.x, "y": ev.y, "hit": hit, "mods": ctrl or shift, "event": ev.copy()}
        return True

    def _on_motion(self, _w, ev):
        if self.band is not None:
            old = self._band_rect()
            self.band = (self.band[0], self.band[1], ev.x, ev.y)
            band = self._band_rect()
            inside = {h.item.key for h in self.hits if h.touches(band)}
            self._set_selection(self.band_base | inside)
            self._damage([old, band])
            return True
        p = self.press
        if p is not None and math.hypot(ev.x - p["x"], ev.y - p["y"]) > DRAG_THRESHOLD:
            if p["hit"].item.key not in self.selection:
                self.press = None
                return True
            self.dragging = [p["hit"].item.key] + [k for k in self.selection if k != p["hit"].item.key]
            self.drag_offset = (p["x"] - p["hit"].rect[0], p["y"] - p["hit"].rect[1])
            self.press = None
            self.area.drag_begin_with_coordinates(
                self.targets, Gdk.DragAction.MOVE | Gdk.DragAction.COPY | Gdk.DragAction.LINK,
                1, ev, int(p["x"]), int(p["y"]))
        return True

    def _on_release(self, _w, ev):
        if self.band is not None:
            band = self._band_rect()
            self.band = None
            self._damage([band])
            return True
        p, self.press = self.press, None
        if p is None or ev.button != 1:
            return True
        item = p["hit"].item
        if item.kind == "stack" and not p["mods"]:
            self.shared.layout.toggle_stack(item.key)
            self.refresh()
        elif not p["mods"] and len(self.selection) > 1:
            self._set_selection({item.key})
        return True

    # --- teclado ---------------------------------------------------------

    def _on_key(self, _w, ev):
        if self.entry is not None:
            return False
        mods = ev.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = bool(mods & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(mods & Gdk.ModifierType.SHIFT_MASK)
        k = Gdk.keyval_to_lower(ev.keyval)
        K = Gdk
        if k in (K.KEY_Return, K.KEY_KP_Enter) and not ctrl:
            self.start_rename()
        elif k == K.KEY_space and not ctrl:
            actions.quick_look(self.selected_files())
        elif k == K.KEY_Delete or (ctrl and k == K.KEY_BackSpace):
            actions.trash([it for it in self.selected() if it.kind == "file"])
            actions.trash([c for it in self.selected() if it.kind == "stack" for c in it.children])
        elif ctrl and k in (K.KEY_o, K.KEY_Down):
            actions.open_items(self.selected())
        elif ctrl and k == K.KEY_a:
            self._set_selection({h.item.key for h in self.hits})
        elif ctrl and k == K.KEY_c:
            actions.copy_to_clipboard(self.selected_files())
        elif ctrl and k == K.KEY_v:
            self.paste()
        elif ctrl and k == K.KEY_i:
            uris = [it.uri for it in self.selected() if it.uri] or [self.shared.model.folder.get_uri()]
            actions.show_info(uris)
        elif ctrl and shift and k == K.KEY_n:
            self.new_folder()
        elif k == K.KEY_Escape:
            self._set_selection(set())
        elif k in (K.KEY_Left, K.KEY_Right, K.KEY_Up, K.KEY_Down):
            self._arrow(k, shift)
        else:
            return False
        return True

    def _arrow(self, keyval, extend):
        if not self.hits:
            return
        cur = next((h for h in self.hits if h.item.key == self.anchor), None)
        if cur is None or cur.item.key not in self.selection:
            self.anchor = self.hits[0].item.key
            self._set_selection({self.anchor})
            return
        dx, dy = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0),
                  Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1)}[keyval]
        cx, cy = cur.rect[0] + CELL_W / 2, cur.rect[1] + CELL_H / 2
        best, best_d = None, None
        for h in self.hits:
            vx, vy = h.rect[0] + CELL_W / 2 - cx, h.rect[1] + CELL_H / 2 - cy
            along = vx * dx + vy * dy
            if along <= 0:
                continue
            d = along + 3 * abs(vx * dy + vy * dx)
            if best_d is None or d < best_d:
                best, best_d = h, d
        if best is not None:
            self.anchor = best.item.key
            self._set_selection(self.selection | {best.item.key} if extend else {best.item.key})

    # --- renombrar -------------------------------------------------------

    def start_rename(self):
        sel = self.selected()
        if len(sel) != 1 or sel[0].kind != "file" or self.entry is not None:
            return False
        hit = next(h for h in self.hits if h.item is sel[0])
        e = Gtk.Entry()
        e.get_style_context().add_class("catadesktop-rename")
        e.set_text(hit.item.name)
        e.set_alignment(0.5)
        e.set_has_frame(True)
        w = CELL_W + 24
        e.set_size_request(w, -1)
        e.set_halign(Gtk.Align.START)
        e.set_valign(Gtk.Align.START)
        e.set_margin_start(max(0, int(hit.rect[0] + CELL_W / 2 - w / 2)))
        e.set_margin_top(int(hit.labels[0][1] - 3) if hit.labels else int(hit.rect[1] + render.LABEL_TOP))
        e.connect("activate", lambda *_: self.finish_rename(True))
        e.connect("key-press-event", self._on_entry_key)
        e.connect("focus-out-event", lambda *_: self.finish_rename(True))
        self.entry = (e, hit.item)
        self.overlay.add_overlay(e)
        e.show()
        e.grab_focus()
        stem = hit.item.name if hit.item.is_dir else hit.item.name.rsplit(".", 1)[0]
        e.select_region(0, len(stem) if stem else -1)
        self._damage([hit.rect])
        return False

    def _on_entry_key(self, _e, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.finish_rename(False)
            return True
        return False

    def finish_rename(self, commit):
        if self.entry is None:
            return False
        e, item = self.entry
        self.entry = None
        text = e.get_text()
        GLib.idle_add(e.destroy)
        if commit:
            new = actions.rename(item, text)
            if new is not None:
                self.shared.layout.renamed(item.key, new)
                self.selection = {new}
                self.anchor = new
        self.area.queue_draw()
        return False

    # --- acciones --------------------------------------------------------

    def new_folder(self):
        name = actions.new_folder(self.shared.model.folder)
        if name is not None:
            self.pending_rename = name

    def paste(self):
        uris, cut = actions.clipboard_files()
        if uris:
            actions.transfer(uris, self.shared.model.folder, copy=not cut)

    # --- menús -----------------------------------------------------------

    @staticmethod
    def _mi(label, cb=None, sensitive=True):
        mi = Gtk.MenuItem(label=label)
        if cb is not None:
            mi.connect("activate", lambda *_: cb())
        mi.set_sensitive(sensitive)
        return mi

    def _popup(self, menu, ev):
        menu.show_all()
        menu.attach_to_widget(self.area, None)
        menu.connect("deactivate", lambda m: GLib.idle_add(m.destroy))
        menu.popup_at_pointer(ev)

    def _item_menu(self, ev):
        sel = self.selected()
        files = self.selected_files()
        m = Gtk.Menu()
        if all(it.kind == "volume" for it in sel):
            m.append(self._mi("Abrir", lambda: actions.open_items(sel)))
            m.append(Gtk.SeparatorMenuItem())
            for it in sel:
                m.append(self._mi(f"Expulsar «{it.name}»", lambda it=it: actions.eject(it, self.window)))
            m.append(Gtk.SeparatorMenuItem())
            m.append(self._mi("Obtener información", lambda: actions.show_info([it.uri for it in sel])))
            self._popup(m, ev)
            return
        n = len(files)
        what = f"«{files[0].name}»" if n == 1 else f"{n} ítems"
        if any(it.kind == "stack" for it in sel):
            opened = self.shared.layout.open_stack
            for it in sel:
                if it.kind == "stack":
                    label = "Contraer pila" if opened == it.key else "Expandir pila"
                    m.append(self._mi(label, lambda it=it: (self.shared.layout.toggle_stack(it.key),
                                                            self.refresh())))
            m.append(Gtk.SeparatorMenuItem())
        m.append(self._mi("Abrir", lambda: actions.open_items(files)))
        apps, default = actions.apps_for(files)
        sub = Gtk.Menu()
        for app in apps:
            label = app.get_name() + (" (por omisión)" if default is not None and app.equal(default) else "")
            sub.append(self._mi(label, lambda app=app: actions.open_with(app, files)))
        if apps:
            sub.append(Gtk.SeparatorMenuItem())
        sub.append(self._mi("Otra…", lambda: actions.choose_app(None, files),
                            sensitive=n >= 1 and all(not f.is_dir for f in files)))
        with_ = self._mi("Abrir con")
        with_.set_submenu(sub)
        m.append(with_)
        m.append(Gtk.SeparatorMenuItem())
        m.append(self._mi("Mover a la papelera", lambda: actions.trash(files)))
        m.append(Gtk.SeparatorMenuItem())
        m.append(self._mi("Obtener información", lambda: actions.show_info([f.uri for f in files])))
        m.append(self._mi("Renombrar", self.start_rename,
                          sensitive=len(sel) == 1 and sel[0].kind == "file"))
        m.append(Gtk.SeparatorMenuItem())
        m.append(self._mi(f"Vista rápida de {what}", lambda: actions.quick_look(files),
                          sensitive=any(not f.is_dir for f in files) or n == 1))
        m.append(self._mi(f"Copiar {what}", lambda: actions.copy_to_clipboard(files)))
        self._popup(m, ev)

    def _desktop_menu(self, ev):
        lay = self.shared.layout
        m = Gtk.Menu()
        m.append(self._mi("Nueva carpeta", self.new_folder))
        m.append(Gtk.SeparatorMenuItem())
        m.append(self._mi("Obtener información",
                          lambda: actions.show_info([self.shared.model.folder.get_uri()])))
        m.append(Gtk.SeparatorMenuItem())
        uris, _cut = actions.clipboard_files()
        label = "Pegar ítem" if len(uris) == 1 else (f"Pegar {len(uris)} ítems" if uris else "Pegar")
        m.append(self._mi(label, self.paste, sensitive=bool(uris)))
        m.append(Gtk.SeparatorMenuItem())
        m.append(self._mi("Cambiar fondo de escritorio…", self.shared.change_wallpaper))
        m.append(Gtk.SeparatorMenuItem())
        stacks_mi = Gtk.CheckMenuItem(label="Usar pilas")
        stacks_mi.set_active(lay.settings["use_stacks"])
        stacks_mi.connect("toggled", lambda mi: (lay.set_stacks(mi.get_active()),
                                                 self.shared.refresh()))
        m.append(stacks_mi)
        sort_menu, group = Gtk.Menu(), None
        for key, label in SORTS.items():
            mi = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = mi
            mi.set_active(lay.settings["sort_by"] == key)
            mi.connect("toggled", lambda mi, key=key: mi.get_active() and (
                lay.set_sort(key), self.shared.refresh()))
            sort_menu.append(mi)
        sort_mi = self._mi("Ordenar por")
        sort_mi.set_submenu(sort_menu)
        m.append(sort_mi)
        m.append(self._mi("Limpiar", self.cleanup, sensitive=not lay.settings["use_stacks"]))
        self._popup(m, ev)

    def cleanup(self):
        lay = self.shared.layout
        if lay.settings["sort_by"]:
            lay.set_sort(None)
        lay.cleanup([h.item for h in self.hits], self.grid)
        self.shared.refresh()

    # --- arrastrar y soltar ---------------------------------------------

    def _drag_uris(self):
        out = []
        for key in self.dragging:
            it = next((h.item for h in self.hits if h.item.key == key), None)
            if it is None:
                continue
            for f in (it.children if it.kind == "stack" else [it]):
                if f.uri:
                    out.append(f.uri)
        return out

    def _on_drag_begin(self, _w, ctx):
        """El ícono del arrastre: los íconos elegidos tal como están en la
        pantalla, semitransparentes, agarrados por donde se tomaron."""
        hits = [h for h in self.hits if h.item.key in self.dragging]
        box = _union([h.rect for h in hits])
        if box is None:
            return
        x0, y0, w, h = (int(v) for v in box)
        w, h = min(w, 1200), min(h, 900)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        for hh in hits:
            s, _b, _l = self.shared.cache.get(hh.item, render.SELECTED)
            cr.set_source_surface(s, hh.rect[0] - x0, hh.rect[1] - y0)
            cr.paint_with_alpha(0.7)
        grab = next(hh for hh in hits if hh.item.key == self.dragging[0])
        surf.set_device_offset(-(grab.rect[0] - x0 + self.drag_offset[0]),
                               -(grab.rect[1] - y0 + self.drag_offset[1]))
        Gtk.drag_set_icon_surface(ctx, surf)

    def _on_drag_get(self, _w, _ctx, data, _info, _time):
        data.set_uris(self._drag_uris())

    def _on_drag_end(self, *_):
        self.dragging = []
        self._set_drop(None)

    def _target_at(self, x, y):
        """Carpeta o disco bajo el puntero que puede recibir lo arrastrado."""
        hit = self.hit_at(x, y)
        if hit is None or not hit.item.is_dir or hit.item.key in self.dragging:
            return None
        return hit

    def _on_drag_motion(self, _w, ctx, x, y, time):
        target = self._target_at(x, y)
        self._set_drop(target.item.key if target else None)
        internal = Gtk.drag_get_source_widget(ctx) is self.area
        action = ctx.get_suggested_action()
        if internal and target is None:
            action = Gdk.DragAction.MOVE
        elif not action & ctx.get_actions():
            action = Gdk.DragAction.MOVE if ctx.get_actions() & Gdk.DragAction.MOVE \
                else Gdk.DragAction.COPY
        Gdk.drag_status(ctx, action, time)
        return True

    def _on_drag_drop(self, w, ctx, _x, _y, time):
        atom = w.drag_dest_find_target(ctx, None)
        if atom is None or atom == Gdk.atom_intern("NONE", False):
            return False
        w.drag_get_data(ctx, atom, time)
        return True

    def _on_drag_data(self, _w, ctx, x, y, data, _info, time):
        uris = data.get_uris() or []
        internal = Gtk.drag_get_source_widget(ctx) is self.area
        copy = True if ctx.get_selected_action() == Gdk.DragAction.COPY and not internal else None
        target = self._target_at(x, y)
        self._set_drop(None)
        folder = self.shared.model.folder
        if target is not None:
            actions.transfer(uris, target.item.gfile, copy=copy)
        elif internal:
            keys = [k for k in self.dragging if not k.startswith("stack:")] or self.dragging
            cell = self.grid.cell_at(x - self.drag_offset[0] + CELL_W / 2,
                                     y - self.drag_offset[1] + CELL_H / 2)
            if self.shared.layout.move(keys, cell, self.grid):
                self.refresh()
        elif uris:
            names = actions.transfer(uris, folder, copy=copy)
            self._place_new(names, self.grid.cell_at(x, y))
        Gtk.drag_finish(ctx, True, False, time)

    def _place_new(self, names, cell):
        """Lo que se suelta desde otra app queda donde se soltó (en orden libre)."""
        lay = self.shared.layout
        if lay.settings["use_stacks"] or lay.settings["sort_by"] or not names:
            return
        taken = set(lay.cells.values())
        for name in names:
            c = lay._nearest_free(cell, taken, self.grid)
            taken.add(c)
            lay.positions[name] = c
        lay.save()
