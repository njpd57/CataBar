#!/bin/sh
# Instala el tema de sonidos «catadesk» (data/sounds/catadesk) y lo deja como
# tema del sistema, para XFCE (xsettings) y para las apps Wayland (gsettings).
#
#   scripts/install-sounds.sh            instala y activa
#   scripts/install-sounds.sh --quitar   vuelve al tema freedesktop
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$HOME/.local/share/sounds/catadesk"

set_theme() {
  xfconf-query -c xsettings -p /Net/SoundThemeName -n -t string -s "$1" 2>/dev/null || true
  xfconf-query -c xsettings -p /Net/EnableEventSounds -n -t bool -s "$2" 2>/dev/null || true
  gsettings set org.gnome.desktop.sound theme-name "$1" 2>/dev/null || true
  gsettings set org.gnome.desktop.sound event-sounds "$2" 2>/dev/null || true
}

if [ "$1" = "--quitar" ]; then
  [ -L "$DEST" ] && rm "$DEST"
  set_theme freedesktop false
  echo "Tema de sonidos catadesk quitado."
  exit 0
fi

[ -f "$DIR/data/sounds/catadesk/index.theme" ] || python3 "$DIR/scripts/gen-sounds.py"
mkdir -p "$HOME/.local/share/sounds"
if [ -e "$DEST" ] && [ ! -L "$DEST" ]; then
  echo "! $DEST existe y no es un enlace: no lo toco." >&2
  exit 1
fi
ln -sfn "$DIR/data/sounds/catadesk" "$DEST"
set_theme catadesk true
echo "Tema de sonidos catadesk instalado ($DEST)."
