# Handoff: panel «Preferencias del Sistema» (CataPrefs)

Estado al 2026-12-06. Para quien retome el trabajo en una sesión nueva. Lee
primero `README.md` y las secciones de `handoff.md` que se citan aquí.

## Objetivo

Hoy cambiar fondo, modo oscuro, sonidos, dock o pantalla se hace a mano
(editando TOML/JSON) o con las herramientas de XFCE. El ítem de la manzana
«Preferencias del sistema…» abre `xfce4-settings-manager`
(`catabar/left/logo_menu.py:158`). Falta una ventana propia, estilo Catalina:
una cuadrícula de iconos que abre cada panel.

Es el hueco más grande que queda para parecerse a Catalina.

## Alcance propuesto (por partes)

**Parte 1: la ventana y cuatro paneles que ya tienen back-end**

| Panel | Qué cambia | Dónde se guarda / cómo se aplica |
|---|---|---|
| Apariencia | Claro/oscuro | `appearance.set_dark(bool)` (`catabar/appearance.py:49`); lee con `appearance.is_dark()` |
| Escritorio y protector | Fondo claro y oscuro | claves `light_wallpaper`/`dark_wallpaper` de `[appearance]` en `~/.config/catabar/config.toml`; para aplicar ya: `appearance.set_wallpaper(path)` (xfconf + D-Bus `ReloadWallpaper` al supervisor) |
| Sonido | Efectos de interfaz y «pop» del volumen | `[sounds] ui` y `volume` en el mismo config.toml (`catabar/sounds.py` lo relee cada 2 s, sin reiniciar) |
| Dock | Ocultar automáticamente, carpetas (pilas) | `~/.config/catadock/settings.json` (`autohide`, `stacks`); el dock hoy solo lo lee al arrancar: `Dock.set_autohide` (`catadock/dock.py:509`). Hace falta un canal para avisarle (ver «Decisiones abiertas») |

**Parte 2 (después):** Pantalla (brillo, escala), Red (abrir `nm-connection-editor`),
Bluetooth, Teclado y gestos (Toshy), Fecha y hora (formato del reloj,
`[clock] format`), Notificaciones/No molestar, Acerca de.

## Cómo está armado el resto (para seguir el mismo patrón)

- Cada pieza es un paquete Python con `__main__.py` y `app.py`: `catashot/`,
  `catalook/`, `cataspot/`, `catalaunch/`. Se lanza con `python3 -m <paquete>`.
  Modelo más simple: `catalook/app.py` (`Gtk.Application` con `application_id`
  propio; una sola instancia).
- **Estilo:** `data/<nombre>.css` y `data/<nombre>-dark.css` se cargan con
  `appearance.Styles("<nombre>")` (`catabar/appearance.py:119`), que sigue el
  cambio de modo en vivo. El oscuro se superpone al claro.
- **Configuración compartida:** `config.load()` (`catabar/config.py`) mezcla
  `data/config.toml` con `~/.config/catabar/config.toml`. Las claves nuevas del
  panel van como secciones nuevas ahí (con su valor por defecto en
  `data/config.toml`). **Ojo:** el panel tiene que escribir en el archivo del
  usuario, no en el del repo, y conservar los comentarios que ya tenga.
- **Ventanas normales:** el panel es una ventana de aplicación (no layer-shell),
  con la decoración QML de CataDesk. Mira `catalook/window.py`.
- **Menú de la manzana:** cambiar `catabar/left/logo_menu.py:158` para que
  «Preferencias del sistema…» abra `python3 -m cataprefs` (con el mismo
  fallback a `xfce4-settings-manager` si no está). En XFCE (X11) la ventana
  debe seguir funcionando.
- **Lanzador:** los scripts de `~/.local/bin` (`launchpad`, `spotlight`)
  los instala `scripts/install-wayland.sh`; añadir ahí uno para el panel y un
  `.desktop` (probablemente `NoDisplay=false`, para que salga en el Launchpad).

## Restricciones y trampas conocidas

- **Hardware:** MacBookAir7,2, Intel HD 6000, 1440×900. Nada de efectos de GPU
  costosos (blur real, sombras grandes animadas). Cairo/CSS simples.
- **Dos sesiones:** XFCE (X11) y CataDesk (Wayland). Lo que se configure debe
  degradar bien en la que no aplique (por ejemplo `kwriteconfig6` no existe en
  XFCE; `xfconf-query` sí en las dos).
- **Toshy** (`xwaykeyz`) remapea teclas y agarra todos los teclados virtuales.
  El panel de Teclado, si se hace, no debe pelear con él. Hoy `catabar-keys`
  está en su `ignore_devices` (fuera del repo, `~/.config/toshy/toshy_config.py`).
- **Cambios en vivo:** el cambio de modo oscuro ya reacciona sin reiniciar
  (`appearance.watch`). El orden importa: primero fondo, y `color-scheme` al
  final (ver comentario en `set_dark`).
- **Efecto `maximize` de KWin:** apagado a mano en esta sesión
  (`maximizeEnabled=false` en kwinrc) para probar el parpadeo del zoom; no está
  en `install-wayland.sh` ni confirmado. No tocar sin hablar con el usuario.
- **Firefox/Chrome/Electron no exportan menú:** CataBar les pinta un menú
  emulado con atajos (`catabar/left/emulated_menu.py`). Si el panel agrega
  atajos propios, ahí está el patrón.

## Decisiones abiertas (preguntar al usuario)

1. **¿Cómo le avisa el panel al dock?** Opciones: que el dock vigile
   `settings.json` con `Gio.FileMonitor` (lo más simple), o un método D-Bus.
   Recomendado: `Gio.FileMonitor`.
2. **¿Fondo de noche de Catalina?** El usuario no tiene uno en
   `~/Pictures/Fondos`. El panel de Escritorio debería permitir elegir un fondo
   distinto para cada modo.
3. **¿Una sola ventana con barra lateral o cuadrícula de iconos que abre
   paneles?** Catalina usa cuadrícula + ventana por panel; recomendado.

## Verificación (cómo probarlo sin cerrar sesión)

Hay un KWin anidado aislado: ver «Cómo probar sin cerrar sesión» en
`handoff.md`. Para el panel basta con lanzar `python3 -m cataprefs` en la
sesión real y comprobar:

- Cambiar claro/oscuro desde el panel cambia barra, dock, Launchpad y el propio
  panel a la vez (igual que el ítem de la manzana).
- Cambiar el fondo se ve en el escritorio, en la barra y en el Launchpad.
- Apagar los sonidos de interfaz silencia la papelera y el obturador sin reiniciar.
- «Ocultar el dock automáticamente» se aplica con el dock ya abierto.
- Con el panel en XFCE (X11) no se cae si falta algo de Wayland.

## Ya hecho hoy (2026-12-06), por si ayuda de contexto

- Menú global: popups bien posicionados y con ítems (`catabar/widgets.py`,
  `catabar/left/global_menu.py`).
- Menú emulado para Firefox, Chrome, VS Code y Electron
  (`catabar/left/emulated_menu.py`, `catabar/services/keysend.py`).
- Launchpad: «Buscar» centrado y sin cursor cuando está vacío; el Launchpad
  se vuelve a fijar en el dock editando `~/.config/catadock/pinned.json`
  (`launchpad.desktop` es `NoDisplay`, no se puede arrastrar desde el propio
  Launchpad).
- Bandeja: el icono de `nm-applet` se oculta (sigue corriendo como agente de
  contraseñas).
- Pruebas a mano confirmadas por el usuario: F3/F4, Spotlight, ⌘Tab, Quick
  Look, sonidos, ⌥+verde y doble clic en el título, pellizco, desbloqueo.
  Pendiente menor: la animación del zoom parpadea un poco.
