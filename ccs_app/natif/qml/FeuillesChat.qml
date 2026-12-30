import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Feuilles d'un chat : étiquettes d'un message, messages enregistrés, galerie de la conversation.
Item {
    id: g
    function etiqueter(chat, d) { fe.chat = chat; fe.d = d; fe.connues = JSON.parse(chat.etiquettes).connues; ec.text = (d.tags || []).join(", "); fe.open(); ec.forceActiveFocus() }
    function enregistres(chat, texte, inserer) { fs.chat = chat; fs.texte = texte; fs.inserer = inserer; sn.clear(); fs.lire(); fs.open() }
    function galerie(chat, ouvrir) { ga.items = JSON.parse(chat.galerie()); ga.chat = chat; ga.ouvrir = ouvrir; ga.filtre = 0; ga.open() }

    Feuille {
        id: fe
        property var chat
        property var d: ({})
        property var connues: []
        readonly property var prises: ec.text.split(",").map(t => t.trim().toLocaleLowerCase()).filter(t => t)
        titre: "Étiqueter le message"; large: 480
        function valider() { close(); const moi = d.genre === "moi"; chat.etiqueter(d.uid, moi ? "moi" : "claude", moi ? chat.texteDe(d.source) : d.texte, ec.text) }
        Texte { text: String(fe.d.texte || "").replace(/\s+/g, " ").slice(0, 160); font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; maximumLineCount: 3; Layout.fillWidth: true }
        Champ { id: ec; Layout.fillWidth: true; placeholderText: "important, à revoir…"; onAccepted: fe.valider() }
        Flow { Layout.fillWidth: true; spacing: 6; Repeater { model: fe.connues.filter(t => !fe.prises.includes(t.toLocaleLowerCase())).slice(0, 12); delegate: Etiquette { required property string modelData; text: modelData; onClicked: { ec.text = [...ec.text.split(",").map(t => t.trim()).filter(t => t), modelData].join(", ") + ", "; ec.forceActiveFocus() } } } }
        Texte { text: "Sépare les étiquettes par des virgules. Aucune : le message n'est plus étiqueté."; font.pixelSize: 12; color: Theme.discret; wrapMode: Text.Wrap; Layout.fillWidth: true }
        boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: fe.close() }, Bouton { genre: "primaire"; text: "Enregistrer"; onClicked: fe.valider() } ]
    }
    Feuille {
        id: fs
        property var chat
        property string texte: ""
        property var inserer: null
        property var items: null
        property string echec: ""
        property string portee: "global"
        titre: "Messages enregistrés"; large: 560
        function lire() { items = null; Api.sur(chat.machine, "saved.list", { cwd: chat.cwd }, (r, e) => { echec = e; items = r.items || [] }) }
        function garder() { Api.sur(chat.machine, "saved.save", { cwd: chat.cwd, scope: portee, name: sn.text.trim(), text: texte }, (r, e) => { if (e) return fen.dire(e, "error"); sn.clear(); fen.dire("Message enregistré."); lire() }) }
        Vide { visible: !fs.items || !fs.items.length; text: fs.echec || (fs.items ? "Aucun message enregistré pour l'instant." : "Lecture…") }
        Repeater {
            model: fs.items || []
            delegate: RowLayout {
                id: si
                required property var modelData
                Layout.fillWidth: true; spacing: 8
                Rectangle { Layout.fillWidth: true; implicitHeight: 54; radius: 8; color: sh.hovered ? Theme.surface2 : Theme.doux; HoverHandler { id: sh; cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: { fs.close(); fs.inserer(si.modelData.text) } } Texte { x: 12; y: 7; width: parent.width - 24; text: si.modelData.name + (si.modelData.scope === "projet" ? "  · ce projet" : "  · tous"); font.pixelSize: 14; font.weight: Font.Medium } Texte { x: 12; y: 29; width: parent.width - 24; text: si.modelData.text.replace(/\s+/g, " ").slice(0, 120); font.pixelSize: 12; color: Theme.discret } }
                Bouton { petit: true; genre: "plat"; icone: "trash"; bulle: "Supprimer"; onClicked: fen.confirmer({ titre: "Supprimer « " + si.modelData.name + " » ?", corps: "Le message enregistré disparaît.", bouton: "Supprimer", danger: true }, () => Api.sur(fs.chat.machine, "saved.delete", { cwd: fs.chat.cwd, scope: si.modelData.scope, name: si.modelData.name }, (r, e) => { if (e) fen.dire(e, "error"); fs.lire() })) }
            }
        }
        ColumnLayout {
            visible: fs.texte.trim() !== ""; Layout.fillWidth: true; Layout.topMargin: 8; spacing: 8
            Texte { text: "Enregistrer le texte en cours"; font.weight: Font.DemiBold; font.pixelSize: 14 }
            Champ { id: sn; Layout.fillWidth: true; placeholderText: "Nom du message"; maximumLength: 80; onAccepted: fs.garder() }
            RowLayout { Onglets { noms: ["Tous les projets", "Ce projet"]; index: fs.portee === "projet" ? 1 : 0; onChoisi: i => fs.portee = i ? "projet" : "global" } Item { Layout.fillWidth: true } Bouton { genre: "primaire"; text: "Enregistrer"; onClicked: fs.garder() } }
        }
        boutons: Bouton { text: "Fermer"; onClicked: fs.close() }
    }
    Feuille {
        id: ga
        property var items: []
        property var chat
        property var ouvrir: null
        property int filtre: 0
        readonly property var liste: items.filter(i => filtre === 0 || (filtre === 1) === ["image", "video", "audio"].includes(i.genre))
        titre: "Galerie"; large: 980
        RowLayout { Layout.fillWidth: true; Onglets { noms: ["Tout", "Médias", "Fichiers"]; index: ga.filtre; onChoisi: i => ga.filtre = i } Texte { text: Api.s(ga.liste.length, "élément"); color: Theme.discret; font.pixelSize: 13; Layout.fillWidth: true; leftPadding: 8 } }
        Vide { visible: !ga.liste.length; text: ga.filtre === 2 ? "Aucun fichier cité dans cette conversation." : "Aucun média dans cette conversation." }
        GridLayout {
            Layout.fillWidth: true; columns: Math.max(2, Math.floor(width / 170)); columnSpacing: 10; rowSpacing: 10
            Repeater {
                model: ga.liste
                delegate: Rectangle {
                    id: ce
                    required property var modelData
                    required property int index
                    property string adresse: modelData.ou.vue || modelData.ou.url || ""
                    Layout.fillWidth: true; Layout.preferredHeight: 130; radius: 10; color: Theme.surface2; border.width: 1; border.color: ch.hovered ? Theme.traitFort : Theme.trait; clip: true
                    Component.onCompleted: if (modelData.genre === "image" && modelData.ou.path) pont.media(ga.chat.machine, modelData.ou.path, true, (u, e) => ce.adresse = u)
                    HoverHandler { id: ch; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { const l = ga.liste, i = ce.index; ga.close(); ga.ouvrir(l, i) } }
                    Image { visible: ce.modelData.genre === "image"; anchors.fill: parent; anchors.margins: 1; source: visible ? ce.adresse : ""; sourceSize.width: 400; fillMode: Image.PreserveAspectCrop; asynchronous: true; mipmap: true }
                    ColumnLayout { visible: ce.modelData.genre !== "image"; anchors.centerIn: parent; width: parent.width - 20; spacing: 8; Icone { Layout.alignment: Qt.AlignHCenter; nom: ({ video: "media", audio: "music" })[ce.modelData.genre] || "file-text"; taille: 28 } Texte { text: ce.modelData.nom; font.pixelSize: 12; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideMiddle } }
                    Accessible.role: Accessible.Button; Accessible.name: modelData.nom
                }
            }
        }
        boutons: Bouton { text: "Fermer"; onClicked: ga.close() }
    }
}
