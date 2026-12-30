import QtQuick
import QtQuick.Layouts

// Lancer une commande sur une machine (web/calcul.js).
ColumnLayout {
    id: l
    property var page: null
    property var dossiers: []
    property string cible: ""
    property string quand: ""
    property string echec: ""
    property bool occupe: false
    spacing: 8

    Component.onCompleted: {
        const dernier = Api.memoire("ccs.project.last", null)
        if (dernier && !dernier.machine && dernier.cwd) dossier.text = dernier.cwd
        if (!pont.machine) page.api.appel("projects.list", {}, (r, e) => { if (!e) dossiers = (r.entries || []).filter(x => x.cwd && x.exists).map(x => x.cwd) })
    }
    Connections { target: l.page; function onMaisonChanged() { if (!dossier.text) dossier.text = l.page.maison } }
    readonly property var cibles: [["", "La moins chargée"], ...page.machines.filter(x => !x.local || x.online).map(x => [x.id, (x.name || x.id) + (x.online ? "" : " (hors ligne)")])]
    property string ciblesVues: ""
    onCiblesChanged: { const s = JSON.stringify(cibles); if (s !== ciblesVues) { ciblesVues = s; choixCible.elements = cibles || []; if (!page.machines.some(x => x.id === cible)) cible = "" } }

    function lancer() {
        if (occupe) return
        echec = ""
        const texte = commande.text.trim()
        let cwd = dossier.text.trim() || page.maison
        if (cwd.startsWith("~") && page.maison) cwd = page.maison + cwd.slice(1)
        if (!texte) { echec = "Écris la commande à lancer."; return }
        if (!cwd) { echec = "Indique le dossier."; return }
        const hm = heure.text.trim()
        if (quand === "heure" && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(hm)) { echec = "Choisis l'heure."; return }
        const params = { command: texte, cwd: cwd, when: quand === "heure" ? hm.padStart(5, "0") : quand }
        if (cible) params.machine = cible
        occupe = true
        page.api.appel("machines.start", params, (r, e) => {
            occupe = false
            if (e) { echec = e; return }
            commande.clear()
            fen.dire(params.when ? "Commande programmée." : "Commande lancée.")
            page.lireCalcul()
        })
    }

    Texte { text: "Commande"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
    Champ { id: commande; Layout.fillWidth: true; placeholderText: "flutter build apk"; font.family: Theme.mono; onAccepted: l.lancer(); Accessible.name: "Commande" }
    ReseauNote { text: "Une ligne de shell, lancée dans le dossier." }
    Texte { text: "Dossier"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Champ { id: dossier; Layout.fillWidth: true; placeholderText: "~/Work/mon-projet"; font.family: Theme.mono; onAccepted: l.lancer(); Accessible.name: "Dossier" }
        Bouton { visible: l.dossiers.length > 0; icone: "folder"; bulle: "Projets connus"; onClicked: fen.menu(l.dossiers.slice(0, 14).map(d => ({ label: Api.court(d), icone: "folder", run: () => { dossier.text = d } }))) }
    }
    Flow {
        Layout.fillWidth: true; spacing: 12
        Column { spacing: 4; Texte { text: "Machine"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            Choix {
                id: choixCible; implicitWidth: 260; valeur: l.cible
                onChoisi: v => { const x = l.page.machines.find(y => y.id === v); if (x && !x.online) { fen.dire("Cette machine est hors ligne.", "warning"); l.cible = ""; currentIndex = 0 } else l.cible = v }
            } }
        Column { spacing: 4; Texte { text: "Quand"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            Choix { implicitWidth: 180; elements: [["", "Maintenant"], ["nuit", "Cette nuit"], ["heure", "À une heure…"]]; valeur: l.quand; onChoisi: v => l.quand = v } }
        Column { visible: l.quand === "heure"; spacing: 4; Texte { text: "Heure"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            Champ { id: heure; width: 110; placeholderText: "HH:MM"; maximumLength: 5; onAccepted: l.lancer() } }
    }
    ReseauNote { visible: l.echec !== ""; text: l.echec; color: Theme.erreur }
    Bouton { genre: "primaire"; text: "Lancer"; enabled: !l.occupe; Layout.alignment: Qt.AlignRight; onClicked: l.lancer() }
}
