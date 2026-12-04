"""Arranque de CataShot (instancia única).

    python3 -m catashot                 arranca oculto (lo hace el supervisor)
    python3 -m catashot --screen        ⌘⇧3: toda la pantalla
    python3 -m catashot --area          ⌘⇧4: elegir un área (Espacio: ventana)
    python3 -m catashot --window        elegir una ventana
    python3 -m catashot --panel         ⌘⇧5: el panel con opciones
    (con --clip, al portapapeles en vez de a un archivo)
    python3 -m catashot --quit

Las teclas: Toshy convierte ⌘⇧3/4/5 (ver README) y kwin/catadesk-bridge las
atrapa y llama a io.github.catadesk.Screenshot.Screen|Area|Window(b clip) y
Panel(). El script de geometría (windows.py) responde con Geometry(s json).
"""

import signal

from gi.repository import Gdk, Gio, GLib, Gtk

from . import APP_ID, DBUS_PATH, capture, settings

DBUS_XML = """
<node>
  <interface name="io.github.catadesk.Screenshot">
    <method name="Screen"><arg type="b" name="clip" direction="in"/></method>
    <method name="Area"><arg type="b" name="clip" direction="in"/></method>
    <method name="Window"><arg type="b" name="clip" direction="in"/></method>
    <method name="Panel"/>
    <method name="Geometry"><arg type="s" name="json" direction="in"/></method>
  </interface>
</node>
"""
HIDE_DELAY_MS = 150     # para que KWin quite el selector antes de capturar


class CataShot(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self._reg = None
        self._ready = False
        self.selector = None
        self.panel = None
        self.thumb = None
        self._busy = False      # una captura en curso (entre tecla y guardado)

    # --- D-Bus -----------------------------------------------------------

    def do_dbus_register(self, conn, path):
        node = Gio.DBusNodeInfo.new_for_xml(DBUS_XML)
        self._reg = conn.register_object(DBUS_PATH, node.interfaces[0], self._on_call, None, None)
        return Gtk.Application.do_dbus_register(self, conn, path)

    def do_dbus_unregister(self, conn, path):
        if self._reg:
            conn.unregister_object(self._reg)
            self._reg = None
        Gtk.Application.do_dbus_unregister(self, conn, path)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        if not self._setup():
            return
        args = params.unpack()
        if method == "Screen":
            self.screen(args[0])
        elif method == "Area":
            self.area(args[0])
        elif method == "Window":
            self.window(args[0])
        elif method == "Panel":
            self.open_panel()
        elif method == "Geometry" and self.selector is not None:
            from . import windows
            self.selector.set_windows(windows.parse(args[0]))

    def _setup(self):
        if self._ready:
            return True
        display = Gdk.Display.get_default()
        if not type(display).__name__.startswith("GdkWayland"):
            print("catashot: solo funciona en Wayland (sesión CataDesk).")
            return False
        from catabar import appearance
        self._styles = appearance.Styles("catashot")
        self.hold()
        self._ready = True
        return True

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--quit" in args:
            self.quit()
            return 0
        if not self._setup():
            return 1
        clip = "--clip" in args
        if "--screen" in args:
            self.screen(clip)
        elif "--area" in args:
            self.area(clip)
        elif "--window" in args:
            self.window(clip)
        elif "--panel" in args:
            self.open_panel()
        return 0

    # --- acciones --------------------------------------------------------

    def _selecting(self):
        return self.selector is not None and self.selector.active

    def screen(self, clip, delay=0):
        if self._selecting() or self._busy:
            return
        self._busy = True
        wait = self._drop_thumb() + delay * 1000
        GLib.timeout_add(max(1, wait), lambda: capture.screen(
            lambda s: self._finish(s, clip)) and False)

    def area(self, clip):
        if self._busy:
            return
        if self._selecting():
            if self.selector.mode != "area":
                self.selector.toggle_mode()
            return
        self._select("area", clip)

    def window(self, clip):
        # Toshy manda la tecla de ventana con ⌘⇧4 y Espacio: con el selector
        # abierto, cambia de modo.
        if self._busy:
            return
        if self._selecting():
            self.selector.toggle_mode()
            return
        self._select("window", clip)

    def _select(self, mode, clip):
        self._drop_thumb()
        if self.panel is not None:
            self.panel.close_panel()
        if self.selector is None:
            from .overlay import Selector
            self.selector = Selector(self._selected)
            self.add_window(self.selector)
        self.selector.begin(mode, clip)

    def _selected(self, kind, data, clip):
        if kind is None:
            return
        self._busy = True
        if kind == "area":
            go = lambda: capture.area(*data, lambda s: self._finish(s, clip))
        else:
            go = lambda: capture.window(data["id"], lambda s: self._finish(s, clip))
        GLib.timeout_add(HIDE_DELAY_MS, lambda: go() and False)

    def open_panel(self):
        if self._selecting() or self._busy:
            return
        if self.panel is None:
            from .panel import Panel
            self.panel = Panel(self._panel_capture)
            self.add_window(self.panel)
        if self.panel.get_visible():
            self.panel.close_panel()
        else:
            self.panel.open_panel()

    def _panel_capture(self, mode, timer):
        if mode == "screen":
            self.screen(False, delay=timer)
        elif timer:
            # macOS espera antes de capturar la ventana o el área elegidas; aquí
            # la espera va antes de elegir (más simple, mismo efecto práctico).
            GLib.timeout_add_seconds(timer, lambda: self._select(mode, False) and False)
        else:
            self._select(mode, False)

    # --- resultado -------------------------------------------------------

    def _drop_thumb(self):
        """Quita la miniatura para que no salga en la captura siguiente.
        Devuelve cuántos ms esperar a que KWin la saque de la pantalla."""
        if self.thumb is None:
            return 0
        self.thumb.dismiss(animate=False)
        self.thumb = None
        return HIDE_DELAY_MS

    def _finish(self, surface, clip):
        if surface is None:
            self._busy = False
            return
        capture.shutter()
        prefs = settings.load()
        folder = None if clip else settings.folder(prefs["save_to"])
        if folder is None:
            capture.copy(surface)
            self._busy = False
            return
        path = capture.file_name(folder)
        capture.save(surface, path, lambda p: self._saved(surface, p, prefs))

    def _saved(self, surface, path, prefs):
        self._busy = False
        if path is None or not prefs["thumbnail"]:
            return
        from .thumb import Thumbnail
        self.thumb = Thumbnail(surface, path, self._thumb_gone)
        self.add_window(self.thumb)

    def _thumb_gone(self, thumb):
        if self.thumb is thumb:
            self.thumb = None


def main(argv):
    app = CataShot()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run(argv)
