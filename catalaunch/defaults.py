"""Orden inicial del Launchpad, como el de un Mac recién instalado.

Página 1: las apps "del sistema" en el orden de Catalina (App Store, Safari,
Mail, Contactos, Calendario…), cada rol ocupado por la primera app instalada que
calce, y al final la carpeta "Otros" con utilidades y ajustes. Después, el resto
de las apps en orden alfabético. Algunas apps que no sirven en CataDesk quedan
ocultas desde el principio.

No depende de GTK: recibe {id: (nombre_normalizado, [categorías])}.
"""

from .layout import Folder

OTHERS_NAME = "Otros"

# Ocultas de entrada (se pueden volver a mostrar desde el menú del fondo).
HIDDEN = {
    "rofi.desktop",
    "rofi-theme-selector.desktop",
    "net.launchpad.plank.desktop",
    "plank.desktop",
    "org.xfce.xfdashboard.desktop",
    "org.xfce.xfdashboard-settings.desktop",
    "xfce4-appfinder.desktop",
    "Toshy_Tray.desktop",
    "org.mageia.dnfdragora-updater.desktop",
    "org.freedesktop.GnomeAbrt.desktop",
    "im-chooser.desktop",
}


def _has(*cats):
    return lambda app_id, c: all(x in c for x in cats)


def _id(*parts):
    return lambda app_id, c: any(p in app_id.lower() for p in parts)


def _not(pred, *cats):
    return lambda app_id, c: pred(app_id, c) and not any(x in c for x in cats)


# Roles de la página 1, en el orden de macOS Catalina.
ROLES = [
    _not(lambda a, c: "PackageManager" in c or "software" in a.lower(), "Game"),  # App Store
    _has("WebBrowser"),                                    # Safari
    _has("Email"),                                         # Mail
    _has("ContactManagement"),                             # Contactos
    _has("Calendar"),                                      # Calendario
    _id("notes"),                                          # Notas
    _has("Maps"),                                          # Mapas
    lambda a, c: "Photography" in c or ("Graphics" in c and "Viewer" in c),  # Fotos
    lambda a, c: "InstantMessaging" in c or "Chat" in c,   # Mensajes
    _has("VideoConference"),                               # FaceTime
    lambda a, c: "Viewer" in c and "Graphics" not in c,    # Vista previa
    _not(_has("Audio", "Player"), "Video"),                # Música
    _has("Video", "Player"),                               # TV
    _has("WordProcessor"),                                 # Pages
    _has("Spreadsheet"),                                   # Numbers
    _has("Presentation"),                                  # Keynote
    _not(_has("TextEditor"), "Development", "IDE"),        # TextEdit
    _has("Calculator"),                                    # Calculadora
    _has("Dictionary"),                                    # Diccionario
    _id("screenshot", "screenshooter"),                    # Captura de pantalla
    _has("FileManager"),                                   # Finder
    _id("settings-manager", "control-center", "systemsettings"),  # Preferencias
]

# Lo que va a la carpeta "Otros" (Utilidades en macOS).
OTHER_CATS = {
    "Settings", "System", "TerminalEmulator", "Monitor", "Filesystem", "Security",
    "HardwareSettings", "DesktopSettings", "Archiving", "Compression", "DiscBurning",
    "Mixer", "FileTools", "Core", "Accessibility", "Utility",
}
NOT_OTHER_CATS = {"Development", "Game", "Office", "Network", "Education", "Science"}


def _is_other(c):
    return bool(OTHER_CATS & c) and not (NOT_OTHER_CATS & c)


def build(apps):
    """Devuelve (páginas, ocultas) para las apps dadas."""
    hidden = {a for a in apps if a in HIDDEN}
    pending = sorted((a for a in apps if a not in hidden), key=lambda a: (apps[a][0], a))
    cats = {a: set(apps[a][1]) for a in pending}

    first = []
    for role in ROLES:
        for a in pending:
            if a not in first and role(a, cats[a]):
                first.append(a)
                break
    taken = set(first)
    others = [a for a in pending if a not in taken and _is_other(cats[a])]
    taken.update(others)
    rest = [a for a in pending if a not in taken]

    page1 = list(first)
    if len(others) > 1:
        page1.append(Folder(OTHERS_NAME, others))
    else:
        rest = sorted(rest + others, key=lambda a: (apps[a][0], a))
    return [page1] + [rest], hidden
