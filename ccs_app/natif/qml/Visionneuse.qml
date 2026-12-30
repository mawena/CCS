import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Templates as T
import "ExplorateurOutils.js" as Outils

// Visionneuse plein cadre (viewer.js) : image, vidéo, son, texte, Markdown, diff, documents.
Popup {
    id: v
    property string machine: ""
    property var items: []
    property int index: 0
    property var dansFichiers: null
    property var item: ({ genre: "file", nom: "", path: "", url: "", vue: "", ligne: 0, lignes: [] })
    property string etat: "pret"            // charge | pret | fichier | erreur
    property string source: ""
    property string texte: ""
    property string note: ""
    property string info: ""
    property string action: ""              // "" | pdf | office
    property bool rendu: false
    property bool retour: false
    property bool chercher: false
    property int seq: 0
    property real zoom: 1
    property real dx: 0
    property real dy: 0
    readonly property bool large: width >= 1100
    readonly property bool cherchable: etat === "pret" && (item.genre === "text" || item.genre === "diff")
    readonly property var lecteur: corps.item && corps.item.trouves !== undefined ? corps.item : null

    parent: T.Overlay.overlay; x: 0; y: 0; width: parent ? parent.width : 800; height: parent ? parent.height : 600
    padding: 0; modal: true; focus: true; closePolicy: Popup.NoAutoClose
    background: Rectangle { color: Theme.fond }
    onClosed: { seq++; source = ""; texte = ""; items = [] }

    function montrer(machine, liste, i, ouvrirDansFichiers) {
        const propre = (liste || []).map(x => {
            const ou = x.ou || {}, path = ou.path || x.path || "", url = ou.url || x.url || "", vue = ou.vue || x.vue || ""
            const nom = x.nom || x.name || decodeURIComponent((path || url).split(/[?#]/)[0].split("/").filter(s => s).pop() || "fichier")
            let genre = x.genre || x.kind || ""
            if (!genre || genre === "fichier") genre = Outils.genre(path || nom)
            return { genre: genre, nom: nom, path: path, url: url, vue: vue, ligne: x.ligne || x.line || 0, lignes: x.lignes || x.lines || null }
        }).filter(x => x.path || x.url || x.vue || x.lignes)
        if (!propre.length) return
        v.machine = machine === undefined ? pont.machine : machine
        dansFichiers = ouvrirDansFichiers || null
        items = propre
        open()
        aller(Math.max(0, Math.min(i || 0, propre.length - 1)))
        zone.forceActiveFocus()
    }
    function aller(i) {
        index = (i + items.length) % items.length
        const it = items[index], n = ++seq
        source = ""; texte = ""; note = ""; info = ""; action = ""; rendu = false; etat = "pret"; ajuster()
        item = it
        if (it.genre !== "text" && it.genre !== "diff") { chercher = false; champ.clear() }
        const vivant = () => n === seq && v.visible
        const direct = it.vue || it.url
        if (it.genre === "image" || it.genre === "video" || it.genre === "audio") {
            if (direct) source = direct
            else {
                etat = "charge"
                pont.media(v.machine, it.path, it.genre === "image", (adresse, erreur) => { if (!vivant()) return; if (erreur) rater(erreur); else { source = adresse; etat = "pret" } })
            }
        } else if (it.genre === "diff") {
            const plus = (it.lignes || []).filter(l => (l.signe || l.t) === "+").length, moins = (it.lignes || []).filter(l => (l.signe || l.t) === "-").length
            info = "+" + plus + " −" + moins
        } else if (it.genre === "text" && it.path) {
            etat = "charge"
            Api.sur(v.machine, "files.read", { path: it.path }, (r, e) => {
                if (!vivant()) return
                if (e) { rater(e); return }
                if (r.kind !== "text") { note = r.kind === "too_big" ? "Fichier trop gros pour être affiché ici." : "Fichier binaire : pas d'aperçu."; etat = "fichier"; return }
                texte = r.text
                const l = r.text.split("\n"); if (l.length > 1 && l[l.length - 1] === "") l.pop()
                info = Api.s(l.length, "ligne")
                rendu = Outils.markdown(it.path) && !it.ligne
                etat = "pret"
            })
        } else {
            etat = "fichier"
            if (it.genre === "pdf") { action = "pdf"; note = "Les PDF s'ouvrent dans le lecteur de cet ordinateur." }
            else if (it.genre === "office" && it.path) { action = "office"; note = "Le document est converti en PDF, enregistré dans Téléchargements puis ouvert." }
            else note = "Pas d'aperçu pour ce type de fichier."
        }
    }
    function rater(message) {
        if (/trop gros/i.test(message)) { note = message; etat = "fichier" } else { note = message; etat = "erreur" }
    }
    function ouvrirPdf() {
        const it = item, n = seq
        if (!it.path) { pont.lien(it.url); return }
        fen.dire("Ouverture de « " + it.nom + " »…")
        pont.media(v.machine, it.path, false, (adresse, erreur) => { if (erreur) { if (n === seq) rater(erreur); return } pont.ouvrirFichier(decodeURIComponent(adresse.replace("file://", ""))) })
    }
    function convertir() {
        const it = item, n = seq
        etat = "charge"
        pont.exporter(v.machine, "files.office", JSON.stringify({ path: it.path, name: it.nom.replace(/\.[^.]*$/, "") + ".pdf" }), (chemin, erreur) => {
            if (n !== seq) return
            if (erreur) { action = ""; note = erreur; etat = "fichier"; return }
            etat = "fichier"; pont.ouvrirFichier(chemin)
        })
    }
    function enregistrer() { if (item.path) pont.telecharger(v.machine, item.path); else if (/^https?:/i.test(item.url)) pont.lien(item.url) }
    function ouvrirDansFichiers() { const it = item, f = dansFichiers; close(); if (f) f(it) }
    function ajuster() { zoom = 1; dx = 0; dy = 0 }
    function agrandir(f) { zoom = Math.min(8, Math.max(1, zoom * f)); if (zoom === 1) { dx = 0; dy = 0 } }
    function ouvrirRecherche() { if (!cherchable) return; chercher = true; champ.forceActiveFocus(); champ.selectAll() }
    function fermerRecherche() { chercher = false; champ.clear(); zone.forceActiveFocus() }
    function contenuTexte() { return item.genre === "diff" ? (item.lignes || []).map(l => { const s = l.signe || l.t; return (s === "@" ? "" : s) + (l.texte !== undefined ? l.texte : l.s || "") }).join("\n") : texte }

    component Outil: Bouton { genre: "plat"; petit: !v.large; property string nom: ""; text: v.large ? nom : ""; bulle: v.large ? "" : nom; Accessible.name: nom }

    contentItem: FocusScope {
        id: zone
        focus: true
        Keys.onPressed: e => {
            if ((e.modifiers & Qt.ControlModifier) && e.key === Qt.Key_F && v.cherchable) v.ouvrirRecherche()
            else if (e.key === Qt.Key_Escape) { if (v.chercher) v.fermerRecherche(); else v.close() }
            else if (e.key === Qt.Key_Left && v.items.length > 1) v.aller(v.index - 1)
            else if (e.key === Qt.Key_Right && v.items.length > 1) v.aller(v.index + 1)
            else if (v.item.genre === "image" && (e.key === Qt.Key_Plus || e.key === Qt.Key_Equal)) v.agrandir(1.5)
            else if (v.item.genre === "image" && e.key === Qt.Key_Minus) v.agrandir(1 / 1.5)
            else if (v.item.genre === "image" && e.key === Qt.Key_0) v.ajuster()
            else return
            e.accepted = true
        }
        ColumnLayout {
            anchors.fill: parent; spacing: 0
            RowLayout {
                Layout.fillWidth: true; Layout.margins: 12; Layout.leftMargin: 20; spacing: 6
                Icone { nom: v.item.genre === "diff" ? "file-pen" : v.item.genre === "text" ? "file-text" : Outils.icone(v.item.nom, false); taille: 20 }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 1
                    Texte { text: v.item.nom; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    Texte {
                        Layout.fillWidth: true; font.pixelSize: Theme.xs; color: Theme.discret
                        text: [({ image: "Image", video: "Vidéo", audio: "Son", pdf: "PDF", text: "Texte", office: "Document", diff: "Modifications" })[v.item.genre] || "Fichier",
                            v.item.genre === "image" && v.source && corps.item && corps.item.naturel ? corps.item.naturel : "", v.item.ligne ? "ligne " + v.item.ligne : "", v.info,
                            v.items.length > 1 ? (v.index + 1) + " / " + v.items.length : ""].filter(x => x).join(" · ")
                    }
                }
                Outil { visible: v.item.genre === "image" && v.etat === "pret"; enabled: v.zoom > 1; icone: "zoom-out"; nom: "Réduire"; onClicked: v.agrandir(1 / 1.5) }
                Outil { visible: v.item.genre === "image" && v.etat === "pret"; enabled: v.zoom < 8; icone: "zoom-in"; nom: "Agrandir"; onClicked: v.agrandir(1.5) }
                Outil { visible: v.item.genre === "image" && v.etat === "pret"; enabled: v.zoom > 1; icone: "maximize"; nom: "Taille réelle"; onClicked: v.ajuster() }
                Outil { visible: v.etat === "pret" && v.item.genre === "text" && Outils.markdown(v.item.path); icone: v.rendu ? "file-code" : "eye"; nom: v.rendu ? "Source" : "Aperçu"; onClicked: v.rendu = !v.rendu }
                Outil { visible: v.cherchable && !v.rendu; icone: "wrap-text"; nom: "Retour à la ligne"; encre: v.retour ? Theme.encre : Theme.discret; onClicked: v.retour = !v.retour }
                Outil { visible: v.cherchable; icone: "search"; nom: "Chercher"; onClicked: v.ouvrirRecherche() }
                Outil { visible: v.cherchable; icone: "copy"; nom: "Copier"; onClicked: { pont.copier(v.contenuTexte()); fen.dire("Texte copié.") } }
                Outil { visible: !!v.dansFichiers && v.item.path !== ""; icone: "folder-open"; nom: "Ouvrir dans Fichiers"; onClicked: v.ouvrirDansFichiers() }
                Outil { visible: v.item.path !== "" || /^https?:/i.test(v.item.url); icone: "download"; nom: "Télécharger"; onClicked: v.enregistrer() }
                Outil { icone: "x"; nom: "Fermer"; onClicked: v.close() }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
            RowLayout {
                visible: v.chercher; Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: 20; spacing: 8
                Champ {
                    id: champ
                    Layout.preferredWidth: 320; implicitHeight: 36; placeholderText: "Chercher dans le texte"
                    Keys.onReturnPressed: e => { if (v.lecteur) v.lecteur.suivant(e.modifiers & Qt.ShiftModifier ? -1 : 1) }
                    Keys.onEscapePressed: v.fermerRecherche()
                }
                Texte { text: !champ.text ? "" : v.lecteur && v.lecteur.trouves.length ? (v.lecteur.courant + 1) + " / " + v.lecteur.trouves.length + (v.lecteur.trouves.length >= 2000 ? "+" : "") : "0 / 0"; color: Theme.discret; font.pixelSize: Theme.sm }
                Bouton { petit: true; genre: "plat"; icone: "chevron-up"; bulle: "Précédent"; onClicked: if (v.lecteur) v.lecteur.suivant(-1) }
                Bouton { petit: true; genre: "plat"; icone: "chevron-down"; bulle: "Suivant"; onClicked: if (v.lecteur) v.lecteur.suivant(1) }
                Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Fermer la recherche"; onClicked: v.fermerRecherche() }
                Item { Layout.fillWidth: true }
            }
            Item {
                id: scene
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                TapHandler { enabled: v.items.length === 1 && v.item.genre !== "image" && v.item.genre !== "text" && v.item.genre !== "diff"; onTapped: p => { if (p.position.x < 72 || p.position.x > scene.width - 72) v.close() } }
                Loader {
                    id: corps
                    anchors { fill: parent; leftMargin: v.items.length > 1 ? 64 : 0; rightMargin: v.items.length > 1 ? 64 : 0 }
                    active: v.visible
                    sourceComponent: v.etat === "charge" ? attente : v.etat === "erreur" ? erreur : v.etat === "fichier" ? fichier
                        : v.item.genre === "image" ? image : v.item.genre === "video" || v.item.genre === "audio" ? media
                        : v.item.genre === "diff" ? code : v.rendu ? markdown : code
                }
                Bouton { visible: v.items.length > 1; icone: "chevron-left"; bulle: "Précédent"; anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter } onClicked: v.aller(v.index - 1) }
                Bouton { visible: v.items.length > 1; icone: "chevron-right"; bulle: "Suivant"; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } onClicked: v.aller(v.index + 1) }
            }
            Row {
                visible: v.items.length > 1 && v.items.length <= 12; Layout.alignment: Qt.AlignHCenter; Layout.margins: 10; spacing: 6
                Repeater { model: v.items.length; delegate: Rectangle { required property int index; width: 7; height: 7; radius: 4; color: index === v.index ? Theme.encre : Theme.traitFort } }
            }
        }
    }
    Component {
        id: attente
        Item {
            Column {
                anchors.centerIn: parent; spacing: 12
                BusyIndicator { anchors.horizontalCenter: parent.horizontalCenter; running: true }
                Texte { text: v.action === "office" ? "Conversion en PDF…" : "Chargement…"; color: Theme.discret }
            }
        }
    }
    Component {
        id: erreur
        Item {
            Column {
                anchors.centerIn: parent; spacing: 12; width: Math.min(parent.width - 48, 420)
                Icone { nom: "triangle-alert"; taille: 40; couleur: Theme.erreur; anchors.horizontalCenter: parent.horizontalCenter }
                Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; text: v.note || "Lecture impossible." }
                Bouton { anchors.horizontalCenter: parent.horizontalCenter; text: "Réessayer"; icone: "refresh"; onClicked: v.aller(v.index) }
            }
        }
    }
    Component {
        id: fichier
        Item {
            Column {
                anchors.centerIn: parent; spacing: 10; width: Math.min(parent.width - 48, 460)
                Icone { nom: Outils.icone(v.item.nom, false); taille: 56; anchors.horizontalCenter: parent.horizontalCenter }
                Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: v.item.nom; font.weight: Font.DemiBold }
                Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: Outils.extension(v.item.nom).toUpperCase() || "Fichier"; color: Theme.discret; font.pixelSize: Theme.sm }
                Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; text: v.note }
                Flow {
                    width: parent.width; spacing: 8
                    Bouton { visible: v.action === "pdf"; genre: "primaire"; text: "Ouvrir le PDF"; icone: "external-link"; onClicked: v.ouvrirPdf() }
                    Bouton { visible: v.action === "office"; genre: "primaire"; text: "Convertir et ouvrir"; icone: "external-link"; onClicked: v.convertir() }
                    Bouton { visible: v.item.path !== "" || v.item.url !== ""; genre: v.action ? "" : "primaire"; text: "Télécharger"; icone: "download"; onClicked: v.enregistrer() }
                    Bouton { visible: !!v.dansFichiers && v.item.path !== ""; text: "Ouvrir dans Fichiers"; icone: "folder-open"; onClicked: v.ouvrirDansFichiers() }
                }
            }
        }
    }
    Component {
        id: image
        Item {
            id: cadre
            clip: true
            readonly property string naturel: img.status === Image.Ready ? img.implicitWidth + " × " + img.implicitHeight : ""
            readonly property real echelle: img.implicitWidth > 0 ? Math.min(1, (width - 32) / img.implicitWidth, (height - 32) / img.implicitHeight) : 1
            MouseArea {
                anchors.fill: parent; cursorShape: v.zoom > 1 ? (pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor) : Qt.ArrowCursor
                property point depart; property point avant
                function dedans(m) { return Math.abs(m.x - cadre.width / 2 - v.dx) <= img.width * v.zoom / 2 && Math.abs(m.y - cadre.height / 2 - v.dy) <= img.height * v.zoom / 2 }
                onPressed: m => { depart = Qt.point(m.x, m.y); avant = Qt.point(v.dx, v.dy) }
                onPositionChanged: m => { if (v.zoom > 1) { v.dx = avant.x + m.x - depart.x; v.dy = avant.y + m.y - depart.y } }
                onReleased: m => {
                    const x = m.x - depart.x, y = m.y - depart.y
                    if (v.zoom > 1) return
                    if (Math.abs(x) > 60 && Math.abs(x) > Math.abs(y) && v.items.length > 1) v.aller(v.index + (x < 0 ? 1 : -1))
                    else if (y > 90 && y > Math.abs(x)) v.close()
                    else if (Math.abs(x) < 8 && Math.abs(y) < 8 && !dedans(m)) v.close()
                }
                onDoubleClicked: { if (v.zoom > 1) v.ajuster(); else v.agrandir(2.5) }
                onWheel: w => v.agrandir(w.angleDelta.y > 0 ? 1.2 : 1 / 1.2)
            }
            Image {
                id: img
                source: v.source; asynchronous: true; mipmap: true
                width: implicitWidth * cadre.echelle; height: implicitHeight * cadre.echelle
                x: (cadre.width - width) / 2 + v.dx; y: (cadre.height - height) / 2 + v.dy; scale: v.zoom
                onStatusChanged: if (status === Image.Error && v.source) v.rater("Image illisible.")
            }
        }
    }
    Component {
        id: media
        Item {
            Column {
                anchors.centerIn: parent; spacing: 16; width: Math.min(parent.width - 32, v.item.genre === "video" ? 1100 : 560)
                Icone { visible: v.item.genre === "audio"; nom: "music"; taille: 56; anchors.horizontalCenter: parent.horizontalCenter }
                Texte { visible: v.item.genre === "audio"; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: v.item.nom; font.weight: Font.DemiBold }
                // Chargé à la demande : sans QtMultimedia, le reste de la visionneuse marche quand même.
                Loader {
                    width: parent.width; height: item ? Math.min(item.implicitHeight, scene.height - 32) : 60; source: "Lecteur.qml"
                    onLoaded: { item.video = v.item.genre === "video"; item.titre = v.item.nom; item.source = v.source }
                }
            }
        }
    }
    Component {
        id: code
        VisionneuseCode { marge: 8; texte: v.texte; diff: v.item.genre === "diff" ? v.item.lignes || [] : null; ligne: v.item.ligne; retour: v.retour; cherche: champ.text }
    }
    Component {
        id: markdown
        VisionneuseMarkdown { source: v.texte; cherche: champ.text }
    }
}
