# Fase 0: hallazgos (2026-12-04)

KWin 6.8.4 (Wayland) instalado. Pruebas hechas con un KWin anidado dentro de la
sesión XFCE, aislado con `dbus-run-session`.

## Funciona tal cual
| Qué | Resultado |
|---|---|
| API de scripts | `workspace.windowList()`, `windowActivated/Added/Removed`, `createDesktop`, `removeDesktop`, `currentDesktop`, `window.desktops`, `fullScreen`, `maximizeMode` + `maximizedChanged`, `desktopFileName`, `pid`, `internalId`, `callDBus` y `registerShortcut` funcionan. **No existe `Qt.callLater`.** |
| Espacios de pantalla completa | `kwin/catadesk-spaces` probado: maximizar crea el escritorio y pone la ventana en pantalla completa; salir o cerrar la ventana vuelve al escritorio original y borra el extra. |
| Barra con GtkLayerShell | Capa TOP, anclas y zona exclusiva OK. Las ventanas se colocan debajo. |
| `Gtk.Menu` desde layer-shell | Se ve completo, fuera de la barra. |
| Ventana POPUP con `set_transient_for(bar)` + `move_to_rect` + seat grab | Se ve completa como xdg_popup. **Se usa para los paneles de volumen y del calendario.** |
| Notificaciones | `xfce4-notifyd` funciona (usa layer-shell). |
| Fondo | `swaybg` funciona. El fondo actual es `~/Pictures/Fondos/catalina-dia.jpg` (modo "zoom" → `-m fill`). |
| Bloqueo de pantalla | `kscreenlocker` viene como dependencia de KWin y KWin lo integra (`org.freedesktop.ScreenSaver`). |
| Inactividad | KWin soporta `ext_idle_notification_v1` y DPMS. |
| Toshy | Detecta `kwin_wayland` y trae su propio script de KWin y servicio D-Bus (`~/.config/toshy/kwin-script`, `toshy-kwin-dbus-service`). |

## No funciona o cambia
| Qué | Decisión |
|---|---|
| `Gtk.Popover` (GTK3) desde layer-shell | Queda **recortado** dentro de la barra. No se usa. |
| xfdesktop | No soporta layer-shell. Se reemplaza por `swaybg`. |
| Decoración Breeze | No está instalada ("Could not locate decoration plugin org.kde.breeze"). Se usará Aurorae (incluido); el tema McMojave-kde queda para la Fase 7. |
| Gestos nativos de cambio de escritorio | KWin los fija en **4 dedos**; no hay opción para 3. Existe `SwipeGestureHandler` (con fingerCount y progreso) para efectos QML: es la base de un gesto propio de 3 dedos. |
| Pruebas de gestos | No se pueden hacer en el KWin anidado: requieren la sesión real. |

## Ajustes actuales a copiar a la sesión nueva
- Teclado: `us`, modelo `pc105` (desde `/etc/X11/xorg.conf.d`).
- Trackpad: defaults de libinput (no hay ajustes propios en xfconf).
- Cursor: `McMojave-cursors`. Tema GTK `Mojave-Light`, iconos `McMojave-circle-light`, fuente `Inter 10`.
- Agente polkit: `/usr/libexec/xfce-polkit`.
- Brillo: `/sys/class/backlight/intel_backlight` (vía logind `SetBrightness`).
