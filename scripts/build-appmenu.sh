#!/bin/sh
# Compila lo necesario para el menú global de las apps GTK3 con barra de menús
# clásica (Thunar, etc.):
#
#  1. appmenu-gtk-module (de vala-panel-appmenu; Fedora no lo empaqueta).
#     En X11 (XFCE) exporta el menú con propiedades X; en CataDesk (Wayland) se
#     lo anuncia a KWin con org_kde_kwin_appmenu.
#  2. catadesk-appmenu-watch (helpers/appmenu-watch): lee de KWin, con
#     org_kde_plasma_window_management, qué menú tiene cada ventana Wayland y se
#     lo pasa a CataBar.
#
# Necesita: sudo dnf install meson ninja-build gtk3-devel plasma-wayland-protocols
#
#   scripts/build-appmenu.sh             compila los dos (sin root)
#   sudo scripts/build-appmenu.sh --instalar-modulo
#                                        copia el módulo a /usr/lib64/gtk-3.0/modules
#   sudo scripts/build-appmenu.sh --quitar-modulo
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$DIR/build"
SRC="$BUILD/vala-panel-appmenu"
REPO="https://gitlab.com/vala-panel-project/vala-panel-appmenu.git"
COMMIT="9babfaa24e70e5bef76cd2aadfff6bc4439423ec"     # probado el 2026-12-04
STAGE="$BUILD/appmenu-stage"
SO="$STAGE/usr/lib64/gtk-3.0/modules/libappmenu-gtk-module.so"

if [ "$1" = "--instalar-modulo" ]; then
  [ -f "$SO" ] || { echo "! Primero compila: scripts/build-appmenu.sh (sin sudo)" >&2; exit 1; }
  # El módulo y su biblioteca libappmenu-gtk3-parser (solo los .so: sin
  # cabeceras ni .pc).
  install -Dm755 "$SO" /usr/lib64/gtk-3.0/modules/libappmenu-gtk-module.so
  for f in "$STAGE"/usr/lib64/libappmenu-gtk3-parser.so*; do
    if [ -L "$f" ]; then cp -P "$f" /usr/lib64/; else install -m755 "$f" /usr/lib64/; fi
  done
  ldconfig
  echo "Módulo instalado en /usr/lib64/gtk-3.0/modules."
  exit 0
fi

if [ "$1" = "--quitar-modulo" ]; then
  rm -f /usr/lib64/gtk-3.0/modules/libappmenu-gtk-module.so /usr/lib64/libappmenu-gtk3-parser.so*
  ldconfig
  echo "Módulo quitado."
  exit 0
fi

need() { command -v "$1" >/dev/null 2>&1 || { echo "! Falta $1 ($2)" >&2; exit 1; }; }
need meson "sudo dnf install meson"
need ninja "sudo dnf install ninja-build"
need wayland-scanner "sudo dnf install wayland-devel"
pkg-config --exists gtk+-3.0 || { echo "! Falta gtk3-devel" >&2; exit 1; }
XML=/usr/share/plasma-wayland-protocols/plasma-window-management.xml
[ -f "$XML" ] || { echo "! Falta plasma-wayland-protocols" >&2; exit 1; }
mkdir -p "$BUILD"

# --- 1. appmenu-gtk-module -----------------------------------------------------
if [ ! -d "$SRC/.git" ]; then
  git clone --quiet "$REPO" "$SRC"
fi
git -C "$SRC" fetch --quiet origin "$COMMIT" 2>/dev/null || true
git -C "$SRC" checkout --quiet --force "$COMMIT"
# El módulo busca appmenu-glib-translator como subproyecto propio: se enlaza el
# que viene en el mismo repositorio.
mkdir -p "$SRC/subprojects/appmenu-gtk-module/subprojects"
ln -sfn ../../appmenu-glib-translator "$SRC/subprojects/appmenu-gtk-module/subprojects/appmenu-glib-translator"
# El traductor exige vapigen (Vala) para generar un .vapi que el módulo en C no
# usa: se quita de la copia clonada (git checkout lo restaura).
TR="$SRC/subprojects/appmenu-glib-translator/meson.build"
python3 - "$TR" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p).read()
s = re.sub(r"translator_vapi = gnome\.generate_vapi\(.*?\n\)\n", "", s, flags=re.S)
s = s.replace("dependencies: [translator_vapi, giounix, gdkpixbuf]",
              "dependencies: [giounix, gdkpixbuf]")
open(p, "w").write(s)
PY
# Error de esta versión: EventGroup (los clics en el menú) lee los eventos con el
# formato inválido "(i&s&vu)" ("&v" no existe), descarta todos y ningún ítem
# hace nada. Se usa "@v" y se libera el valor.
EX="$SRC/subprojects/appmenu-glib-translator/exporter/exporter.c"
python3 - "$EX" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
old = """	while (g_variant_iter_next(&iter, "(i&s&vu)", &id, &event_id, &data, &timestamp))
	{
		DBusMenuExporterItem *item = dbus_menu_exporter_get_by_id(self, id);
"""
new = """	while (g_variant_iter_next(&iter, "(i&s@vu)", &id, &event_id, &data, &timestamp))
	{
		DBusMenuExporterItem *item = dbus_menu_exporter_get_by_id(self, id);
		g_clear_pointer(&data, g_variant_unref);
"""
if old in s:
    open(p, "w").write(s.replace(old, new))
elif '"(i&s@vu)"' not in s:
    sys.exit("! exporter.c cambió: revisar el arreglo de EventGroup")
# GetProperty devuelve el valor sin envolver en una variante ("v"): la app
# aborta (g_variant_new: expected 'v' but received 'i').
s = open(p).read()
old = "dbus_menu_xml_complete_get_property(object, invocation, value);"
new = "dbus_menu_xml_complete_get_property(object, invocation, g_variant_new_variant(value));"
if old in s:
    open(p, "w").write(s.replace(old, new))
elif new not in s:
    sys.exit("! exporter.c cambió: revisar el arreglo de GetProperty")
PY
# Solo el subproyecto del módulo, para GTK3, con Wayland, sin depender de
# bibliotecas propias instaladas (el traductor queda estático dentro del .so).
meson setup --reconfigure "$BUILD/appmenu-gtk-module" "$SRC/subprojects/appmenu-gtk-module" \
  -Dgtk=3 -Dwayland=true -Ddefault_library=static --prefix=/usr --libdir=lib64 >/dev/null 2>&1 \
  || meson setup "$BUILD/appmenu-gtk-module" "$SRC/subprojects/appmenu-gtk-module" \
       -Dgtk=3 -Dwayland=true -Ddefault_library=static --prefix=/usr --libdir=lib64
ninja -C "$BUILD/appmenu-gtk-module"
# Instalación de prueba en build/: deja los .so con las rutas finales (sin el
# rpath al directorio de compilación).
rm -rf "$STAGE"
meson install -C "$BUILD/appmenu-gtk-module" --destdir "$STAGE" --tags runtime >/dev/null
echo "appmenu-gtk-module: $SO"

# --- 2. catadesk-appmenu-watch -------------------------------------------------
H="$BUILD/appmenu-watch"
mkdir -p "$H"
wayland-scanner client-header "$XML" "$H/plasma-window-management-client-protocol.h"
wayland-scanner private-code "$XML" "$H/plasma-window-management-protocol.c"
cc -O2 -Wall -I"$H" -o "$DIR/helpers/appmenu-watch/catadesk-appmenu-watch" \
  "$DIR/helpers/appmenu-watch/main.c" "$H/plasma-window-management-protocol.c" \
  $(pkg-config --cflags --libs wayland-client)
echo "catadesk-appmenu-watch: $DIR/helpers/appmenu-watch/catadesk-appmenu-watch"

echo
echo "Falta copiar el módulo (pide contraseña):"
echo "  sudo $0 --instalar-modulo"
