#!/usr/bin/env bash
# Vuelve a mostrar la barra superior de XFCE (panel-1) tal como estaba.
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$DIR/backup/panel-1-output-name.previo"

previous=""
[ -f "$STATE" ] && previous="$(cat "$STATE")"

if [ -n "$previous" ]; then
  xfconf-query -c xfce4-panel -p /panels/panel-1/output-name -s "$previous"
else
  xfconf-query -c xfce4-panel -p /panels/panel-1/output-name -r 2>/dev/null || true
fi

# xfce4-panel no siempre reacciona al cambio en caliente: reiniciarlo.
xfce4-panel -r >/dev/null 2>&1 &
echo "Panel-1 restaurado."
