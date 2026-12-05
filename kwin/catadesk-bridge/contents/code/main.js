// CataDesk Bridge: le cuenta a CataBar y CataDock qué ventanas hay y cuál está
// activa (un cliente Wayland no puede verlo por sí mismo), y registra las teclas
// de volumen y brillo, que reenvía a CataBar, y ⌘Espacio para Spotlight.

const TARGETS = ["io.github.catabar.CataBar", "io.github.catadesk.CataDock"];
const PATH = "/io/github/catadesk/Bridge";
const IFACE = "io.github.catadesk.Bridge";

function info(w) {
    return {
        id: w.internalId.toString(), cls: w.resourceClass || "", inst: w.resourceName || "",
        title: w.caption || "", pid: w.pid || 0, desktopFile: w.desktopFileName || "",
        minimized: !!w.minimized, normal: !!w.normalWindow && !w.skipTaskbar,
        full: !!w.fullScreen,
        special: !!(w.specialWindow || w.dock || w.desktopWindow),
        xid: (typeof w.windowId === "number") ? w.windowId : 0
    };
}

function send() {
    // skipTaskbar descarta las superficies layer-shell (barra, dock, fondo).
    const list = workspace.windowList().filter(function (w) {
        return w.normalWindow && !w.skipTaskbar;
    }).map(info);
    const a = workspace.activeWindow;
    const active = a ? JSON.stringify(info(a)) : "";
    const payload = JSON.stringify(list);
    TARGETS.forEach(function (t) {
        // El callback vacío evita que un destino ausente quede como error pendiente.
        callDBus(t, PATH, IFACE, "Windows", payload, active, function () {});
    });
}

function watch(w) {
    w.captionChanged.connect(send);
    w.minimizedChanged.connect(send);
    w.desktopsChanged.connect(send);
    w.fullScreenChanged.connect(send);
}

workspace.windowList().forEach(watch);
workspace.windowAdded.connect(function (w) { watch(w); send(); });
workspace.windowRemoved.connect(send);
workspace.windowActivated.connect(send);

function key(name) {
    callDBus(TARGETS[0], PATH, IFACE, "Key", name, function () {});
}

registerShortcut("CataDesk volumen +", "CataDesk: subir volumen", "Volume Up", function () { key("volume-up"); });
registerShortcut("CataDesk volumen -", "CataDesk: bajar volumen", "Volume Down", function () { key("volume-down"); });
registerShortcut("CataDesk silencio", "CataDesk: silenciar", "Volume Mute", function () { key("volume-mute"); });
registerShortcut("CataDesk brillo +", "CataDesk: subir brillo", "Monitor Brightness Up", function () { key("brightness-up"); });
registerShortcut("CataDesk brillo -", "CataDesk: bajar brillo", "Monitor Brightness Down", function () { key("brightness-down"); });
registerShortcut("CataDesk luz teclado +", "CataDesk: subir luz del teclado", "Keyboard Brightness Up", function () { key("kbd-brightness-up"); });
registerShortcut("CataDesk luz teclado -", "CataDesk: bajar luz del teclado", "Keyboard Brightness Down", function () { key("kbd-brightness-down"); });

// ⌘Espacio: Toshy lo convierte en Alt+F1 (no reconoce CataDesk y usa su
// valor general). Abre o cierra Spotlight (cataspot).
registerShortcut("CataDesk Spotlight", "CataDesk: Spotlight", "Alt+F1", function () {
    callDBus("io.github.catadesk.CataSpot", "/io/github/catadesk/Spotlight",
             "io.github.catadesk.Spotlight", "Toggle", function () {});
});

// Capturas de pantalla (catashot). Toshy convierte las teclas de macOS:
//   ⌘⇧3 → Print, ⌘⇧4 → Shift+Print, y con Control (⌘⌃⇧) al portapapeles;
//   ⌘⇧4 y Espacio → Meta+Print (ventana), ⌘⇧5 → Meta+Shift+Print (panel).
// Las dos últimas se fijan en ~/.config/toshy/toshy_config.py (ver README):
// Alt+Print, el valor general de Toshy, en muchos teclados es SysRq.
function shot(method, clip) {
    callDBus("io.github.catadesk.CataShot", "/io/github/catadesk/Screenshot",
             "io.github.catadesk.Screenshot", method, clip, function () {});
}
registerShortcut("CataDesk captura pantalla", "CataDesk: capturar la pantalla", "Print", function () { shot("Screen", false); });
registerShortcut("CataDesk captura pantalla copiar", "CataDesk: copiar la pantalla", "Ctrl+Print", function () { shot("Screen", true); });
registerShortcut("CataDesk captura área", "CataDesk: capturar un área", "Shift+Print", function () { shot("Area", false); });
registerShortcut("CataDesk captura área copiar", "CataDesk: copiar un área", "Ctrl+Shift+Print", function () { shot("Area", true); });
registerShortcut("CataDesk captura ventana", "CataDesk: capturar una ventana", "Meta+Print", function () { shot("Window", false); });
registerShortcut("CataDesk captura ventana copiar", "CataDesk: copiar una ventana", "Meta+Ctrl+Print", function () { shot("Window", true); });
registerShortcut("CataDesk captura panel", "CataDesk: panel de capturas", "Meta+Shift+Print", function () {
    callDBus("io.github.catadesk.CataShot", "/io/github/catadesk/Screenshot",
             "io.github.catadesk.Screenshot", "Panel", function () {});
});

send();
