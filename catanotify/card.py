"""La tarjeta de una notificación, igual en los globos y en el Centro.

    [icono] NOMBRE DE LA APP                     ahora
    Título en negrita                          [imagen]
    Cuerpo del mensaje (2 líneas en el globo)
    [Acción 1] [Acción 2]

Al pasar el mouse aparece la ✕ arriba a la izquierda, como en macOS.
"""

import os
import time

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

ICON = 16
IMAGE = 40


def app_info(n):
    for key in (n.desktop_entry, n.app_name.lower().replace(" ", "-")):
        if not key:
            continue
        try:
            info = Gio.DesktopAppInfo.new(key if key.endswith(".desktop") else key + ".desktop")
        except TypeError:
            info = None
        if info is not None:
            return info
    return None


def _is_file(name):
    return name.startswith("/") or name.startswith("file://")


def _path(name):
    return Gio.File.new_for_uri(name).get_path() if name.startswith("file://") else name


def app_name(n):
    info = app_info(n)
    return info.get_name() if info is not None else (n.app_name or "Notificación")


def header_icon(n):
    """Gtk.Image con el icono de la app."""
    img = Gtk.Image()
    info = app_info(n)
    names = [x for x in (n.app_icon, n.image_path) if x and not _is_file(x)]
    if names:
        img.set_from_icon_name(names[0], Gtk.IconSize.MENU)
    elif info is not None and info.get_icon() is not None:
        img.set_from_gicon(info.get_icon(), Gtk.IconSize.MENU)
    else:
        img.set_from_icon_name("dialog-information", Gtk.IconSize.MENU)
    img.set_pixel_size(ICON)
    return img


def content_pixbuf(n):
    """La imagen de la derecha: image-data, image-path o un app_icon que es archivo."""
    pb = n.pixbuf
    for name in (n.image_path, n.app_icon):
        if pb is None and name and _is_file(name) and os.path.exists(_path(name)):
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file(_path(name))
            except GLib.Error:
                pb = None
    if pb is None:
        return None
    w, h = pb.get_width(), pb.get_height()
    k = IMAGE / max(w, h)
    return pb.scale_simple(max(1, int(w * k)), max(1, int(h * k)),
                           GdkPixbuf.InterpType.BILINEAR)


def when(ts):
    delta = time.time() - ts
    if delta < 60:
        return "ahora"
    if delta < 3600:
        return f"hace {int(delta // 60)} min"
    if time.localtime(ts)[:3] == time.localtime()[:3]:
        return time.strftime("%H:%M", time.localtime(ts))
    return time.strftime("%-d %b", time.localtime(ts))


class Card(Gtk.EventBox):
    """on_click(n), on_close(n), on_action(n, clave)."""

    def __init__(self, n, on_click, on_close, on_action, body_lines=2, actions=True):
        super().__init__()
        self.n = n
        self.get_style_context().add_class("card")
        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK)

        overlay = Gtk.Overlay()
        self.add(overlay)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        box.get_style_context().add_class("card-box")
        overlay.add(box)

        head = Gtk.Box(spacing=6)
        head.pack_start(header_icon(n), False, False, 0)
        app = Gtk.Label(label=app_name(n).upper(), xalign=0)
        app.get_style_context().add_class("app")
        app.set_ellipsize(Pango.EllipsizeMode.END)
        head.pack_start(app, True, True, 0)
        self.time_label = Gtk.Label(label=when(n.time))
        self.time_label.get_style_context().add_class("time")
        head.pack_end(self.time_label, False, False, 0)
        box.pack_start(head, False, False, 0)

        row = Gtk.Box(spacing=10)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        if n.summary:
            title = Gtk.Label(label=n.summary, xalign=0)
            title.get_style_context().add_class("title")
            title.set_ellipsize(Pango.EllipsizeMode.END)
            texts.pack_start(title, False, False, 0)
        if n.body:
            body = Gtk.Label(xalign=0, yalign=0)
            body.set_markup(n.body)
            body.get_style_context().add_class("body")
            body.set_line_wrap(True)
            body.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            body.set_lines(body_lines)
            body.set_ellipsize(Pango.EllipsizeMode.END)
            body.set_max_width_chars(36)
            body.connect("activate-link", self._on_link)
            texts.pack_start(body, False, False, 0)
        row.pack_start(texts, True, True, 0)
        pb = content_pixbuf(n)
        if pb is not None:
            img = Gtk.Image.new_from_pixbuf(pb)
            img.set_valign(Gtk.Align.START)
            row.pack_end(img, False, False, 0)
        box.pack_start(row, False, False, 0)

        buttons = [(k, t) for k, t in n.actions if k != "default" and t] if actions else []
        if buttons:
            bar = Gtk.Box(spacing=6, homogeneous=True)
            bar.get_style_context().add_class("actions")
            for key, text in buttons[:3]:
                b = Gtk.Button(label=text)
                b.connect("clicked", lambda _b, k=key: on_action(n, k))
                bar.pack_start(b, True, True, 0)
            box.pack_start(bar, False, False, 2)

        self.close_btn = Gtk.Button()
        self.close_btn.get_style_context().add_class("close")
        self.close_btn.add(Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))
        self.close_btn.set_halign(Gtk.Align.START)
        self.close_btn.set_valign(Gtk.Align.START)
        self.close_btn.set_no_show_all(True)
        self.close_btn.connect("clicked", lambda *_a: on_close(n))
        overlay.add_overlay(self.close_btn)

        self.connect("enter-notify-event", lambda *_a: self.close_btn.show_all())
        self.connect("leave-notify-event", self._on_leave)
        self.connect("button-press-event",
                     lambda _w, e: (e.button == 1 and on_click(n)) or False)

    def _on_leave(self, _w, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.close_btn.hide()

    def refresh_time(self):
        self.time_label.set_text(when(self.n.time))

    def _on_link(self, _label, uri):
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error:
            pass
        return True
