"""Arranque de CataPrefs (instancia única).

    python3 -m cataprefs            muestra la cuadrícula
    python3 -m cataprefs PANEL      abre ese panel (apariencia, escritorio, sonido, dock)
"""

import signal

from gi.repository import Gio, GLib, Gtk

from . import APP_ID


class CataPrefs(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        from catabar import appearance
        self._styles = appearance.Styles("cataprefs")

    def do_command_line(self, cmdline):
        args = [a for a in cmdline.get_arguments()[1:] if not a.startswith("--")]
        if self.win is None:
            from .window import PrefsWindow
            self.win = PrefsWindow(self)
        self.win.show_panel(args[0] if args else None)
        self.win.present()
        return 0


def main(argv):
    app = CataPrefs()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run(argv)
