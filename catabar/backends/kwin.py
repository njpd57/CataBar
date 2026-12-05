"""Backend Wayland: ventanas a través de KWin (sesión CataDesk).

KWin no deja que un cliente Wayland vea las ventanas de los demás. Por eso:
- El script `kwin/catadesk-bridge` (cargado en KWin) nos avisa por D-Bus la
  lista de ventanas y la activa, llamando a `io.github.catadesk.Bridge.Windows`.
- Las acciones (activar, ocultar, salir…) se ejecutan cargando en KWin un
  script JavaScript de un solo uso, como hace kdotool.
"""

import itertools
import json
import os

from gi.repository import Gio, GLib

from ..windows import WindowInfo

BRIDGE_PATH = "/io/github/catadesk/Bridge"
BRIDGE_XML = """
<node>
  <interface name="io.github.catadesk.Bridge">
    <method name="Windows">
      <arg name="windows" type="s" direction="in"/>
      <arg name="active" type="s" direction="in"/>
    </method>
    <method name="Key">
      <arg name="name" type="s" direction="in"/>
    </method>
  </interface>
</node>
"""

# Código común que serializa las ventanas igual que el bridge.
_JS_INFO = r"""
function catadeskInfo(w) {
    return {
        id: w.internalId.toString(), cls: w.resourceClass || "", inst: w.resourceName || "",
        title: w.caption || "", pid: w.pid || 0, desktopFile: w.desktopFileName || "",
        minimized: !!w.minimized, normal: !!w.normalWindow && !w.skipTaskbar,
        full: !!w.fullScreen,
        special: !!(w.specialWindow || w.dock || w.desktopWindow),
        xid: (typeof w.windowId === "number") ? w.windowId : 0
    };
}
function catadeskFind(id) {
    return workspace.windowList().find(function (w) { return w.internalId.toString() === id; });
}
"""


def _js_str(s):
    return json.dumps(s)


class KWinScripts:
    """Ejecuta JavaScript de un solo uso dentro de KWin."""

    _counter = itertools.count()

    def __init__(self):
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.dir = os.path.join(GLib.get_user_runtime_dir(), "catadesk")
        os.makedirs(self.dir, exist_ok=True)

    def run(self, code):
        n = next(self._counter)
        name = f"catadesk-{os.getpid()}-{n}"
        path = os.path.join(self.dir, name + ".js")
        with open(path, "w") as f:
            f.write(_JS_INFO + "\n" + code)

        def loaded(conn, res, _d):
            try:
                script_id = conn.call_finish(res).unpack()[0]
            except GLib.Error as e:
                print(f"catabar: KWin no cargó el script: {e.message}")
                return
            conn.call("org.kde.KWin", f"/Scripting/Script{script_id}",
                      "org.kde.kwin.Script", "run", None, None,
                      Gio.DBusCallFlags.NONE, -1, None, None, None)
            GLib.timeout_add_seconds(3, self._unload, name, path)

        self.conn.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting",
                       "loadScript", GLib.Variant("(ss)", (path, name)),
                       GLib.VariantType("(i)"), Gio.DBusCallFlags.NONE, -1, None,
                       loaded, None)

    def _unload(self, name, path):
        self.conn.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting",
                       "unloadScript", GLib.Variant("(s)", (name,)), None,
                       Gio.DBusCallFlags.NONE, -1, None, None, None)
        try:
            os.remove(path)
        except OSError:
            pass
        return False


def _parse(d):
    return WindowInfo(
        id=d.get("id", ""), app_class=d.get("cls", ""), instance=d.get("inst", ""),
        title=d.get("title", ""), pid=int(d.get("pid") or 0),
        desktop_file=d.get("desktopFile", ""), minimized=bool(d.get("minimized")),
        is_desktop=bool(d.get("special")) or not d.get("normal", True),
        xid=int(d.get("xid") or 0), fullscreen=bool(d.get("full")))


class BridgeReceiver:
    """Recibe las llamadas del bridge de KWin. Lo comparten CataBar y CataDock."""

    def __init__(self, on_windows, on_key=None):
        self.on_windows = on_windows
        self.on_key = on_key
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        node = Gio.DBusNodeInfo.new_for_xml(BRIDGE_XML)
        conn.register_object(BRIDGE_PATH, node.interfaces[0], self._on_call, None, None)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        if method == "Windows":
            raw, active = params.unpack()
            try:
                wins = [_parse(d) for d in json.loads(raw or "[]")]
                act = _parse(json.loads(active)) if active else None
            except (ValueError, TypeError):
                wins, act = [], None
            self.on_windows(wins, act)
        elif method == "Key" and self.on_key:
            self.on_key(params.unpack()[0])
        inv.return_value(None)


class KWinBackend:
    def __init__(self):
        self.scripts = KWinScripts()
        self._callbacks = []
        self._key_callbacks = []
        self._win_callbacks = []
        self._windows = []
        self._active = None
        self.receiver = BridgeReceiver(self._on_windows, self._on_key)
        # Pedir el estado actual: el bridge solo avisa cuando algo cambia.
        self.request_sync()

    def request_sync(self):
        self.scripts.run(r"""
var list = workspace.windowList().filter(function (w) { return w.normalWindow; }).map(catadeskInfo);
var a = workspace.activeWindow;
callDBus("%s", "%s", "io.github.catadesk.Bridge", "Windows",
         JSON.stringify(list), a ? JSON.stringify(catadeskInfo(a)) : "");
""" % (Gio.Application.get_default().get_application_id()
       if Gio.Application.get_default() else "io.github.catabar.CataBar", BRIDGE_PATH))

    # --- Eventos ----------------------------------------------------------
    def _on_windows(self, wins, active):
        self._windows = wins
        for cb in self._win_callbacks:
            cb(self.windows(), active)
        if active is not None and active.pid == os.getpid():
            active = self._active  # nuestros diálogos no cambian la barra
        if active != self._active:
            self._active = active
            for cb in self._callbacks:
                cb(active)

    def _on_key(self, name):
        for cb in self._key_callbacks:
            cb(name)

    def connect_windows(self, cb):
        """cb(lista_de_ventanas, activa) en cada cambio (lo usa CataDock)."""
        self._win_callbacks.append(cb)

    def connect_key(self, cb):
        self._key_callbacks.append(cb)

    # --- Interfaz común con WnckBackend ------------------------------------
    @property
    def active(self):
        return self._active

    def connect_changed(self, cb):
        self._callbacks.append(cb)
        cb(self._active)

    def windows(self):
        return [w for w in self._windows if not w.is_desktop]

    def _for_app(self, info, body):
        self.scripts.run(r"""
var ref = catadeskFind(%s);
var cls = ref ? ref.resourceClass : %s;
workspace.windowList().forEach(function (w) {
    if (!w.normalWindow) return;
    var same = (w.resourceClass === cls);
    %s
});
""" % (_js_str(info.id), _js_str(info.app_class), body))

    def hide_app(self, info):
        self._for_app(info, "if (same) w.minimized = true;")

    def hide_others(self, info):
        self._for_app(info, "if (!same) w.minimized = true;")

    def show_all(self):
        self.scripts.run("workspace.windowList().forEach(function (w) {"
                         " if (w.normalWindow) w.minimized = false; });")

    def quit_app(self, info):
        self._for_app(info, "if (same) w.closeWindow();")

    def activate(self, info):
        self.scripts.run(r"""
var w = catadeskFind(%s);
if (w) {
    if (w.minimized) w.minimized = false;
    if (w.desktops.length && w.desktops.indexOf(workspace.currentDesktop) < 0)
        workspace.currentDesktop = w.desktops[0];
    workspace.activeWindow = w;
}
""" % _js_str(info.id))

    def close_window(self, info):
        self.scripts.run("var w = catadeskFind(%s); if (w) w.closeWindow();" % _js_str(info.id))

    def minimize(self, info):
        self.scripts.run("var w = catadeskFind(%s); if (w) w.minimized = true;" % _js_str(info.id))

    def exit_fullscreen(self, info):
        # kwin/catadesk-spaces devuelve la ventana a su escritorio de origen.
        self.scripts.run("var w = catadeskFind(%s); if (w) w.fullScreen = false;" % _js_str(info.id))
