#!/bin/sh
# Prueba la pantalla de bloqueo SIN bloquear de verdad (modo --testing de KWin).
#
#   scripts/probar-bloqueo.sh
#
# Escribe tu contraseña y da Enter: si es correcta, la ventana se cierra sola.
# Seguro: se cierra sola después de 60 segundos (o con Ctrl+C en esta terminal).
# El registro detallado queda en ~/.cache/catadesk/probar-bloqueo.log.

DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${XDG_CACHE_HOME:-$HOME/.cache}/catadesk/probar-bloqueo.log"
mkdir -p "$(dirname "$LOG")"

echo "Abriendo la pantalla de bloqueo de prueba. Se cierra sola en 60 s."
QML_IMPORT_PATH="$DIR/session/qml" \
QT_FORCE_STDERR_LOGGING=1 \
QT_LOGGING_RULES='kscreenlocker*.debug=true' \
  timeout -s KILL 60 /usr/libexec/kscreenlocker_greet --testing >"$LOG" 2>&1
status=$?
pkill -9 -x kscreenlocker_w 2>/dev/null
case $status in
  0)   echo "Resultado: DESBLOQUEÓ (la contraseña llegó y fue aceptada)." ;;
  137) echo "Resultado: NO desbloqueó (se cerró a los 60 s o la cerraron a la fuerza). Ver $LOG" ;;
  *)   echo "Resultado: terminó con código $status. Ver $LOG" ;;
esac
