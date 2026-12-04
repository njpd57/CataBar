#!/usr/bin/env bash
# Oculta la barra superior de XFCE (panel-1) sin borrarla.
#
# xfce4-panel sigue corriendo (invisible) porque su plugin de PulseAudio atiende
# las teclas de volumen. Para ocultarlo se le asigna un monitor que no existe:
# xfce4-panel esconde los paneles cuyo monitor no está conectado.
# Se revierte con scripts/xfce-panel-on.sh.
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP="$DIR/backup"
STATE="$BACKUP/panel-1-output-name.previo"
mkdir -p "$BACKUP"

XML="$HOME/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml"
if [ -f "$XML" ]; then
  cp "$XML" "$BACKUP/xfce4-panel-$(date +%Y%m%d-%H%M%S).xml"
fi

current="$(xfconf-query -c xfce4-panel -p /panels/panel-1/output-name 2>/dev/null || true)"
if [ "$current" != "CataBar-oculto" ]; then
  # Guardar el valor anterior (vacío si no existía) para poder restaurarlo.
  printf '%s' "$current" > "$STATE"
fi

xfconf-query -c xfce4-panel -p /panels/panel-1/output-name \
  -n -t string -s "CataBar-oculto"

# Por si algún día vuelve a activarse: sin sombra bajo los docks.
xfconf-query -c xfwm4 -p /general/show_dock_shadow -n -t bool -s false

echo "Panel-1 oculto. Para volver atrás: $DIR/scripts/xfce-panel-on.sh"
