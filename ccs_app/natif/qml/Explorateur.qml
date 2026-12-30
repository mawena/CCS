import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Dossiers à gauche, aperçu à droite. `racine` : dossier de départ.
RowLayout {
    id: x
    property string machine: pont.machine
    property string racine: ""
    property string rel: ""
    property var entrees: []
    property string echec: ""
    property string fichier: ""
    property var contenu: null
    spacing: 0
    function lire(r) {
        rel = r; echec = ""; if (!racine) return
        const d = racine
        Api.sur(machine, "files.list", { root: d, rel: r }, (v, e) => { if (d !== racine || r !== rel) return; echec = e; entrees = e ? [] : v.entries })
    }
    function voir(e) {
        const p = racine + "/" + e.path; fichier = p; contenu = null
        if (/\.(png|jpe?g|gif|webp|svg)$/i.test(p)) Api.sur(machine, "files.image", { path: p }, (r, err) => { if (p === fichier) contenu = err ? { erreur: err } : { image: "data:" + r.mime + ";base64," + r.data } })
        else Api.sur(machine, "files.read", { path: p }, (r, err) => { if (p === fichier) contenu = err ? { erreur: err } : r.kind === "text" ? { texte: r.text.slice(0, 400000), long: r.text.length > 400000 } : { erreur: "Aperçu impossible pour ce type de fichier." } })
    }
    onRacineChanged: { entrees = []; fichier = ""; contenu = null; lire("") }
    ColumnLayout {
        Layout.fillWidth: false; Layout.preferredWidth: Math.min(380, x.width * 0.4); Layout.fillHeight: true; spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; spacing: 4
            Bouton { petit: true; genre: "plat"; icone: "arrow-left"; enabled: x.rel !== ""; bulle: "Dossier parent"; onClicked: x.lire(x.rel.split("/").slice(0, -1).join("/")) }
            Texte { text: x.rel || Api.court(x.racine); elide: Text.ElideLeft; font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
            Bouton { petit: true; genre: "plat"; icone: "refresh"; bulle: "Actualiser"; onClicked: x.lire(x.rel) }
        }
        Vide { visible: x.echec !== ""; text: x.echec; Layout.leftMargin: 20 }
        ListView {
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true; model: x.entrees; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            delegate: Item {
                id: en
                required property var modelData
                readonly property bool la: x.fichier === x.racine + "/" + modelData.path
                width: ListView.view.width; height: 36
                Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8 } radius: 6; color: en.la ? Theme.surface2 : eh.hovered ? Theme.doux : "transparent" }
                Icone { x: 20; anchors.verticalCenter: parent.verticalCenter; nom: en.modelData.dir ? "folder" : /\.(png|jpe?g|gif|webp|svg)$/i.test(en.modelData.name) ? "image" : "file"; taille: 16; couleur: en.modelData.dir ? Theme.encre : Theme.encre2 }
                Texte { x: 46; width: parent.width - 80; anchors.verticalCenter: parent.verticalCenter; text: en.modelData.name; font.pixelSize: 14 }
                Texte { anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter } text: en.modelData.mark || ""; font.pixelSize: 12; font.weight: Font.Bold; color: Theme.attente }
                HoverHandler { id: eh; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: en.modelData.dir ? x.lire(en.modelData.path) : x.voir(en.modelData) }
            }
        }
    }
    Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: Theme.trait }
    Item {
        Layout.fillWidth: true; Layout.fillHeight: true
        Texte { anchors.centerIn: parent; visible: !x.contenu || !!x.contenu.erreur; text: !x.fichier ? "Choisis un fichier." : x.contenu ? x.contenu.erreur || "" : "Lecture…"; color: Theme.discret; font.pixelSize: Theme.sm }
        ColumnLayout {
            anchors.fill: parent; visible: !!x.contenu && !x.contenu.erreur; spacing: 0
            RowLayout { Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: 16; Texte { text: Api.base(x.fichier); font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true } Bouton { petit: true; genre: "plat"; icone: "copy"; bulle: "Copier le chemin"; onClicked: { pont.copier(x.fichier); fen.dire("Chemin copié.") } } }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
            Image { visible: !!(x.contenu && x.contenu.image); source: x.contenu && x.contenu.image || ""; fillMode: Image.PreserveAspectFit; Layout.fillWidth: true; Layout.fillHeight: true; Layout.margins: 16; mipmap: true }
            ScrollView {
                visible: !!(x.contenu && x.contenu.texte !== undefined); Layout.fillWidth: true; Layout.fillHeight: true
                TextArea { readOnly: true; text: x.contenu && x.contenu.texte || ""; textFormat: TextEdit.PlainText; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 13; background: null; padding: 16; wrapMode: TextEdit.NoWrap; selectByMouse: true }
            }
        }
    }
}
