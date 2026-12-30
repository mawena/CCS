import QtQuick
import QtQuick.Controls.Basic

// Infobulle aux couleurs du thème.
ToolTip {
    id: b
    delay: 600; padding: 0
    contentItem: Texte { text: b.text; font.pixelSize: 12; topPadding: 6; bottomPadding: 6; leftPadding: 10; rightPadding: 10 }
    background: Rectangle { radius: 8; color: Theme.surface2; border.width: 1; border.color: Theme.traitFort }
}
