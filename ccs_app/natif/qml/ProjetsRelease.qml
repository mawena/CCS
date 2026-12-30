import QtQuick
import QtQuick.Layouts

// Feuille de publication : plan à blanc, puis release suivie en direct. Rien ne part sans « Lancer ».
Feuille {
    id: f
    property var projet: ({ nom: "", chemin: "", tag: "" })
    property var plan: null
    property var etapes: []
    property int actif: -1
    property bool rate: false
    property bool tout: false
    property string id_: ""
    property int lu: 0
    property int numero: 0
    property string etat: ""              // « » avant lancement, « en cours », « fini », « echec »
    property string message: ""
    property string alerteTexte: ""
    property var alertes: []
    property bool bloque: true
    property bool planEnCours: false
    property string resultat: ""
    signal fini()
    titre: "Publier " + projet.nom; large: 640

    function remettre() { numero++; plan = null; etapes = []; actif = -1; rate = false; tout = false; id_ = ""; lu = 0; etat = ""; message = ""; alertes = []; bloque = true; planEnCours = false; resultat = ""; journal.clear() }
    function ouvrir(p) { projet = p; remettre(); version.text = ""; open(); charger() }
    function reprendre(s) {
        projet = { nom: String(s.chemin).split("/").pop(), chemin: s.chemin, tag: "" }
        remettre(); version.text = ""; open(); plan = { etapes: [] }; suivre(s.id)
    }
    function charger() {
        const n = ++numero
        planEnCours = true; bloque = true; message = ""
        Api.appel("projets.release", { chemin: projet.chemin, sec: true, version: version.text.trim() }, (r, e) => {
            if (n !== numero || !visible) return
            planEnCours = false
            if (e) { message = e || "Plan impossible."; return }
            plan = r
            if (!version.text.trim() || r.version) version.text = r.version || version.text
            etapes = r.etapes || []
            alertes = (r.journal || []).filter(l => l.startsWith("Attention")).map(l => l.replace(/^Attention : /, ""))
            message = r.erreur || ""
            resultat = !r.erreur && !alertes.length ? "rien" : ""
            bloque = !!r.erreur || alertes.length > 0
        })
    }
    function lancer() {
        bloque = true
        Api.appel("projets.release", { chemin: projet.chemin, version: version.text.trim() }, (r, e) => {
            if (e) { bloque = false; message = e || "Lancement impossible."; return }
            suivre(r.id)
        })
    }
    function suivre(id) {
        id_ = id; lu = 0; actif = -1; etat = "en cours"; message = ""; alertes = []; resultat = ""
        Api.retenir("release_en_cours", { id: id, chemin: projet.chemin })
        tour()
    }
    function tour() {
        const n = numero, id = id_
        Api.appel("projets.release", { id: id, offset: lu }, (r, e) => {
            if (n !== numero || id !== id_ || !visible) return
            if (e) { message = e || "Suivi impossible."; etat = "echec"; return }
            lu = r.offset
            for (const l of r.lignes) { journal.append(l); if (l.startsWith("== ")) actif++ }
            if (r.lignes.length) Qt.callLater(() => defil.contentY = Math.max(0, defil.contentHeight - defil.height))
            rate = r.etat === "echec"; tout = r.etat === "fini"
            if (r.etat === "en cours") { suite.restart(); return }
            Api.retenir("release_en_cours", null)
            etat = r.etat
            if (r.etat === "fini") resultat = "Release " + r.version + " publiée."; else message = r.erreur || "La release s'est arrêtée : voir le journal."
            fen.dire(r.etat === "fini" ? projet.nom + " " + r.version + " publié." : "Release de " + projet.nom + " arrêtée.", r.etat === "fini" ? "info" : "error")
            f.fini()
        })
    }
    Timer { id: suite; interval: 1200; onTriggered: if (f.visible) f.tour() }

    ComptesNote { text: "Dernier tag : " + (f.projet.tag || "aucun") + ". Version proposée d'après le CHANGELOG, modifiable." }
    RowLayout {
        spacing: 10
        Texte { text: "Version"; font.pixelSize: Theme.sm }
        Champ { id: version; implicitWidth: 150; implicitHeight: 36; font.family: Theme.mono; enabled: f.etat === ""; Accessible.name: "Version"; onEditingFinished: if (f.etat === "" && f.plan && text.trim() !== (f.plan.version || "")) f.charger() }
    }
    ComptesNote { visible: f.planEnCours; text: "Plan à blanc…" }
    ComptesNote { visible: f.message !== ""; text: f.message; color: Theme.erreur }
    Bouton { visible: f.message !== "" && !f.plan && f.etat === ""; petit: true; text: "Réessayer"; onClicked: f.charger() }
    Repeater {
        model: f.alertes
        delegate: RowLayout {
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            Icone { nom: "triangle-alert"; taille: 15; couleur: Theme.attente; Layout.alignment: Qt.AlignTop }
            ComptesNote { text: modelData; color: Theme.encre }
        }
    }
    ComptesNote { visible: f.resultat === "rien"; text: "Rien ne bloque : arbre propre, sur develop." }
    ComptesNote { visible: f.resultat !== "" && f.resultat !== "rien"; text: f.resultat; color: Theme.succes }
    Repeater {
        model: f.etapes
        delegate: RowLayout {
            id: e
            required property var modelData
            required property int index
            readonly property string k: f.tout || index < Math.min(f.actif, f.etapes.length - 1) ? "ok" : index === Math.min(f.actif, f.etapes.length - 1) && f.etat !== "" ? (f.rate ? "echec" : "cours") : "attente"
            Layout.fillWidth: true; spacing: 8
            Icone { nom: ({ ok: "circle-check", echec: "circle-x", cours: "circle-play", attente: "circle-dot" })[e.k]; taille: 16; couleur: e.k === "ok" ? Theme.succes : e.k === "echec" ? Theme.erreur : e.k === "cours" ? Theme.encre : Theme.discret }
            Texte { text: e.modelData.titre; font.pixelSize: Theme.sm; color: e.k === "attente" ? Theme.discret : Theme.encre; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        }
    }
    Rectangle {
        visible: f.etat !== ""; Layout.fillWidth: true; implicitHeight: 240; radius: 8; color: Theme.surface2
        Flickable {
            id: defil
            anchors { fill: parent; margins: 10 } clip: true; contentHeight: journal.implicitHeight; boundsBehavior: Flickable.StopAtBounds
            TextEdit { id: journal; width: defil.width; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; textFormat: TextEdit.PlainText; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 12; Accessible.name: "Journal de la release" }
        }
    }
    boutons: [
        Bouton { text: "Fermer"; onClicked: f.close() },
        Bouton { visible: f.etat === ""; genre: "primaire"; text: "Lancer la release"; enabled: !f.bloque; onClicked: f.lancer() }]
}
