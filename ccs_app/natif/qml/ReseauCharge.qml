import QtQuick
import QtQuick.Layouts

// Barre de charge ou de mémoire d'une machine.
RowLayout {
    id: c
    property var mesure: ({})
    readonly property int pct: Math.round(Math.min(1, Math.max(0, mesure.ratio || 0)) * 100)
    Layout.fillWidth: true; spacing: 8
    Accessible.role: Accessible.ProgressBar; Accessible.name: (mesure.titre || mesure.nom) + " : " + pct + " %"
    Texte { text: c.mesure.nom || ""; font.pixelSize: 12; color: Theme.encre2; Layout.preferredWidth: 72 }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: 6; radius: 3; color: Theme.surface2
        Rectangle { width: parent.width * c.pct / 100; height: 6; radius: 3; color: c.pct >= 90 ? Theme.erreur : Theme.encre2 }
    }
    Texte { text: c.mesure.valeur || ""; font.pixelSize: 12; color: Theme.encre2; horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 92 }
}
