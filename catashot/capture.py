"""Capturas con org.kde.KWin.ScreenShot2: pantalla, área y ventana.

KWin solo atiende a programas autorizados; la sesión CataDesk exporta
KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 (ver session/catadesk-session).

La imagen llega en crudo por un pipe y se lee en un hilo. Guardar el PNG y
copiarlo también se hace en un hilo: con 1440×900 tarda ~0,1 s en la CPU.
"""

import io
import os
import subprocess
import threading
import time

from gi.repository import Gio, GLib

from catadock.thumbnails import _read_all, decode

BUS = ("org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2")
SOUND = "/usr/share/sounds/freedesktop/stereo/screen-capture.oga"


def _call(method, args, sig, opts, callback):
    """Llama a un Capture* de KWin. callback(cairo.ImageSurface | None) en el
    hilo principal."""
    conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    rfd, wfd = os.pipe()
    fds = Gio.UnixFDList.new()
    idx = fds.append(wfd)
    os.close(wfd)
    variant_opts = {k: GLib.Variant("b", v) for k, v in opts.items()}

    def done(c, res, _d):
        try:
            meta = c.call_with_unix_fd_list_finish(res)[0].unpack()[0]
        except GLib.Error as e:
            os.close(rfd)
            print(f"catashot: KWin no dio la captura ({method}): {e.message}")
            callback(None)
            return

        def work():
            surface = decode(_read_all(rfd), meta)
            GLib.idle_add(lambda: callback(surface) and False)

        threading.Thread(target=work, daemon=True).start()

    conn.call_with_unix_fd_list(
        *BUS, method, GLib.Variant(sig, (*args, variant_opts, idx)),
        GLib.VariantType("(a{sv})"), Gio.DBusCallFlags.NONE, 10000, fds, None, done, None)


def screen(callback):
    _call("CaptureWorkspace", (), "(a{sv}h)",
          {"include-cursor": False, "native-resolution": True}, callback)


def area(x, y, w, h, callback):
    _call("CaptureArea", (int(x), int(y), int(w), int(h)), "(iiuua{sv}h)",
          {"include-cursor": False, "native-resolution": True}, callback)


def window(uuid, callback):
    # Con la sombra, como macOS (en macOS se quita con Opción al hacer clic).
    _call("CaptureWindow", (uuid,), "(sa{sv}h)",
          {"include-decoration": True, "include-shadow": True,
           "include-cursor": False, "native-resolution": True}, callback)


def file_name(folder):
    """"Captura de pantalla 2026-12-04 a la(s) 19.20.31.png", como macOS en
    español. Si ya existe, agrega " (2)", " (3)"..."""
    stamp = time.strftime("%Y-%m-%d a la(s) %H.%M.%S")
    base = os.path.join(folder, f"Captura de pantalla {stamp}")
    path, n = base + ".png", 2
    while os.path.exists(path):
        path, n = f"{base} ({n}).png", n + 1
    return path


def png_bytes(surface):
    buf = io.BytesIO()
    surface.write_to_png(buf)
    return buf.getvalue()


def save(surface, path, callback):
    """Escribe el PNG en un hilo. callback(path | None) en el hilo principal."""
    def work():
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            data = png_bytes(surface)
            tmp = path + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
            result = path
        except OSError as e:
            print(f"catashot: no se pudo guardar {path}: {e}")
            result = None
        GLib.idle_add(lambda: callback(result) and False)

    threading.Thread(target=work, daemon=True).start()


def copy(surface):
    """Copia la imagen al portapapeles con wl-copy, que se queda sirviéndola
    en segundo plano (un cliente GTK sin foco no puede ser dueño del
    portapapeles en Wayland)."""
    def work():
        try:
            p = subprocess.Popen(["wl-copy", "--type", "image/png"], stdin=subprocess.PIPE)
            p.communicate(png_bytes(surface), timeout=10)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"catashot: no se pudo copiar al portapapeles: {e}")

    threading.Thread(target=work, daemon=True).start()


def shutter():
    """El sonido del obturador: el del tema catadesk (respeta «efectos de
    sonido de la interfaz»); sin CataBar, el de freedesktop."""
    try:
        from catabar import sounds
        sounds.play("screen-capture")
        return
    except ImportError:
        pass
    for cmd in (["canberra-gtk-play", "-i", "screen-capture"], ["pw-play", SOUND],
                ["paplay", SOUND]):
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            continue
