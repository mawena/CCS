import QtQuick
import QtQuick.Layouts

// Tâches de nuit (pages-tasks.js) : liste par état, journal, nouvelle tâche, reprise, annulation.
ComptesCarte {
    id: c
    property string accueil: ""
    property var toutes: null
    property string echec: ""
    property string filtre: ""
    ComptesOutils { id: o }
    readonly property var etats: ({ queued: "En attente", running: "En cours", waiting: "À reprendre (limite atteinte)", done: "Finie", failed: "Échouée", cancelled: "Annulée" })
    readonly property var vives: ["queued", "running", "waiting"]
    readonly property var filtres: [["actives", "À venir", vives], ["done", "Finies", ["done"]], ["failed", "Échouées", ["failed"]], ["cancelled", "Annulées", ["cancelled"]]]
    readonly property var droits: [["lecture", "Lecture seule", "Claude lit et analyse ; tout ce qui demande une permission est refusé."],
        ["modifications", "Modifications des fichiers", "Claude modifie les fichiers du dossier sans demander ; le reste est refusé."],
        ["tout", "Tout (aucune vérification)", "Attention : Claude peut tout faire sans rien demander, y compris supprimer."]]
    readonly property var jours: ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
    readonly property var vues: {
        const f = filtres.find(x => x[0] === (filtre || "actives"))
        return (toutes || []).filter(t => f[2].includes(t.state)).reverse()
    }

    function genre(s) { return s === "done" ? "done" : s === "failed" ? "failed" : s === "waiting" ? "waiting" : "" }
    function repetition(r) { return !r ? "" : r === "daily" ? "chaque jour" : r.map(d => jours[d]).join(", ") }
    function quandTexte(t) { return t.when === "quota" ? "dès qu'il y a du quota" : t.when === "nuit" ? "cette nuit" : t.repeat ? repetition(t.repeat) + " à " + t.when : "à " + t.when }
    function dernier(t) {
        const l = t.extra && t.extra.last_run
        if (!l || !etats[l.state]) return ""
        return "dernier passage : " + etats[l.state] + (l.finished ? " " + o.depuis(l.finished) : "") + (l.state === "failed" && l.error ? " (" + String(l.error).slice(0, 60) + ")" : "")
    }
    function sous(t) {
        const p = [etats[t.state] || t.state]
        if (t.repeat) p.push(quandTexte(t))
        if (t.state === "queued" || t.state === "waiting") { if (t.note || !t.repeat) p.push(t.note || quandTexte(t)) }
        else if (t.error) p.push(t.error)
        else if (t.finished) p.push(o.depuis(t.finished))
        const d = dernier(t); if (d) p.push(d)
        p.push(Api.court(t.cwd))
        return p.join(" · ")
    }
    function premiere(m) { return String(m || "").split("\n")[0].slice(0, 120) }
    function session(t) { return t.session_id || (t.extra && t.extra.last_run && t.extra.last_run.session_id) || "" }
    function lire() {
        Api.appel("tasks.list", {}, (v, e) => {
            echec = e
            if (e) return
            toutes = v.tasks || []
            if (!filtre) { const f = filtres.find(x => toutes.some(t => x[2].includes(t.state))); filtre = f ? f[0] : "actives" }
        })
    }
    Timer { interval: 15000; repeat: true; running: c.visible && !!pont && pont.etat === "pret" && !!c.toutes && c.toutes.some(t => c.vives.includes(t.state)); onTriggered: c.lire() }

    RowLayout { Layout.fillWidth: true; Texte { text: "Tâches de nuit"; font.weight: Font.DemiBold; Layout.fillWidth: true } Bouton { petit: true; genre: "primaire"; text: "Nouvelle tâche"; onClicked: nouvelle.ouvrir() } }
    Onglets {
        noms: c.filtres.map(f => f[1] + " (" + (c.toutes || []).filter(t => f[2].includes(t.state)).length + ")")
        index: Math.max(0, c.filtres.findIndex(f => f[0] === c.filtre))
        onChoisi: i => c.filtre = c.filtres[i][0]
    }
    ComptesEtat { visible: c.echec !== ""; texte: c.echec; erreur: true; onReessayer: c.lire() }
    ComptesNote { visible: !c.toutes && !c.echec; text: "Chargement…" }
    ComptesEtat {
        visible: !!c.toutes && !c.vues.length && !c.echec
        texte: c.toutes && c.toutes.length ? "Rien dans cette catégorie." : "Aucune tâche pour l'instant."
        Bouton { visible: !!c.toutes && !c.toutes.length; petit: true; text: "Créer une tâche"; onClicked: nouvelle.ouvrir() }
    }
    Repeater {
        model: c.vues
        delegate: Rectangle {
            id: ligne
            required property var modelData
            Layout.fillWidth: true; implicitHeight: rl.implicitHeight + 16; radius: 8; color: s.hovered ? Theme.surface2 : "transparent"; border.width: 1; border.color: Theme.trait
            HoverHandler { id: s; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: detail.voir(ligne.modelData.id) }
            RowLayout {
                id: rl
                x: 12; y: 8; width: parent.width - 24; spacing: 10
                ColumnLayout {
                    spacing: 2; Layout.fillWidth: true
                    Texte { text: c.premiere(ligne.modelData.message); font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    ComptesNote { text: c.sous(ligne.modelData) }
                }
                ComptesPilule { texte: c.etats[ligne.modelData.state] || ligne.modelData.state; genre: c.genre(ligne.modelData.state) }
            }
        }
    }

    // ---- détail et journal ---------------------------------------------------------------
    Feuille {
        id: detail
        property string numero: ""
        property var t: null
        property var j: null
        property string echec: ""
        titre: t ? c.premiere(t.message) : "Tâche"; large: 760
        function voir(id) { numero = id; t = null; j = null; echec = ""; open(); lire() }
        function lire() {
            const n = numero
            Api.appel("tasks.log", { id: n }, (v, e) => {
                if (n !== numero || !visible) return
                if (e) { echec = e; if (/introuvable|inconnue/i.test(e)) c.lire(); return }
                const bas = defil.contentY >= defil.contentHeight - defil.height - 24
                echec = ""; t = v.task; j = v
                if (bas) Qt.callLater(() => defil.contentY = Math.max(0, defil.contentHeight - defil.height))
            })
        }
        function reprendre() { const x = t; close(); pont.ouvrir(x.cwd, c.session(x), "", "{}") }
        function annuler() {
            const x = t
            fen.confirmer({ titre: "Annuler cette tâche ?", corps: x.state === "running" ? "Claude est en train de la faire : il sera arrêté." : "Elle ne sera pas lancée.", bouton: "Annuler la tâche", danger: true },
                () => Api.appel("tasks.cancel", { id: x.id }, (v, e) => { fen.dire(e || "Tâche annulée.", e ? "error" : "info"); if (!e) { detail.close(); c.lire() } }))
        }
        function supprimer() {
            const x = t
            fen.confirmer({ titre: "Supprimer cette tâche ?", corps: "Son journal sera supprimé aussi.", bouton: "Supprimer", danger: true },
                () => Api.appel("tasks.remove", { id: x.id }, (v, e) => { fen.dire(e || "Tâche supprimée.", e ? "error" : "info"); if (!e) { detail.close(); c.lire() } }))
        }
        Timer { interval: 3000; repeat: true; running: detail.opened && !!detail.t && c.vives.includes(detail.t.state); onTriggered: detail.lire() }
        ComptesNote { visible: !!detail.t; text: detail.t ? c.sous(detail.t) + (detail.j && detail.j.summary ? " · " + detail.j.summary : "") : "" }
        ComptesNote { visible: !!detail.t; text: { const t = detail.t; if (!t) return ""; const d = c.droits.find(x => x[0] === t.rights); return (d ? d[1] : t.rights) + (t.model ? " · " + t.model : "") } }
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 320; radius: 8; color: Theme.surface2
            Flickable {
                id: defil
                anchors { fill: parent; margins: 10 } clip: true; contentHeight: journal.implicitHeight; boundsBehavior: Flickable.StopAtBounds
                TextEdit {
                    id: journal
                    width: defil.width; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 12
                    text: detail.echec ? detail.echec : !detail.j ? "Chargement…" : (detail.j.truncated ? "… (début du journal omis)\n" : "") + (detail.j.lines.length ? detail.j.lines.join("\n") : "Pas encore de journal.")
                }
            }
        }
        boutons: [
            Bouton { visible: !!detail.t && c.session(detail.t) !== ""; genre: "primaire"; text: "Reprendre"; onClicked: detail.reprendre() },
            Bouton { visible: !!detail.t && c.vives.includes(detail.t.state); genre: "danger"; text: "Annuler la tâche"; onClicked: detail.annuler() },
            Bouton { visible: !!detail.t && !c.vives.includes(detail.t.state); genre: "danger"; text: "Supprimer"; onClicked: detail.supprimer() },
            Bouton { text: "Fermer"; onClicked: detail.close() }]
    }

    // ---- nouvelle tâche -------------------------------------------------------------------
    Feuille {
        id: nouvelle
        property var projets: []
        property string erreur: ""
        property string quandVal: "quota"
        property string repeter: ""
        property var choisis: [false, false, false, false, false, false, false]
        property string droit: "modifications"
        property string modele: ""
        property bool envoi: false
        property bool garde: false          // message gardé après « Continuer »
        titre: "Nouvelle tâche"; large: 620
        function ouvrir() {
            if (!garde) { dossier.text = c.accueil; message.clear(); quandVal = "quota"; repeter = ""; heure.text = ""; choisis = [false, false, false, false, false, false, false]; droit = "modifications"; modele = "" }
            garde = false; erreur = ""; open(); message.zone.forceActiveFocus()
            Api.appel("projects.list", {}, (r, e) => { if (!e) projets = (r.entries || []).filter(x => x.cwd && x.exists).map(x => x.cwd) })
        }
        // du texte tapé ne part pas sans confirmation (bouton Annuler, Échap, croix)
        onClosed: if (!envoi && !garde && message.text.trim()) {
            garde = true
            fen.choisir({ titre: "Abandonner cette tâche ? Le message tapé sera perdu.", choix: [{ value: "continuer", label: "Continuer", primaire: true }, { value: "abandonner", label: "Abandonner", danger: true }] },
                v => { if (v === "continuer") nouvelle.ouvrir(); else { nouvelle.garde = false; message.clear() } })
        }
        function ajouter() {
            erreur = ""
            let cwd = dossier.text.trim()
            if (cwd.startsWith("~") && c.accueil) cwd = c.accueil + cwd.slice(1)
            if (!cwd) { erreur = "Indique le dossier du projet."; return }
            if (!message.text.trim()) { erreur = "Écris ce que Claude doit faire."; return }
            const h = heure.text.trim()
            if (quandVal === "heure" && !/^([01]\d|2[0-3]):[0-5]\d$/.test(h)) { erreur = "Choisis l'heure."; return }
            let rep = null
            if (quandVal === "heure" && repeter === "daily") rep = "daily"
            else if (quandVal === "heure" && repeter === "days") {
                rep = choisis.map((v, i) => v ? i : -1).filter(i => i >= 0)
                if (!rep.length) { erreur = "Choisis au moins un jour."; return }
            }
            envoi = true
            Api.appel("tasks.add", { cwd: cwd, message: message.text, rights: droit, model: modele || null, when: quandVal === "heure" ? h : quandVal, repeat: rep }, (v, e) => {
                if (e) { envoi = false; erreur = e; return }
                close(); envoi = false; message.clear(); fen.dire("Tâche ajoutée."); c.filtre = "actives"; c.lire()
            })
        }
        Texte { text: "Dossier du projet"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        Champ { id: dossier; Layout.fillWidth: true; placeholderText: "~/Work/mon-projet" }
        Flow {
            visible: dossier.activeFocus; Layout.fillWidth: true; spacing: 6
            Repeater {
                model: nouvelle.projets.filter(p => p !== dossier.text && p.toLowerCase().includes(dossier.text === c.accueil ? "" : dossier.text.trim().toLowerCase())).slice(0, 6)
                delegate: Bouton { required property var modelData; petit: true; focusPolicy: Qt.NoFocus; text: Api.court(modelData); onClicked: dossier.text = modelData }
            }
        }
        Texte { text: "Message"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        ZoneTexte { id: message; Layout.fillWidth: true; Layout.preferredHeight: 110; placeholderText: "Ce que Claude doit faire…" }
        Texte { text: "Quand"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Choix { Layout.fillWidth: true; elements: [["quota", "Dès qu'il y a du quota"], ["nuit", "Cette nuit (meilleur créneau)"], ["heure", "À une heure précise…"]]; valeur: nouvelle.quandVal; onChoisi: v => nouvelle.quandVal = v }
            Champ { id: heure; visible: nouvelle.quandVal === "heure"; implicitWidth: 100; placeholderText: "HH:MM"; Accessible.name: "Heure" }
        }
        Texte { visible: nouvelle.quandVal === "heure"; text: "Répétition"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        Choix { visible: nouvelle.quandVal === "heure"; Layout.fillWidth: true; elements: [["", "Une fois"], ["daily", "Chaque jour"], ["days", "Certains jours…"]]; valeur: nouvelle.repeter; onChoisi: v => nouvelle.repeter = v }
        Row {
            visible: nouvelle.quandVal === "heure" && nouvelle.repeter === "days"; spacing: 6
            Repeater {
                model: 7
                delegate: Bouton { required property int index; petit: true; text: c.jours[index]; genre: nouvelle.choisis[index] ? "primaire" : ""
                    onClicked: { const v = nouvelle.choisis.slice(); v[index] = !v[index]; nouvelle.choisis = v } }
            }
        }
        Texte { text: "Droits"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        Choix { Layout.fillWidth: true; elements: c.droits.map(d => [d[0], d[1]]); valeur: nouvelle.droit; onChoisi: v => nouvelle.droit = v }
        ComptesNote { text: c.droits.find(d => d[0] === nouvelle.droit)[2]; color: nouvelle.droit === "tout" ? Theme.erreur : Theme.discret }
        Texte { text: "Modèle"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        Choix { Layout.fillWidth: true; elements: [["", "Modèle par défaut"], ["opus", "Opus"], ["sonnet", "Sonnet"], ["haiku", "Haiku"], ["fable", "Fable"]]; valeur: nouvelle.modele; onChoisi: v => nouvelle.modele = v }
        ComptesNote { visible: nouvelle.erreur !== ""; text: nouvelle.erreur; color: Theme.erreur }
        boutons: [ Bouton { text: "Annuler"; onClicked: nouvelle.close() }, Bouton { genre: "primaire"; text: "Ajouter"; enabled: !nouvelle.envoi; onClicked: nouvelle.ajouter() } ]
    }
}
