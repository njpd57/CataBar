"""Servidor org.freedesktop.Notifications y el historial de notificaciones.

Implementa la especificación de notificaciones de escritorio (versión 1.2):
Notify, CloseNotification, GetCapabilities, GetServerInformation y las señales
NotificationClosed y ActionInvoked. No muestra nada: avisa a quien se suscriba
(los globos de catanotify/banners.py y el Centro de catanotify/center.py).

El historial se guarda en ~/.cache/catadesk/notifications.json (las últimas
MAX_HISTORY), sin las imágenes en memoria (image-data), que no se guardan.
"""

import json
import os
import time
from dataclasses import asdict, dataclass, field

from gi.repository import GdkPixbuf, Gio, GLib, Pango

BUS_NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"
MAX_HISTORY = 100
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                     "catadesk", "notifications.json")

XML = """
<node>
  <interface name="org.freedesktop.Notifications">
    <method name="GetCapabilities"><arg type="as" direction="out"/></method>
    <method name="Notify">
      <arg name="app_name" type="s" direction="in"/>
      <arg name="replaces_id" type="u" direction="in"/>
      <arg name="app_icon" type="s" direction="in"/>
      <arg name="summary" type="s" direction="in"/>
      <arg name="body" type="s" direction="in"/>
      <arg name="actions" type="as" direction="in"/>
      <arg name="hints" type="a{sv}" direction="in"/>
      <arg name="expire_timeout" type="i" direction="in"/>
      <arg name="id" type="u" direction="out"/>
    </method>
    <method name="CloseNotification"><arg name="id" type="u" direction="in"/></method>
    <method name="GetServerInformation">
      <arg name="name" type="s" direction="out"/>
      <arg name="vendor" type="s" direction="out"/>
      <arg name="version" type="s" direction="out"/>
      <arg name="spec_version" type="s" direction="out"/>
    </method>
    <signal name="NotificationClosed">
      <arg name="id" type="u"/><arg name="reason" type="u"/>
    </signal>
    <signal name="ActionInvoked">
      <arg name="id" type="u"/><arg name="action_key" type="s"/>
    </signal>
  </interface>
</node>
"""

# Razones de cierre de la especificación.
EXPIRED, DISMISSED, CLOSED_BY_CALL, UNDEFINED = 1, 2, 3, 4


@dataclass
class Notification:
    id: int
    app_name: str
    app_icon: str
    summary: str
    body: str
    actions: list            # [(clave, texto), ...]
    urgency: int = 1         # 0 baja, 1 normal, 2 crítica
    desktop_entry: str = ""
    image_path: str = ""
    timeout: int = -1        # ms; -1 = el del servidor, 0 = no expira
    time: float = field(default_factory=time.time)
    transient: bool = False
    resident: bool = False
    pixbuf: object = None    # imagen de image-data (no se guarda)
    sound: str = ""          # sound-name o sound-file pedido por la app (no se guarda)

    def to_json(self):
        d = asdict(self)
        d.pop("pixbuf")
        d.pop("sound")
        return d


def safe_markup(text):
    """El cuerpo admite <b>, <i>, <u> y <a>. Si el marcado no es válido para
    Pango, se muestra como texto plano."""
    text = (text or "").replace("<br>", "\n").replace("<br/>", "\n")
    try:
        Pango.parse_markup(text, -1, "\0")
        return text
    except GLib.Error:
        return GLib.markup_escape_text(text)


def _pixbuf_from_image_data(value):
    try:
        w, h, stride, alpha, bps, channels, data = value
        return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(data)),
                                               GdkPixbuf.Colorspace.RGB, alpha, bps,
                                               w, h, stride)
    except (ValueError, TypeError, GLib.Error):
        return None


class Server:
    def __init__(self):
        self.next_id = 1
        self.live = {}            # id -> Notification (todavía no cerradas)
        self.history = self._load()
        self.listeners = []       # objetos con on_notify / on_closed / on_history
        self.conn = None
        self.dnd = False          # No molestar: sin globos, pero al historial

    # --- Historial ----------------------------------------------------------
    def _load(self):
        try:
            with open(CACHE) as f:
                items = json.load(f)
            out = []
            for d in items:
                d["actions"] = [tuple(a) for a in d.get("actions", [])]
                out.append(Notification(**d))
            if out:
                self.next_id = max(n.id for n in out) + 1
            return out
        except (OSError, ValueError, TypeError):
            return []

    def _save(self):
        try:
            os.makedirs(os.path.dirname(CACHE), exist_ok=True)
            with open(CACHE + ".tmp", "w") as f:
                json.dump([n.to_json() for n in self.history[-MAX_HISTORY:]], f,
                          ensure_ascii=False)
            os.replace(CACHE + ".tmp", CACHE)
        except OSError:
            pass

    def remove_from_history(self, nid=None, app=None):
        """Borra una notificación, las de una app o (sin argumentos) todas."""
        if nid is None and app is None:
            self.history = []
        else:
            self.history = [n for n in self.history
                            if not (n.id == nid or (app is not None and n.app_name == app))]
        self._save()
        self._emit("on_history")

    # --- D-Bus --------------------------------------------------------------
    def register(self, conn):
        self.conn = conn
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        conn.register_object(PATH, node.interfaces[0], self._on_call, None, None)

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        if method == "GetCapabilities":
            inv.return_value(GLib.Variant("(as)", (["actions", "body", "body-markup",
                                                    "body-hyperlinks", "icon-static",
                                                    "persistence"],)))
        elif method == "GetServerInformation":
            inv.return_value(GLib.Variant("(ssss)", ("CataNotify", "CataDesk", "0.1", "1.2")))
        elif method == "Notify":
            inv.return_value(GLib.Variant("(u)", (self.notify(*params.unpack()),)))
        elif method == "CloseNotification":
            self.close(params.unpack()[0], CLOSED_BY_CALL)
            inv.return_value(None)
        else:
            inv.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def notify(self, app_name, replaces_id, app_icon, summary, body, actions, hints, timeout):
        nid = replaces_id if replaces_id in self.live else self.next_id
        if nid == self.next_id:
            self.next_id += 1
        pairs = list(zip(actions[0::2], actions[1::2]))
        image = hints.get("image-data") or hints.get("image_data") or hints.get("icon_data")
        n = Notification(
            id=nid, app_name=app_name or "", app_icon=app_icon or "",
            summary=summary or "", body=safe_markup(body), actions=pairs,
            urgency=int(hints.get("urgency", 1)),
            desktop_entry=str(hints.get("desktop-entry", "")),
            image_path=str(hints.get("image-path") or hints.get("image_path") or ""),
            timeout=timeout, transient=bool(hints.get("transient", False)),
            resident=bool(hints.get("resident", False)),
            pixbuf=_pixbuf_from_image_data(image) if image else None,
            sound="" if hints.get("suppress-sound") else
                  str(hints.get("sound-file") or hints.get("sound-name") or ""))
        self.live[nid] = n
        if not n.transient:
            self.history = [h for h in self.history if h.id != nid] + [n]
            self.history = self.history[-MAX_HISTORY:]
            self._save()
            self._emit("on_history")
        self._emit("on_notify", n)
        return nid

    def close(self, nid, reason):
        if self.live.pop(nid, None) is None:
            return
        self._emit("on_closed", nid)
        if self.conn is not None:
            self.conn.emit_signal(None, PATH, BUS_NAME, "NotificationClosed",
                                  GLib.Variant("(uu)", (nid, reason)))

    def invoke(self, n, key):
        """El usuario eligió una acción (o hizo clic: acción "default")."""
        if self.conn is not None and (n.id in self.live or n.resident):
            self.conn.emit_signal(None, PATH, BUS_NAME, "ActionInvoked",
                                  GLib.Variant("(us)", (n.id, key)))
        if not n.resident:
            self.close(n.id, DISMISSED)

    def _emit(self, name, *args):
        for listener in list(self.listeners):
            fn = getattr(listener, name, None)
            if fn is not None:
                fn(*args)
