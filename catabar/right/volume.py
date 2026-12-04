"""Volumen con pactl (PipeWire/PulseAudio): icono, rueda del mouse y panel con slider."""

import json

from gi.repository import Gdk, Gio, GLib, Gtk

from ..widgets import Item, Popup, icon_image, run, set_icon


def _pactl(args, callback=None):
    try:
        proc = Gio.Subprocess.new(
            ["pactl", *args],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error as e:
        print(f"catabar: pactl: {e.message}")
        return

    def done(p, res):
        try:
            _ok, out, _err = p.communicate_utf8_finish(res)
        except GLib.Error:
            out = None
        if callback:
            callback(out or "")

    proc.communicate_utf8_async(None, None, done)


def _volume_icon(vol, muted):
    if muted or vol == 0:
        return "audio-volume-muted-symbolic"
    if vol < 34:
        return "audio-volume-low-symbolic"
    if vol < 67:
        return "audio-volume-medium-symbolic"
    return "audio-volume-high-symbolic"


class Volume(Item):
    def __init__(self, cfg):
        self.icon = icon_image("audio-volume-muted-symbolic")
        super().__init__(self.icon, css_class="volume")
        self.vol = 0
        self.muted = False
        self.sinks = []
        self.default = None
        self._pending = None
        self._updating = False
        self.connect("scroll-event", self._on_scroll)
        self._build_popup()
        self._subscribe()
        self.refresh()

    # --- Estado -----------------------------------------------------------
    def refresh(self):
        _pactl(["get-default-sink"], self._got_default)

    def _got_default(self, out):
        self.default = out.strip() or None
        _pactl(["-f", "json", "list", "sinks"], self._got_sinks)

    def _got_sinks(self, out):
        try:
            self.sinks = json.loads(out) if out.strip() else []
        except json.JSONDecodeError:
            self.sinks = []
        sink = next((s for s in self.sinks if s.get("name") == self.default), None)
        if sink is None and self.sinks:
            sink = self.sinks[0]
        if sink:
            pcts = [int(str(ch.get("value_percent", "0")).rstrip("%"))
                    for ch in sink.get("volume", {}).values()]
            self.vol = max(pcts) if pcts else 0
            self.muted = bool(sink.get("mute"))
        set_icon(self.icon, _volume_icon(self.vol, self.muted))
        self.set_tooltip_text(f"Volumen: {self.vol} %" + (" (silenciado)" if self.muted else ""))
        if self.popup.get_visible():
            self._sync_popup()

    def _subscribe(self):
        """Escucha `pactl subscribe` para reaccionar a las teclas de volumen, etc."""
        try:
            self._sub = Gio.Subprocess.new(
                ["pactl", "subscribe"],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return
        self._stream = Gio.DataInputStream.new(self._sub.get_stdout_pipe())
        self._stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._on_line)

    def _on_line(self, stream, res):
        try:
            line, _len = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None:
            # pactl terminó (p. ej. se reinició PipeWire): reintentar en 2 s.
            GLib.timeout_add_seconds(2, self._resubscribe)
            return
        if " on sink " in line or " on server " in line:
            if self._pending is None:
                self._pending = GLib.timeout_add(80, self._debounced)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._on_line)

    def _resubscribe(self):
        self._subscribe()
        self.refresh()
        return False

    def _debounced(self):
        self._pending = None
        self.refresh()
        return False

    # --- Acciones ---------------------------------------------------------
    def set_volume(self, pct):
        pct = max(0, min(100, int(pct)))
        self.vol = pct
        set_icon(self.icon, _volume_icon(pct, self.muted))
        _pactl(["set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"])
        if self.muted and pct > 0:
            _pactl(["set-sink-mute", "@DEFAULT_SINK@", "0"])

    def toggle_mute(self):
        self.muted = not self.muted
        set_icon(self.icon, _volume_icon(self.vol, self.muted))
        _pactl(["set-sink-mute", "@DEFAULT_SINK@", "1" if self.muted else "0"])

    def _on_scroll(self, _w, event):
        ok, _dx, dy = event.get_scroll_deltas()
        if ok and dy:
            step = -5 if dy > 0 else 5
        else:
            d = event.direction
            step = 5 if d == Gdk.ScrollDirection.UP else -5 if d == Gdk.ScrollDirection.DOWN else 0
        if step:
            self.set_volume(self.vol + step)
        return True

    def on_click(self, event):
        if event.button == 1:
            self.popup.toggle()
            return True
        if event.button == 2:
            _pactl(["set-sink-mute", "@DEFAULT_SINK@", "toggle"])
            return True
        return False

    # --- Panel desplegable ------------------------------------------------
    def _build_popup(self):
        self.popup = Popup(self)
        c = self.popup.content
        title = Gtk.Label(label="Sonido", xalign=0)
        title.get_style_context().add_class("popup-title")
        c.pack_start(title, False, False, 0)
        row = Gtk.Box(spacing=6)
        row.pack_start(icon_image("audio-volume-low-symbolic", 14), False, False, 0)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_size_request(220, -1)
        self.scale.connect("value-changed", self._on_scale)
        row.pack_start(self.scale, True, True, 0)
        row.pack_start(icon_image("audio-volume-high-symbolic", 14), False, False, 0)
        c.pack_start(row, False, False, 0)
        self.mute_check = Gtk.CheckButton(label="Silenciar")
        self.mute_check.connect("toggled", self._on_mute)
        c.pack_start(self.mute_check, False, False, 0)
        c.pack_start(Gtk.Separator(), False, False, 2)
        out = Gtk.Label(label="Salida", xalign=0)
        out.get_style_context().add_class("popup-title")
        c.pack_start(out, False, False, 0)
        self.sinks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        c.pack_start(self.sinks_box, False, False, 0)
        c.pack_start(Gtk.Separator(), False, False, 2)
        prefs = Gtk.Button(label="Preferencias de sonido…")
        prefs.set_relief(Gtk.ReliefStyle.NONE)
        prefs.get_child().set_xalign(0)
        prefs.connect("clicked", self._open_prefs)
        c.pack_start(prefs, False, False, 0)
        self.popup.on_open = self._sync_popup

    def _open_prefs(self, *_a):
        self.popup.close_popup()
        run("pavucontrol")

    def _sync_popup(self):
        self._updating = True
        self.scale.set_value(self.vol)
        self.mute_check.set_active(self.muted)
        for child in self.sinks_box.get_children():
            self.sinks_box.remove(child)
        group = None
        for s in self.sinks:
            rb = Gtk.RadioButton.new_with_label_from_widget(
                group, s.get("description") or s.get("name"))
            group = group or rb
            rb.set_active(s.get("name") == self.default)
            rb.connect("toggled", self._on_sink, s.get("name"))
            self.sinks_box.pack_start(rb, False, False, 0)
        self.sinks_box.show_all()
        self._updating = False

    def _on_scale(self, scale):
        if not self._updating:
            self.set_volume(scale.get_value())

    def _on_mute(self, check):
        if not self._updating:
            _pactl(["set-sink-mute", "@DEFAULT_SINK@", "1" if check.get_active() else "0"])

    def _on_sink(self, rb, name):
        if not self._updating and rb.get_active():
            _pactl(["set-default-sink", name])
