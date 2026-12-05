/*
    Semáforo de la decoración de CataDesk, adaptado de AuroraeButton.qml de KWin.
    SPDX-FileCopyrightText: 2012 Martin Gräßlin <mgraesslin@kde.org>
    SPDX-License-Identifier: GPL-2.0-or-later
*/
import QtQuick
import org.kde.ksvg 1.0 as KSvg

Item {
    id: button
    property int size: 16
    property string svgPath: ""
    property bool groupHovered: false     // el mouse está sobre algún semáforo
    property bool acceptMiddleRight: false
    readonly property bool hovered: mouseArea.containsMouse
    readonly property bool pressed: mouseArea.pressed
    // ⌥ apretada mientras el mouse está encima. La decoración no recibe teclas:
    // se lee de los eventos del mouse, así que cambia al moverlo.
    property bool altHeld: false
    signal clicked(var mouse)

    width: size
    height: size

    KSvg.FrameSvg {
        id: svg
        property bool supportsHover: hasElementPrefix("hover")
        property bool supportsPressed: hasElementPrefix("pressed")
        property bool supportsDeactivated: hasElementPrefix("deactivated")
        property bool supportsInactive: hasElementPrefix("inactive")
        imagePath: button.svgPath
    }
    // Qué estado del SVG mostrar: uno solo a la vez.
    readonly property string state_: {
        if (!button.enabled && svg.supportsDeactivated) return "deactivated";
        if (button.pressed && svg.supportsPressed) return "pressed";
        if (button.groupHovered && svg.supportsHover) return "hover";
        if (!decoration.client.active && svg.supportsInactive) return "inactive";
        return "active";
    }
    KSvg.FrameSvgItem {
        anchors.fill: parent
        imagePath: svg.imagePath
        prefix: button.state_
    }
    MouseArea {
        id: mouseArea
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: button.acceptMiddleRight
            ? (Qt.LeftButton | Qt.MiddleButton | Qt.RightButton) : Qt.LeftButton
        onPositionChanged: function (mouse) {
            button.altHeld = (mouse.modifiers & Qt.AltModifier) !== 0;
        }
        onPressed: function (mouse) {
            button.altHeld = (mouse.modifiers & Qt.AltModifier) !== 0;
        }
        onExited: button.altHeld = false
        onClicked: function (mouse) { button.clicked(mouse); }
    }
}
