"""Globos con números y barras de progreso en los iconos del dock.

Usa la API estándar de Linux para esto, com.canonical.Unity.LauncherEntry: las
apps emiten la señal Update con "application://<app>.desktop" y propiedades
count / count-visible, progress / progress-visible y urgent. La usan, entre
otras, Firefox (progreso de descargas), Thunderbird, Telegram, Signal y
Discord. Cuando la app se cierra (su nombre deja el bus), se borra lo suyo.
"""

from gi.repository import Gio

IFACE = "com.canonical.Unity.LauncherEntry"
PROPS = ("count", "count-visible", "progress", "progress-visible", "urgent")


def _key(uri):
    app = uri.removeprefix("application://").removesuffix(".desktop").lower()
    return app


class Badges:
    def __init__(self, on_change):
        self.on_change = on_change
        self.entries = {}         # clave (id sin .desktop, en minúsculas) -> dict
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        conn.signal_subscribe(None, IFACE, "Update", None, None,
                              Gio.DBusSignalFlags.NONE, self._on_update)
        conn.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus",
                              "NameOwnerChanged", "/org/freedesktop/DBus", None,
                              Gio.DBusSignalFlags.NONE, self._on_owner)

    def _on_update(self, _conn, sender, _path, _iface, _signal, params):
        try:
            uri, props = params.unpack()
        except ValueError:
            return
        key = _key(uri)
        if not key:
            return
        # Firefox manda "firefox.desktop" aunque su id sea
        # org.mozilla.firefox.desktop: se guarda también con la última parte.
        e = self.entries.get(key) or self.entries.get(key.rsplit(".", 1)[-1]) or {}
        self.entries[key] = self.entries[key.rsplit(".", 1)[-1]] = e
        e["sender"] = sender
        for p in PROPS:
            if p in props:
                e[p] = props[p]
        self.on_change()

    def _on_owner(self, _conn, _sender, _path, _iface, _signal, params):
        name, _old, new = params.unpack()
        if new:
            return
        gone = [k for k, e in self.entries.items() if e.get("sender") == name]
        for k in gone:
            del self.entries[k]
        if gone:
            self.on_change()

    def for_keys(self, keys):
        """Lo de la primera clave de la app que tenga datos: (número, progreso, urgente)."""
        for k in keys:
            e = self.entries.get(k)
            if e is None:
                continue
            count = int(e.get("count", 0)) if e.get("count-visible") else 0
            progress = float(e.get("progress", 0.0)) if e.get("progress-visible") else None
            return count, progress, bool(e.get("urgent"))
        return 0, None, False
