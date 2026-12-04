"""Las vistas previas de Quick Look, una por tipo de archivo.

Cada vista es un widget GTK con:
    size_hint()   tamaño que le gustaría tener (ancho, alto), o None
    stop()        suelta lo que use (el video se detiene)

Se elige con make(gfile, info). Todo se dibuja en la CPU o con widgets
comunes: nada se recalcula en cada cuadro (Intel HD 6000). El video usa
gtkglsink si está y si no gtksink.
"""

import os
import threading

import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

TEXT_LIMIT = 512 * 1024        # bytes de texto que se muestran como máximo
PDF_GAP = 12


def _fmt_size(n):
    return GLib.format_size(n)


MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")


def _fmt_date(info):
    """En español aunque el sistema esté en otro idioma."""
    dt = info.get_modification_date_time()
    if dt is None:
        return ""
    dt = dt.to_local()
    return (f"{dt.get_day_of_month()} de {MONTHS[dt.get_month() - 1]} de "
            f"{dt.get_year()}, {dt.get_hour():02d}:{dt.get_minute():02d}")


# --- Imágenes ----------------------------------------------------------------

class ImageView(Gtk.DrawingArea):
    """Imagen escalada para caber, sin agrandarla.

    Una foto grande tarda (6016×6016 en JPEG: ~2 s), así que se decodifica en
    un hilo, reducida al tamaño de la pantalla, y mientras tanto se ve la
    miniatura de Thunar (tumbler) si existe. Los GIF animados van con
    PixbufAnimation y avanzan con un timeout."""

    def __init__(self, path, info):
        super().__init__()
        self.pixbuf = None
        self.iter = None
        self._timer = None
        self._scaled = None
        self._alive = True
        fmt, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
        self.natural = (w, h) if w > 0 and h > 0 else None
        self.connect("draw", self._draw)

        if fmt is not None and fmt.get_name() in ("gif", "webp", "ani"):
            anim = GdkPixbuf.PixbufAnimation.new_from_file(path)
            if not anim.is_static_image():
                self.iter = anim.get_iter(None)
                self.pixbuf = self.iter.get_pixbuf()
                self._schedule()
                return
        thumb = info.get_attribute_byte_string("thumbnail::path")
        if thumb and os.path.exists(thumb):
            try:
                self.pixbuf = GdkPixbuf.Pixbuf.new_from_file(thumb)
            except GLib.Error:
                pass
        screen = Gdk.Screen.get_default()
        max_w, max_h = screen.get_width(), screen.get_height()
        threading.Thread(target=self._load, args=(path, max_w, max_h), daemon=True).start()

    def _load(self, path, max_w, max_h):
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, max_w, max_h, True)
            pb = pb.apply_embedded_orientation()
        except GLib.Error as e:
            print(f"catalook: no se pudo abrir la imagen: {e.message}")
            return
        GLib.idle_add(self._loaded, pb)

    def _loaded(self, pb):
        if self._alive:
            if self.natural:
                nw, nh = self.natural
                if (pb.get_width() > pb.get_height()) != (nw > nh) and nw != nh:
                    self.natural = (nh, nw)     # tenía orientación EXIF
            self.pixbuf, self._scaled = pb, None
            self.queue_draw()
        return False

    def size_hint(self):
        if self.natural:
            return self.natural
        return (self.pixbuf.get_width(), self.pixbuf.get_height()) if self.pixbuf else None

    def _schedule(self):
        delay = self.iter.get_delay_time()
        if delay < 0:
            return
        self._timer = GLib.timeout_add(max(20, delay), self._advance)

    def _advance(self):
        self._timer = None
        self.iter.advance(None)
        self.pixbuf = self.iter.get_pixbuf()
        self._scaled = None
        self.queue_draw()
        self._schedule()
        return False

    def stop(self):
        self._alive = False
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def _draw(self, w, cr):
        if self.pixbuf is None:
            return True
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        pw, ph = self.pixbuf.get_width(), self.pixbuf.get_height()
        # Hasta el tamaño natural (la miniatura de tumbler se agranda hasta ahí).
        nw, nh = self.natural or (pw, ph)
        k = min(aw / nw, ah / nh, 1.0)
        tw, th = max(1, int(nw * k)), max(1, int(nh * k))
        # Escalar una vez por tamaño (no en cada dibujo).
        if self._scaled is None or (self._scaled.get_width(), self._scaled.get_height()) != (tw, th):
            self._scaled = self.pixbuf if (pw, ph) == (tw, th) else \
                self.pixbuf.scale_simple(tw, th, GdkPixbuf.InterpType.BILINEAR)
        Gdk.cairo_set_source_pixbuf(cr, self._scaled, (aw - tw) // 2, (ah - th) // 2)
        cr.paint()
        return True


# --- PDF ---------------------------------------------------------------------

class PdfView(Gtk.ScrolledWindow):
    """Páginas una debajo de otra. Cada página se renderiza al dibujarse por
    primera vez con ese ancho y queda en caché."""

    def __init__(self, path):
        super().__init__()
        from gi.repository import Poppler
        self.doc = Poppler.Document.new_from_file(Gio.File.new_for_path(path).get_uri(), None)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=PDF_GAP)
        box.set_margin_top(PDF_GAP)
        box.set_margin_bottom(PDF_GAP)
        self.pages = []
        for i in range(self.doc.get_n_pages()):
            page = self.doc.get_page(i)
            w, h = page.get_size()
            da = Gtk.DrawingArea()
            da.page, da.ratio, da.cache = page, h / w, None
            da.connect("draw", self._draw_page)
            box.pack_start(da, False, False, 0)
            self.pages.append(da)
        self.add(box)
        self.get_style_context().add_class("look-pdf")
        self._width = 0
        self.connect("size-allocate", self._fit)

    def size_hint(self):
        if not self.pages:
            return None
        return 760, int(760 * self.pages[0].ratio) + 2 * PDF_GAP

    def stop(self):
        pass

    def _page_width(self):
        return max(100, self.get_allocated_width() - 2 * PDF_GAP)

    def _fit(self, _w, alloc):
        # El alto de cada página depende del ancho: se fija fuera de la
        # asignación de tamaño (dentro de ella GTK lo ignora).
        if alloc.width != self._width:
            self._width = alloc.width
            GLib.idle_add(self._apply_heights)

    def _apply_heights(self):
        pw = self._page_width()
        for da in self.pages:
            da.set_size_request(-1, int(pw * da.ratio))
        return False

    def _draw_page(self, da, cr):
        aw = da.get_allocated_width()
        pw = self._page_width()
        ph = int(pw * da.ratio)
        if da.cache is None or da.cache.get_width() != pw:
            s = cairo.ImageSurface(cairo.FORMAT_RGB24, pw, ph)
            c = cairo.Context(s)
            c.set_source_rgb(1, 1, 1)
            c.paint()
            w, _h = da.page.get_size()
            c.scale(pw / w, pw / w)
            da.page.render(c)
            da.cache = s
        cr.set_source_surface(da.cache, (aw - pw) // 2, 0)
        cr.paint()
        return True


# --- Texto y código ------------------------------------------------------------

class TextView(Gtk.ScrolledWindow):
    def __init__(self, path, content_type):
        super().__init__()
        gi_ok = True
        try:
            from gi.repository import GtkSource
        except ImportError:
            gi_ok = False
        with open(path, "rb") as f:
            raw = f.read(TEXT_LIMIT)
        text = raw.decode("utf-8", errors="replace")
        if gi_ok:
            buf = GtkSource.Buffer()
            lang = GtkSource.LanguageManager.get_default().guess_language(path, content_type)
            if lang is not None:
                buf.set_language(lang)
            scheme = GtkSource.StyleSchemeManager.get_default().get_scheme(
                "oblivion" if _dark() else "classic")
            if scheme is not None:
                buf.set_style_scheme(scheme)
            buf.set_highlight_matching_brackets(False)
            view = GtkSource.View.new_with_buffer(buf)
        else:
            buf = Gtk.TextBuffer()
            view = Gtk.TextView.new_with_buffer(buf)
        buf.set_text(text)
        view.set_editable(False)
        view.set_cursor_visible(False)
        view.set_can_focus(False)        # las flechas son para pasar de archivo
        view.set_monospace(True)
        view.set_left_margin(14)
        view.set_right_margin(14)
        view.set_top_margin(10)
        view.set_bottom_margin(10)
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        view.get_style_context().add_class("look-text")
        self.add(view)

    def size_hint(self):
        return 760, 620

    def stop(self):
        pass


def _dark():
    try:
        from catabar import appearance
        return appearance.is_dark()
    except Exception:
        return False


# --- Video y audio -------------------------------------------------------------

class MediaView(Gtk.Overlay):
    """playbin de GStreamer. Empieza a reproducir solo, como en macOS. Clic
    pausa o sigue; abajo, botón y barra de progreso."""

    def __init__(self, path, info, audio_only):
        super().__init__()
        from gi.repository import Gst
        Gst.init(None)
        self.Gst = Gst
        self.player = Gst.ElementFactory.make("playbin", None)
        self.player.set_property("uri", Gio.File.new_for_path(path).get_uri())
        self._natural = (854, 480)
        if audio_only:
            self.player.set_property("video-sink", Gst.ElementFactory.make("fakesink", None))
            self.add(_info_card(Gio.File.new_for_path(path), info, big=128))
            self._natural = (520, 320)
        else:
            video = self._video_sink()
            self.add(video)
        self.connect("button-press-event", self._toggle)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

        bar = Gtk.Box(spacing=8)
        bar.get_style_context().add_class("look-media-bar")
        bar.set_valign(Gtk.Align.END)
        bar.set_halign(Gtk.Align.CENTER)
        bar.set_margin_bottom(14)
        self.play_btn = Gtk.Button.new_from_icon_name("media-playback-pause-symbolic",
                                                      Gtk.IconSize.BUTTON)
        self.play_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.play_btn.connect("clicked", lambda *_: self._toggle())
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.01)
        self.scale.set_draw_value(False)
        self.scale.set_size_request(320, -1)
        self.scale.connect("change-value", self._seek)
        self.time = Gtk.Label(label="0:00")
        self.time.get_style_context().add_class("look-media-time")
        bar.pack_start(self.play_btn, False, False, 0)
        bar.pack_start(self.scale, True, True, 0)
        bar.pack_start(self.time, False, False, 0)
        self.add_overlay(bar)

        bus = self.player.get_bus()
        bus.add_signal_watch()
        bus.connect("message::eos", lambda *_: self._set_playing(False, rewind=True))
        bus.connect("message::error", self._error)
        self._tick = GLib.timeout_add(250, self._update)
        self.playing = False
        # Recién al estar en pantalla: si gtksink arranca antes, crea su propia
        # ventana y se lleva este widget a ella.
        self._map_id = self.connect("map", self._first_map)

    def _first_map(self, *_):
        self.disconnect(self._map_id)
        self._set_playing(True)

    def _video_sink(self):
        Gst = self.Gst
        gl = Gst.ElementFactory.make("gtkglsink", None)
        if gl is not None:
            binsink = Gst.ElementFactory.make("glsinkbin", None)
            if binsink is not None:
                binsink.set_property("sink", gl)
                self.player.set_property("video-sink", binsink)
                return gl.props.widget
        sink = Gst.ElementFactory.make("gtksink", None)
        self.player.set_property("video-sink", sink)
        return sink.props.widget

    def size_hint(self):
        return self._natural

    def _set_playing(self, on, rewind=False):
        Gst = self.Gst
        if rewind:
            self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, 0)
        self.player.set_state(Gst.State.PLAYING if on else Gst.State.PAUSED)
        self.playing = on
        self.play_btn.get_image().set_from_icon_name(
            "media-playback-pause-symbolic" if on else "media-playback-start-symbolic",
            Gtk.IconSize.BUTTON)

    def _toggle(self, *_):
        self._set_playing(not self.playing)
        return True

    def _seek(self, _scale, _scroll, value):
        Gst = self.Gst
        ok, dur = self.player.query_duration(Gst.Format.TIME)
        if ok and dur > 0:
            self.player.seek_simple(Gst.Format.TIME,
                                    Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
                                    int(max(0.0, min(1.0, value)) * dur))
        return False

    def _update(self):
        Gst = self.Gst
        ok_d, dur = self.player.query_duration(Gst.Format.TIME)
        ok_p, pos = self.player.query_position(Gst.Format.TIME)
        if ok_d and ok_p and dur > 0:
            self.scale.set_value(pos / dur)
            s = pos // Gst.SECOND
            self.time.set_text(f"{s // 60}:{s % 60:02d}")
        return True

    def _error(self, _bus, msg):
        err, _dbg = msg.parse_error()
        print(f"catalook: no se pudo reproducir: {err.message}")

    def stop(self):
        if self._tick:
            GLib.source_remove(self._tick)
            self._tick = None
        self.player.set_state(self.Gst.State.NULL)
        self.player.get_bus().remove_signal_watch()


# --- Carpetas y lo demás -----------------------------------------------------

def _icon_pixbuf(gfile, info, size):
    """Miniatura de tumbler si existe; si no, el icono del tipo."""
    thumb = info.get_attribute_byte_string("thumbnail::path")
    if thumb and os.path.exists(thumb):
        try:
            return GdkPixbuf.Pixbuf.new_from_file_at_size(thumb, size, size)
        except GLib.Error:
            pass
    icon = info.get_icon()
    theme = Gtk.IconTheme.get_default()
    if icon is not None:
        found = theme.lookup_by_gicon(icon, size, Gtk.IconLookupFlags.FORCE_SIZE)
        if found is not None:
            try:
                return found.load_icon()
            except GLib.Error:
                pass
    return theme.load_icon("text-x-generic", size, Gtk.IconLookupFlags.FORCE_SIZE)


def _count_items(path):
    try:
        return sum(1 for e in os.scandir(path) if not e.name.startswith("."))
    except OSError:
        return None


def _info_card(gfile, info, big=160):
    box = Gtk.Box(spacing=22)
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    box.get_style_context().add_class("look-card")
    box.pack_start(Gtk.Image.new_from_pixbuf(_icon_pixbuf(gfile, info, big)), False, False, 0)

    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    text.set_valign(Gtk.Align.CENTER)
    name = Gtk.Label(label=info.get_display_name(), xalign=0)
    name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    name.set_max_width_chars(36)
    name.get_style_context().add_class("look-card-name")
    text.pack_start(name, False, False, 0)

    lines = []
    ctype = info.get_content_type() or ""
    if info.get_file_type() == Gio.FileType.DIRECTORY:
        n = _count_items(gfile.get_path())
        if n is not None:
            lines.append("1 ítem" if n == 1 else f"{n} ítems")
    else:
        lines.append(Gio.content_type_get_description(ctype))
        lines.append(_fmt_size(info.get_size()))
    date = _fmt_date(info)
    if date:
        lines.append(f"Modificado: {date}")
    for line in lines:
        lb = Gtk.Label(label=line, xalign=0)
        lb.get_style_context().add_class("look-card-dim")
        text.pack_start(lb, False, False, 0)
    box.pack_start(text, False, False, 0)
    return box


class InfoView(Gtk.Box):
    def __init__(self, gfile, info):
        super().__init__()
        self.pack_start(_info_card(gfile, info), True, True, 0)

    def size_hint(self):
        return 560, 300

    def stop(self):
        pass


# --- Elegir ----------------------------------------------------------------------

ATTRS = ",".join(["standard::*", "time::modified", "thumbnail::path", "access::can-read"])
TEXT_EXTRA = ("application/json", "application/xml", "application/javascript",
              "application/x-shellscript", "application/toml", "application/x-yaml",
              "application/x-desktop", "application/sql")


def query(gfile):
    return gfile.query_info(ATTRS, Gio.FileQueryInfoFlags.NONE, None)


def make(gfile, info):
    path = gfile.get_path()
    ctype = info.get_content_type() or ""
    try:
        if info.get_file_type() != Gio.FileType.DIRECTORY and path:
            if ctype.startswith("image/"):
                return ImageView(path, info)
            if ctype == "application/pdf":
                return PdfView(path)
            if ctype.startswith("video/"):
                return MediaView(path, info, audio_only=False)
            if ctype.startswith("audio/"):
                return MediaView(path, info, audio_only=True)
            if Gio.content_type_is_a(ctype, "text/plain") or ctype in TEXT_EXTRA:
                return TextView(path, ctype)
    except (GLib.Error, OSError, ValueError, ImportError) as e:
        print(f"catalook: sin vista previa para {path}: {e}")
    return InfoView(gfile, info)


def sort_key(info):
    """Orden de Thunar por defecto: carpetas primero, luego por nombre."""
    is_dir = info.get_file_type() == Gio.FileType.DIRECTORY
    return (not is_dir, GLib.utf8_collate_key_for_filename(info.get_display_name(), -1))

