import QtQuick
import QtQuick.Layouts

// Une seule recherche sur toutes les machines : conversations, fichiers, tâches (search-all.js).
Page {
    id: p
    titre: "Recherche"
    property string requete: ""
    property int seq: 0
    property int seulement: 0                 // 0 tout, 1 conversations, 2 fichiers, 3 tâches
    property var etats: []                    // [{ id, name, etat: attente|ok|erreur|absente, texte }]
    property var reponses: ({})               // id → réponse
    property var saut: null
    readonly property var types: [["conversations", "Conversations", "messages"], ["files", "Fichiers", "file-text"], ["tasks", "Tâches", "list-checks"]]
    readonly property var etatsTache: ({ queued: "En attente", running: "En cours", waiting: "En attente", scheduled: "Programmée", sending: "En cours", done: "Finie", failed: "Échouée", cancelled: "Annulée", stopped: "Arrêtée" })
    readonly property var repondu: etats.filter(x => reponses[x.id] !== undefined)
    readonly property int enAttente: etats.filter(x => x.etat === "attente").length
    readonly property var partiels: repondu.filter(m => { const r = reponses[m.id]; return Object.keys(r.partial || {}).some(k => r.partial[k]) || (r.errors || []).length > 0 }).map(m => m.name)
    readonly property int affiches: types.reduce((n, t, i) => n + (seulement && seulement !== i + 1 ? 0 : total(t[0], reponses)), 0)

    function compte(r, k) { return k === "conversations" ? (r.conversations || []).reduce((n, c) => n + (c.hits || []).length, 0) : (r[k] || []).length }
    function total(k, rs) { return Object.keys(rs).reduce((n, id) => n + compte(rs[id], k), 0) }
    function noter(m, etat, texte) {
        const l = etats.slice(), i = l.findIndex(x => x.id === m.id), v = { id: m.id, name: m.name, etat: etat, texte: texte }
        if (i < 0) l.push(v); else l[i] = v
        etats = l
    }
    function interroger(m, n, q) {
        noter(m, "attente", "recherche…")
        Api.sur("", "machines.search", { query: q, machine: m.id }, (r, e) => {
            if (n !== seq) return
            if (e) { noter(m, "erreur", e); return }
            const c = types.reduce((s, t) => s + compte(r, t[0]), 0)
            const rs = Object.assign({}, reponses); rs[m.id] = r; reponses = rs
            noter(m, "ok", Api.s(c, "résultat") + (r.old ? " · conversations seules (CCS ancien)" : ""))
        })
    }
    // Les machines pas encore interrogées : le serveur, puis les autres dès que leur liste est connue.
    function diffuser() {
        if (requete.length < 2) return
        const toutes = [{ id: "", name: "Ce serveur", online: true }].concat(JSON.parse(pont.machines).filter(m => m.id && !m.local && !m.shared_by))
        for (const m of toutes) {
            if (etats.some(x => x.id === m.id)) continue
            const c = { id: m.id, name: m.name || m.id }
            if (!m.online) noter(c, "absente", "hors ligne")
            else if (m.id && !m.tunnel && !m.mesh_ip) noter(c, "absente", "sans SSH")
            else interroger(c, seq, requete)
        }
    }
    function lancer() {
        delai.stop()
        seq++; etats = []; reponses = ({}); requete = champ.text.trim()
        diffuser()
    }
    function extrait(h) {
        const s = String(h.excerpt || ""), ech = t => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        let out = "", a = 0
        for (const m of h.marks || []) {
            if (m[0] < a || m[1] <= m[0] || m[1] > s.length) continue
            out += ech(s.slice(a, m[0])) + "<span style='background-color:" + (Theme.sombre ? "#5c4a1f" : "#f8e3b0") + "'>" + ech(s.slice(m[0], m[1])) + "</span>"
            a = m[1]
        }
        return (out + ech(s.slice(a))).replace(/\s+/g, " ")
    }
    function ouvrirConversation(m, r, h) {
        fen.aller("sessions")
        pont.ouvrirSur(m, r.cwd || "", r.session_id, r.title || "", "{}")
        saut = h && h.msg_id ? { sid: r.session_id, uid: h.msg_id, essais: 0 } : null
    }
    function ouvrirFichier(m, h) {
        Api.retenir("ouvrir_fichier", { machine: m, root: h.root, rel: h.path, line: h.line || null })
        fen.aller("fichiers")
    }
    function fichiers(hits) {
        const g = [], cles = ({})
        for (const h of hits) { const k = h.root + "/" + h.path; if (cles[k] === undefined) { cles[k] = g.length; g.push([]) } g[cles[k]].push(h) }
        return g
    }
    // Cartes d'un type pour une machine : { titre, sous, ouvrir, lignes: [{ role, html, bulle, ouvrir }] }.
    function cartes(cle, m) {
        const hits = reponses[m.id][cle] || []
        if (cle === "conversations") return hits.map(r => ({ titre: r.title || "Sans titre", sous: [Api.court(r.cwd), Api.quand(r.updated_at)].filter(x => x).join(" · "),
            ouvrir: () => ouvrirConversation(m.id, r, (r.hits || [])[0]),
            lignes: (r.hits || []).map(h => ({ role: h.role === "user" ? "Vous" : "Claude", html: extrait(h), ouvrir: () => ouvrirConversation(m.id, r, h) })) }))
        if (cle === "files") return fichiers(hits).map(l => ({ titre: l[0].name, sous: Api.court(l[0].root + "/" + l[0].path),
            ouvrir: () => ouvrirFichier(m.id, l.find(h => h.line) || l[0]),
            lignes: l.filter(h => h.line).map(h => ({ role: "l. " + h.line, html: extrait(h), ouvrir: () => ouvrirFichier(m.id, h) })) }))
        return hits.map(t => ({ titre: t.title || "Tâche", sous: [(t.kind === "job" ? "travail " : "tâche ") + t.id, etatsTache[t.state] || t.state || "", t.at ? Api.quand(t.at) : "", Api.court(t.cwd)].filter(x => x).join(" · "),
            ouvrir: () => tache.montrer(m, t),
            lignes: t.excerpt ? [{ role: "", html: extrait(t), ouvrir: () => tache.montrer(m, t) }] : [] }))
    }

    Component.onCompleted: { pont.lireMachines(); champ.forceActiveFocus() }
    onVisibleChanged: if (visible) { champ.forceActiveFocus(); pont.lireMachines() }
    Connections { target: pont; function onMachinesChange() { if (!!pont && p.etats.length) p.diffuser() } }
    Connections { target: fen; function onRecherche(texte) { champ.text = texte; p.lancer() } }
    Timer { id: delai; interval: 500; onTriggered: p.lancer() }
    // Saut au message trouvé, dès que la conversation est ouverte.
    Timer {
        interval: 700; repeat: true; running: !!p.saut
        onTriggered: {
            const c = pont.montre()
            if (c && c.sessionId === p.saut.sid && typeof c.allerA === "function") { c.allerA(p.saut.uid); p.saut = null }
            else if (++p.saut.essais > 15) p.saut = null
        }
    }

    Champ { id: champ; Layout.fillWidth: true; implicitHeight: 48; placeholderText: "Chercher partout : conversations, fichiers, tâches"; onTextEdited: delai.restart(); onAccepted: p.lancer() }
    Onglets {
        noms: [["", "Tout"]].concat(p.types).map((t, i) => t[1] + (Object.keys(p.reponses).length ? " (" + (i ? p.total(t[0], p.reponses) : p.types.reduce((n, x) => n + p.total(x[0], p.reponses), 0)) + ")" : ""))
        index: p.seulement; onChoisi: i => p.seulement = i
    }
    Flow {
        visible: p.etats.length > 0; Layout.fillWidth: true; spacing: 8
        Repeater {
            model: p.etats
            delegate: Rectangle {
                required property var modelData
                width: Math.min(rang.implicitWidth + 24, p.width - 96); height: 30; radius: 15; color: "transparent"; border.width: 1; border.color: Theme.trait; clip: true
                Row {
                    id: rang
                    x: 12; height: parent.height; spacing: 8
                    Rectangle { width: 7; height: 7; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: modelData.etat === "ok" ? Theme.succes : modelData.etat === "erreur" ? Theme.erreur : modelData.etat === "attente" ? Theme.attente : Theme.traitFort }
                    Texte { anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Texte { anchors.verticalCenter: parent.verticalCenter; text: modelData.texte; font.pixelSize: 13; color: Theme.discret }
                }
            }
        }
    }
    Vide {
        visible: text !== ""
        text: {
            const n = []
            if (p.enAttente) n.push("Recherche en cours…")
            if (p.partiels.length) n.push("Résultats partiels (" + p.partiels.join(", ") + ") : précisez les mots.")
            return n.join(" ")
        }
    }
    Vide {
        visible: !p.requete
        text: "Tapez des mots : ils sont cherchés dans les conversations, les noms et le contenu des fichiers des projets, et les résultats des tâches, sur toutes vos machines. Les fichiers sensibles (.env, clés, jetons) ne sont jamais lus."
    }
    Vide { visible: p.requete.length === 1; text: "Tapez au moins deux lettres." }
    Vide {
        readonly property var serveur: p.etats.find(x => x.id === "")
        visible: p.requete.length >= 2 && !p.enAttente && p.affiches === 0
        text: serveur && serveur.etat === "erreur" && !p.repondu.length ? serveur.texte : p.partiels.length ? "Rien trouvé dans ce qui a pu être parcouru." : "Rien trouvé. Chaque mot doit être dans le même message ou la même ligne."
    }
    Repeater {
        model: p.types
        delegate: ColumnLayout {
            id: section
            required property var modelData
            required property int index
            Layout.fillWidth: true; spacing: 12
            visible: (!p.seulement || p.seulement === index + 1) && p.total(modelData[0], p.reponses) > 0
            Row {
                spacing: 8
                Icone { nom: section.modelData[2]; taille: 18; anchors.verticalCenter: parent.verticalCenter }
                Texte { text: section.modelData[1]; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
            }
            Repeater {
                model: section.visible ? p.repondu.filter(m => (p.reponses[m.id][section.modelData[0]] || []).length > 0) : []
                delegate: ColumnLayout {
                    id: groupe
                    required property var modelData
                    Layout.fillWidth: true; spacing: 8
                    Row {
                        spacing: 8
                        Icone { nom: groupe.modelData.id ? "monitor" : "cloud"; taille: 15; anchors.verticalCenter: parent.verticalCenter }
                        Texte { text: groupe.modelData.name; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; color: Theme.encre2 }
                    }
                    GridLayout {
                        Layout.fillWidth: true; columnSpacing: 12; rowSpacing: 12
                        columns: Math.max(1, Math.floor((p.width - 96) / 432))
                        Repeater {
                            model: p.cartes(section.modelData[0], groupe.modelData)
                            delegate: Rectangle {
                                id: carte
                                required property var modelData
                                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
                                implicitHeight: dedans.implicitHeight + 24; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait
                                Column {
                                    id: dedans
                                    x: 12; y: 12; width: parent.width - 24; spacing: 2
                                    Rectangle {
                                        width: parent.width; height: 48; radius: 8; color: th.hovered ? Theme.doux : "transparent"
                                        HoverHandler { id: th; cursorShape: Qt.PointingHandCursor }
                                        TapHandler { onTapped: carte.modelData.ouvrir() }
                                        Texte { x: 8; y: 5; width: parent.width - 16; text: carte.modelData.titre; font.weight: Font.DemiBold }
                                        Texte { x: 8; y: 27; width: parent.width - 16; text: carte.modelData.sous; font.pixelSize: 12; color: Theme.discret }
                                    }
                                    Repeater {
                                        model: carte.modelData.lignes
                                        delegate: Rectangle {
                                            id: ligne
                                            required property var modelData
                                            width: dedans.width; height: Math.max(30, ex.implicitHeight + 10); radius: 8; color: lh.hovered ? Theme.doux : "transparent"
                                            HoverHandler { id: lh; cursorShape: Qt.PointingHandCursor }
                                            TapHandler { onTapped: ligne.modelData.ouvrir() }
                                            Text { x: 8; y: 5; width: 58; text: ligne.modelData.role; color: Theme.encre; font.family: Theme.police; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight }
                                            Text { id: ex; x: ligne.modelData.role ? 70 : 8; y: 5; width: parent.width - x - 8; text: ligne.modelData.html; textFormat: Text.RichText; wrapMode: Text.Wrap; color: Theme.encre2; font.family: Theme.police; font.pixelSize: 13 }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Feuille {
        id: tache
        large: 860
        property var m: null
        property var t: null
        property var r: null
        property string journal: ""
        function montrer(machine, x) {
            m = machine; t = x; r = null; journal = "Chargement…"; titre = x.title || "Tâche"; open()
            Api.sur("", "machines.search_task", { machine: machine.id, kind: x.kind, id: x.id }, (v, e) => {
                if (t !== x) return
                if (e) { journal = e; return }
                r = v; journal = (v.lines || []).length ? v.lines.join("\n") : "Pas de journal pour cette tâche."
            })
        }
        Texte { Layout.fillWidth: true; color: Theme.discret; font.pixelSize: Theme.sm; text: tache.t ? [tache.m.name, p.etatsTache[tache.t.state] || tache.t.state || "", Api.court(tache.t.cwd)].filter(x => x).join(" · ") : "" }
        TextEdit { Layout.fillWidth: true; text: tache.journal; textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 12 }
        boutons: [
            Bouton { text: "Fermer"; onClicked: tache.close() },
            Bouton { visible: !!tache.r && !!tache.r.session_id; genre: "primaire"; text: "Ouvrir la conversation"; onClicked: { const v = tache.r, id = tache.m.id; tache.close(); p.ouvrirConversation(id, v, null) } }
        ]
    }
}
