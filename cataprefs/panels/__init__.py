"""Los paneles: (id, título, icono, función que construye el widget)."""

from . import apariencia, dock, escritorio, sonido

PANELS = [
    ("apariencia", "Apariencia", "preferences-desktop-theme", apariencia.build),
    ("escritorio", "Escritorio", "preferences-desktop-wallpaper", escritorio.build),
    ("sonido", "Sonido", "audio-volume-high", sonido.build),
    ("dock", "Dock", "preferences-desktop", dock.build),
]
