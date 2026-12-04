"""Arranque de CataLook (instancia única).

    python3 -m catalook                 arranca oculto (el supervisor de CataDesk)
    python3 -m catalook ARCHIVO...      muestra la vista rápida; si ya muestra
                                        esos mismos archivos, la cierra
    python3 -m catalook --quit

Thunar lo llama con su acción personalizada "Vista rápida" (⌘Y), que
instala scripts/install-quicklook.sh. La primera llamada en XFCE arranca la
instancia, que después queda en memoria para abrir rápido.
"""

import signal

from gi.repository import Gio, GLib, Gtk

from . import APP_ID


class CataLook(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        from catabar import appearance
        self._styles = appearance.Styles("catalook")
        self.hold()

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--quit" in args:
            self.quit()
            return 0
        files = [cmdline.create_file_for_arg(a) for a in args if not a.startswith("--")]
        if not files:
            return 0
        if self.win is None:
            from .window import LookWindow
            self.win = LookWindow(self)
        if self.win.same(files):
            self.win.close_look()
        else:
            self.win.show_files(files)
        return 0


def main(argv):
    app = CataLook()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run(argv)
