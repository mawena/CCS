import QtQuick
import QtQuick.Layouts

// Fiche d'une annonce ; les détails ne sont lus que sur demande.
ComptesCarte {
    id: f
    property var annonce: ({})
    property var details: null
    property bool lecture: false
    property bool autresOuverts: false
    ComptesOutils { id: o }
    readonly property string url: sur(annonce.url)
    readonly property var autres: annonce.others || []
    function sur(u) { return /^https:\/\//.test(String(u || "")) ? String(u) : "" }
    function prix(n) { return n === null || n === undefined ? "Prix à demander" : Number(n).toLocaleString(Qt.locale("fr_FR"), "f", 0).replace(/[\u202f\u00a0]/g, " ") + " F" }
    function voir() {
        lecture = true
        Api.appel("market.item", { url: url }, (d, e) => { lecture = false; if (e) fen.dire(e, "error"); else details = d })
    }
    marge: 12; ecart: 6

    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 170; radius: 8; color: Theme.surface2; clip: true
        Image { id: img; anchors.fill: parent; source: f.sur(f.annonce.image); fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 600 }
        Icone { anchors.centerIn: parent; visible: img.status !== Image.Ready; nom: "image"; taille: 28 }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Texte { text: f.prix(f.annonce.price); font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
        Texte { visible: !!f.annonce.old; text: f.annonce.old ? f.prix(f.annonce.old) : ""; font.pixelSize: Theme.sm; color: Theme.discret; font.strikeout: true }
        Item { Layout.fillWidth: true }
    }
    Texte { text: f.annonce.title || "Sans titre"; font.weight: Font.DemiBold; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; maximumLineCount: 3; Layout.fillWidth: true }
    Flow {
        Layout.fillWidth: true; spacing: 6
        ComptesPilule { texte: f.annonce.site || "" }
        ComptesPilule { visible: f.annonce.kind === "nouveau" || f.annonce.kind === "baisse"; texte: f.annonce.kind === "nouveau" ? "Nouveau" : "Prix en baisse"; genre: "done" }
        ComptesPilule { visible: !!f.annonce.condition; texte: f.annonce.condition ? f.annonce.condition[0].toUpperCase() + f.annonce.condition.slice(1) : ""; genre: f.annonce.condition === "cassé" ? "failed" : "" }
        ComptesPilule { visible: !!f.annonce.suspect; texte: "Prix à vérifier"; genre: "waiting" }
    }
    ComptesNote { visible: text !== ""; text: [f.annonce.city, f.annonce.kind && f.annonce.at ? o.depuis(f.annonce.at) : ""].filter(x => x).join(" · ") }
    Bouton { visible: f.autres.length > 0; petit: true; genre: "plat"; icone: f.autresOuverts ? "chevron-down" : "chevron-right"; text: f.autres.length + " annonce" + (f.autres.length > 1 ? "s semblables" : " semblable"); onClicked: f.autresOuverts = !f.autresOuverts }
    Repeater {
        model: f.autresOuverts ? f.autres : []
        delegate: Texte {
            required property var modelData
            text: f.prix(modelData.price) + " · " + modelData.site; font.pixelSize: Theme.sm; font.underline: f.sur(modelData.url) !== ""; Layout.fillWidth: true
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: if (f.sur(modelData.url)) pont.lien(modelData.url) }
        }
    }
    Repeater {
        model: f.details ? [["État", f.details.condition], ["Lieu", f.details.place], ["Vendeur", f.details.seller]].filter(x => x[1]) : []
        delegate: ComptesNote { required property var modelData; text: modelData[0] + " : " + modelData[1]; color: Theme.encre }
    }
    ComptesNote { visible: !!f.details; text: f.details ? f.details.description || "Pas de description." : "" }
    Item { Layout.fillHeight: true }
    Flow {
        Layout.fillWidth: true; spacing: 8
        Bouton { visible: f.url !== ""; petit: true; genre: "primaire"; text: "Voir l'annonce"; onClicked: pont.lien(f.url) }
        Bouton { visible: f.url !== "" && !f.details; petit: true; genre: "plat"; text: "Détails"; enabled: !f.lecture; onClicked: f.voir() }
    }
}
