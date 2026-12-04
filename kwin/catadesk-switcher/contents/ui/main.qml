/*
 Selector ⌘Tab estilo macOS Catalina para CataDesk.

 Toshy convierte ⌘Tab en Alt+Tab, que abre el selector de KWin con este
 diseño. KWin lo configura con una ventana por app (kwinrc [TabBox]
 ApplicationsMode=1), así que cada icono es una app.

 KWin solo da el título de cada ventana. El nombre de la app lo escribe CataBar
 en ~/.cache/catadesk/app-names.json (id de ventana → nombre); leerlo requiere
 QML_XHR_ALLOW_FILE_READ=1 en el entorno de KWin (session/catadesk-session).
 Sin ese archivo se usa la última parte del título.

 Sin desenfoque ni sombras animadas: un panel gris claro, barato para la GPU.
*/

import QtQuick
import QtQuick.Window
import QtCore
import org.kde.kwin as KWin
import org.kde.kirigami as Kirigami

KWin.TabBoxSwitcher {
    id: tabBox

    property var appNames: ({})

    function normId(id) {
        return String(id).replace(/[{}]/g, "").toLowerCase();
    }

    function loadNames() {
        const base = StandardPaths.writableLocation(StandardPaths.GenericCacheLocation);
        const req = new XMLHttpRequest();
        req.onreadystatechange = function () {
            if (req.readyState === XMLHttpRequest.DONE && req.responseText) {
                try { tabBox.appNames = JSON.parse(req.responseText); } catch (e) {}
            }
        };
        try {
            req.open("GET", base + "/catadesk/app-names.json");
            req.send();
        } catch (e) {}
    }

    function nameFor(windowId, caption) {
        const n = appNames[normId(windowId)];
        if (n) return n;
        const parts = String(caption).split(/ [—–-] /);
        return parts[parts.length - 1];
    }

    onVisibleChanged: if (visible) loadNames()

    Instantiator {
        active: tabBox.visible
        delegate: Window {
            id: dialog
            visible: true
            flags: Qt.BypassWindowManagerHint | Qt.FramelessWindowHint | Qt.ToolTip
            color: "transparent"
            width: panel.width
            height: panel.height
            x: tabBox.screenGeometry.x + Math.round((tabBox.screenGeometry.width - width) / 2)
            y: tabBox.screenGeometry.y + Math.round((tabBox.screenGeometry.height - height) / 2)

            readonly property int pad: 16
            // Iconos de 96 px, más chicos si no caben en el 90 % de la pantalla.
            readonly property int cell: Math.max(48, Math.min(112,
                Math.floor((tabBox.screenGeometry.width * 0.9 - 2 * pad) / Math.max(1, apps.count))))
            readonly property int icon: Math.round(cell * 0.86)
            // ⌘` (ventanas de la misma app): se muestra el título en vez del nombre.
            readonly property bool sameApp: {
                if (apps.count < 2) return false;
                let first = null;
                for (let i = 0; i < apps.count; i++) {
                    const it = apps.itemAtIndex(i);
                    if (!it) return false;
                    if (first === null) first = it.appName;
                    else if (it.appName !== first) return false;
                }
                return true;
            }

            Rectangle {
                id: panel
                width: Math.max(apps.contentWidth, dialog.cell) + 2 * dialog.pad
                height: dialog.cell + 2 * dialog.pad + label.height + 4
                radius: 20
                color: Qt.rgba(0.925, 0.925, 0.925, 0.94)
                border.width: 1
                border.color: Qt.rgba(0, 0, 0, 0.14)

                ListView {
                    id: apps
                    x: dialog.pad
                    y: dialog.pad
                    width: contentWidth
                    height: dialog.cell
                    orientation: ListView.Horizontal
                    interactive: false
                    model: tabBox.model
                    currentIndex: tabBox.currentIndex
                    highlightMoveDuration: 0
                    onCurrentIndexChanged: tabBox.currentIndex = currentIndex

                    highlight: Rectangle {
                        radius: 12
                        color: Qt.rgba(0, 0, 0, 0.16)
                    }

                    delegate: Item {
                        id: entry
                        width: dialog.cell
                        height: dialog.cell
                        readonly property string appName: tabBox.nameFor(model.windowId, model.caption)
                        readonly property string title: model.caption

                        Kirigami.Icon {
                            anchors.centerIn: parent
                            width: dialog.icon
                            height: dialog.icon
                            source: model.icon
                            opacity: model.minimized ? 0.55 : 1.0
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: tabBox.model.activate(index)
                        }
                    }
                }

                Text {
                    id: label
                    readonly property var cur: apps.currentItem
                    anchors.top: apps.bottom
                    anchors.topMargin: 2
                    // Bajo el icono elegido, sin salirse del panel.
                    x: cur ? Math.max(dialog.pad, Math.min(panel.width - width - dialog.pad,
                                apps.x + cur.x + (cur.width - width) / 2)) : dialog.pad
                    width: Math.min(implicitWidth, panel.width - 2 * dialog.pad)
                    elide: Text.ElideRight
                    text: cur ? (dialog.sameApp ? cur.title : cur.appName) : ""
                    font.family: "Inter"
                    font.pixelSize: 13
                    color: "#1d1d1f"
                }
            }

            Keys.onPressed: (event) => {
                if (event.key === Qt.Key_Left) {
                    apps.decrementCurrentIndex(); event.accepted = true;
                } else if (event.key === Qt.Key_Right) {
                    apps.incrementCurrentIndex(); event.accepted = true;
                }
            }
        }
    }
}
