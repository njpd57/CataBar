// CataDesk Gestures: abre y cierra el Launchpad (CataLaunch) como en macOS.
// - Tecla F4 de la MacBook (manda "Launch (B)").
// - Pellizco con 4 dedos (el pulgar y tres): juntar abre, separar cierra.
// Es un script QML porque los gestos de touchpad solo existen en QML.

import QtQuick
import org.kde.kwin

Item {
    id: root

    DBusCall {
        id: launchpad
        service: "io.github.catadesk.CataLaunch"
        path: "/io/github/catadesk/Launchpad"
        dbusInterface: "io.github.catadesk.Launchpad"
        method: "Toggle"
    }

    function call(m) {
        launchpad.method = m;
        launchpad.call();
    }

    ShortcutHandler {
        name: "CataDesk Launchpad"
        text: "CataDesk: Launchpad"
        sequence: "Launch (B)"
        onActivated: root.call("Toggle")
    }

    PinchGestureHandler {
        direction: PinchGestureHandler.Direction.Contracting
        fingerCount: 4
        onActivated: root.call("Show")
    }

    PinchGestureHandler {
        direction: PinchGestureHandler.Direction.Expanding
        fingerCount: 4
        onActivated: root.call("Hide")
    }
}
