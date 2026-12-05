// Pantalla de bloqueo estilo macOS Catalina: SOLO la parte visual.
// La carga Unlock.qml con un Loader y le pasa `engine` (el propio Unlock), que
// tiene el campo de contraseña, la verificación con PAM y el foco. Si este
// archivo falla, el Loader queda vacío y se ve la pantalla azul, que sigue
// desbloqueando igual.
//
// - Fondo: ~/.cache/catadesk/lockscreen.png (el fondo de pantalla desenfocado,
//   lo genera CataBar). Sin él, un degradado oscuro.
// - Foto, nombre, el campo de contraseña con puntos y la flecha para entrar.
// - Si la contraseña es incorrecta, el campo se sacude, como en macOS.
import QtQuick
import QtCore

Item {
    id: root
    anchors.fill: parent

    property var engine: null
    readonly property var auth: engine ? engine.auth : null
    readonly property int typed: engine ? engine.typed : 0
    readonly property bool capsLock: engine ? engine.capsLock : false
    readonly property string userName: typeof kscreenlocker_userName !== "undefined" ? kscreenlocker_userName : ""
    readonly property string userImage: typeof kscreenlocker_userImage !== "undefined" ? String(kscreenlocker_userImage) : ""
    property string message: ""

    function submit() {
        if (engine) {
            engine.submit();
            engine.focusInput();
        }
    }

    // --- Fondo --------------------------------------------------------------
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#2b3550" }
            GradientStop { position: 1; color: "#141824" }
        }
    }
    Image {
        anchors.fill: parent
        source: StandardPaths.writableLocation(StandardPaths.GenericCacheLocation) + "/catadesk/lockscreen.png"
        fillMode: Image.PreserveAspectCrop
        cache: false
        asynchronous: false
    }

    // --- Usuario y contraseña -------------------------------------------------
    Column {
        id: block
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        spacing: 14

        Item {
            width: 128; height: 128
            anchors.horizontalCenter: parent.horizontalCenter
            Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: Qt.rgba(1, 1, 1, 0.22)
                border.width: 1
                border.color: Qt.rgba(1, 1, 1, 0.35)
                Text {
                    anchors.centerIn: parent
                    text: root.userName.length ? root.userName.charAt(0).toUpperCase() : "?"
                    color: "white"
                    font.pixelSize: 56
                    font.weight: Font.Light
                    visible: avatar.status !== Image.Ready
                }
            }
            Image {
                id: avatar
                anchors.fill: parent
                source: root.userImage
                fillMode: Image.PreserveAspectCrop
                visible: false
            }
            // Recorte circular sin efectos de GPU: una máscara con OpacityMask
            // sería más cara; se dibuja la foto en un Canvas una sola vez.
            Canvas {
                anchors.fill: parent
                visible: avatar.status === Image.Ready
                onPaint: {
                    const ctx = getContext("2d");
                    ctx.reset();
                    ctx.beginPath();
                    ctx.arc(width / 2, height / 2, width / 2, 0, 2 * Math.PI);
                    ctx.clip();
                    ctx.drawImage(avatar, 0, 0, width, height);
                }
                Connections {
                    target: avatar
                    function onStatusChanged() { parent.requestPaint(); }
                }
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.userName
            color: "white"
            font.family: "Inter"
            font.pixelSize: 18
            font.weight: Font.DemiBold
            style: Text.Raised
            styleColor: Qt.rgba(0, 0, 0, 0.25)
        }

        Item {
            id: fieldBox
            width: 196; height: 30
            anchors.horizontalCenter: parent.horizontalCenter

            Rectangle {
                id: pill
                width: parent.width; height: parent.height
                radius: height / 2
                color: Qt.rgba(1, 1, 1, 0.24)
                border.width: 1
                border.color: Qt.rgba(1, 1, 1, 0.30)

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 14
                    visible: root.typed === 0
                    text: "Introduce la contraseña"
                    color: Qt.rgba(1, 1, 1, 0.62)
                    font.family: "Inter"
                    font.pixelSize: 13
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 14
                    width: parent.width - 48
                    clip: true
                    visible: root.typed > 0
                    text: "●".repeat(Math.min(root.typed, 40))
                    color: "white"
                    font.pixelSize: 9
                    font.letterSpacing: 2
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: arrow.left
                    anchors.rightMargin: 4
                    visible: root.capsLock
                    text: "⇪"
                    color: Qt.rgba(1, 1, 1, 0.8)
                    font.pixelSize: 14
                }
                Rectangle {
                    id: arrow
                    width: 22; height: 22; radius: 11
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    anchors.rightMargin: 4
                    visible: root.typed > 0
                    color: Qt.rgba(1, 1, 1, 0.30)
                    border.width: 1
                    border.color: Qt.rgba(1, 1, 1, 0.5)
                    Text {
                        anchors.centerIn: parent
                        text: "→"
                        color: "white"
                        font.pixelSize: 13
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: root.submit()
                    }
                }

                SequentialAnimation on x {
                    id: shake
                    running: false
                    NumberAnimation { to: -12; duration: 50 }
                    NumberAnimation { to: 12; duration: 70 }
                    NumberAnimation { to: -8; duration: 60 }
                    NumberAnimation { to: 8; duration: 60 }
                    NumberAnimation { to: 0; duration: 50 }
                }
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.message
            visible: text.length > 0
            color: Qt.rgba(1, 1, 1, 0.85)
            font.family: "Inter"
            font.pixelSize: 12
        }
    }

    // Un clic en cualquier parte devuelve el foco al campo de contraseña.
    MouseArea {
        anchors.fill: parent
        z: -1
        onClicked: if (root.engine) root.engine.focusInput()
    }

    Connections {
        target: root.engine
        ignoreUnknownSignals: true
        function onRejected() {
            root.message = "";
            shake.restart();        // como en macOS: se borra y se sacude
        }
    }
    Connections {
        target: root.auth
        ignoreUnknownSignals: true
        function onInfoMessageChanged() { root.message = root.auth.infoMessage || ""; }
        function onErrorMessageChanged() { root.message = root.auth.errorMessage || ""; }
    }
}
