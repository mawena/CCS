import QtQuick
import QtQuick.Layouts

// Son ou vidéo d'une réponse : le lecteur (Lecteur.qml, QtMultimedia) ne se charge qu'à la première lecture.
Rectangle {
    id: d
    property var ou: ({})
    property string genre: "audio"
    property string titre: ""
    property var message: null
    property string adresse: ou.url || ""
    property string echec: ""
    property bool lance: false
    readonly property bool video: genre === "video"
    function lire() { if (adresse) { lance = true; return } echec = "Chargement…"; pont.media(message ? message.machine : pont.machine, ou.path, false, (u, e) => { adresse = u; echec = e; lance = u !== "" }) }
    implicitHeight: lance && lec.item ? lec.item.implicitHeight : 60; radius: 12; color: Theme.surface2; border.width: 1; border.color: Theme.trait; clip: true
    RowLayout {
        visible: !d.lance || lec.status === Loader.Error; anchors { fill: parent; leftMargin: 10; rightMargin: 10 } spacing: 10
        Bouton { implicitWidth: 40; implicitHeight: 40; petit: true; genre: "primaire"; icone: "play"; bulle: "Lire"; enabled: lec.status !== Loader.Error; onClicked: d.lire() }
        ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: d.titre || Api.base(d.ou.path || d.ou.url); font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true } Texte { text: lec.status === Loader.Error ? "Lecteur absent (paquet qml6-module-qtmultimedia)." : d.echec || (d.video ? "Vidéo" : "Son"); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true } }
        Bouton { petit: true; genre: "plat"; icone: d.ou.path ? "download" : "external-link"; bulle: d.ou.path ? "Télécharger" : "Ouvrir"; onClicked: d.ou.path ? pont.telecharger(d.message ? d.message.machine : pont.machine, d.ou.path) : pont.lien(d.ou.url) }
    }
    Loader { id: lec; anchors.fill: parent; active: d.lance; source: d.lance ? "Lecteur.qml" : ""; onLoaded: { item.video = d.video; item.titre = d.titre || Api.base(d.ou.path || d.ou.url); item.source = d.adresse } }
}
