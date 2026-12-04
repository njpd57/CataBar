// Sustituto mínimo del módulo de Plasma que usa la pantalla de bloqueo de KWin
// (kscreenlocker_greet). Sin él el bloqueo falla y no se puede desbloquear.
// CataDesk no tiene cambio de usuario, así que solo lo declara deshabilitado.
//
// La pantalla de respaldo crea este objeto dentro de su raíz, así que es un
// Item que la cubre. Carga Unlock.qml, que arregla el desbloqueo de
// kscreenlocker 6.8.4 (ver la explicación ahí). CataLock.qml (estilo
// Catalina) ya no se carga.
// Ojo: un error en ESTE archivo sí rompe el bloqueo. Mantenerlo mínimo.
import QtQuick

Item {
    readonly property bool canSwitchUser: false
    readonly property bool canLogout: false
    readonly property bool canShutdown: false
    readonly property bool canReboot: false
    readonly property bool canSuspend: false
    readonly property bool canHibernate: false
    function switchUser() {}
    function lock() {}

    anchors.fill: parent
    z: 1000

    Loader {
        anchors.fill: parent
        source: "Unlock.qml"
        asynchronous: false
    }
}
