import QtQuick

// Pastille d'état ronde (« net-state ») ; `niveau` : ok, warn, danger ou "".
Rectangle {
    id: e
    property string texte: ""
    property string niveau: ""
    implicitWidth: r.implicitWidth + 20; implicitHeight: 26; radius: 13; color: Theme.surface2; border.width: 1; border.color: Theme.trait
    Row {
        id: r
        anchors.centerIn: parent; spacing: 6
        Rectangle { width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: e.niveau === "ok" ? Theme.succes : e.niveau === "warn" ? Theme.attente : Theme.erreur }
        Texte { text: e.texte; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.encre2 }
    }
}
