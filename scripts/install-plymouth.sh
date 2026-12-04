#!/bin/sh
# Instala el tema de arranque de CataDesk (Plymouth) y reconstruye el initramfs.
#
#   sudo scripts/install-plymouth.sh
#
# Para volver al de Fedora:  sudo plymouth-set-default-theme -R bgrt
set -e

if [ "$(id -u)" -ne 0 ]; then
  echo "Ejecútalo con sudo: sudo $0"
  exit 1
fi

DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST=/usr/share/plymouth/themes/catadesk

install -d "$DEST"
install -m644 "$DIR"/themes/plymouth/catadesk/* "$DEST"/
echo "Tema copiado a $DEST. Reconstruyendo el initramfs (tarda un poco)…"
plymouth-set-default-theme -R catadesk
echo "Listo. Se ve en el próximo arranque."
