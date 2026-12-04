#!/bin/sh
# Instala CataGreet, el login de CataDesk (greeter de LightDM).
#
#   sudo scripts/install-greeter.sh            instala, sin cambiar el login
#   sudo scripts/install-greeter.sh --activar  además lo deja como login
#   sudo scripts/install-greeter.sh --desactivar  vuelve a lightdm-gtk-greeter
#
# El cambio de login se ve al cerrar sesión o al reiniciar.
set -e

if [ "$(id -u)" -ne 0 ]; then
  echo "Ejecútalo con sudo: sudo $0 $*"
  exit 1
fi

DIR="$(cd "$(dirname "$0")/.." && pwd)"
CONF=/etc/lightdm/lightdm.conf.d/50-catadesk.conf

if [ "${1:-}" = "--desactivar" ]; then
  rm -f "$CONF"
  echo "Desactivado: el login vuelve a ser lightdm-gtk-greeter."
  exit 0
fi

# Copia (no enlace): lightdm no puede leer /home.
DEST=/usr/local/share/catadesk/catagreet
rm -rf "$DEST"
install -d "$DEST"
install -m644 "$DIR"/catagreet/*.py "$DIR"/catagreet/style.css "$DEST"/
install -Dm755 "$DIR"/session/greeter/catadesk-greeter /usr/local/bin/catadesk-greeter
install -Dm644 "$DIR"/session/greeter/catadesk-greeter.desktop /usr/share/xgreeters/catadesk-greeter.desktop
echo "CataGreet instalado en $DEST."

if [ "${1:-}" = "--activar" ]; then
  install -Dm644 "$DIR"/session/greeter/50-catadesk.conf "$CONF"
  echo "Activado: se verá al cerrar sesión. Para volver atrás: sudo $0 --desactivar"
fi
