"""CataDesktop: el escritorio de la sesión CataDesk (fondo e íconos).

Una superficie layer-shell por monitor, en la capa BACKGROUND, con el
namespace "desktop". KWin trata ese namespace como ventana de escritorio
(NET::Desktop), y eso es lo que Overview (Mission Control) dibuja como fondo
detrás de las ventanas y en las miniaturas de los escritorios. Con swaybg
(namespace "wallpaper") Overview se veía negro.

La imagen se escala a "fill" una sola vez y queda en caché
(~/.cache/catadesk/desktop-*.png): una foto de 6016×6016 tarda ~2 s en
decodificarse, desde la caché ~0,05 s. Después cada cuadro solo la copia.

    python3 -m catadesktop               el fondo de XFCE (xfconf), como CataBar
    python3 -m catadesktop IMAGEN
    python3 -m catadesktop --color '#3b4a6b'
    python3 -m catadesktop --sin-iconos  solo el fondo

SIGHUP vuelve a leer el fondo sin recrear las ventanas (lo manda el supervisor
con ReloadWallpaper, al cambiar al modo oscuro). Al arrancar recarga el efecto
Overview de KWin, que si no seguiría sin ver el fondo (ver App._refresh_overview).

En el monitor principal dibuja además los íconos de ~/Desktop y los discos
(icons.py), como el Finder: ver items, layout, stacks, render, actions.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
