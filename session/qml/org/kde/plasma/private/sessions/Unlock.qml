// Arreglo del desbloqueo de la pantalla de respaldo de kscreenlocker 6.8.4.
// La carga SessionManagement.qml. Encima carga CataLock.qml (solo visual, estilo
// Catalina). Si CataLock falla, se ve la pantalla azul y se desbloquea igual.
//
// El error (en el QML de respaldo, embebido en kscreenlocker_greet):
// - Enter llama a authenticator.startAuthenticating(), que no hace nada si PAM
//   ya está esperando la contraseña.
// - Cuando PAM pide la contraseña, responde AL INSTANTE con el campo (vacío) y
//   kscreenlocker lo rechaza ("Received prompt response, but no pending prompt
//   was found!"): la pregunta aún no está registrada.
// Resultado: PAM espera para siempre y ninguna contraseña llega.
//
// Aquí: las teclas van a un campo propio (invisible), que copia el texto al
// campo azul para que se vean los puntos. Con Enter:
// - si PAM ya está esperando, se le responde;
// - si no, se empieza una verificación y se responde cuando PAM pregunte
//   (un momento después, para no caer en el mismo rechazo).
import QtQuick

Item {
    id: root
    anchors.fill: parent

    readonly property var auth: typeof authenticator !== "undefined" ? authenticator : null
    // La raíz de la pantalla de respaldo: Unlock → Loader → SessionManagement → raíz.
    readonly property var lockRoot: parent && parent.parent ? parent.parent.parent : null
    property var field: null      // el campo de contraseña azul (solo para los puntos)
    property bool pending: false  // PAM está esperando la contraseña
    property bool wanted: false   // se dio Enter y falta responder
    property bool sent: false     // se respondió y falta el resultado

    // Para CataLock.qml
    readonly property int typed: input.text.length
    readonly property bool capsLock: lockRoot !== null && lockRoot.capsLockOn === true
    signal rejected()
    function focusInput() { input.forceActiveFocus(); }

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

    function submit() {
        if (!auth || input.text.length === 0 || sent)
            return;
        wanted = true;
        if (pending)
            answer.restart();
        else
            auth.startAuthenticating();
    }

    function send() {
        if (!auth || !wanted)
            return;
        wanted = false;
        pending = false;
        sent = true;
        auth.respond(input.text);
        watchdog.restart();
    }

    Connections {
        target: root.auth
        // PAM preguntó: kscreenlocker deja de estar ocupado con una pregunta puesta.
        function onBusyChanged() {
            if (!root.auth.busy && root.auth.promptForSecret && !root.sent) {
                root.pending = true;
                if (root.wanted)
                    answer.restart();
            }
        }
        function onPromptForSecretChanged() {
            if (root.auth.promptForSecret && !root.auth.busy && !root.sent) {
                root.pending = true;
                if (root.wanted)
                    answer.restart();
            }
        }
        function onFailed() {
            root.pending = false;
            root.sent = false;
            watchdog.stop();
            input.text = "";
            root.rejected();
        }
        function onSucceeded() {
            watchdog.stop();
        }
    }

    // Responder un momento después de la pregunta (ver arriba).
    Timer {
        id: answer
        interval: 200
        onTriggered: root.send()
    }

    // Si la respuesta se perdió (ni falla ni éxito), se vuelve a empezar.
    Timer {
        id: watchdog
        interval: 5000
        onTriggered: {
            if (root.auth && !root.auth.busy && root.sent) {
                root.sent = false;
                root.pending = false;
                root.wanted = true;
                root.auth.startAuthenticating();
            }
        }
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

    TextInput {
        id: input
        // Invisible pero dentro de la pantalla: un item oculto no recibe teclas.
        x: 0; y: 0; width: 1; height: 1
        opacity: 0
        focus: true
        echoMode: TextInput.Password
        onTextChanged: if (root.field) root.field.text = text
        Keys.onReturnPressed: root.submit()
        Keys.onEnterPressed: root.submit()
        Keys.onEscapePressed: text = ""
    }

    // La pantalla azul le devuelve el foco a su campo después de cada intento.
    Timer {
        interval: 400
        repeat: true
        running: true
        onTriggered: if (!input.activeFocus) input.forceActiveFocus()
    }
    Component.onCompleted: input.forceActiveFocus()

    // Estilo Catalina, encima de la pantalla azul.
    Loader {
        id: look
        anchors.fill: parent
        source: "CataLock.qml"
        asynchronous: false
        onLoaded: item.engine = root
        onStatusChanged: if (status === Loader.Error) console.warn("Unlock: CataLock.qml no cargó; queda la pantalla azul")
    }
}
