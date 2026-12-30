import QtQuick
import QtQuick.Layouts
import CCS.Natif

// Onglet terminal.
Item {
    id: s
    property var chat
    property bool premier: false
    signal choisi()
    onPremierChanged: if (premier) vue.forceActiveFocus()
    Component.onCompleted: if (premier) vue.forceActiveFocus()
    Rectangle { anchors.fill: parent; color: Theme.surface }
    VueTerminal {
        id: vue
        anchors { fill: parent; margins: 10 } terminal: s.chat; sombre: Theme.sombre; taille: Number(pont.pref("terminalTaille", "13")) || 13
        onTailleChanged: pont.garder("terminalTaille", String(taille)); onActiveFocusChanged: if (activeFocus) s.choisi()
    }
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: fen.menu([{ label: "Copier", icone: "copy", disabled: !vue.aSelection(), run: () => { vue.copier(); vue.forceActiveFocus() } }, { label: "Coller", icone: "paste", run: () => { vue.coller(); vue.forceActiveFocus() } }, null, { label: "Tout sélectionner", run: () => vue.toutSelectionner() }, { label: "Effacer l'écran", run: () => { vue.effacer(); vue.forceActiveFocus() } }, null, { label: "Texte plus grand", icone: "zoom-in", run: () => vue.taille++ }, { label: "Texte plus petit", icone: "zoom-out", run: () => vue.taille-- }])
    }
}
