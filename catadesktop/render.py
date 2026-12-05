"""El dibujo de un ícono del escritorio, al estilo del Finder de Catalina.

Cada ícono se dibuja una vez por estado en una superficie de CELL_W×CELL_H y
queda en caché (IconCache): pintar el escritorio es copiar esas superficies,
sin texto ni escalado en cada cuadro (HD 6000).

  - imagen de 64 px (miniatura con borde blanco fino y sombra suave, o el ícono
    del tema; las pilas son tres hojas apiladas con la miniatura del más nuevo)
  - etiqueta blanca de 12 px con sombra, hasta dos líneas; la segunda se corta
    al medio con «…» como en macOS
  - seleccionado: recuadro gris redondeado detrás de la imagen y la etiqueta en
    una píldora azul (gris si el escritorio no tiene el foco)
"""

import math

import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo

from .layout import CELL_H, CELL_W, ICON

NORMAL, SELECTED, SELECTED_INACTIVE, DROP = range(4)

ICON_TOP = 6
LABEL_TOP = ICON_TOP + ICON + 6
LABEL_W = CELL_W - 8
FONT = "Sans 9"
BLUE = (0.039, 0.388, 0.839)            # #0a63d6, la selección de Catalina
GREY = (0.55, 0.55, 0.58)


def _rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def theme_pixbuf(gicon, size, scale=1):
    """Un GIcon del tema (o un archivo) como pixbuf de size×size."""
    if gicon is None:
        gicon = Gio.ThemedIcon.new("text-x-generic")
    theme = Gtk.IconTheme.get_default()
    info = theme.lookup_by_gicon_for_scale(gicon, size, scale, Gtk.IconLookupFlags.FORCE_SIZE)
    if info is None:
        info = theme.lookup_icon_for_scale("text-x-generic", size, scale,
                                           Gtk.IconLookupFlags.FORCE_SIZE)
    try:
        return info.load_icon() if info is not None else None
    except GLib.Error:
        return None


def _paint_pixbuf(cr, pb, cx, bottom, box, scale):
    """Dibuja pb (en píxeles de dispositivo) centrado en cx, apoyado en bottom,
    entrando en box×box lógicos."""
    pw, ph = pb.get_width() / scale, pb.get_height() / scale
    k = min(1.0, box / max(pw, ph))
    w, h = pw * k, ph * k
    x, y = cx - w / 2, bottom - h
    cr.save()
    cr.translate(x, y)
    cr.scale(k / scale, k / scale)
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.paint()
    cr.restore()
    return x, y, w, h


def _paint_thumb(cr, pb, cx, bottom, box, scale):
    """Miniatura como en el Finder: borde blanco de 1 px y sombra suave."""
    pw, ph = pb.get_width() / scale, pb.get_height() / scale
    k = min(1.0, (box - 4) / max(pw, ph))
    w, h = pw * k, ph * k
    x, y = round(cx - w / 2), round(bottom - h - 2)
    for i, a in ((3, 0.06), (2, 0.08), (1, 0.12)):     # sombra en capas, sin desenfoque
        cr.set_source_rgba(0, 0, 0, a)
        cr.rectangle(x - i, y - i + 1, w + 2 * i, h + 2 * i)
        cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.rectangle(x - 1, y - 1, w + 2, h + 2)
    cr.fill()
    cr.save()
    cr.translate(x, y)
    cr.scale(k / scale, k / scale)
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.paint()
    cr.restore()
    return x, y, w, h


def _paint_stack(cr, pb, gicon, cx, bottom, scale):
    """Una pila: dos hojas detrás y adelante la miniatura (o el ícono) del más nuevo."""
    for i, a in ((2, 0.55), (1, 0.8)):
        w, h = ICON - 14 - 4 * i, ICON - 22 - 4 * i
        x, y = cx - w / 2, bottom - h - 2 - 5 * i
        cr.set_source_rgba(0, 0, 0, 0.18)
        cr.rectangle(x - 1, y, w + 2, h + 2)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, a)
        cr.rectangle(x, y, w, h)
        cr.fill()
    if pb is not None:
        return _paint_thumb(cr, pb, cx, bottom, ICON - 14, scale)
    pb = theme_pixbuf(gicon, (ICON - 14) * scale, scale)
    if pb is not None:
        return _paint_pixbuf(cr, pb, cx, bottom, ICON - 14, scale)
    return cx, bottom, 0, 0


def _layouts(ctx, text):
    """Una o dos líneas de etiqueta, la segunda cortada al medio."""
    first = PangoCairo.create_layout(ctx)
    font = Pango.FontDescription.from_string(FONT)
    first.set_font_description(font)
    first.set_alignment(Pango.Alignment.CENTER)
    first.set_width(LABEL_W * Pango.SCALE)
    first.set_wrap(Pango.WrapMode.WORD_CHAR)
    first.set_text(text, -1)
    if first.get_line_count() <= 2:
        return [first]
    raw = text.encode()
    line = first.get_line_readonly(0)
    head = raw[:line.start_index + line.length].decode(errors="ignore")
    rest = raw[line.start_index + line.length:].decode(errors="ignore")
    first.set_text(head.rstrip(), -1)
    second = PangoCairo.create_layout(ctx)
    second.set_font_description(font)
    second.set_alignment(Pango.Alignment.CENTER)
    second.set_width(LABEL_W * Pango.SCALE)
    second.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    second.set_text(rest.lstrip(), -1)
    return [first, second]


def _paint_label(cr, text, state):
    layouts = _layouts(cr, text)
    cx = CELL_W / 2
    rects, y = [], LABEL_TOP
    for lay in layouts:
        _ink, logical = lay.get_pixel_extents()
        w, h = logical.width, logical.height
        rects.append((lay, cx - w / 2, y, w, h, logical.x))
        y += h
    if state in (SELECTED, SELECTED_INACTIVE):
        cr.set_source_rgb(*(BLUE if state == SELECTED else GREY))
        for _lay, _x, ly, w, h, _lx in rects:
            _rounded(cr, cx - w / 2 - 4, ly, w + 8, h, 4)
            cr.fill()
    for lay, _x, ly, w, h, lx in rects:
        ox = cx - w / 2 - lx
        if state not in (SELECTED, SELECTED_INACTIVE):
            for dx, dy, a in ((0, 1, 0.55), (0, 0, 0.35), (1, 1, 0.2), (-1, 1, 0.2)):
                cr.move_to(ox + dx, ly + dy)
                cr.set_source_rgba(0, 0, 0, a)
                PangoCairo.show_layout(cr, lay)
        cr.move_to(ox, ly)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, lay)
    return rects


def paint_icon(item, state, thumb, scale=1):
    """Superficie CELL_W×CELL_H (lógicos) con el ícono en `state`.

    Devuelve (superficie, caja_de_imagen, cajas_de_etiqueta) en coordenadas de
    la celda; las cajas sirven para saber si un clic o el recuadro de selección
    tocan el ícono (como en macOS, no cuenta el hueco de la celda)."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, CELL_W * scale, CELL_H * scale)
    surf.set_device_scale(scale, scale)
    cr = cairo.Context(surf)
    cx, bottom = CELL_W / 2, ICON_TOP + ICON
    if state in (SELECTED, SELECTED_INACTIVE, DROP):
        cr.set_source_rgba(0, 0, 0, 0.28 if state != DROP else 0.4)
        _rounded(cr, cx - ICON / 2 - 4, ICON_TOP - 4, ICON + 8, ICON + 8, 5)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.25)
        cr.set_line_width(1)
        cr.stroke()
    if item.kind == "stack":
        box = _paint_stack(cr, thumb, item.children[0].gicon if item.children else None,
                           cx, bottom, scale)
    elif thumb is not None:
        box = _paint_thumb(cr, thumb, cx, bottom, ICON, scale)
    else:
        pb = theme_pixbuf(item.gicon, ICON * scale, scale)
        box = _paint_pixbuf(cr, pb, cx, bottom, ICON, scale) if pb is not None \
            else (cx - ICON / 2, ICON_TOP, ICON, ICON)
    rects = _paint_label(cr, item.name, state)
    surf.flush()
    labels = [(cx - w / 2 - 4, ly, w + 8, h) for _l, _x, ly, w, h, _lx in rects]
    return surf, box, labels


class IconCache:
    """Superficies por (ítem, estado). Se invalida un ítem cuando cambia su
    nombre, su fecha o llega su miniatura."""

    def __init__(self, thumbs, scale=1):
        self.thumbs, self.scale = thumbs, scale
        self.entries = {}

    def _thumb(self, item):
        if item.kind == "stack":
            return self.thumbs.get(item.children[0], ICON * self.scale) if item.children else None
        return self.thumbs.get(item, ICON * self.scale)

    def get(self, item, state):
        sig = (item.name, item.mtime, len(item.children),
               item.children[0].key if item.children else None, self.scale)
        key = (item.key, state)
        hit = self.entries.get(key)
        if hit is not None and hit[0] == sig and (hit[4] or self._thumb(item) is None):
            return hit[1], hit[2], hit[3]
        thumb = self._thumb(item)
        surf, box, labels = paint_icon(item, state, thumb, self.scale)
        self.entries[key] = (sig, surf, box, labels, thumb is not None)
        return surf, box, labels

    def forget(self, keys=None):
        if keys is None:
            self.entries.clear()
            return
        for k in [k for k in self.entries if k[0] in keys]:
            del self.entries[k]

    def prune(self, keys):
        """Suelta las superficies de lo que ya no está en el escritorio."""
        for k in [k for k in self.entries if k[0] not in keys]:
            del self.entries[k]

    def forget_uris(self, uris, items):
        keys = set()
        for it in items:
            if it.uri in uris or any(c.uri in uris for c in it.children):
                keys.add(it.key)
        self.forget(keys)
