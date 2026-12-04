"""Utilidades X11 que GTK3 no expone bien desde Python.

Gdk.property_change con formato 32 no funciona desde PyGObject en 64 bits,
así que el strut y la lectura de propiedades de otras ventanas usan xprop.
"""

import re
import subprocess

from gi.repository import Gio, GLib


def set_strut(xid, top, x_start, x_end):
    """Reserva `top` píxeles en el borde superior entre x_start y x_end."""
    partial = [0, 0, top, 0, 0, 0, 0, 0, x_start, x_end, 0, 0]
    for prop, vals in (("_NET_WM_STRUT_PARTIAL", partial),
                       ("_NET_WM_STRUT", partial[:4])):
        subprocess.run(
            ["xprop", "-id", str(xid), "-f", prop, "32c",
             "-set", prop, ",".join(str(v) for v in vals)],
            check=False)


_PROP_RE = re.compile(r'^(\w+)\([\w]+\) = "(.*)"$')


def read_string_props(xid, names, callback):
    """Lee propiedades de texto de una ventana de forma asíncrona.

    Llama a callback(dict) con las propiedades encontradas.
    """
    try:
        proc = Gio.Subprocess.new(
            ["xprop", "-id", str(xid), *names],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        callback({})
        return

    def done(p, res):
        try:
            _ok, out, _err = p.communicate_utf8_finish(res)
        except GLib.Error:
            out = ""
        props = {}
        for line in (out or "").splitlines():
            m = _PROP_RE.match(line.strip())
            if m:
                props[m.group(1)] = m.group(2)
        callback(props)

    proc.communicate_utf8_async(None, None, done)
