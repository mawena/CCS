import QtQuick
import QtQuick.Layouts

// État d'une section : lecture, vide ou erreur, avec « Réessayer » ou d'autres actions.
ColumnLayout {
    id: e
    property string texte: ""
    property bool erreur: false
    property bool reessai: erreur
    signal reessayer()
    default property alias actions: zone.data
    Layout.fillWidth: true; spacing: 8
    ComptesNote { text: e.texte; color: e.erreur ? Theme.erreur : Theme.discret; topPadding: 6 }
    Row { id: zone; spacing: 8; Bouton { visible: e.reessai; petit: true; text: "Réessayer"; onClicked: e.reessayer() } }
}
