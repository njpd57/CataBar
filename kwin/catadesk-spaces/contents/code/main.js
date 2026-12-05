// CataDesk Spaces: maximizar una ventana la pone en pantalla completa en su
// propio escritorio, como el botón verde de macOS. Al salir de pantalla
// completa (o al cerrarla) vuelve a su escritorio de origen y el escritorio
// extra se borra. ⌃⌘F (Ctrl+Meta+F) alterna lo mismo con el teclado.
//
// Zoom (doble clic en el título o ⌥+verde) llena el área libre sin crear un
// espacio. KWin no dice de dónde viene una maximización, así que cada origen
// llega con un modo distinto (la decoración y kwinrc lo arreglan así):
//   verde               → completo (3)   → pantalla completa
//   doble clic / ⌥+verde → vertical (1)   → zoom (se completa aquí)
//   lo mismo con zoom   → horizontal (2) → vuelve a su tamaño
//   verde con zoom      → vertical (1)   → pantalla completa

const MAXIMIZE_FULL = 3;
const MAXIMIZE_VERTICAL = 1;
const MAXIMIZE_HORIZONTAL = 2;
const spaces = new Map();   // internalId -> { window, origin, space }
const zoomed = new Set();   // internalId de las ventanas con zoom
let busy = false;           // evita reaccionar a nuestros propios cambios

function log(msg) { print("catadesk-spaces: " + msg); }

function eligible(w) {
    return w && w.normalWindow && !w.transient && !w.specialWindow
        && w.fullScreenable && !w.onAllDesktops;
}

function idOf(w) { return w.internalId.toString(); }

function enterSpace(w) {
    if (!eligible(w) || spaces.has(idOf(w))) return;
    busy = true;
    const origin = w.desktops.length ? w.desktops[0] : workspace.currentDesktop;
    const pos = workspace.desktops.indexOf(origin) + 1;
    workspace.createDesktop(pos, w.caption || w.resourceClass);
    const space = workspace.desktops[pos];
    spaces.set(idOf(w), { window: w, origin: origin, space: space });
    w.setMaximize(false, false);
    w.desktops = [space];
    w.fullScreen = true;
    workspace.currentDesktop = space;
    workspace.activeWindow = w;
    busy = false;
    log("entra " + w.resourceClass + " en " + space.name);
}

function leaveSpace(id, windowGone) {
    const s = spaces.get(id);
    if (!s) return;
    spaces.delete(id);
    busy = true;
    if (!windowGone) {
        if (s.window.fullScreen) s.window.fullScreen = false;
        if (workspace.desktops.indexOf(s.origin) >= 0) s.window.desktops = [s.origin];
    }
    if (workspace.currentDesktop === s.space && workspace.desktops.indexOf(s.origin) >= 0) {
        workspace.currentDesktop = s.origin;
    }
    if (!windowGone) workspace.activeWindow = s.window;
    // Borrar el escritorio solo si quedó vacío y no es el último.
    const others = workspace.windowList().filter(function (o) {
        return o.desktops.indexOf(s.space) >= 0 && !o.onAllDesktops;
    });
    if (others.length === 0 && workspace.desktops.length > 1) {
        workspace.removeDesktop(s.space);
    }
    busy = false;
    log("sale " + id);
}

function watch(w) {
    if (!w || !w.normalWindow) return;
    // maximizedChanged llega cuando KWin ya terminó de maximizar.
    w.maximizedChanged.connect(function () {
        if (busy || spaces.has(idOf(w))) return;
        const id = idOf(w);
        const mode = w.maximizeMode;
        if (zoomed.has(id)) {
            if (mode === MAXIMIZE_FULL) return;
            zoomed.delete(id);
            if (mode === MAXIMIZE_HORIZONTAL) {
                busy = true;
                w.setMaximize(false, false);
                busy = false;
            } else if (mode === MAXIMIZE_VERTICAL) {
                enterSpace(w);
            }
            return;
        }
        if (mode === MAXIMIZE_VERTICAL) {
            busy = true;
            w.setMaximize(true, true);
            busy = false;
            zoomed.add(id);
        } else if (mode === MAXIMIZE_FULL) {
            enterSpace(w);
        }
    });
    w.fullScreenChanged.connect(function () {
        if (busy) return;
        if (!w.fullScreen && spaces.has(idOf(w))) leaveSpace(idOf(w), false);
    });
}

workspace.windowList().forEach(watch);
workspace.windowAdded.connect(watch);
workspace.windowRemoved.connect(function (w) {
    zoomed.delete(idOf(w));
    if (spaces.has(idOf(w))) leaveSpace(idOf(w), true);
});

registerShortcut("CataDesk: pantalla completa", "Pantalla completa en su propio espacio",
                 "Ctrl+Meta+F", function () {
    const w = workspace.activeWindow;
    if (!w) return;
    if (spaces.has(idOf(w))) leaveSpace(idOf(w), false);
    else enterSpace(w);
});

log("listo");
