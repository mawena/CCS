import QtQuick
import QtQuick.Layouts
Rectangle {
    id: r
    readonly property var d: JSON.parse(jarvis.radio)
    visible: !!d.titre; implicitHeight: 48; radius: 12; color: Theme.surface2
    RowLayout {
        anchors { fill: parent; leftMargin: 14; rightMargin: 8 } spacing: 6
        Icone { nom: "music"; taille: 16 }
        Texte { text: r.d.titre + " · " + r.d.etat; font.pixelSize: 14; Layout.fillWidth: true }
        Bouton { petit: true; genre: "plat"; text: r.d.joue ? "Pause" : "Lecture"; onClicked: jarvis.radioBasculer() }
        Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Arrêter la radio"; onClicked: jarvis.radioArreter() }
    }
}
