# CataBar

Barra superior estilo macOS Catalina para XFCE en X11. Reemplaza al panel superior
de XFCE (panel-1), igual que Plank reemplaza al dock.

- **Izquierda:** menú del logo (Acerca de, Preferencias, Forzar salida, Suspender,
  Reiniciar, Apagar, Bloquear, Cerrar sesión), el nombre de la app activa en negrita
  con su menú (Ocultar, Ocultar otras, Mostrar todo, Salir) y el **menú global**
  (Archivo, Editar, Ver…) de la app activa, cuando la app lo exporta.
- **Derecha:** iconos de la bandeja (StatusNotifierItem: Toshy, etc.), Bluetooth,
  Wi‑Fi, volumen (con un panel con slider y la salida de audio; rueda del mouse
  para subir o bajar; clic con el botón del medio para silenciar), batería y
  reloj con calendario.

## Uso

```sh
catabar              # iniciar (instancia única)
catabar --replace    # reiniciar (para cargar cambios del código o del CSS)
catabar --quit       # cerrar
```

Desde el código fuente: `cd ~/CataBar && python3 -m catabar`.

## Instalar y desinstalar

```sh
scripts/install.sh     # lanzador, autoarranque, oculta el panel-1, menú global GTK
scripts/uninstall.sh   # deja todo como estaba
```

- `scripts/xfce-panel-off.sh` / `scripts/xfce-panel-on.sh` ocultan o restauran el
  panel-1. No lo borran: le asignan un monitor inexistente, y xfce4-panel sigue
  corriendo invisible porque su plugin de PulseAudio atiende las teclas de volumen.
  Antes de cada cambio se guarda una copia de la configuración en `backup/`.

### Menú global

- **Apps GtkApplication** (Mousepad, GNOME, etc.) funcionan solas.
- **Apps GTK3 con barra de menús clásica** (Thunar, etc.): necesitan
  `appmenu-gtk-module`, que **Fedora no empaqueta**. `scripts/build-appmenu.sh`
  lo compila desde
  [vala-panel-appmenu](https://gitlab.com/vala-panel-project/vala-panel-appmenu)
  junto con el ayudante de CataDesk (`helpers/appmenu-watch`):
  ```sh
  sudo dnf install meson ninja-build gtk3-devel plasma-wayland-protocols
  scripts/build-appmenu.sh                       # compila (sin root)
  sudo scripts/build-appmenu.sh --instalar-modulo
  scripts/install.sh                             # lo activa en XFCE
  ```
  Las apps que abras desde ese momento (en CataDesk, después de volver a entrar
  a la sesión) mostrarán su menú en CataBar y ocultarán la barra de menús
  interna; si CataBar no está corriendo, la vuelven a mostrar.
- **En CataDesk, las apps Wayland nativas** le anuncian el menú a KWin
  (`org_kde_kwin_appmenu`) y KWin no se lo cuenta a los scripts.
  `helpers/appmenu-watch` lo lee con `org_kde_plasma_window_management` y
  CataBar lo cruza con la ventana activa. Así funcionan Thunar y las demás GTK3
  (y las Qt que lo anuncian) sin pasar a XWayland.
- **Apps Qt y LibreOffice:** se registran en `com.canonical.AppMenu.Registrar`,
  que CataBar provee.
- **Chrome, Firefox, Electron y GTK4 no exportan su menú.** Para ellas solo se
  muestra el nombre de la app.

## Personalizar

- **Configuración:** copia a `~/.config/catabar/config.toml` solo las claves que
  quieras cambiar de `data/config.toml`. Ahí están el icono del logo, el formato
  del reloj, el porcentaje de batería, los items ocultos de la bandeja y los
  nombres de las apps.
- **Estilo:** `~/.config/catabar/style.css` se carga encima de `data/style.css`.

Ejecuta `catabar --replace` para aplicar los cambios.

## Estructura

```
catabar/
  app.py, bar.py         arranque y ventana DOCK con strut
  widgets.py             Item (botón de la barra), Popup, utilidades
  tracker.py, names.py   ventana activa (Wnck) y su nombre amigable
  left/                  logo, nombre de la app, menú global
  right/                 bandeja, bluetooth, wifi, volumen, batería, reloj
  services/              StatusNotifierWatcher/Host y AppMenu Registrar
data/                    config.toml, style.css, catabar.desktop
scripts/                 instalar, desinstalar, ocultar/restaurar panel-1
```

## Dependencias

Python 3 con PyGObject, más los typelibs Gtk 3, Wnck 3, NM, UPowerGlib, Dbusmenu y
DbusmenuGtk3, y los programas `pactl`, `xprop` y `nmcli`. En este equipo ya
estaban todos instalados.

## CataDesk: sesión Wayland con KWin

Sesión propia y mínima: **KWin** (sin Plasma) + **CataBar** + **CataDock** + **CataLaunch** + **CataSpot** + **CataNotify**. Agrega
cosas que XFCE en X11 no tiene:

- **Maximizar = pantalla completa en su propio espacio**, como el botón verde de
  macOS. Al salir de pantalla completa (o con ⌃⌘F) la ventana vuelve a su
  escritorio y el espacio extra se borra. Lo hace `kwin/catadesk-spaces`.
- **Zoom:** el doble clic en el título, o ⌥+verde (el verde muestra "+" con ⌥),
  llena el espacio libre sin crear un escritorio. Para eso la decoración es QML
  propia (`themes/kwin-decoration/catadesk`), con los SVG de McMojave.
- **En pantalla completa**, al llevar el mouse arriba bajan la barra y una barra
  de título con los semáforos (`catabar/fullscreen.py`): el verde sale de
  pantalla completa y el rojo cierra la ventana.
- **4 dedos a izquierda o derecha** en el trackpad: cambiar de espacio, con la
  animación nativa de KWin (efecto "slide"), que sigue los dedos. KWin fija los
  gestos de escritorio en 4 dedos.

- **Mission Control:** 4 dedos hacia arriba, la tecla F3 de la Mac (Launch A),
  ⌘W o la esquina inferior izquierda. Ctrl+↓ muestra las ventanas de la app
  activa. Es el efecto `overview` de KWin.
- **Genio al minimizar** (efecto `magiclamp`).
- **Barra, dock y Launchpad translúcidos** con el fondo desenfocado. El
  desenfoque es "falso": se calcula una vez con la CPU, queda en
  `~/.cache/catadesk/` y cada superficie pinta el trozo de fondo que tiene
  detrás (`catabar/wallpaper.py`). El efecto `blur` de KWin queda apagado para no
  cargar la GPU (Intel HD 6000). Funciona también en XFCE.

- **Spotlight** (`cataspot/`): ⌘Espacio o la lupa de la barra. Busca apps,
  documentos y carpetas de tu casa (plocate, más los recientes de GTK) y hace
  cuentas (`12,5*4+1`, `2^10`, `sqrt(16)`). Muestra los resultados por
  secciones con una vista previa. ↑/↓ eligen, Enter abre (en una cuenta copia
  el resultado), ⌘Enter muestra el archivo en su carpeta y Esc borra o cierra.
  plocate actualiza su base una vez al día, así que un archivo recién creado
  puede tardar en aparecer (salvo que esté entre los recientes).
- **⌘Tab estilo Catalina** (`kwin/catadesk-switcher`): selector de KWin con
  diseño propio, con un icono por app (de todos los espacios) y el nombre de
  la app debajo del elegido. ⌘` recorre las ventanas de la app activa.

- **Notificaciones** (`catanotify/`, reemplaza a xfce4-notifyd en CataDesk):
  globos arriba a la derecha que entran deslizándose y se van a los 5 s (con el
  mouse encima se quedan), con el icono y nombre de la app, imagen y botones de
  acción. El **Centro de notificaciones** (icono de la derecha de la barra)
  tiene "Hoy" (fecha y calendario) y "Notificaciones" (historial agrupado por
  app, ✕ por notificación o por app, "Borrar todo" y **No molestar**). El
  historial queda en `~/.cache/catadesk/notifications.json`.
- **Modo oscuro**: menú de la manzana → Modo oscuro. Cambia la clave estándar
  `color-scheme` (Firefox, GTK4 y libadwaita lo siguen), el tema GTK (también
  en XFCE), la decoración de ventanas (McMojave / McMojave-light), el tema de
  Plank y el CSS de la barra, el dock, Spotlight y las notificaciones, en vivo.
  Los temas de cada modo y un fondo opcional por modo están en `[appearance]`
  de `data/config.toml`.
- **Pantalla de bloqueo estilo Catalina**: fondo desenfocado, foto o inicial,
  nombre y campo de contraseña que se sacude si te equivocas. La pantalla se
  apaga un minuto después de bloquear (`kscreen-doctor --dpms off`).

- **Dock** (lote 4):
  - **Ocultación automática**: clic derecho en el separador o en el fondo del
    dock → "Activar ocultación automática". Oculto no reserva lugar y vuelve
    al llevar el puntero al borde inferior.
  - **Soltar archivos**: encima de una app la abre con ese archivo; encima de
    la papelera lo tira; encima de una pila lo mueve a esa carpeta.
  - **Globos con números y progreso**: las apps que usan la API estándar
    (`com.canonical.Unity.LauncherEntry`: Firefox con las descargas,
    Thunderbird, Telegram, Signal, Discord…).
  - **Pila de Descargas** junto a la papelera: muestra el archivo más nuevo; un
    clic lista los últimos 20. Las pilas están en `~/.config/catadock/settings.json`.
- **Launchpad** (lote 4):
  - Se abre con **F4** y con el **pellizco de 4 dedos** (separar cierra).
  - **Modo de edición**: mantén apretado un icono. Los iconos se mueven y las
    apps que se pueden desinstalar muestran una ✕. La ✕ abre una terminal con
    `sudo dnf remove` o `flatpak uninstall`, que pide confirmación. Esc, Enter
    o un clic en el fondo salen. Las herramientas del sistema y las piezas de
    XFCE no tienen ✕ (`catalaunch/uninstall.py`).
  - **Arrastrar una app al dock**: al bajar el icono hasta la franja del dock,
    pasa a ser un arrastre GTK (tipo `application/x-catadesk-app-id`). El
    dock abre un hueco y, al soltar, la app queda fijada en ese lugar. Si ya
    estaba fijada, se mueve. El Launchpad sigue abierto.

- **Capturas de pantalla** (`catashot/`, lote 5):
  - **⌘⇧3** toda la pantalla; **⌘⇧4** arrastrar un área (los números junto a la
    cruz son la posición y luego el tamaño); **⌘⇧4 y Espacio** elegir una
    ventana (se tiñe de azul; sale con su sombra). Esc cancela.
  - Con **Control** (⌘⌃⇧3, ⌘⌃⇧4) va al portapapeles en vez de a un archivo.
  - **⌘⇧5**: panel con pantalla, ventana, área, **Opciones** (guardar en
    Escritorio, Documentos, Imágenes o Portapapeles; temporizador de 5 o 10 s;
    miniatura flotante) y Capturar. Sin grabación de video.
  - Se guarda como `Captura de pantalla AAAA-MM-DD a la(s) HH.MM.SS.png` en el
    Escritorio, con el sonido de la cámara. La **miniatura flotante** queda 5 s
    abajo a la derecha: clic la abre, arrastrarla suelta el archivo en otra app
    y deslizarla a la derecha la descarta.
  - Las teclas: Toshy convierte ⌘⇧3/4 en Print y Shift+Print (con Control,
    Ctrl+…). La ventana y ⌘⇧5 salen como Meta+Print y Meta+Shift+Print gracias
    a un bloque en `~/.config/toshy/toshy_config.py` (tramo `user_apps`, solo
    cuando el escritorio es CataDesk), porque Alt+Print es SysRq. Los atrapa
    `kwin/catadesk-bridge`.

  `kwin/catadesk-swipe` es un efecto propio de 3 dedos que quedó desactivado:
  en el hardware real la ventana parpadeaba al terminar el gesto. No se instala.

La sesión XFCE sigue intacta: se elige una u otra en LightDM.

### Instalar
```sh
scripts/install-wayland.sh   # enlaza los scripts de KWin y escribe kwinrc y kxkbrc
sudo install -Dm644 session/catadesk.desktop /usr/share/wayland-sessions/catadesk.desktop
sudo install -Dm644 session/pam.d/kde /etc/pam.d/kde   # para desbloquear la pantalla con la contraseña
sudo install -Dm644 session/pam.d/kde-fingerprint /etc/pam.d/kde-fingerprint   # sin él la huella falla en bucle y el bloqueo no acepta la contraseña
```
Después cierra sesión y elige **CataDesk (Wayland)** en LightDM.

### Piezas
| Pieza | Qué hace |
|---|---|
| `session/catadesk-session` | Define el entorno y lanza `kwin_wayland --xwayland --exit-with-session supervisor.py`. |
| `session/supervisor.py` | Arranca el fondo (`catadesktop`, con tu fondo de XFCE), notificaciones, polkit, xsettings, CataBar, CataDock y el autoarranque XDG. Reinicia la barra y el dock si se caen. "Cerrar sesión" del menú del logo lo termina, y con él KWin. |
| `kwin/catadesk-bridge` | Script de KWin que le pasa a CataBar y CataDock la lista de ventanas y la activa, y las teclas de volumen, brillo y luz del teclado. |
| `catadock/` | Dock: tus lanzadores de Plank (importados la primera vez a `~/.config/catadock/pinned.json`), punto de app abierta, nombre al pasar el mouse, menú con ventanas, Mantener en el Dock y Salir. Ampliación de iconos al pasar el mouse, rebote al abrir una app, ventanas minimizadas con su miniatura junto a la papelera, y arrastrar para reordenar (soltar entre las fijadas fija la app; sacar el icono hacia arriba la quita). Se dibuja con cairo en un solo lienzo (`catadock/dock.py`); las miniaturas salen de `catadock/thumbnails.py`. |
| `catabar/osd.py` | Aviso de volumen, brillo y luz del teclado estilo macOS. |
| `catadesktop/` | El escritorio: fondo e íconos (ver «Íconos del escritorio»). El fondo reemplaza a swaybg. Es una superficie layer-shell con namespace `desktop`, que KWin trata como ventana de escritorio: así Mission Control (Overview) muestra el fondo detrás de las ventanas. SIGHUP vuelve a leer el fondo (lo manda el supervisor al cambiar de modo). |
| `catashot/` | **Capturas** (⌘⇧3/4/5). Pide la imagen a KWin (`org.kde.KWin.ScreenShot2`, `capture.py`), elige área o ventana en una superficie transparente que solo redibuja lo que cambia (`overlay.py`; la geometría de las ventanas la da un script de KWin de un solo uso, `windows.py`), muestra la miniatura flotante (`thumb.py`) y el panel de ⌘⇧5 (`panel.py`). Preferencias en `~/.config/catashot/settings.json`. D-Bus `io.github.catadesk.CataShot` `/io/github/catadesk/Screenshot` `io.github.catadesk.Screenshot.Screen|Area|Window(b clip)` y `Panel`. |
| `cataprefs/` | **Preferencias del Sistema** (manzana → Preferencias del sistema…, o el Launchpad). Cuadrícula de iconos y un panel por categoría: Apariencia (claro/oscuro), Escritorio (fondo de cada modo), Sonido y Dock (ocultar automáticamente, pilas). Escribe en `~/.config/catabar/config.toml` conservando comentarios (`tomlconf.py`); el dock aplica los cambios en vivo vigilando `settings.json`. `python3 -m cataprefs [panel]`. |
| `catalaunch/` | **Launchpad** estilo Catalina. Arranca oculto con la sesión y se abre con el ítem Launchpad del dock (`~/.local/bin/launchpad` → `python3 -m catalaunch --toggle`; en XFCE sigue rofi). Fondo de pantalla desenfocado, búsqueda (se escribe directo; Enter abre, flechas eligen), cuadrícula 7×5 con páginas y puntos (2 dedos, rueda, ←/→, clic en los puntos o arrastrar el fondo), reordenar arrastrando (junto al borde cambia de página) y carpetas (soltar un icono sobre otro y esperar; clic en el nombre para renombrarla; sacar una app arrastrándola fuera del panel). Esc cierra la carpeta, borra la búsqueda o cierra el Launchpad. El orden queda en `~/.config/catalaunch/layout.json`. Capa TOP; el dock pasó a la capa OVERLAY para quedar encima. |

### Si algo falla
- El registro de la sesión queda en `~/.cache/catadesk/session.log`.
- Si KWin o el supervisor terminan, vuelves al login de LightDM. Desde ahí eliges
  "Xfce Session" y todo sigue como antes.

### Limitaciones conocidas
- **Menú global:** solo para apps XWayland. Las apps GTK y Qt nativas de Wayland
  no lo exportan a CataBar.
- **Diálogos de configuración de XFCE** (teclado, pantalla, mouse): no aplican en
  esta sesión.
- **Bloqueo de pantalla:** lo hace KWin, con su pantalla de respaldo (azul).
  Esa pantalla no desbloquea en kscreenlocker 6.8.4: lo arregla
  `session/qml/.../Unlock.qml` (ver handoff.md). Para que acepte la contraseña
  necesita `/etc/pam.d/kde` y `/etc/pam.d/kde-fingerprint` (copias en
  `session/pam.d/`): en Fedora los trae plasma-workspace, que esta sesión no
  instala. Se prueba sin bloquear con `scripts/probar-bloqueo.sh`. Necesita el sustituto de `session/qml/` que carga
  `catadesk-session`: sin él, el bloqueador queda roto y solo se desbloquea con
  `loginctl unlock-session <id>` desde otra consola. El apagado de pantalla por
  inactividad todavía no está configurado.
- **Capturas sin permiso** (`KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1` en
  `session/catadesk-session`): CataDock lo necesita para las miniaturas de las
  ventanas minimizadas, y CataShot para las capturas. Con eso, cualquier app de la sesión CataDesk puede sacar
  capturas de pantalla sin pedir permiso, como en X11. Si se quita, el dock
  muestra el icono de la app en vez de la miniatura.

## Íconos del escritorio (CataDesk)

En CataDesk el escritorio muestra los archivos de `~/Desktop` y los discos
externos (pendrives, discos USB) arriba a la derecha, como el Finder. En XFCE
los sigue mostrando xfdesktop. Es parte de `catadesktop/`: los íconos se dibujan
en la misma superficie del fondo (así también se ven en Mission Control).

- **Ratón:** clic selecciona; ⌘clic o ⇧clic suman; arrastrar en un lugar vacío
  dibuja el recuadro de selección; doble clic abre (carpetas y discos en Thunar).
  Arrastrar un ícono lo deja en otra celda; sobre una carpeta o disco lo mueve
  adentro (lo copia si es otro disco). Se puede arrastrar al dock (papelera,
  pilas, apps) o a Thunar, y desde Thunar al escritorio.
- **Teclas:** Enter renombra (Esc cancela), Espacio abre la Vista rápida, ⌘⌫ o
  Supr a la papelera, ⌘O o ⌘↓ abren, ⌘A, ⌘C, ⌘V (en el formato de Thunar), ⌘I
  información (las propiedades de Thunar), ⌘⇧N carpeta nueva, flechas.
- **Clic derecho en un ícono:** Abrir, Abrir con, Mover a la papelera, Obtener
  información, Renombrar, Vista rápida, Copiar; en un disco, **Expulsar**.
- **Clic derecho en el escritorio:** Nueva carpeta, Obtener información, Pegar,
  **Cambiar fondo de escritorio…** (elige entre `~/Pictures/Fondos`,
  `~/Pictures` y `/usr/share/backgrounds`, o «+» para cualquier imagen; lo
  guarda en xfconf, así que vale también en XFCE), **Usar pilas** (agrupa por
  tipo: Capturas de pantalla, Imágenes, PDF, Documentos…; clic en una pila la
  abre o la cierra), Ordenar por (nada, nombre, tipo, fecha) y Limpiar.
- Las posiciones quedan en `~/.config/catadesktop/layout.json` y las
  preferencias en `settings.json` (misma carpeta). Las miniaturas son las de
  tumbler (las mismas de Thunar).
- `python3 -m catadesktop --sin-iconos` deja solo el fondo.

## Sonidos del sistema

El tema de sonidos **catadesk** (`data/sounds/catadesk`) tiene sonidos cortos
al estilo de Catalina, generados con código (`scripts/gen-sounds.py`, sin
muestras de Apple): el «pop» de las teclas de volumen, papel arrugado al vaciar
la papelera, el roce al tirar algo a la papelera (desde el dock o el
escritorio), el «puf» al quitar una app del dock, el obturador de las capturas,
el aviso al enchufar el cargador, el «tink» de las alertas y la campanita de las
notificaciones que piden sonido.

```sh
scripts/install-sounds.sh            # lo instala y lo deja como tema (XFCE y CataDesk)
scripts/install-sounds.sh --quitar   # vuelve al tema freedesktop
```
Como en Preferencias del Sistema → Sonido, en `~/.config/catabar/config.toml`:
```toml
[sounds]
ui = true        # efectos de sonido de la interfaz
volume = true    # sonido al cambiar el volumen
```
Con «No molestar» las notificaciones no suenan.

## Quick Look (las dos sesiones)

**⌘Y** en Thunar (o clic derecho → **Vista rápida**) abre la vista rápida
del archivo elegido, como en el Finder. Es `catalook/`, una ventana GTK normal,
así que funciona en CataDesk y en XFCE.

- **Imágenes** (también GIF animados; las fotos grandes se cargan en un hilo y
  mientras tanto se ve la miniatura de Thunar), **PDF** (página por página),
  **texto y código** (con colores, GtkSourceView), **video y audio**
  (GStreamer, empieza solo; clic pausa). Lo demás muestra su ficha: icono o
  miniatura, tipo, tamaño y fecha. Las carpetas, cuántos ítems tienen.
- **Espacio** o **Esc** cierran, **← →** pasan al anterior o siguiente (de los
  elegidos, o de la carpeta si se eligió uno solo), **↑ ↓** desplazan, **Enter**
  abre con la app predeterminada (el botón "Abrir con…"), **F11** pantalla
  completa.

```sh
scripts/install-quicklook.sh            # agrega la acción y el atajo ⌘Y (Ctrl+Y) a Thunar
scripts/install-quicklook.sh --quitar   # los quita
```
El script cierra Thunar antes de editar `~/.config/Thunar/accels.scm`, porque
Thunar lo reescribe al salir. **No es Espacio** como en el Finder: Thunar exige
una tecla modificadora en los atajos de sus acciones y descarta "space" solo
(Espacio sigue abriendo el archivo, como siempre en Thunar). Dentro de la vista
rápida, Espacio sí la cierra. En CataDesk el supervisor deja CataLook cargado;
en XFCE la primera vez tarda un poco más en abrir.

## Arranque y login

- **Plymouth** (`themes/plymouth/catadesk`): fondo negro, la manzana blanca y
  una barra de progreso fina; también al apagar y reiniciar. Si el disco está
  cifrado, la contraseña se pide ahí mismo.
- **CataGreet** (`catagreet/`): el login de LightDM estilo Catalina. Muestra el
  fondo desenfocado (lo deja CataBar en `/var/lib/lightdm-data/$USER/`), la
  foto o inicial, el campo de contraseña, la sesión (CataDesk o XFCE) y
  Suspender, Reiniciar y Apagar. Si se cae al arrancar, el lanzador abre
  `lightdm-gtk-greeter`.

```sh
sudo scripts/install-plymouth.sh          # tema de arranque (reconstruye el initramfs)
sudo scripts/install-greeter.sh           # copia CataGreet, sin cambiar el login
sudo scripts/install-greeter.sh --activar # además lo deja como login
```

Para volver atrás: `sudo plymouth-set-default-theme -R bgrt` y
`sudo scripts/install-greeter.sh --desactivar`. Si el login no deja entrar,
desde un TTY (Ctrl+Alt+F3): `sudo rm /etc/lightdm/lightdm.conf.d/50-catadesk.conf
&& sudo systemctl restart lightdm`.

Probar CataGreet sin tocar el login (necesita `xorg-x11-server-Xephyr`): ver
"Plymouth y LightDM" en handoff.md.

## Pendiente (fuera de la v1)

- Desenfoque de las ventanas que pasan por detrás de la barra o del dock: se
  descartó el efecto `blur` real porque le cuesta a la Intel HD 6000.
- Iconos de bandeja XEmbed.
- Barra en monitores secundarios.
