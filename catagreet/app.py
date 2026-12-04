"""Ventanas, formulario y flujo de LightDM de CataGreet.

Flujo: authenticate(usuario) → PAM pregunta (show-prompt) → respond(texto) →
authentication-complete. Si se autenticó, start_session_sync(sesión); si no,
el campo se sacude y se vuelve a empezar. Las preguntas que no son secretas
(por ejemplo "login:" cuando no hay lista de usuarios) se muestran en el mismo
campo, visible.
"""

import math
import os
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("LightDM", "1")
gi.require_version("PangoCairo", "1.0")

import cairo  # noqa: E402
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, LightDM, Pango, PangoCairo  # noqa: E402

from . import blur  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LOGIN_BG = "catadesk-login.png"          # lo escribe CataBar (catabar/wallpaper.py)
SYSTEM_BG = ("/usr/share/backgrounds/default.jxl",
             "/usr/share/backgrounds/default.png")
DIM = 0.12                                # oscurecido del fondo del sistema
AVATAR = 128

# Nombres más cortos para el selector de sesión.
SESSION_NAMES = {"catadesk": "CataDesk", "xfce": "XFCE"}


def log(*args):
    print("catagreet:", *args, file=sys.stderr, flush=True)


# --- Fondo -------------------------------------------------------------------

class Background:
    """Superficie de fondo por tamaño, con el fondo del usuario o el del sistema."""

    def __init__(self):
        self.path = None
        self._cache = {}

    def set_path(self, path):
        if path != self.path:
            self.path = path
            self._cache.clear()

    def surface(self, width, height):
        key = (width, height)
        if key not in self._cache:
            self._cache[key] = self._make(width, height)
        return self._cache[key]

    def _make(self, width, height):
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
        cr = cairo.Context(surface)
        # Degradado oscuro de respaldo (el mismo de la pantalla de bloqueo).
        grad = cairo.LinearGradient(0, 0, 0, height)
        grad.add_color_stop_rgb(0, 0x2b / 255, 0x35 / 255, 0x50 / 255)
        grad.add_color_stop_rgb(1, 0x14 / 255, 0x18 / 255, 0x24 / 255)
        cr.set_source(grad)
        cr.paint()
        pb, dim = None, 0.0
        if self.path:
            try:
                # Ya viene desenfocado y oscurecido; solo se ajusta el tamaño.
                pb = blur.fill(GdkPixbuf.Pixbuf.new_from_file(self.path), width, height)
            except GLib.Error as e:
                log("no pude leer", self.path, e.message)
        if pb is None:
            for path in SYSTEM_BG:
                try:
                    pb = blur.blur(GdkPixbuf.Pixbuf.new_from_file(path), width, height)
                    dim = DIM
                    break
                except GLib.Error:
                    continue
        if pb is not None:
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
            if dim:
                cr.set_source_rgba(0, 0, 0, dim)
                cr.paint()
        return surface


# --- Avatar ------------------------------------------------------------------

class Avatar(Gtk.DrawingArea):
    """Foto redonda del usuario, o un círculo translúcido con la inicial."""

    def __init__(self, size=AVATAR):
        super().__init__()
        self.size = size
        self.set_size_request(size, size)
        self.set_halign(Gtk.Align.CENTER)
        self.pixbuf = None
        self.letter = "?"
        self.connect("draw", self._draw)

    def set_user(self, user):
        self.pixbuf = None
        image = user.get_image() if user else None
        if image and os.path.isfile(image):
            try:
                self.pixbuf = blur.fill(GdkPixbuf.Pixbuf.new_from_file(image),
                                        self.size, self.size)
            except GLib.Error:
                self.pixbuf = None
        name = (user.get_display_name() or user.get_name()) if user else ""
        self.letter = name[:1].upper() or "?"
        self.queue_draw()

    def _draw(self, _w, cr):
        s = self.size
        cr.arc(s / 2, s / 2, s / 2 - 0.5, 0, 2 * math.pi)
        if self.pixbuf is not None:
            cr.save()
            cr.clip()
            Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
            cr.paint()
            cr.restore()
            return
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.35)
        cr.set_line_width(1)
        cr.stroke()
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription(f"Inter Light {int(s * 0.33)}px"))
        layout.set_text(self.letter, -1)
        _ink, logical = layout.get_pixel_extents()
        cr.move_to((s - logical.width) / 2, (s - logical.height) / 2)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, layout)


# --- Ventana por monitor -----------------------------------------------------

class ScreenWindow(Gtk.Window):
    def __init__(self, background, monitor):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.background = background
        self.set_decorated(False)
        self.set_app_paintable(True)
        g = monitor.get_geometry()
        self.scale = monitor.get_scale_factor()
        self.move(g.x, g.y)
        self.set_default_size(g.width, g.height)
        self.resize(g.width, g.height)
        self.overlay = Gtk.Overlay()
        self.add(self.overlay)
        self.connect("draw", self._draw)

    def _draw(self, _w, cr):
        a = self.get_allocation()
        s = self.scale
        surf = self.background.surface(a.width * s, a.height * s)
        cr.save()
        cr.scale(1 / s, 1 / s)
        cr.set_source_surface(surf, 0, 0)
        cr.paint()
        cr.restore()
        return False


# --- Greeter -----------------------------------------------------------------

class Greeter:
    def __init__(self):
        self.greeter = LightDM.Greeter()
        self.greeter.connect("show-prompt", self._on_prompt)
        self.greeter.connect("show-message", self._on_message)
        self.greeter.connect("authentication-complete", self._on_complete)
        self.greeter.connect_to_daemon_sync()

        self.users = [u for u in LightDM.UserList.get_instance().get_users()]
        if self.greeter.get_hide_users_hint():
            self.users = []
        self.sessions = LightDM.get_sessions()
        self.user = None          # LightDM.User elegido (None = escribir el nombre)
        self.session = None       # clave de la sesión elegida
        self.secret = True        # la pregunta actual de PAM es secreta
        self.waiting = False      # PAM espera una respuesta
        self.busy = False         # se respondió y falta el resultado
        self._pending = None      # texto de un Enter dado antes de que PAM preguntara

        self.background = Background()
        self._load_css()
        self._build_windows()
        self._pick_initial_user()

    # -- interfaz --------------------------------------------------------------

    def _load_css(self):
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_path(os.path.join(HERE, "style.css"))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _build_windows(self):
        display = Gdk.Display.get_default()
        primary = display.get_primary_monitor() or display.get_monitor(0)
        self.windows = []
        for i in range(display.get_n_monitors()):
            mon = display.get_monitor(i)
            win = ScreenWindow(self.background, mon)
            if mon == primary:
                win.overlay.add_overlay(self._build_form())
                win.overlay.add_overlay(self._build_bottom())
                self.main_window = win
            win.show_all()
            self.windows.append(win)
        root = Gdk.get_default_root_window()
        root.set_cursor(Gdk.Cursor.new_for_display(display, Gdk.CursorType.LEFT_PTR))
        self.main_window.present()
        self.caps.set_visible(False)
        self._update_caps()
        Gdk.Keymap.get_for_display(display).connect("state-changed",
                                                    lambda *_: self._update_caps())

    def _build_form(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        box.get_style_context().add_class("form")

        # Varios usuarios: fila de avatares pequeños para elegir.
        self.user_row = Gtk.Box(spacing=28)
        self.user_row.set_halign(Gtk.Align.CENTER)
        self.user_row.set_margin_bottom(18)
        if len(self.users) > 1:
            for u in self.users:
                b = Gtk.Button()
                b.get_style_context().add_class("user-choice")
                v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                av = Avatar(56)
                av.set_user(u)
                v.add(av)
                lbl = Gtk.Label(label=u.get_display_name() or u.get_name())
                lbl.get_style_context().add_class("user-choice-name")
                v.add(lbl)
                b.add(v)
                b.connect("clicked", lambda _b, user=u: self.select_user(user))
                self.user_row.add(b)
            box.add(self.user_row)

        self.avatar = Avatar()
        box.add(self.avatar)

        self.name = Gtk.Label()
        self.name.get_style_context().add_class("name")
        box.add(self.name)

        self.pill = Gtk.Box(spacing=0)
        self.pill.get_style_context().add_class("pill")
        self.pill.set_halign(Gtk.Align.CENTER)
        self.entry = Gtk.Entry()
        self.entry.set_visibility(False)
        self.entry.set_invisible_char("●")
        self.entry.set_width_chars(1)
        self.entry.set_has_frame(False)
        self.entry.get_style_context().add_class("password")
        self.entry.connect("activate", lambda *_: self.submit())
        self.entry.connect("changed", lambda *_: self._update_arrow())
        self.entry.connect("key-press-event", self._on_key)
        # GTK3 oculta el placeholder cuando el campo tiene el foco (siempre,
        # aquí): se pone un texto propio encima mientras está vacío.
        self.hint = Gtk.Label()
        self.hint.get_style_context().add_class("hint")
        self.hint.set_halign(Gtk.Align.START)
        self.hint.set_no_show_all(True)
        field = Gtk.Overlay()
        field.add(self.entry)
        field.add_overlay(self.hint)
        field.set_overlay_pass_through(self.hint, True)
        self.pill.pack_start(field, True, True, 0)
        self.caps = Gtk.Label(label="⇪")
        self.caps.get_style_context().add_class("caps")
        self.pill.pack_start(self.caps, False, False, 0)
        self.arrow = Gtk.Button(label="→")
        self.arrow.get_style_context().add_class("arrow")
        self.arrow.set_valign(Gtk.Align.CENTER)
        self.arrow.connect("clicked", lambda *_: self.submit())
        self.pill.pack_start(self.arrow, False, False, 0)
        # Se sacude moviendo los márgenes (la suma queda igual: no mueve lo demás).
        self.pill.set_margin_start(12)
        self.pill.set_margin_end(12)
        box.add(self.pill)

        self.message = Gtk.Label()
        self.message.get_style_context().add_class("message")
        self.message.set_line_wrap(True)
        self.message.set_max_width_chars(40)
        self.message.set_justify(Gtk.Justification.CENTER)
        box.add(self.message)

        # Un poco abajo del centro, como en macOS.
        box.set_margin_top(120)
        return box

    def _build_bottom(self):
        bar = Gtk.Box(spacing=36)
        bar.set_halign(Gtk.Align.CENTER)
        bar.set_valign(Gtk.Align.END)
        bar.set_margin_bottom(48)
        bar.get_style_context().add_class("bottom")

        # Selector de sesión.
        self.session_button = Gtk.MenuButton()
        self.session_button.get_style_context().add_class("session")
        menu = Gtk.Menu()
        for s in self.sessions:
            item = Gtk.MenuItem(label=self._session_label(s))
            item.connect("activate", lambda _i, key=s.get_key(): self.select_session(key))
            menu.append(item)
        menu.show_all()
        self.session_button.set_popup(menu)
        self.session_button.set_direction(Gtk.ArrowType.UP)
        bar.add(self._labeled(self.session_button, "Sesión", self._session_icon()))

        actions = (
            ("Suspender", "weather-clear-night-symbolic", LightDM.get_can_suspend, LightDM.suspend),
            ("Reiniciar", "view-refresh-symbolic", LightDM.get_can_restart, LightDM.restart),
            ("Apagar", "system-shutdown-symbolic", LightDM.get_can_shutdown, LightDM.shutdown),
        )
        for label, icon, can, do in actions:
            if not can():
                continue
            b = Gtk.Button()
            b.get_style_context().add_class("power")
            b.connect("clicked", lambda _b, fn=do, name=label: self._power(fn, name))
            bar.add(self._labeled(b, label, Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)))
        return bar

    @staticmethod
    def _session_icon():
        return Gtk.Image.new_from_icon_name("view-grid-symbolic", Gtk.IconSize.LARGE_TOOLBAR)

    @staticmethod
    def _labeled(button, text, image):
        button.add(image)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        button.set_halign(Gtk.Align.CENTER)
        v.add(button)
        lbl = Gtk.Label(label=text)
        lbl.get_style_context().add_class("bottom-label")
        v.add(lbl)
        if text == "Sesión":
            # El nombre de la sesión elegida va en esta etiqueta.
            button._label = lbl
        return v

    def _session_label(self, s):
        key = s.get_key()
        for prefix, name in SESSION_NAMES.items():
            if key.startswith(prefix):
                return name + (" (Wayland)" if "wayland" in (s.get_session_type() or "")
                               or key.endswith("wayland") else "")
        return s.get_name()

    # -- estado ----------------------------------------------------------------

    def _pick_initial_user(self):
        hint = self.greeter.get_select_user_hint()
        user = None
        for u in self.users:
            if u.get_name() == hint:
                user = u
        if user is None and self.users:
            # El último que entró suele ser el que tiene sesión o el primero.
            user = next((u for u in self.users if u.get_logged_in()), self.users[0])
        self.select_user(user)

    def select_user(self, user):
        self.user = user
        self.avatar.set_user(user)
        self.name.set_text((user.get_display_name() or user.get_name()) if user else "")
        self.name.set_visible(user is not None)
        for child in self.user_row.get_children():
            child.set_opacity(1.0)
        path = None
        if user is not None:
            try:
                d = self.greeter.ensure_shared_data_dir_sync(user.get_name())
                if d and os.path.isfile(os.path.join(d, LOGIN_BG)):
                    path = os.path.join(d, LOGIN_BG)
            except GLib.Error as e:
                log("sin directorio compartido:", e.message)
        self.background.set_path(path)
        for w in self.windows:
            w.queue_draw()
        key = (user.get_session() if user else None) or self.greeter.get_default_session_hint()
        if not any(s.get_key() == key for s in self.sessions) and self.sessions:
            key = self.sessions[0].get_key()
        self.select_session(key)
        self.message.set_text("")
        self.entry.set_text("")
        self._start()

    def select_session(self, key):
        self.session = key
        name = next((self._session_label(s) for s in self.sessions if s.get_key() == key), key)
        lbl = getattr(self.session_button, "_label", None)
        if lbl is not None:
            lbl.set_text(name or "Sesión")

    def _start(self):
        """Empieza (o reinicia) la autenticación del usuario elegido."""
        if self.greeter.get_in_authentication():
            self.greeter.cancel_authentication()
        self.waiting = False
        self.busy = False
        self._set_prompt(True, "Introduce la contraseña" if self.user else "Nombre de usuario")
        try:
            self.greeter.authenticate(self.user.get_name() if self.user else None)
        except GLib.Error as e:
            log("authenticate:", e.message)
            self.message.set_text("No se pudo iniciar la verificación")
        self.entry.grab_focus()

    def _set_prompt(self, secret, text):
        self.secret = secret
        self.entry.set_visibility(not secret)
        self.hint.set_text(text)
        self._update_arrow()

    def _update_arrow(self):
        empty = not self.entry.get_text()
        self.arrow.set_opacity(0.0 if empty else 1.0)
        self.hint.set_visible(empty)

    def _update_caps(self):
        on = Gdk.Keymap.get_for_display(Gdk.Display.get_default()).get_caps_lock_state()
        self.caps.set_visible(on and self.secret)

    # -- acciones --------------------------------------------------------------

    def submit(self):
        text = self.entry.get_text()
        if self.busy or (not text and self.secret):
            return
        if not self.waiting:
            # PAM aún no pregunta: se responde apenas pregunte.
            self._pending = text
            return
        self.waiting = False
        self.busy = True
        self.entry.set_sensitive(False)
        self.greeter.respond(text)
        if not self.secret:
            self.entry.set_text("")

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.entry.set_text("")
            return True
        return False

    def _power(self, fn, name):
        try:
            fn()
        except GLib.Error as e:
            self.message.set_text(f"No se pudo {name.lower()}: {e.message}")

    # -- señales de LightDM ----------------------------------------------------

    def _on_prompt(self, _g, text, ptype):
        secret = ptype == LightDM.PromptType.SECRET
        self.busy = False
        self.waiting = True
        self.entry.set_sensitive(True)
        if secret:
            self._set_prompt(True, "Introduce la contraseña")
        else:
            label = text.strip().rstrip(":")
            self._set_prompt(False, "Nombre de usuario" if label.lower() in ("login", "usuario") else label)
        self._update_caps()
        self.entry.grab_focus()
        pending = self._pending
        if pending:
            self._pending = None
            if secret:
                self.entry.set_text(pending)
            self.submit()

    def _on_message(self, _g, text, mtype):
        self.message.set_text(text)

    def _on_complete(self, _g):
        self.entry.set_sensitive(True)
        self.busy = False
        if self.greeter.get_is_authenticated():
            try:
                if not self.greeter.start_session_sync(self.session):
                    self.message.set_text("No se pudo iniciar la sesión")
                    self._start()
            except GLib.Error as e:
                self.message.set_text(f"No se pudo iniciar la sesión: {e.message}")
                self._start()
            return
        self.entry.set_text("")
        self._shake()
        self._start()

    def _shake(self):
        offsets = [-12, 12, -9, 9, -5, 5, -2, 0]
        state = {"i": 0}

        def step():
            o = offsets[state["i"]]
            self.pill.set_margin_start(12 + o)
            self.pill.set_margin_end(12 - o)
            state["i"] += 1
            return state["i"] < len(offsets)
        GLib.timeout_add(45, step)


def main():
    Gtk.init(sys.argv)
    # LightDM termina el greeter con SIGTERM al empezar la sesión: salir con 0
    # para que el lanzador no lo confunda con una caída (ver install-greeter.sh).
    import signal
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: Gtk.main_quit() or False)
    try:
        Greeter()
    except GLib.Error as e:
        log("no pude conectar con LightDM:", e.message)
        return 1
    Gtk.main()
    return 0
