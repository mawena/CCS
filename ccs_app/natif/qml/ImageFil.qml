import QtQuick

// Image d'une réponse : adresse https, ou fichier lu sur la machine du chat ; un clic l'agrandit.
Item {
    id: g
    property var ou: ({})                    // { url } | { path } | { vue }
    property string alt: ""
    property var message: null
    property int haut: 420
    property string adresse: ou.vue || ou.url || ""
    property string echec: ""
    Component.onCompleted: if (ou.path && message) pont.media(message.machine, ou.path, true, (u, e) => { g.adresse = u; g.echec = e })
    implicitHeight: im.status === Image.Ready ? Math.min(haut, im.implicitHeight * Math.min(1, width / Math.max(1, im.implicitWidth))) : it.implicitHeight
    Image {
        id: im
        height: parent.height; width: Math.min(parent.width, implicitWidth * height / Math.max(1, implicitHeight))
        source: g.adresse; fillMode: Image.PreserveAspectFit; horizontalAlignment: Image.AlignLeft; asynchronous: true; mipmap: true
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: if (g.message) g.message.agrandir(g.ou) }
        Accessible.role: Accessible.Graphic; Accessible.name: g.alt || "Image"
    }
    Texte { id: it; visible: im.status !== Image.Ready; width: parent.width; text: g.echec || im.status === Image.Error ? (g.alt || g.ou.path || g.ou.url || "Image") + (g.echec ? " — " + g.echec : " — image illisible") : "Image : " + (g.alt || "chargement…"); color: Theme.discret; font.pixelSize: Theme.sm }
}
