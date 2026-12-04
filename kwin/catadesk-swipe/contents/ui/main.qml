// CataDesk Swipe: cambiar de escritorio con 3 dedos siguiendo el gesto, como
// en macOS. También anima los cambios de escritorio que no vienen del gesto
// (teclado, entrar a un espacio de pantalla completa), así que reemplaza al
// efecto "slide" de KWin, que debe quedar desactivado.
//
// Mientras dura la animación se dibuja una capa encima de todo con el escritorio
// de origen y el de destino uno al lado del otro. Las ventanas tipo dock
// (CataBar, CataDock) se dibujan fijas, sin deslizarse.

import QtQuick
import org.kde.kwin as KWinComponents

KWinComponents.SceneEffect {
    id: effect

    // 0 = en el escritorio de origen, 1 = en el de destino.
    property real offset: 0
    // +1: el destino está a la derecha. -1: a la izquierda.
    property int direction: 1
    property var fromDesktop: null
    property var toDesktop: null
    // true mientras somos nosotros quienes cambiamos el escritorio.
    property bool switching: false
    // ¿Hay una ventana en pantalla completa en el origen / destino? Ahí la
    // barra y el dock no se ven, así que se desvanecen según el avance.
    property bool fromFull: false
    property bool toFull: false
    readonly property real panelsOpacity: (fromFull ? 0 : 1) * (1 - offset) + (toFull ? 0 : 1) * offset

    readonly property int duration: 260
    readonly property real rubberBand: 0.06

    function hasFullScreen(desktop) {
        if (!desktop) return false;
        return KWinComponents.Workspace.windows.some(function (w) {
            return w.fullScreen && !w.minimized && w.desktops.indexOf(desktop) >= 0;
        });
    }

    function setEnds(from, to) {
        fromDesktop = from;
        toDesktop = to;
        fromFull = hasFullScreen(from);
        toFull = hasFullScreen(to);
    }

    function desktopAt(delta) {
        const ds = KWinComponents.Workspace.desktops;
        const i = ds.indexOf(KWinComponents.Workspace.currentDesktop) + delta;
        return (i >= 0 && i < ds.length) ? ds[i] : null;
    }

    // --- Gesto -------------------------------------------------------------
    function gestureUpdate(dir, progress) {
        // Eventos tardíos del gesto anterior: se ignoran hasta terminar.
        if (anim.running || settle.running) return;
        if (!effect.visible || direction !== dir) {
            direction = dir;
            setEnds(KWinComponents.Workspace.currentDesktop, desktopAt(dir));
            effect.visible = true;
        }
        const p = Math.max(0, Math.min(1, progress));
        // Sin escritorio vecino: solo un pequeño rebote.
        offset = toDesktop ? p : p * rubberBand;
    }

    function gestureEnd(commit) {
        if (!effect.visible) return;
        anim.commit = commit && toDesktop !== null;
        if (anim.commit) {
            // Cambiar de escritorio ya, al soltar, y no al final: así la app
            // de destino (que estaba suspendida) se vuelve a dibujar mientras
            // la animación todavía la cubre. Si no, al quitar la animación se
            // ve el fondo un instante y la ventana parpadea.
            switching = true;
            KWinComponents.Workspace.currentDesktop = toDesktop;
            switching = false;
        }
        anim.from = offset;
        anim.to = anim.commit ? 1 : 0;
        anim.duration = Math.max(90, duration * Math.abs(anim.to - offset));
        anim.restart();
    }

    // --- Cambios que no vienen del gesto -----------------------------------
    function animateSwitch(previous, current) {
        if (switching || effect.visible || !previous || !current || previous === current) return;
        const ds = KWinComponents.Workspace.desktops;
        const a = ds.indexOf(previous), b = ds.indexOf(current);
        if (a < 0 || b < 0) return;
        direction = b > a ? 1 : -1;
        setEnds(previous, current);
        offset = 0;
        effect.visible = true;
        anim.commit = false;
        anim.alreadySwitched = true;
        anim.from = 0;
        anim.to = 1;
        anim.duration = duration;
        anim.restart();
    }

    function hide() {
        effect.visible = false;
        offset = 0;
        fromDesktop = null;
        toDesktop = null;
    }

    NumberAnimation {
        id: anim
        target: effect
        property: "offset"
        easing.type: Easing.OutCubic
        property bool commit: false
        property bool alreadySwitched: false
        onFinished: {
            commit = false;
            alreadySwitched = false;
            // Unos cuadros más con la animación encima, para que las ventanas
            // reales terminen de dibujarse antes de mostrarlas.
            settle.restart();
        }
    }

    Timer {
        id: settle
        interval: 80
        onTriggered: effect.hide()
    }

    Connections {
        target: KWinComponents.Workspace
        function onCurrentDesktopChanged(previous) {
            effect.animateSwitch(previous, KWinComponents.Workspace.currentDesktop);
        }
    }

    // Dedos hacia la izquierda: aparece el escritorio de la derecha.
    KWinComponents.SwipeGestureHandler {
        direction: KWinComponents.SwipeGestureHandler.Direction.Left
        fingerCount: 3
        onProgressChanged: if (progress > 0) effect.gestureUpdate(1, progress)
        onActivated: effect.gestureEnd(true)
        onCancelled: effect.gestureEnd(false)
    }
    KWinComponents.SwipeGestureHandler {
        direction: KWinComponents.SwipeGestureHandler.Direction.Right
        fingerCount: 3
        onProgressChanged: if (progress > 0) effect.gestureUpdate(-1, progress)
        onActivated: effect.gestureEnd(true)
        onCancelled: effect.gestureEnd(false)
    }

    KWinComponents.WindowModel { id: stackModel }

    component DesktopView: Item {
        id: view
        property var desktop: null
        property var screen: null
        KWinComponents.DesktopBackground {
            anchors.fill: parent
            activity: KWinComponents.Workspace.currentActivity
            desktop: view.desktop
            outputName: view.screen ? view.screen.name : ""
        }
        Repeater {
            model: KWinComponents.WindowFilterModel {
                activity: KWinComponents.Workspace.currentActivity
                desktop: view.desktop
                screenName: view.screen ? view.screen.name : ""
                windowModel: stackModel
                minimizedWindows: false
                windowType: ~KWinComponents.WindowFilterModel.Dock
                          & ~KWinComponents.WindowFilterModel.Desktop
                          & ~KWinComponents.WindowFilterModel.Notification
                          & ~KWinComponents.WindowFilterModel.CriticalNotification
            }
            KWinComponents.WindowThumbnail {
                required property QtObject window
                client: window
                x: window.x - (view.screen ? view.screen.geometry.x : 0)
                y: window.y - (view.screen ? view.screen.geometry.y : 0)
                width: window.width
                height: window.height
            }
        }
    }

    delegate: Item {
        id: screenItem
        readonly property var screen: KWinComponents.SceneView.screen
        clip: true

        Rectangle { anchors.fill: parent; color: "black" }

        DesktopView {
            width: screenItem.width
            height: screenItem.height
            x: -effect.direction * effect.offset * screenItem.width
            desktop: effect.fromDesktop
            screen: screenItem.screen
        }
        DesktopView {
            width: screenItem.width
            height: screenItem.height
            x: effect.direction * (1 - effect.offset) * screenItem.width
            visible: effect.toDesktop !== null
            desktop: effect.toDesktop
            screen: screenItem.screen
        }

        // Barra, dock y otras superficies layer-shell fijas encima, sin
        // deslizarse. KWin no las marca como tipo Dock: se reconocen porque no
        // van en la barra de tareas y están en una capa superior (no el fondo).
        Repeater {
            model: stackModel
            KWinComponents.WindowThumbnail {
                required property QtObject window
                visible: window.skipTaskbar && !window.minimizable && window.layer >= 3
                         && window.output === screenItem.screen
                opacity: effect.panelsOpacity
                client: window
                x: window.x - (screenItem.screen ? screenItem.screen.geometry.x : 0)
                y: window.y - (screenItem.screen ? screenItem.screen.geometry.y : 0)
                width: window.width
                height: window.height
            }
        }
    }
}
