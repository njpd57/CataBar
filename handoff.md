# Handoff: CataDesk / CataDock

Estado al 2026-12-04. Todo el código de CataDesk vive en este repo (`~/CataBar`).

## Estado actual

- **Dos sesiones en LightDM**, con dos docks:
  - **Xfce Session** (X11): CataBar arriba y Plank abajo.
  - **CataDesk (Wayland)**: KWin sin Plasma, con CataBar arriba y CataDock
    (`catadock/`) abajo.
- CataDock no funciona en X11, así que en XFCE se sigue usando Plank.
- **Gestos:** se usa el gesto nativo de KWin con 4 dedos (efecto `slide`). El
  efecto propio de 3 dedos (`kwin/catadesk-swipe`) quedó desactivado y no se
  instala: en el hardware real la ventana parpadeaba al terminar el gesto.
- **Bloqueo de pantalla:** funciona con el sustituto de
  `session/qml/org/kde/plasma/private/sessions`, que carga `catadesk-session`
  mediante `QML_IMPORT_PATH`. La pantalla es la de respaldo de KWin: azul, sin
  estilo macOS. Para desbloquear con la contraseña hace falta `/etc/pam.d/kde`
  (`session/pam.d/kde`, se instala con sudo). Sin él, el greeter dice
  "Worker not ready / authenticator defunct" y no acepta ninguna contraseña.
- `KWIN_DRM_NO_DIRECT_SCANOUT=1` se quitó de `session/catadesk-session`. En su
  lugar está `KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1`, que CataDock necesita para
  las miniaturas (aplica al volver a entrar a la sesión).
- **Decoración de ventanas:** McMojave-light (Aurorae), con una copia en
  `themes/aurorae/`.

## Qué hace CataDock hoy

- Muestra los lanzadores de Plank, importados la primera vez a
  `~/.config/catadock/pinned.json`, en el mismo orden. Un separador los aparta
  de la papelera.
- Marca con un punto las apps abiertas. Las apps abiertas que no están fijadas
  aparecen mientras están abiertas.
- **Clic izquierdo:** abre la app. Si ya está abierta la trae al frente, y si ya
  está al frente pasa a su siguiente ventana.
- **Clic del medio:** abre una ventana nueva.
- **Clic derecho:** lista de ventanas, Nueva ventana, Mantener en el Dock y
  Salir.
- **Papelera:** el icono cambia cuando está llena, y el menú trae Vaciar
  papelera.
- Muestra el nombre de la app al pasar el mouse.
- Se oculta cuando una app está en pantalla completa.
- **Ampliación** al pasar el mouse (48 → 80 px, 3 iconos de cada lado).
- **Rebote** al abrir una app desde el dock, hasta que aparece una ventana nueva
  (máximo 10 s).
- **Ventanas minimizadas** entre el separador y la papelera, con su miniatura
  (captura de KWin ScreenShot2 al minimizar) y el icono de la app en la esquina.
- **Arrastrar** para reordenar. Si una app no fijada se suelta entre las fijadas,
  queda fijada; si se saca hacia arriba (más de 70 px), se quita.
- Todo se dibuja con cairo en un `Gtk.DrawingArea` (`catadock/dock.py`).

## Qué le falta para parecerse al de macOS

Hechos: ampliación, rebote, minimizadas con miniatura y arrastrar (ver arriba).
También soltar archivos, ocultación automática, globos con números y progreso, y
pilas (ver "Lote 4" al final).

Hay que revisar además:
- Los iconos: algunos se ven distintos a los de Plank porque toman el tema de
  iconos actual (Catalina-reloaded).

## Recomendación

- Dejar el punto 6 como opción en `~/.config/catadock/config.toml`.
- Si se quiere un solo dock en ambas sesiones, hacer que CataDock también
  funcione en X11 (backend Wnck, como CataBar) y reemplazar a Plank en XFCE.

**Decidido:** CataDock queda solo en CataDesk; en XFCE sigue Plank.

## Toshy en CataDesk

- El instalador de Toshy solo instala su script de KWin
  (`toshy-dbus-notifyactivewindow`) en Plasma. Sin ese script, Toshy no sabe qué
  app está activa y en la terminal ⌘C/⌘V llega como Ctrl+C/V (corta el proceso
  en vez de copiar). Ahora `scripts/install-wayland.sh` lo enlaza desde
  `~/.config/toshy/kwin-script/kde5_kde6_merged/` y lo activa en kwinrc.
- Para revisar qué ventana ve Toshy:
  `busctl --user call org.toshy.Plasma /org/toshy/Plasma org.toshy.Plasma GetActiveWindow`.
  Devuelve `NO_DATA` hasta el primer cambio de ventana.
- El aviso "DE or window manager not in desktop_env_names list: 'CataDesk'" no
  afecta, porque Toshy elige el método por el gestor de ventanas
  (`kwin_wayland`), no por el escritorio.

## Otros pendientes

- **Apagado de pantalla por inactividad** en CataDesk: todavía no está
  configurado.
- **Logo de CataBar:** resuelto. La manzana es un icono simbólico propio
  (`data/icons/hicolor/scalable/apps/catadesk-apple-symbolic.svg`, sacado de
  McMojave-circle-light) que GTK pinta con el color del texto (blanca en modo
  oscuro). CataBar agrega `data/icons` a la ruta de iconos.
- **Menú global de Thunar:** resuelto. `appmenu-gtk-module` está compilado e
  instalado (`scripts/build-appmenu.sh`) y el usuario confirmó el 2026-12-06 que
  funciona. Firefox usa un menú emulado con atajos (`catabar/left/emulated_menu.py`;
  con Toshy hay que ignorar `catabar-keys` en `ignore_devices`).

## Cómo probar sin cerrar sesión

Hay un KWin anidado aislado. Ver la memoria `nested-compositor-tests`:
- `kwin_wayland --virtual --no-lockscreen` dentro de `dbus-run-session`, con
  `XDG_CONFIG_HOME` aislado.
- Capturas por D-Bus con `org.kde.KWin.ScreenShot2` y
  `KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1`.
- Las apps X11 deben usar el `DISPLAY` del XWayland anidado.
- Los procesos se terminan por PID.

Este método no reproduce lo que pasa solo en el hardware real (gestos del
trackpad, direct scanout). Además, en el KWin anidado las superficies layer-shell
(barra, dock) no salen en las capturas de ScreenShot2: para ver el dock, dibujar
su lienzo en un `cairo.ImageSurface` llamando a `Dock._draw`.

Para recargar un efecto o script en la sesión real sin cerrar sesión, usar el
D-Bus de `org.kde.KWin` en `/Effects` con `unloadEffect` y `loadEffect`.

## CataLaunch (Launchpad), 2026-12-04

- Paquete `catalaunch/`, solo para CataDesk. Lo arranca el supervisor (oculto) y
  `~/.local/bin/launchpad` lo abre o cierra con `--toggle`. En XFCE ese script
  sigue abriendo rofi.
- **Hecho (v1):**
  - fondo desenfocado (caché en `~/.cache/catalaunch/`) y búsqueda;
  - páginas de 7×5 con puntos, deslizamiento con 2 dedos, rueda y teclado;
  - reordenar arrastrando, también entre páginas;
  - carpetas: crear, abrir, renombrar, sacar apps y se deshacen al quedar con una;
  - animación de apertura y cierre.
- **Dock:** pasó a la capa OVERLAY para verse sobre el Launchpad. Al usar otra
  app desde el dock, el Launchpad se cierra (acción D-Bus `hide`), y el icono de
  Launchpad ya no rebota.
- **Probado:**
  - en KWin anidado: escenarios renderizados a PNG, IPC (`--toggle`, `hide` y
    `--quit`), y eventos simulados de scroll, clic, teclado y arrastre;
  - sin pantalla: el modelo (`catalaunch/layout.py`).
- **Falta probar en la sesión real:**
  - que la sensibilidad del deslizamiento de 2 dedos sea la correcta (`SWIPE_GAIN`
    en `catalaunch/grid.py`);
  - que el dock quede encima y la barra debajo;
  - el campo de búsqueda y el nombre de la carpeta, que son widgets GTK y no salen
    en los PNG.
- **Hecho en el lote 4:** pellizco de 4 dedos, F4 y el modo de edición con la ✕
  (ver al final).

## Lote 1 "100 % Catalina" (visual), 2026-12-04

Restricción del equipo: **MacBookAir7,2, Intel HD 6000, 1440×900**. Nada de
efectos que se recalculen en cada cuadro.

- **Desenfoque falso** (`catabar/wallpaper.py`): fondo desenfocado con la CPU una
  vez (2,2 s; desde la caché `~/.cache/catadesk/`, 0,04 s). `Backdrop` pinta el
  recorte en la barra (`catabar/bar.py`) y en el dock (`catadock/dock.py`);
  `catalaunch/background.py` lo usa con `dim=0.22`. La barra quedó en
  `rgba(246,246,246,0.70)`. Límite: si una ventana pasa por detrás del dock
  (pantalla completa), el dock sigue mostrando el fondo de pantalla.
- **KWin** (`scripts/install-wayland.sh`): `blur` y `squash` apagados;
  `overview`, `windowview` y `magiclamp` encendidos; esquina inferior izquierda
  → overview (la superior izquierda, que es la de KWin por defecto, chocaba con
  la manzana). Atajos: Overview = ⌘W + `Launch (A)` (F3 de la Mac, con
  `hid_apple fnmode=3`); ExposeClass = Ctrl+↓.
- **Falta probar en la sesión real:** F3, que el genio vaya hacia el dock
  (CataDock no publica la geometría del icono; si se ve mal, volver a
  `squash`) y la fluidez del overview.
- **Siguientes lotes:** Spotlight + ⌘Tab; notificaciones, modo oscuro y bloqueo;
  el resto del dock y del Launchpad.

## Lote 2: Spotlight y ⌘Tab, 2026-12-04

- **Teclas con Toshy en CataDesk:** Toshy no reconoce el escritorio "CataDesk"
  y usa sus valores generales: ⌘Espacio → **Alt+F1**, ⌘Tab → **Alt+Tab**,
  ⌘` → Alt+`.
- **Spotlight** = `cataspot/` (GTK + layer-shell, capa OVERLAY, teclado
  exclusivo). Es una superficie transparente de pantalla completa: un clic fuera
  del panel lo cierra. Lo lanza el supervisor (oculto). Se abre con:
  - el atajo "CataDesk Spotlight" (Alt+F1) de `kwin/catadesk-bridge`;
  - la lupa de CataBar (`catabar/right/spotlight.py`, solo en Wayland);
  - `python3 -m cataspot --toggle` (o `--show --query TEXTO`, útil para probar).

  D-Bus: `io.github.catadesk.CataSpot` `/io/github/catadesk/Spotlight`
  `io.github.catadesk.Spotlight.Toggle|Show|Hide`. Las búsquedas están en
  `cataspot/search.py`, que se puede probar sin pantalla.
- **⌘Tab** = selector de KWin (tabbox) con diseño propio
  `kwin/catadesk-switcher` (QML), enlazado en `~/.local/share/kwin/tabbox/`.
  kwinrc `[TabBox]`: LayoutName=catadesk-switcher, ApplicationsMode=1 (una
  entrada por app), DesktopMode=0 (todos los escritorios), HighlightWindows=false.
  El nombre de la app sale de `~/.cache/catadesk/app-names.json`, que escribe
  CataBar. QML necesita `QML_XHR_ALLOW_FILE_READ=1` (agregado en
  `session/catadesk-session`, aplica al volver a entrar); sin eso usa la última
  parte del título.
- **Probado:** búsquedas (cuentas, apps, plocate en 0,2 s); Spotlight en la
  sesión real (capturas); atajo Alt+F1 invocado por kglobalaccel; QML del
  selector dibujado fuera de KWin con PySide6 y módulos simulados.
- **Falta probar a mano:** ⌘Espacio y ⌘Tab con el teclado (no se pueden simular
  con el modificador apretado) y el selector dentro de KWin.
- **Ojo al probar:** `catabar --replace` desde una terminal compite con el
  supervisor, que reinicia su propia barra y se rinde tras 5 intentos. Para
  probar cambios, mejor matar el proceso y dejar que el supervisor lo
  reinicie.
- Para capturas con ScreenShot2: el formato 16 (RGBX8888) tiene R y B al revés
  respecto de cairo.

## Lote 3: notificaciones, modo oscuro y bloqueo, 2026-12-04

- **CataNotify** (`catanotify/`): servidor `org.freedesktop.Notifications`
  propio (spec 1.2: acciones, image-data, image-path, desktop-entry, urgencia,
  transient, resident). Lo lanza el supervisor en lugar de xfce4-notifyd (en XFCE
  sigue xfce4-notifyd). Toma el nombre con REPLACE y **sin** ALLOW_REPLACEMENT: si
  lo permitiera, xfce4-notifyd (que sí pide reemplazar) se lo quitaría.
  - `server.py`: D-Bus e historial (`~/.cache/catadesk/notifications.json`, 100
    como máximo, sin las imágenes en memoria).
  - `banners.py`: los globos van en una superficie layer-shell OVERLAY arriba a
    la derecha. Para entrar se anima el margen de la superficie (KWin solo la
    mueve). **Gtk.Revealer no anima en una superficie layer-shell que empieza
    vacía**: se quedaba a 200 px sin desplegarse.
  - `center.py`: el Centro, en una superficie de pantalla completa transparente
    (un clic fuera cierra) con un Revealer, que ahí sí funciona.
  - D-Bus del Centro: `io.github.catadesk.CataNotify`
    `/io/github/catadesk/NotificationCenter` `Toggle|Show|Hide`. El icono de
    la barra está en `catabar/right/spotlight.py` (`NotificationCenter`).
- **Modo oscuro** (`catabar/appearance.py`): la fuente de verdad es gsettings
  `org.gnome.desktop.interface color-scheme`. `set_dark()` cambia tema GTK
  (gsettings y xsettings de xfconf), xfwm4, Plank, la decoración Aurorae
  (McMojave = oscura, en `themes/aurorae/McMojave`, del mismo commit que la
  clara) y un fondo opcional por modo. Primero cambia el fondo y al final
  color-scheme, porque las demás piezas reaccionan a color-scheme y releen el
  fondo. `Styles(nombre)` carga `data/<nombre>.css` y, en oscuro,
  `<nombre>-dark.css` encima. El dock cambia sus colores de cairo.
  El supervisor tiene `ReloadWallpaper`: le manda SIGHUP a catadesktop (antes reiniciaba swaybg).
  No hay fondo de noche de Catalina en `~/Pictures/Fondos`: si se agrega uno,
  ponerlo en `dark_wallpaper` de `[appearance]`.
- **Pantalla de bloqueo**: kscreenlocker no puede cargar temas propios sin el
  packagestructure `Plasma/LookAndFeel` (viene con plasma-workspace), así que
  siempre usa su pantalla de respaldo, que importa
  `org.kde.plasma.private.sessions` (nuestro sustituto en `session/qml`).
  `SessionManagement.qml` ahora es un Item que cubre la pantalla y carga
  `CataLock.qml` con un Loader:
  - CataLock es **solo visual**. La contraseña se escribe en el campo real de
    la pantalla de respaldo, que sigue con el foco debajo, y el desbloqueo lo
    hace su código. CataLock encuentra ese campo (`echoMode == Password`) para
    mostrar los puntos.
  - Si CataLock.qml falla, el Loader queda vacío y se ve la pantalla azul, que
    funciona igual. **Un error en SessionManagement.qml sí rompe el bloqueo**:
    mantenerlo mínimo.
  - El fondo es `~/.cache/catadesk/lockscreen.png`, que genera CataBar
    (`wallpaper.export_lockscreen`).
  - La API de la pantalla de respaldo (extraída del binario): `authenticator`
    con `startAuthenticating()`, `respond()`, `busy`, `failed`, `succeeded`,
    `infoMessage`, `errorMessage` y `promptForSecret`, más
    `kscreenlocker_userName` y `kscreenlocker_userImage`.
  - Para probar sin bloquear:
    `QML_IMPORT_PATH=~/CataBar/session/qml /usr/libexec/kscreenlocker_greet --testing`
    (se cierra al escribir la contraseña).
- **Pantalla al bloquear**: el supervisor escucha
  `org.freedesktop.ScreenSaver.ActiveChanged` y apaga la pantalla 60 s después
  (`kscreen-doctor --dpms off`). El bloqueo por inactividad es el de KWin (5 min
  por defecto).
- **Probado (lote 3):** globos, Centro y Spotlight capturados en claro y
  oscuro en la sesión real; la pantalla de bloqueo, en el bloqueador real con
  `--testing` (se ve bien y sin errores) y en PySide6 con un campo simulado
  (encuentra el campo y muestra los puntos y Bloq Mayús).
- **Falta probar a mano:** desbloquear escribiendo la contraseña (primero con
  `--testing` y después con un bloqueo de verdad) y el apagado de pantalla al
  minuto de bloquear.

## Lote 4: dock y Launchpad, 2026-12-04

- **F4 y pellizco** (`kwin/catadesk-gestures`): script **QML** de KWin
  (`declarativescript`), porque los gestos de touchpad (`PinchGestureHandler`)
  solo existen en QML. Llama por `DBusCall` a la interfaz nueva de CataLaunch:
  `io.github.catadesk.CataLaunch` `/io/github/catadesk/Launchpad`
  `io.github.catadesk.Launchpad.Toggle|Show|Hide`. F4 de la MacBook = "Launch (B)".
  Pellizco: 4 dedos juntando abre, separando cierra.
- **Dock** (`catadock/dock.py`):
  - La superficie ahora tiene margen 0 y mide `CANVAS_H = SURFACE_H +
    BOTTOM_MARGIN`. El contenido se dibuja igual que antes, corrido `shift`
    píxeles hacia abajo al ocultarse. `_pos(event)` pasa los eventos a
    coordenadas del contenido: **usarlo en todo evento nuevo**.
  - Ocultación automática: oculto, la región de entrada es una franja de 2 px
    en el borde (`REVEAL_STRIP`). Visible, la región llega hasta el borde para
    que el puntero abajo del todo no lo vuelva a esconder. Se oculta 350 ms
    después de que el puntero se va (no con un menú abierto, al arrastrar ni
    con un archivo encima). Oculto, la zona exclusiva es 0.
  - Preferencias en `~/.config/catadock/settings.json` (`catadock/settings.py`).
  - Globos (`catadock/badges.py`): señal `com.canonical.Unity.LauncherEntry.Update`.
    Se guarda por id y por su última parte (Firefox manda `firefox.desktop`).
    Se borra cuando el emisor deja el bus. Por eso, para probar, **`gdbus emit`
    no sirve** (se desconecta enseguida): usar un proceso que siga conectado.
  - Pilas (`catadock/stacks.py`): item `kind="stack"`. Lee la carpeta solo
    cuando su `Gio.FileMonitor` avisa (`top_stale`), no en cada cuadro. El menú
    es un `Gtk.Menu` (lista), no la cuadrícula de macOS.
  - Soltar archivos: Gtk DnD con `text/uri-list`. La papelera usa
    `Gio.File.trash`, la pila `Gio.File.move` (sin sobrescribir) y una app
    `launch_uris`.
- **Launchpad: modo de edición** (`catalaunch/grid.py`, `catalaunch/uninstall.py`):
  - Se entra manteniendo apretado un icono 0,7 s. Se redibuja con un timeout de
    33 ms (~30 cuadros por segundo), no con el tick.
  - Los iconos girados se precalculan en 9 ángulos (`_rotated`, `_rot_cache`).
    Girarlos en cada cuadro costaba 12,5 ms y así cuesta 8,1 ms, contra 5,8 ms
    del Launchpad quieto (1440×900, medido en esta máquina). Recortar a un
    rectángulo girado lo empeoraba (25 ms).
  - La ✕ sale en Flatpak y en apps de paquetes RPM con su .desktop en
    `/usr/share/applications`, menos `PROTECTED_PREFIXES`. Con un solo
    `rpm -qf` asíncrono para todos los archivos. Nunca se borra directo: se abre
    `xfce4-terminal` con `sudo dnf remove <paquete>` o `flatpak uninstall`.
- **Icono del Launchpad**: `view-app-grid` no existe en Catalina-reloaded y el
  dock dejaba el hueco vacío. Ahora es `data/icons/.../catadesk-launchpad.svg`
  (diseño propio). `~/.local/share/applications/launchpad.desktop` no está en
  el repo: lo actualiza `install-wayland.sh`.
- **Falta probar a mano:** el pellizco, la ocultación automática con el
  puntero, soltar un archivo y el menú de la pila (no puedo mover el puntero
  desde aquí).

## Arreglo del bloqueo, 2026-12-04

- **Síntoma:** con CataLock no se podía desbloquear.
- **Flujo real de la pantalla de respaldo** (Greeter.qml, sacado del binario,
  comprimido con zstd): Enter → `authenticator.startAuthenticating()`. Cuando
  PAM pide la contraseña (`promptForSecretChanged`), le manda
  `respond(texto del campo real)`. Después de cada intento le devuelve el foco
  a su campo (`resetFocus`).
- **Causa probable:** CataLock dependía de darle el foco al campo real,
  escondido debajo. Si el foco no llegaba, lo escrito no llegaba a PAM.
- **Arreglo:** CataLock tiene su propio `TextInput`, con el foco siempre (un
  reloj lo recupera), y copia el texto al campo real. Enter llama a
  `startAuthenticating()`, como el original. Si falla, se borra y se sacude.
  Probado con PySide6 y un verificador falso que imita ese flujo (también el
  robo de foco): una contraseña mala falla y la buena llega entera.
- **No hacer:** reintentar `startAuthenticating()` con un reloj. Cada intento
  hace que la pantalla de respaldo mande lo que haya en el campo (vacío) y
  cuenta como contraseña incorrecta.
- En el registro son normales "Worker not ready yet" al arrancar y "Received
  prompt response, but no pending prompt": salen también sin CataLock.
- Los `console.log` de QML no aparecen en el journal (Fedora apaga el nivel
  debug): usar `console.warn`.
- **Para volver a la pantalla azul** (siempre funciona): renombrar
  `session/qml/org/kde/plasma/private/sessions/CataLock.qml`. El Loader queda
  vacío.

## Bloqueo: error de kscreenlocker 6.8.4 (resuelto el 2026-12-04, ver abajo)

Lo de arriba sobre CataLock quedó obsoleto: CataLock ya no se carga.

- **Causa 1, huella:** kscreenlocker siempre arranca también el servicio PAM
  `kde-fingerprint`. Sin `/etc/pam.d/kde-fingerprint` PAM usa `other`
  (pam_deny): la huella "falla" (código 7) en bucle. Arreglo:
  `session/pam.d/kde-fingerprint` (pam_fprintd). Sin lector responde 9 y
  kscreenlocker la marca no disponible. Instalado con sudo.
- **Causa 2, el QML de respaldo** (sacado del binario, recurso zstd): Enter llama
  a `startAuthenticating()`, que no hace nada si PAM ya espera la contraseña,
  y `onPromptForSecretChanged` llama a `respond()` al instante, antes de que la
  pregunta quede registrada ("no pending prompt"). PAM espera para siempre.
  Mientras PAM espera, `busy` es false y `promptForSecret` = "Password: ".
- **Arreglo:** `Unlock.qml` (lo carga `SessionManagement.qml`). Campo propio
  invisible. Con Enter responde si PAM espera; si no, llama a
  `startAuthenticating()` y responde 200 ms después de la pregunta. Tras un
  fallo el estado vuelve a Idle y el siguiente Enter empieza de nuevo.
  `promptForSecret` no se borra tras un fallo (queda el texto viejo).
- **Verificado** con `--testing` y un SessionManagement de prueba que escribe
  dos contraseñas falsas: las dos llegan a PAM (`unix_chkpwd res=failed` ×2).
  Falta que el usuario pruebe la contraseña correcta:
  `scripts/probar-bloqueo.sh` (sin argumentos; registro en
  `~/.cache/catadesk/probar-bloqueo.log`).
- Si se queda bloqueado: desde un TTY, `loginctl unlock-session <id>`. No hace
  falta cerrar la sesión.

## Plymouth y LightDM, 2026-12-04

- **Plymouth:** tema `themes/plymouth/catadesk` con el plugin `two-step` (no
  hace falta `plymouth-plugin-script`). `watermark.png` es la manzana de
  `data/icons` en blanco (72×88, generada con `magick`). Throbber y animación
  son opcionales en two-step y no se incluyen. El diálogo de contraseña de
  disco usa las imágenes de `spinner`. Se instala con
  `scripts/install-plymouth.sh` (`plymouth-set-default-theme -R`). **Sin
  probar en un arranque real** al escribir esto.
- **Fondo del login:** `catabar/wallpaper.py` `_export_login()` escribe
  `/var/lib/lightdm-data/$USER/catadesk-login.png` (ya desenfocado y
  oscurecido) cada vez que exporta el fondo del bloqueo, ahora también en XFCE.
  El directorio es 770 grupo lightdm, el archivo 0644 (queda con grupo del
  usuario).
- **CataGreet** (`catagreet/`, GTK3 + `gi LightDM 1`): `app.py` (ventanas por
  monitor, formulario, flujo), `blur.py` (copia del desenfoque de CataBar) y
  `style.css`. Se instala COPIADO en `/usr/local/share/catadesk/catagreet`
  (lightdm no lee /home). Lanzador `/usr/local/bin/catadesk-greeter`
  (`session/greeter/`): en `/usr/local/libexec` SELinux lo etiqueta `usr_t` y
  xdm_t podría no ejecutarlo; `/usr/local/bin` es `bin_t`. Si CataGreet sale
  con error en menos de 15 s, abre `lightdm-gtk-greeter`. SIGTERM (LightDM lo
  manda al empezar la sesión) sale con 0 para no disparar ese respaldo.
  - GTK3 oculta el placeholder cuando el campo tiene foco: se usa una etiqueta
    propia (`.hint`) encima del campo.
  - Enter antes de que PAM pregunte se guarda y se responde al preguntar.
- **Probar sin tocar el login** (Xephyr instalado):
  config de prueba con `greeters-directory` propio (un .desktop con
  `Exec=env PYTHONPATH=$HOME/CataBar python3 -m catagreet`) y
  `lightdm --test-mode --debug -c test.conf --log-dir=...`. Xephyr abre a
  640×480 e ignora `xserver-command`: para 1440×900, un `Xephyr` envoltorio en
  el PATH con `-screen 1440x900`. Capturas con `import -window root` usando
  el `run/root/:N` como XAUTHORITY. Para escribir, XTEST con ctypes (no hay
  xdotool).
- **Probado** en Xephyr: fondo, inicial, nombre, sesión recordada
  (CataDesk Wayland), botones, placeholder, puntos y flecha, contraseña falsa →
  PAM "Authentication failure" → campo vacío y nueva verificación.
- **Probado por el usuario en el equipo real** (2026-12-04): login con la
  contraseña, menú de sesión con el mouse y Plymouth al arrancar y al apagar.
- **Falta:** varios usuarios (hoy hay uno solo).


## Lote 5: capturas de pantalla (CataShot), 2026-12-04

- **Teclas con Toshy en CataDesk:** ⌘⇧3 → Print, ⌘⇧4 → Shift+Print, con Control
  → Ctrl+… (portapapeles). ⌘⇧4 y luego Espacio: Toshy manda la tecla de
  ventana (es su "4-then-Space"). Su valor general para la ventana es
  Alt+Print, que en muchos teclados es SysRq, y ⌘⇧5 no tenía salida. Por eso
  en `~/.config/toshy/toshy_config.py`, tramo `user_apps` (sobrevive a las
  actualizaciones), hay un bloque con `set_custom_output` solo si
  `DESKTOP_ENV == 'catadesk'`: ventana → Meta+Print (Ctrl+Meta+Print al
  portapapeles), ⌘⇧5 → Meta+Shift+Print. **No está en el repo**: si se
  reinstala Toshy desde cero, hay que volver a ponerlo (ver README).
- `kwin/catadesk-bridge` registra los 7 atajos y llama a
  `io.github.catadesk.Screenshot` (`Screen|Area|Window(b clip)`, `Panel`).
  Con el selector abierto, Window cambia de modo (así llega el Espacio).
- **CataShot** (`catashot/`), lo lanza el supervisor:
  - `capture.py`: ScreenShot2 (`CaptureWorkspace`, `CaptureArea`,
    `CaptureWindow` con sombra). Decodifica con `catadock.thumbnails.decode`
    (separado de `_to_surface`). PNG y wl-copy en hilos. Sonido
    `screen-capture` del tema freedesktop.
  - `overlay.py`: superficie transparente, no congela la pantalla. Se esconde y
    se captura 150 ms después (`HIDE_DELAY_MS`). Solo invalida el rectángulo
    que cambia. Cursor de cámara dibujado con cairo.
  - `windows.py`: la geometría sale de un script de KWin de un solo uso
    (`/Scripting loadScript` + `Script<N>.run`) que responde con
    `Geometry(s json)` en orden de apilamiento, y se descarga al segundo.
  - `thumb.py`: miniatura (5 s, se para con el puntero encima). Clic abre,
    arrastrar = DnD `text/uri-list`, deslizar a la derecha descarta. Se quita
    antes de la captura siguiente para que no salga en ella.
  - `panel.py` (⌘⇧5) y `settings.py` (`~/.config/catashot/settings.json`).
    Estilos `data/catashot.css` y `-dark.css`.
- **Probado** en la sesión real: pantalla, área y ventana por D-Bus (0,34 s),
  colores correctos, nombre del archivo, miniatura y panel (capturas), el
  dibujo del selector en los dos modos (renderizado a PNG), los 7 atajos en
  kglobalaccel y la resolución de Toshy (7 de 7).
- **Probado por el usuario en el equipo real** (2026-12-04): las teclas
  (⌘⇧3/4/5, ⌘⇧4 + Espacio, Control), área, ventana, la miniatura (arrastrar
  y deslizar), el menú Opciones y el temporizador.

## Lote 6: Quick Look (CataLook), 2026-12-04

- `catalook/`: Gtk.Application de instancia única (`io.github.catadesk.CataLook`).
  `python3 -m catalook ARCHIVOS` muestra; si ya muestra esos mismos, cierra.
  Ventana normal con barra CSD (no layer-shell): funciona también en XFCE.
  El supervisor la deja cargada en CataDesk.
  - `viewers.py`: una vista por tipo, con `size_hint()` y `stop()`.
    - Imagen: `get_file_info` da el tamaño enseguida y la foto se decodifica
      en un hilo, reducida a la pantalla (una de 6016×6016 tarda ~2 s). Mientras
      tanto se ve la miniatura de tumbler (`thumbnail::path`).
    - PDF: Poppler, cada página se renderiza al dibujarse y queda en caché. El
      alto de las páginas se fija en un idle después de `size-allocate`
      (dentro de la asignación GTK lo ignoraba y las páginas quedaban de alto 0).
    - Video/audio: playbin con `glsinkbin`+`gtkglsink` (si no, `gtksink`). **Se
      pone en PLAYING recién en `map`**: antes, gtksink creaba su propia ventana
      y se llevaba el widget.
    - Fechas con meses en español a mano (el sistema está en inglés).
  - `window.py`: las carpetas se abren con Thunar, porque la app
    predeterminada de `inode/directory` en este equipo es Catfish.
- Thunar: `scripts/install-quicklook.sh` agrega la acción
  (`unique-id` `catalook-quicklook`, con startup-notify para el token de
  activación) y `(gtk_accel_path "<Actions>/ThunarActions/uca-action-catalook-quicklook" "<Primary>y")`
  (⌘Y con Toshy, como en macOS).
- **Espacio no se pudo:** Thunar exige un modificador en los atajos de las
  acciones personalizadas (su editor de atajos espera una segunda tecla) y
  descarta "space" solo al leer accels.scm. Sin atajo, Espacio cae en el
  `activate-focus` de GtkWindow, que activa la vista y abre el archivo.
  Descartado antes: la vista de iconos (ExoIconView) **no** asocia Espacio
  (probado cargando libexo con ctypes), así que un `unbind` por CSS no sirve.
  Opciones si se retoma, que el usuario dejó para después: un módulo GTK en C
  (~60 líneas, necesita `gtk3-devel`) que en ventanas ThunarWindow convierta
  Espacio en Ctrl+Y cuando el foco no es un campo de texto; o Toshy
  Espacio → Ctrl+Y en Thunar (rompe escribir espacios en la ruta y la búsqueda).
- **Probado** (sesión real, capturas): imagen grande, PDF, código, video con
  controles, zip y carpeta; abrir y cerrar con la misma llamada.
- **Probado por el usuario:** clic derecho → Vista rápida.
- **Falta probar a mano:** ⌘Y, ← →, Enter, y en la sesión XFCE.

## Mission Control negro → fondo propio (catadesktop), 2026-12-04

- **Síntoma:** con 4 dedos hacia arriba (Overview) el fondo detrás de las
  ventanas y las miniaturas de los escritorios se veían negros.
- **Causa:** Overview dibuja el fondo con `DesktopBackgroundItem`, que busca una
  ventana con `isDesktop()`. swaybg es layer-shell con namespace "wallpaper" y
  KWin lo trata como ventana normal. KWin le da el tipo escritorio
  (NET::Desktop) a las superficies layer-shell con namespace **"desktop"**.
- **Arreglo:** `catadesktop/` reemplaza a swaybg (el supervisor lo lanza sin
  argumentos y toma el fondo de xfconf como CataBar). Una superficie por
  monitor, capa BACKGROUND, namespace "desktop". La imagen escalada a "fill"
  queda en `~/.cache/catadesk/desktop-*.png` (6016×6016: 4 s la primera vez,
  0,05 s desde la caché). Se escala al tamaño del **monitor**, no al de la
  ventana: GTK primero da un tamaño provisional y escalar para ese duplicaba
  el tiempo y además borraba la caché.
- **Ojo:** Overview busca la ventana de escritorio al abrirse la primera vez y
  no ve una que llegue después. Por eso catadesktop (1) al arrancar recarga el
  efecto (`/Effects` unloadEffect + loadEffect "overview") y (2) al cambiar el
  fondo **no se reinicia**: ReloadWallpaper del supervisor le manda SIGHUP y
  cambia la imagen en las mismas ventanas.
- swaybg ya no hace falta (se quitó del chequeo de install-wayland.sh).
- **Probado:** Overview con el fondo (captura), KWin la ve como `desktopWindow`,
  SIGHUP recarga sin reiniciar.
- **Probado por el usuario:** el gesto de 4 dedos muestra el fondo.
- **Falta probar a mano:** después de volver a entrar a la sesión (sin swaybg)
  y el cambio a modo oscuro.
- Los íconos del escritorio se dibujan en esta misma superficie (ver
  «Lote 7»).

## Dock pegado al borde, 2026-12-04

- El fondo del dock baja hasta el borde de la pantalla (cubre `BOTTOM_MARGIN`)
  con solo las esquinas de arriba redondeadas (`catadock.util.rounded_top`),
  como en Catalina. El borde fino se traza abierto abajo. El área de entrada,
  la zona exclusiva y la ocultación no cambiaron. Probado con una captura.
- Radio de las esquinas de arriba: `RADIUS = 4` (antes 16, más parecido a Big
  Sur). Medido en una imagen de Catalina que pasó el usuario: la curva ocupa
  un píxel con iconos de ~15,6 px, es decir 3–4 px con nuestros iconos de 48.

## Lote 7: íconos del escritorio (catadesktop), 2026-12-04

- **Qué:** archivos de `~/Desktop` y discos externos en el escritorio de
  CataDesk, al estilo del Finder. Más los extras que eligió el usuario:
  **discos y USB** (con Expulsar), **Usar pilas** y **Cambiar fondo de
  escritorio…**. Detalle de uso en el README («Íconos del escritorio»).
- **Módulos** (`catadesktop/`):
  - `items.py`: el modelo. Gio enumerate + FileMonitor; recarga a los 150 ms.
    Los discos salen de `Gio.VolumeMonitor` y solo se muestran los que tienen
    volumen, ruta local y se pueden expulsar o desmontar.
  - `layout.py`: la grilla, desde arriba a la derecha y por columnas; celda
    100×108, ícono 64.
  - `stacks.py`: las pilas.
  - `thumbs.py`: las miniaturas. Las busca en la caché freedesktop y, si
    faltan, `Queue` a tumbler y repinta con `Ready`.
  - `render.py`: el dibujo de un ícono. Una superficie por (ítem, estado) en
    caché: pintar es copiar superficies.
  - `icons.py`: `IconLayer`, la interacción.
  - `actions.py`: abrir, mover y copiar (asíncrono, «nombre 2»), papelera,
    portapapeles (`wl-copy`/`wl-paste` con `x-special/gnome-copied-files`,
    porque PyGObject no tiene `Gtk.Clipboard.set_with_data`), expulsar.
  - `wallpaper.py`: la ventana para cambiar el fondo; usa
    `catabar.appearance.set_wallpaper`, un alias nuevo.
- **Cambios en `app.py`:**
  - La ventana del monitor principal lleva los íconos y tiene teclado
    `ON_DEMAND`; las demás siguen en `NONE`.
  - El fondo se convierte **una vez** a una superficie de cairo.
    `Gdk.cairo_set_source_pixbuf` en cada cuadro convertía 1440×900 cada vez.
- **Ojo (grilla):** usa el tamaño del **monitor**, no la asignación de la
  ventana. GTK da primero un tamaño provisional, y con ese la grilla quedó de
  una fila y se guardó en `layout.json` (pasó en la primera prueba).
- **Ojo (PyGObject):** `Gio.File.copy_async`/`move_async` son las versiones
  con closures: `(dst, flags, prio, cancellable, progress, ready)`, sin
  user_data.
- **Probado:**
  - Dibujo fuera de pantalla: normal, seleccionado, sin foco, destino al soltar,
    pilas, nombres largos cortados al medio. Un cuadro completo tarda 8 ms y
    copiar los íconos de la caché ~0,2 ms.
  - En la sesión real, con captura: columna arriba a la derecha. Un archivo y
    una carpeta creados en `~/Desktop` aparecieron solos en la celda libre
    siguiente; después los borré.
  - En una carpeta temporal: renombrar (el Entry selecciona sin la extensión),
    carpeta nueva («carpeta sin título 2»), copiar y mover con nombres
    repetidos, no meter una carpeta en sí misma.
  - Sin pantalla: flechas y ⇧flechas, pilas abiertas y cerradas, los dos
    menús, mover un ícono.
  - En reposo no consume CPU; RSS ~80 MB.
- **Falta probar a mano** (no puedo hacer clics ni teclas en la pantalla del
  usuario):
  - Que el clic le dé el teclado al escritorio (KWin con `ON_DEMAND` en la capa
    BACKGROUND).
  - Doble clic, recuadro, menús reales, Enter para renombrar, Espacio y ⌘⌫.
  - Arrastrar al dock, a Thunar y desde Thunar.
  - ⌘C/⌘V con Thunar.
  - Un pendrive real (mostrar y Expulsar).
  - La ventana de Cambiar fondo.
  - Qué muestra la barra (menú global) cuando el escritorio tiene el foco.

## Lote 8: sonidos del sistema y menú global en Wayland, 2026-12-04

### Sonidos (listo)
- **Qué:** el usuario eligió sonidos **generados** (no se pueden usar los de
  Apple). `scripts/gen-sounds.py` los sintetiza en Python puro (math + wave,
  sin numpy). Es determinista (semilla 1015) y escribe
  `data/sounds/catadesk/stereo/*.wav` más `index.theme` (hereda freedesktop).
  Son ~520 KB; los duplicados son enlaces.
- **Reproductor:** `catabar/sounds.py` con `play(nombre)`. Busca en
  `~/.local/share/sounds/catadesk`, después en el repo y después en freedesktop.
  Toca con `pw-play`/`paplay` en otro proceso, ignora repeticiones en menos de
  60 ms y relee `[sounds] ui/volume` de la config como mucho cada 2 s.
- **Dónde suena:**
  - volumen (`catabar/keys.py`)
  - cargador enchufado (`right/battery.py`, UPower `on-battery`)
  - papelera y «puf» al soltar una app fuera del dock (`catadock/dock.py`)
  - papelera del escritorio (`catadesktop/actions.py`)
  - obturador (`catashot/capture.shutter`)
  - notificaciones con `sound-name`/`sound-file`, salvo `suppress-sound` o
    «No molestar» (`catanotify/banners.py`)
- **Tema del sistema:** `scripts/install-sounds.sh` crea el enlace y fija xsettings
  `/Net/SoundThemeName` y `/Net/EnableEventSounds`, más gsettings
  `org.gnome.desktop.sound`. Ya está corrido en esta máquina.
- **Probado:** todos los nombres se encuentran y los interruptores funcionan.
  No los hice sonar: **falta que el usuario los escuche** y diga si van.
- **Arreglo de paso:** `catadesktop/wallpaper.py` tocaba GTK desde el hilo de
  miniaturas y fallaba al cerrar la ventana mientras cargaba. Ahora el hilo solo
  decodifica.

### Menú global en Wayland (código listo, falta compilar)
- **Problema:** en CataDesk, Thunar y las GTK3 son Wayland nativas, sin xid, así
  que CataBar no veía su menú. appmenu-gtk-module (versión actual) tiene la
  plataforma `kwin-wayland`: anuncia `servicio + ruta` del dbusmenu con
  `org_kde_kwin_appmenu`. Pero KWin 6.8 **no lo expone** ni a los scripts (solo
  `hasApplicationMenu`) ni por D-Bus (`getWindowInfo` no lo trae). Lo comprobé
  con un script de prueba.
- **Solución (la eligió el usuario):**
  - `helpers/appmenu-watch/main.c`, un cliente Wayland en C, se suscribe a
    `org_kde_plasma_window_management`. KWin 6.8 no restringe ese protocolo:
    no aparecen chequeos de permisos en libkwin.
  - Por cada ventana (`window_with_uuid`/`window_created` →
    `get_window_by_uuid`) escribe `menu <uuid> <servicio> <ruta>` o
    `gone <uuid>`. Usa `wl_proxy_add_dispatcher` para no depender de la
    versión del XML.
  - `catabar/services/wlmenus.py` lo lanza y lo reinicia hasta 5 veces.
    `left/global_menu.py`, si la ventana activa no tiene xid, busca su uuid (el
    `internalId` del bridge, sin llaves) y usa el mismo cliente dbusmenu de Qt.
- **Compilación:** `scripts/build-appmenu.sh` clona vala-panel-appmenu fijado a
  `9babfaa…`, compila solo el subproyecto del módulo (`-Dgtk=3 -Dwayland=true`,
  estático) y el ayudante. El módulo se copia con `sudo … --instalar-modulo` a
  `/usr/lib64/gtk-3.0/modules`.
- `session/catadesk-session` exporta `GTK_MODULES` con
  appmenu-gtk-module y canberra-gtk-module si están instalados, porque las apps
  Wayland no leen `/Gtk/Modules` de xsettings.
- El módulo solo esconde la barra de menús de la app mientras existe
  `com.canonical.AppMenu.Registrar` (lo da CataBar): si CataBar se cae, el menú
  vuelve a la ventana.
- **Compilación, detalles:**
  - el módulo compilado como raíz no encuentra su subproyecto
    appmenu-glib-translator: el script lo enlaza en `subprojects/`.
  - el traductor exige `vapigen` para un .vapi que el módulo en C no usa: el
    script lo quita de la copia clonada.
  - el módulo depende de `libappmenu-gtk3-parser.so.0`: se instala desde
    `meson install --destdir build/appmenu-stage --tags runtime`, sin el rpath
    al directorio de compilación.
- **Probado en CataDesk (con capturas):**
  - KWin ofrece `org_kde_kwin_appmenu_manager` v2 y
    `org_kde_plasma_window_management` v21.
  - Thunar con el módulo publica `/org/xfce/Thunar/menus/dbusmenu/0`, el
    ayudante informa `menu <uuid de la ventana> :1.259 …`, y la barra muestra
    File, Edit, View, Go, Bookmarks y Help, con la barra interna de Thunar
    escondida.
- **Ojo:**
  - libdbusmenu devuelve «Label Empty» si un ítem no tiene etiqueta; el módulo
    exporta uno así arriba en Thunar. `global_menu` solo muestra arriba ítems
    con etiqueta y submenú.
  - El ayudante usa `PR_SET_PDEATHSIG`: sin eso quedaba huérfano al reiniciar
    CataBar.
  - Thunar corre como servicio (`Thunar --daemon`, autoarranque). Para que tome
    el módulo hay que reiniciarlo (`thunar -q`) o volver a entrar a la sesión
    (`catadesk-session` exporta `GTK_MODULES`).
- **Falta probar a mano:**
  - abrir los submenús y usarlos (sin «Label Empty» adentro)
  - XFCE (después de `scripts/install.sh`)
  - otras apps GTK3 con barra de menús clásica
  - volver a entrar a la sesión

## Bloqueo con estilo Catalina otra vez, 2026-12-05

- `Unlock.qml` sigue haciendo todo el desbloqueo (campo, PAM, foco) y ahora carga
  encima `CataLock.qml` con un Loader. CataLock es **solo visual**: recibe
  `engine` (el Unlock) y lee `typed`, `capsLock` y la señal `rejected` (sacudida).
  La flecha y los clics llaman a `engine.submit()` / `engine.focusInput()`.
- Si CataLock.qml falla, el Loader queda vacío y se ve la pantalla azul, que
  desbloquea igual (aviso "Unlock: CataLock.qml no cargó" en el journal).
- Probado con `--testing`: carga sin errores de QML y se ve el fondo
  desenfocado, la inicial, el nombre y el campo. En `--testing` el dock queda
  encima (es una ventana normal); en el bloqueo real no.
- El bloque (foto, nombre y campo) va centrado en la pantalla.
- **Probado por el usuario** (2026-12-05): desbloquea con la contraseña.

## Pantalla completa y zoom como en macOS, 2026-12-05

- **Zoom frente a pantalla completa.** KWin no dice de dónde viene una
  maximización, así que cada origen llega con un modo distinto y
  `kwin/catadesk-spaces` decide:
  - Verde → completo (3) → pantalla completa (igual que antes).
  - Doble clic en el título (`TitlebarDoubleClickCommand=Maximize (vertical
    only)`) o ⌥+verde → vertical (1) → el script la completa y la anota en
    `zoomed`.
  - Lo mismo sobre una ventana con zoom → horizontal (2) → vuelve a su tamaño.
  - Verde sobre una ventana con zoom → la decoración manda Right → vertical
    (1) → pantalla completa.
- **Decoración QML propia:** `themes/kwin-decoration/catadesk`, adaptada de
  `aurorae.qml`. `install-wayland.sh` genera `kwin4_decoration_qml_catadesk_light`
  y `_dark`, y `appearance.py` las alterna. Usa los SVG de McMojave más
  `zoom.svg`, que es el verde con "+". ⌥ se lee de los eventos del mouse: si se
  aprieta sin mover el mouse, el icono cambia recién al moverlo.
  Para volver a la de antes: `theme=__aurorae__svg__McMojave-light` en kwinrc.
- **Barra en pantalla completa:** el bridge manda `full` (`fullScreen`) y
  CataBar (`catabar/fullscreen.py`) pone una franja OVERLAY de 1 px arriba. Con
  el mouse 150 ms ahí, la barra pasa a la capa OVERLAY y aparece la tira de
  título: rojo cierra, amarillo desactivado, verde `exit_fullscreen`. Se oculta
  400 ms después de que el mouse sale, salvo con un menú POPUP abierto.
- **Dock en pantalla completa:** CataDock (capa OVERLAY) quedaba encima de la
  app. Ahora, con la ventana activa en pantalla completa (`full` del bridge),
  se esconde como con la ocultación automática y sube al llevar el mouse al
  borde de abajo, sin cambiar la preferencia `autohide` ni la zona exclusiva.
- **Probado aquí:** la decoración carga (clara y oscura, con las mismas medidas
  de antes: 4/26/4/6). El zoom va y vuelve con una ventana de prueba (queda
  1440×813 entre la barra y el dock, sin escritorio nuevo). La tira se dibuja
  bien fuera de pantalla.
- **Falta probar a mano:** ⌥ sobre el verde, el doble clic en el título, y
  llevar el mouse arriba en pantalla completa (mostrar, ocultar, verde y rojo).

## Lote 7: Preferencias del Sistema (CataPrefs), 2026-12-06

- `cataprefs/`: Gtk.Application de instancia única (`io.github.catadesk.CataPrefs`),
  cuadrícula (`window.py`) y paneles en `panels/` (apariencia, escritorio,
  sonido, dock). Diseño y Parte 2 pendiente: `docs/handoff-preferencias.md`.
- `tomlconf.py`: edita por líneas `~/.config/catabar/config.toml` sin perder
  comentarios (no hay tomlkit).
- `catadock/dock.py`: `_watch_settings` vigila `settings.json` (Gio.FileMonitor)
  y aplica `autohide` y `stacks` en vivo.
- La manzana abre `cataprefs` (cae a `xfce4-settings-manager`); `install-wayland.sh`
  crea `cataprefs.desktop` (Exec simple + `Path=`; las comillas con `&&` no valen).
- **Falta probar a mano:** cambios de cada panel en la sesión real y en XFCE.
