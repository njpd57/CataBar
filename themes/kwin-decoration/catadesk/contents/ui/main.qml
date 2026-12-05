/*
    Decoración de CataDesk: adaptada de aurorae.qml de KWin.
    SPDX-FileCopyrightText: 2012 Martin Gräßlin <mgraesslin@kde.org>
    SPDX-License-Identifier: GPL-2.0-or-later

    Dibuja los SVG de McMojave igual que el motor Aurorae, con un cambio: el
    botón verde funciona como en macOS. Sin ⌥ muestra las flechas de pantalla
    completa y, con ⌥, un "+" que hace zoom. scripts/install-wayland.sh genera
    las variantes clara y oscura desde esta plantilla (cambian @THEMEDIR@ y los
    colores).
*/
import QtQuick
import org.kde.kwin.decoration
import org.kde.ksvg 1.0 as KSvg

Decoration {
    id: root
    readonly property string themeDir: "@THEMEDIR@"
    // Medidas de McMojave-lightrc, tal como las calcula Aurorae.
    readonly property int titleEdgeTop: 4
    readonly property int titleEdgeLeft: 7
    readonly property int titleEdgeTopMaximized: 4
    readonly property int titleEdgeLeftMaximized: 4
    readonly property int titleBorderLeft: 3
    readonly property int titleBorderRight: 3
    readonly property int buttonSize: 16
    readonly property int buttonSpacing: 8
    readonly property int buttonMarginTop: 2
    readonly property int titleHeight: 16
    readonly property color activeTextColor: "@ACTIVE_TEXT@"
    readonly property color inactiveTextColor: "@INACTIVE_TEXT@"
    readonly property int animationTime: 150
    property bool animate: false
    property alias decorationMask: maskItem.mask
    property alias supportsMask: backgroundSvg.supportsMask

    Component.onCompleted: {
        borders.left = 4;
        borders.right = 4;
        borders.top = 26;
        borders.bottom = 6;
        maximizedBorders.left = 0;
        maximizedBorders.right = 0;
        maximizedBorders.top = 26;
        maximizedBorders.bottom = 0;
        padding.left = 76;
        padding.right = 76;
        padding.bottom = 86;
        padding.top = 36;
        root.animate = true;
    }
    DecorationOptions {
        id: options
        deco: decoration
    }
    Item {
        id: titleRect
        x: decoration.client.maximized ? maximizedBorders.left : borders.left
        y: decoration.client.maximized ? 0 : root.borders.bottom
        width: decoration.client.width
        height: decoration.client.maximized ? maximizedBorders.top : borders.top
        Component.onCompleted: decoration.installTitleItem(titleRect)
    }
    KSvg.FrameSvg {
        property bool supportsInactive: hasElementPrefix("decoration-inactive")
        property bool supportsMask: hasElementPrefix("mask")
        property bool supportsMaximized: hasElementPrefix("decoration-maximized")
        property bool supportsMaximizedInactive: hasElementPrefix("decoration-maximized-inactive")
        id: backgroundSvg
        imagePath: root.themeDir + "/decoration.svg"
    }
    KSvg.FrameSvgItem {
        id: decorationActive
        property bool shown: (!decoration.client.maximized || !backgroundSvg.supportsMaximized) && (decoration.client.active || !backgroundSvg.supportsInactive)
        anchors.fill: parent
        imagePath: backgroundSvg.imagePath
        prefix: "decoration"
        opacity: shown ? 1 : 0
        enabledBorders: decoration.client.maximized ? KSvg.FrameSvg.NoBorder : KSvg.FrameSvg.TopBorder | KSvg.FrameSvg.BottomBorder | KSvg.FrameSvg.LeftBorder | KSvg.FrameSvg.RightBorder
        Behavior on opacity {
            enabled: root.animate
            NumberAnimation { duration: root.animationTime }
        }
    }
    KSvg.FrameSvgItem {
        id: decorationInactive
        anchors.fill: parent
        imagePath: backgroundSvg.imagePath
        prefix: "decoration-inactive"
        opacity: (!decoration.client.active && backgroundSvg.supportsInactive) ? 1 : 0
        enabledBorders: decoration.client.maximized ? KSvg.FrameSvg.NoBorder : KSvg.FrameSvg.TopBorder | KSvg.FrameSvg.BottomBorder | KSvg.FrameSvg.LeftBorder | KSvg.FrameSvg.RightBorder
        Behavior on opacity {
            enabled: root.animate
            NumberAnimation { duration: root.animationTime }
        }
    }
    KSvg.FrameSvgItem {
        id: decorationMaximized
        property bool shown: decoration.client.maximized && backgroundSvg.supportsMaximized && (decoration.client.active || !backgroundSvg.supportsMaximizedInactive)
        anchors { left: parent.left; right: parent.right; top: parent.top }
        imagePath: backgroundSvg.imagePath
        prefix: "decoration-maximized"
        height: parent.maximizedBorders.top
        opacity: shown ? 1 : 0
        enabledBorders: KSvg.FrameSvg.NoBorder
    }
    KSvg.FrameSvgItem {
        id: decorationMaximizedInactive
        anchors { left: parent.left; right: parent.right; top: parent.top }
        imagePath: backgroundSvg.imagePath
        prefix: "decoration-maximized-inactive"
        height: parent.maximizedBorders.top
        opacity: (!decoration.client.active && decoration.client.maximized && backgroundSvg.supportsMaximizedInactive) ? 1 : 0
        enabledBorders: KSvg.FrameSvg.NoBorder
    }

    // Semáforos: cerrar, minimizar y el verde. Al pasar el mouse sobre el grupo,
    // los tres muestran su glifo, como en macOS.
    Row {
        id: buttons
        spacing: root.buttonSpacing
        property bool groupHovered: closeButton.hovered || minimizeButton.hovered || maximizeButton.hovered
        anchors {
            left: root.left
            leftMargin: decoration.client.maximized ? root.titleEdgeLeftMaximized : (root.titleEdgeLeft + root.padding.left)
            top: root.top
            topMargin: decoration.client.maximized ? root.titleEdgeTopMaximized : (root.titleEdgeTop + root.padding.top + root.buttonMarginTop)
        }
        CataButton {
            id: closeButton
            size: root.buttonSize
            svgPath: root.themeDir + "/close.svg"
            groupHovered: buttons.groupHovered
            enabled: decoration.client.closeable
            onClicked: function (mouse) { decoration.requestClose(); }
        }
        CataButton {
            id: minimizeButton
            size: root.buttonSize
            svgPath: root.themeDir + "/minimize.svg"
            groupHovered: buttons.groupHovered
            enabled: decoration.client.minimizeable
            onClicked: function (mouse) { decoration.requestMinimize(); }
        }
        CataButton {
            id: maximizeButton
            size: root.buttonSize
            acceptMiddleRight: true
            // ⌥ cambia las flechas por el "+" (zoom), igual que en macOS.
            svgPath: root.themeDir + (altHeld ? "/zoom.svg" : "/maximize.svg")
            groupHovered: buttons.groupHovered
            enabled: decoration.client.maximizeable
            onClicked: function (mouse) {
                // Cada origen llega a kwin/catadesk-spaces con un modo distinto:
                //   verde → completo, que pasa a pantalla completa;
                //   ⌥+verde → vertical, que el script completa como zoom;
                //   verde con zoom → horizontal sobre el completo (queda en
                //   vertical), que el script pasa a pantalla completa.
                const alt = (mouse.modifiers & Qt.AltModifier) || mouse.button === Qt.MiddleButton;
                if (alt) {
                    decoration.requestToggleMaximization(Qt.MiddleButton);
                } else if (decoration.client.maximized) {
                    decoration.requestToggleMaximization(Qt.RightButton);
                } else {
                    decoration.requestToggleMaximization(Qt.LeftButton);
                }
            }
        }
    }

    Text {
        id: caption
        text: decoration.client.caption
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        height: root.titleHeight
        color: decoration.client.active ? root.activeTextColor : root.inactiveTextColor
        font: options.titleFont
        renderType: Text.NativeRendering
        anchors {
            left: buttons.right
            right: root.right
            top: root.top
            topMargin: decoration.client.maximized ? root.titleEdgeTopMaximized : (root.titleEdgeTop + root.padding.top)
            leftMargin: root.titleBorderLeft
            // Mismo margen a la derecha que el que ocupan los semáforos, para
            // que el título quede centrado en la ventana.
            rightMargin: root.titleBorderRight + buttons.width
                + (decoration.client.maximized ? root.titleEdgeLeftMaximized : (root.titleEdgeLeft + root.padding.right))
        }
        Behavior on color {
            enabled: root.animate
            ColorAnimation { duration: root.animationTime }
        }
    }
    KSvg.FrameSvgItem {
        id: maskItem
        anchors.fill: parent
        anchors.margins: 1
        imagePath: backgroundSvg.imagePath
        opacity: 0
        enabledBorders: KSvg.FrameSvg.TopBorder | KSvg.FrameSvg.BottomBorder | KSvg.FrameSvg.LeftBorder | KSvg.FrameSvg.RightBorder
    }
}
