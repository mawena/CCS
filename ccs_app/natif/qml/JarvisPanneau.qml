import QtQuick
import QtQuick.Layouts

// Jarvis à droite d'un chat ; largeur réglée à la poignée, retenue, 40 % de la fenêtre au plus.
Item {
    id: p
    property int voulue: 420
    readonly property int large: Math.max(320, Math.min(Math.round(fen.width * 0.4), voulue))
    signal ferme()
    signal agrandi()
    implicitWidth: large
    Component.onCompleted: voulue = +pont.pref("jarvisLargeur", "420") || 420
    Rectangle { anchors.fill: parent; color: Theme.sombre ? "#1c1c1f" : Theme.surface }
    Rectangle { width: 1; height: parent.height; color: prise.active || survol.hovered ? Theme.discret : Theme.trait }
    Item {
        z: 2; x: -4; width: 9; height: parent.height; activeFocusOnTab: true
        Accessible.role: Accessible.Separator; Accessible.name: "Largeur du panneau de Jarvis"
        HoverHandler { id: survol; cursorShape: Qt.SplitHCursor }
        DragHandler { id: prise; target: null; property int depart; onActiveChanged: { if (active) depart = p.large; else pont.garder("jarvisLargeur", String(p.large)) } onTranslationChanged: if (active) p.voulue = depart - (centroid.scenePosition.x - centroid.scenePressPosition.x) }
        Keys.onLeftPressed: { p.voulue = p.large + 24; pont.garder("jarvisLargeur", String(p.large)) }
        Keys.onRightPressed: { p.voulue = p.large - 24; pont.garder("jarvisLargeur", String(p.large)) }
    }
    ColumnLayout {
        anchors { fill: parent; margins: 16 } spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            Texte { text: "Jarvis"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
            Texte { text: JSON.parse(jarvis.sujet).nom || ""; font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true }
            Bouton { petit: true; genre: "plat"; icone: "maximize"; bulle: "Ouvrir Jarvis en grand"; onClicked: p.agrandi() }
            Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Fermer Jarvis"; onClicked: p.ferme() }
        }
        RowLayout { Layout.fillWidth: true; spacing: 12; Orbe { taille: 96 } ColumnLayout { spacing: 4; Layout.fillWidth: true; Texte { text: jarvis.texte; font.pixelSize: 14; font.weight: Font.Medium; wrapMode: Text.Wrap; elide: Text.ElideNone; color: jarvis.etat === "erreur" ? Theme.erreur : Theme.encre; Layout.fillWidth: true } Texte { text: jarvis.aide; font.pixelSize: 12; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } } }
        JarvisConfirmations { Layout.fillWidth: true }
        JarvisRadio { Layout.fillWidth: true }
        JarvisFil { compact: true; Layout.fillWidth: true; Layout.fillHeight: true }
    }
}
