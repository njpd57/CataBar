// Pantalla de bloqueo estilo macOS Catalina (solo la parte visual).
// La carga SessionManagement.qml; ver la explicación ahí.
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

    // El campo de contraseña real (de la pantalla de respaldo), para mostrar
    // cuántos caracteres se escribieron. Se busca entre los hijos de la raíz.
    property var field: null
    readonly property int typed: input.text.length
    readonly property var auth: typeof authenticator !== "undefined" ? authenticator : null
    readonly property string userName: typeof kscreenlocker_userName !== "undefined" ? kscreenlocker_userName : ""
    readonly property string userImage: typeof kscreenlocker_userImage !== "undefined" ? String(kscreenlocker_userImage) : ""
    // CataLock → Loader → SessionManagement → raíz de la pantalla de bloqueo.
    readonly property var lockRoot: parent && parent.parent ? parent.parent.parent : null
    readonly property bool capsLock: lockRoot !== null && lockRoot.capsLockOn === true
    property string message: ""

    function findField(item) {
        if (!item || item === root)
            return null;
        if (item.echoMode !== undefined && item.echoMode === TextInput.Password && item.text !== undefined)
            return item;
        const kids = item.children || [];
        for (let i = 0; i < kids.length; i++) {
            const found = findField(kids[i]);
            if (found)
                return found;
        }
        return null;
    }

    Timer {
        interval: 300
        repeat: true
        running: root.field === null
        onTriggered: {
            root.field = root.findField(root.lockRoot);
            if (root.field)
                root.field.text = input.text;
        }
    }

    // --- Contraseña -----------------------------------------------------------
    // Se escribe en un campo propio (visible, así siempre puede tener el foco) y
    // se copia al campo real de la pantalla de respaldo, que queda debajo. Enter
    // hace lo mismo que el original: startAuthenticating(); cuando PAM pide la
    // contraseña, la pantalla de respaldo le manda el texto del campo real.
    //
    // Error de kscreenlocker 6.8.4: al abrirse llama a startAuthenticating()
    // antes de que el proceso de PAM esté listo ("Worker not ready yet"); falla,
    // pero el estado queda en "Authenticating" (busy) para siempre, con el campo
    // desactivado. Por eso, si al dar Enter está ocupado y PAM no está pidiendo
    // la contraseña, se cancela esa verificación fantasma y se empieza otra.
    function submit() {
        if (!root.auth || input.text.length === 0)
            return;
        if (root.field)
            root.field.text = input.text;
        else
            console.warn("CataLock: no encontré el campo real de contraseña");
        if (root.auth.busy && root.auth.promptForSecret) {
            // PAM ya espera la contraseña: se la manda la pantalla de respaldo.
            root.auth.respond(input.text);
        } else if (root.auth.busy) {
            root.auth.stopAuthenticating();
            restart.restart();
        } else {
            root.auth.startAuthenticating();
        }
    }
    Timer {
        id: restart
        interval: 300
        onTriggered: root.auth.startAuthenticating()
    }

    TextInput {
        id: input
        // Transparente (los puntos los dibuja la píldora), pero visible y
        // dentro de la pantalla: un item oculto no recibe teclas.
        x: 0; y: 0; width: 1; height: 1
        opacity: 0
        focus: true
        echoMode: TextInput.Password
        onTextChanged: if (root.field) root.field.text = text
        Keys.onReturnPressed: root.submit()
        Keys.onEnterPressed: root.submit()
        Keys.onEscapePressed: text = ""
    }

    // La pantalla de respaldo le devuelve el foco a su campo después de cada
    // intento: aquí se recupera, siempre que no se esté verificando.
    Timer {
        interval: 400
        repeat: true
        running: true
        onTriggered: if (!input.activeFocus) input.forceActiveFocus()
    }
    Component.onCompleted: input.forceActiveFocus()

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
        y: Math.round(parent.height * 0.56) - 64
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
                        onClicked: {
                            root.submit();
                            input.forceActiveFocus();
                        }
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

    // Un clic en cualquier parte devuelve el foco al campo real.
    MouseArea {
        anchors.fill: parent
        z: -1
        onClicked: input.forceActiveFocus()
    }

    Connections {
        target: root.auth
        ignoreUnknownSignals: true
        function onFailed() {
            root.message = "";
            input.text = "";        // como en macOS: se borra y se sacude
            shake.restart();
        }
        function onBusyChanged() {
            if (root.auth && !root.auth.busy)
                Qt.callLater(input.forceActiveFocus);
        }
        function onInfoMessageChanged() { root.message = root.auth.infoMessage || ""; }
        function onErrorMessageChanged() { root.message = root.auth.errorMessage || ""; }
    }
}
