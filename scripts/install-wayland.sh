#!/usr/bin/env bash
# Prepara la sesión CataDesk (KWin Wayland + CataBar + CataDock).
# No toca la sesión XFCE: solo escribe configuración de KDE/KWin, que XFCE no usa.
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"

for cmd in kwin_wayland kwriteconfig6; do
  command -v "$cmd" >/dev/null || { echo "Falta $cmd: sudo dnf install kwin"; exit 1; }
done

# 1. Scripts y efecto de KWin (enlaces al repo, así se actualizan solos).
mkdir -p "$DATA/kwin/scripts" "$DATA/kwin/effects"
ln -sfn "$DIR/kwin/catadesk-bridge" "$DATA/kwin/scripts/catadesk-bridge"
ln -sfn "$DIR/kwin/catadesk-spaces" "$DATA/kwin/scripts/catadesk-spaces"
# Launchpad con F4 y con el pellizco de 4 dedos.
ln -sfn "$DIR/kwin/catadesk-gestures" "$DATA/kwin/scripts/catadesk-gestures"
# El efecto propio de 3 dedos (kwin/catadesk-swipe) quedó desactivado: se usa
# el gesto nativo de KWin con 4 dedos y su efecto "slide".
rm -f "$DATA/kwin/effects/catadesk-swipe"
# Script de Toshy: le avisa qué ventana está activa (sin él, ⌘C/⌘V no se
# adaptan a cada app, por ejemplo en la terminal). Su instalador solo lo pone en
# Plasma, así que se enlaza aquí.
TOSHY_KWIN="$HOME/.config/toshy/kwin-script/kde5_kde6_merged/toshy-dbus-notifyactivewindow"
if [ -d "$TOSHY_KWIN" ]; then
  ln -sfn "$TOSHY_KWIN" "$DATA/kwin/scripts/toshy-dbus-notifyactivewindow"
fi
echo "✓ Scripts de KWin enlazados"

# 2. Configuración de KWin.
kw() { kwriteconfig6 --file kwinrc --group "$1" --key "$2" "$3"; }
kw Plugins catadesk-bridgeEnabled true
kw Plugins catadesk-spacesEnabled true
kw Plugins catadesk-gesturesEnabled true
kw Plugins catadesk-swipeEnabled false
if [ -d "$TOSHY_KWIN" ]; then kw Plugins toshy-dbus-notifyactivewindowEnabled true; fi
kw Plugins slideEnabled true           # animación nativa del gesto de 4 dedos
# Efectos pensados para la Intel HD 6000: nada que se recalcule en cada cuadro.
# - blur (activo por defecto en KWin) queda apagado: la barra, el dock y el
#   Launchpad usan un desenfoque "falso" precalculado (catabar/wallpaper.py).
# - Mission Control = efecto overview (4 dedos arriba, ⌘W, tecla F3 de la Mac).
# - Genio al minimizar = magiclamp en lugar de squash.
kw Plugins blurEnabled false
kw Plugins overviewEnabled true
kw Plugins windowviewEnabled true
kw Plugins magiclampEnabled true
kw Plugins squashEnabled false
# Esquina activa: inferior izquierda → Mission Control. KWin trae la superior
# izquierda, que choca con el menú de la manzana. Valores: 0 arriba,
# 1 arriba-der, 2 der, 3 abajo-der, 4 abajo, 5 abajo-izq, 6 izq, 7 arriba-izq.
kw Effect-overview BorderActivate 5
# Atajos (la tecla F3 de la MacBook manda "Launch (A)").
ks() { kwriteconfig6 --file kglobalshortcutsrc --group kwin --key "$1" "$2"; }
ks Overview $'Meta+W\tLaunch (A),Meta+W,Toggle Overview'
ks ExposeClass $'Ctrl+Down\tCtrl+F7\tMeta+F7,Ctrl+F7\tMeta+F7,Toggle Present Windows (Window class)'
# ⌘Tab (Toshy lo manda como Alt+Tab): selector propio estilo Catalina, una
# entrada por app y de todos los escritorios (las apps en pantalla completa
# viven en su propio escritorio). Sin resaltar ventanas: menos trabajo de GPU.
mkdir -p "$DATA/kwin/tabbox"
ln -sfn "$DIR/kwin/catadesk-switcher" "$DATA/kwin/tabbox/catadesk-switcher"
kw TabBox LayoutName catadesk-switcher
kw TabBox ApplicationsMode 1
kw TabBox DesktopMode 0
kw TabBox HighlightWindows false
kw TabBox ShowTabBox true
kw Desktops Number 1
kw Desktops Rows 1
kw org.kde.kdecoration2 ButtonsOnLeft XIA   # cerrar, minimizar, maximizar a la izquierda
kw org.kde.kdecoration2 ButtonsOnRight ""
kw Xwayland Scale 1
# Decoración de ventanas estilo macOS (McMojave-light, incluida en themes/).
mkdir -p "$DATA/aurorae/themes"
# McMojave = variante oscura, para el modo oscuro (menú de la manzana).
for t in McMojave-light McMojave; do
  rm -rf "$DATA/aurorae/themes/$t"
  cp -r "$DIR/themes/aurorae/$t" "$DATA/aurorae/themes/"
done
# Decoración QML propia (themes/kwin-decoration/catadesk), que dibuja esos SVG
# con el botón verde de macOS: con ⌥ muestra "+" y hace zoom. Se genera una
# variante por modo: kwin4_decoration_qml_catadesk_light y _dark.
deco_pkg() {  # modo, tema aurorae, color del título activo, inactivo
  local dst="$DATA/kwin/decorations/kwin4_decoration_qml_catadesk_$1"
  rm -rf "$dst"
  cp -r "$DIR/themes/kwin-decoration/catadesk" "$dst"
  sed -i -e "s|@MODE@|$1|g" -e "s|@THEME@|$2|g" "$dst/metadata.json"
  sed -i -e "s|@THEMEDIR@|$DATA/aurorae/themes/$2|g" -e "s|@ACTIVE_TEXT@|$3|g" \
         -e "s|@INACTIVE_TEXT@|$4|g" "$dst/contents/ui/main.qml"
}
mkdir -p "$DATA/kwin/decorations"
deco_pkg light McMojave-light "#444444" "#b1b1b1"
deco_pkg dark McMojave "#e1e1e1" "#e1787878"
mode=light
case "$(kreadconfig6 --file kwinrc --group org.kde.kdecoration2 --key theme 2>/dev/null)" in
  *McMojave|*_dark) mode=dark ;;
esac
kw org.kde.kdecoration2 library org.kde.kwin.aurorae
kw org.kde.kdecoration2 theme "kwin4_decoration_qml_catadesk_$mode"
# Doble clic en el título = zoom (sin espacio nuevo). Llega como maximizar en
# vertical y kwin/catadesk-spaces lo completa.
kw Windows TitlebarDoubleClickCommand "Maximize (vertical only)"
echo "✓ kwinrc (decoración CataDesk, $mode)"

# 3. Teclado: la misma distribución que usa X11 hoy.
layout="$(setxkbmap -query 2>/dev/null | awk '/^layout/{print $2}')"
model="$(setxkbmap -query 2>/dev/null | awk '/^model/{print $2}')"
variant="$(setxkbmap -query 2>/dev/null | awk '/^variant/{print $2}')"
kwriteconfig6 --file kxkbrc --group Layout --key Use true
kwriteconfig6 --file kxkbrc --group Layout --key LayoutList "${layout:-us}"
kwriteconfig6 --file kxkbrc --group Layout --key Model "${model:-pc105}"
[ -n "$variant" ] && kwriteconfig6 --file kxkbrc --group Layout --key VariantList "$variant"
echo "✓ Teclado: ${layout:-us} (${model:-pc105})"

# 4. Entrada de sesión para LightDM (requiere sudo).
if [ -f /usr/share/wayland-sessions/catadesk.desktop ] \
   && cmp -s "$DIR/session/catadesk.desktop" /usr/share/wayland-sessions/catadesk.desktop; then
  echo "✓ La sesión CataDesk ya está en LightDM"
else
  echo
  echo "Falta un paso con sudo para que LightDM muestre la sesión:"
  echo "  sudo install -Dm644 $DIR/session/catadesk.desktop /usr/share/wayland-sessions/catadesk.desktop"
fi

# 5. Icono del Launchpad (diseño propio, en data/icons) en su lanzador.
LP="$DATA/applications/launchpad.desktop"
if [ -f "$LP" ]; then
  sed -i "s|^Icon=.*|Icon=$DIR/data/icons/hicolor/scalable/apps/catadesk-launchpad.svg|" "$LP"
  echo "✓ Icono del Launchpad"
fi

# 6. Preferencias del Sistema (CataPrefs) en el Launchpad.
mkdir -p "$DATA/applications"
cat > "$DATA/applications/cataprefs.desktop" <<PREFS
[Desktop Entry]
Type=Application
Name=Preferencias del Sistema
Comment=Apariencia, escritorio, sonido y dock
Exec=python3 -m cataprefs
Path=$DIR
Icon=preferences-system
Terminal=false
Categories=Settings;
PREFS
echo "✓ Preferencias del Sistema en el Launchpad"
