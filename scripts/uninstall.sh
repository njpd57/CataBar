#!/usr/bin/env bash
# Quita CataBar y deja la barra de XFCE como estaba.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
"$HOME/.local/bin/catabar" --quit 2>/dev/null || true
rm -f "$HOME/.config/autostart/catabar.desktop" "$HOME/.local/bin/catabar"
xfconf-query -c xsettings -p /Gtk/Modules -r 2>/dev/null || true
"$DIR/scripts/xfce-panel-on.sh"
echo "CataBar desinstalada."
