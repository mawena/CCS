import QtQuick
import QtQuick.Layouts

// Grille de touches sur toute la largeur.
GridLayout {
    id: g
    property var touches: []                     // [{ label, nom, coche, … }]
    property int mini: 76
    signal touche(var t)
    Layout.fillWidth: true; columnSpacing: 6; rowSpacing: 6
    columns: Math.max(1, Math.floor((width + 6) / (mini + 6)))
    
    Repeater {
        model: g.touches
        delegate: ReseauTouche {
            required property var modelData
            Layout.fillWidth: true; Layout.preferredWidth: 1
            text: modelData.label; nom: modelData.nom || ""; enfoncee: !!modelData.coche
            onClicked: g.touche(modelData)
        }
    }
}
