"""Geometría de las ventanas visibles, para el modo ventana (⌘⇧4 y Espacio).

Un cliente Wayland no puede ver las demás ventanas. kwin/catadesk-bridge manda
la lista, pero sin geometría (mandarla en cada movimiento costaría). Así que
al entrar al modo ventana se carga un script de KWin de un solo uso que
responde por D-Bus con las ventanas en orden de apilamiento (la de más arriba
al final), y se descarga.
"""

import json
import os

from gi.repository import Gio, GLib

PLUGIN = "catashot-geometry"
SCRIPT = """
const out = [];
const desk = workspace.currentDesktop;
workspace.stackingOrder.forEach(function (w) {
    if (!(w.normalWindow || w.dialog || w.utility) || w.skipTaskbar || w.minimized)
        return;
    if (!w.onAllDesktops && w.desktops.indexOf(desk) < 0)
        return;
    const g = w.frameGeometry;
    out.push({id: w.internalId.toString(), x: g.x, y: g.y, w: g.width, h: g.height,
              title: w.caption || ""});
});
callDBus("%(bus)s", "%(path)s", "%(iface)s", "Geometry", JSON.stringify(out));
"""


def request(bus_name, path, iface):
    """Pide la geometría; la respuesta llega como llamada a Geometry(s json)
    en el objeto D-Bus de CataShot."""
    cache = os.path.join(GLib.get_user_cache_dir(), "catadesk")
    os.makedirs(cache, exist_ok=True)
    js = os.path.join(cache, "catashot-geometry.js")
    with open(js, "w", encoding="utf-8") as f:
        f.write(SCRIPT % {"bus": bus_name, "path": path, "iface": iface})

    conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def call(obj, iface_, method, args, sig_out):
        return conn.call_sync("org.kde.KWin", obj, iface_, method, args,
                              GLib.VariantType(sig_out) if sig_out else None,
                              Gio.DBusCallFlags.NONE, 2000, None)

    try:
        # Por si quedó cargado de una vez anterior.
        call("/Scripting", "org.kde.kwin.Scripting", "unloadScript",
             GLib.Variant("(s)", (PLUGIN,)), "(b)")
        sid = call("/Scripting", "org.kde.kwin.Scripting", "loadScript",
                   GLib.Variant("(ss)", (js, PLUGIN)), "(i)").unpack()[0]
        if sid < 0:
            raise RuntimeError("loadScript devolvió -1")
        call(f"/Scripting/Script{sid}", "org.kde.kwin.Script", "run", None, None)
    except (GLib.Error, RuntimeError) as e:
        print(f"catashot: no se pudo pedir la geometría de las ventanas: {e}")
        return False
    finally:
        GLib.timeout_add(1000, _unload, conn)
    return True


def _unload(conn):
    conn.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
              GLib.Variant("(s)", (PLUGIN,)), None, Gio.DBusCallFlags.NONE, 2000, None)
    return False


def parse(payload):
    """JSON de KWin → lista de dicts con id, x, y, w, h, de abajo hacia arriba."""
    try:
        data = json.loads(payload)
    except ValueError:
        return []
    return [d for d in data if isinstance(d, dict) and d.get("w", 0) > 0 and d.get("h", 0) > 0]


def at(wins, x, y):
    """La ventana más alta bajo el punto (x, y), o None."""
    for d in reversed(wins):
        if d["x"] <= x < d["x"] + d["w"] and d["y"] <= y < d["y"] + d["h"]:
            return d
    return None
