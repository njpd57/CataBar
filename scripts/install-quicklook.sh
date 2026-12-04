#!/usr/bin/env bash
# Quick Look (catalook) en Thunar: acción personalizada "Vista rápida" con
# ⌘Y (Ctrl+Y). Sirve en las dos sesiones (CataDesk y XFCE). Sin sudo.
#
#   scripts/install-quicklook.sh            instala (se puede repetir)
#   scripts/install-quicklook.sh --quitar   quita la acción y el atajo
#
# Thunar guarda accels.scm al salir y pisaría el cambio: por eso se cierra
# antes (thunar -q). Las ventanas abiertas de Thunar se cierran.
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/Thunar"
UCA="$CONF/uca.xml"
ACCELS="$CONF/accels.scm"
ID="catalook-quicklook"
ACCEL_PATH="<Actions>/ThunarActions/uca-action-$ID"
MODE="${1:-instalar}"

mkdir -p "$CONF"
if pgrep -x thunar >/dev/null; then
  echo "Cerrando Thunar para que no pise el atajo…"
  thunar -q || true
  sleep 1
fi

python3 - "$UCA" "$ID" "$DIR" "$MODE" <<'EOF'
import os
import sys
import xml.etree.ElementTree as ET

uca, uid, root_dir, mode = sys.argv[1:5]
if os.path.exists(uca):
    tree = ET.parse(uca)
    actions = tree.getroot()
else:
    actions = ET.Element("actions")
    tree = ET.ElementTree(actions)

for a in list(actions.findall("action")):
    if a.findtext("unique-id") == uid:
        actions.remove(a)

if mode != "--quitar":
    a = ET.SubElement(actions, "action")
    fields = [
        ("icon", "view-preview"),
        ("name", "Vista rápida"),
        ("submenu", ""),
        ("unique-id", uid),
        ("command", f"env PYTHONPATH={root_dir} python3 -m catalook %F"),
        ("description", "Vista rápida del ítem (CataLook)"),
        ("range", ""),
        ("patterns", "*"),
    ]
    for tag, text in fields:
        ET.SubElement(a, tag).text = text
    # startup-notify: Thunar pasa el token de activación y la ventana
    # puede tomar el foco.
    for tag in ("startup-notify", "directories", "audio-files", "image-files",
                "other-files", "text-files", "video-files"):
        ET.SubElement(a, tag)

ET.indent(tree, "\t")
tree.write(uca, encoding="UTF-8", xml_declaration=True)
EOF

# Limpieza: versiones anteriores importaban un CSS que no servía.
GTKCSS="${XDG_CONFIG_HOME:-$HOME/.config}/gtk-3.0/gtk.css"
if [ -f "$GTKCSS" ]; then
  grep -vF "catalook-thunar.css" "$GTKCSS" > "$GTKCSS.tmp" || true
  mv "$GTKCSS.tmp" "$GTKCSS"
  [ -s "$GTKCSS" ] || rm -f "$GTKCSS"
fi

touch "$ACCELS"
# Quita cualquier línea anterior de este atajo (activa o comentada).
grep -vF "\"$ACCEL_PATH\"" "$ACCELS" > "$ACCELS.tmp" || true
mv "$ACCELS.tmp" "$ACCELS"
if [ "$MODE" != "--quitar" ]; then
  # Thunar exige una tecla modificadora en los atajos: "space" solo lo ignora.
  # ⌘Y es también el atajo de Quick Look en macOS; Toshy lo convierte en Ctrl+Y.
  echo "(gtk_accel_path \"$ACCEL_PATH\" \"<Primary>y\")" >> "$ACCELS"
  echo "✓ Vista rápida instalada: ⌘Y en Thunar (y en el menú contextual)."
else
  echo "✓ Vista rápida quitada de Thunar."
fi
