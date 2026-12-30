import QtQuick

// Bouton d'effacement : deux clics, le second dans les 4 secondes.
Bouton {
    id: b
    property string mot: ""
    property bool sur: false
    signal faire()
    petit: true; text: sur ? mot + " vraiment ?" : mot; encre: sur ? Theme.erreur : hovered ? Theme.encre : Theme.encre2
    onClicked: { if (sur) { sur = false; faire() } else { sur = true; oubli.restart() } }
    Timer { id: oubli; interval: 4000; onTriggered: b.sur = false }
}
