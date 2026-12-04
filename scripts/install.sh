#!/usr/bin/env bash
# Instala CataBar para el usuario actual:
#  - lanzador ~/.local/bin/catabar
#  - autoarranque al iniciar sesión
#  - oculta el panel-1 de XFCE (reversible con xfce-panel-on.sh)
#  - activa el menú global para apps GTK (si appmenu-gtk-module está compilado e instalado)
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"

mkdir -p "$HOME/.local/bin" "$HOME/.config/autostart"
cat > "$HOME/.local/bin/catabar" <<LAUNCHER
#!/bin/sh
cd "$DIR" && exec python3 -m catabar "\$@"
LAUNCHER
chmod +x "$HOME/.local/bin/catabar"
sed "s|^Exec=.*|Exec=$HOME/.local/bin/catabar|" "$DIR/data/catabar.desktop" \
  > "$HOME/.config/autostart/catabar.desktop"
echo "✓ Lanzador y autoarranque instalados"

"$DIR/scripts/xfce-panel-off.sh"

# Fedora no empaqueta appmenu-gtk-module: hay que compilarlo (ver README).
if ls /usr/lib64/gtk-3.0/modules/libappmenu-gtk-module.so \
      /usr/local/lib64/gtk-3.0/modules/libappmenu-gtk-module.so >/dev/null 2>&1; then
  xfconf-query -c xsettings -p /Gtk/Modules -n -t string -s "appmenu-gtk-module"
  echo "✓ Menú global activado para apps GTK (se aplica a las apps que abras desde ahora)"
else
  echo "! Para el menú global de apps GTK clásicas (Thunar, etc.) falta appmenu-gtk-module."
  echo "  Fedora no lo empaqueta; ver la sección 'Menú global' del README para compilarlo."
fi
