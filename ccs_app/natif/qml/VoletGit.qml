import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Git du projet : changements, diff, index par fichier et par bloc, commit, fetch / pull / push, historique.
Flickable {
    id: g
    property string machine: ""
    property string dossier: ""
    property var st: null
    property var diffs: ({})                 // « côté:chemin » → diff, ou null pendant la lecture
    property var commits: null
    property bool plus: false
    property int vue: 0
    property bool occupe: false
    property string echec: ""
    readonly property var lettres: ({ M: "modifié", T: "type changé", A: "ajouté", D: "supprimé", R: "renommé", C: "copié", U: "en conflit", "?": "non suivi" })
    readonly property var groupes: !st || !st.repo ? [] : [
        { titre: "Indexés", cote: "staged", l: st.files.filter(f => f.staged !== "." && f.staged !== "?"), signe: f => f.staged, verbe: "Désindexer", tout: "Tout désindexer", m: "git.unstage" },
        { titre: "Modifiés", cote: "work", l: st.files.filter(f => f.unstaged !== "." && f.unstaged !== "?"), signe: f => f.unstaged, verbe: "Indexer", tout: "Tout indexer", m: "git.stage" },
        { titre: "Non suivis", cote: "work", l: st.files.filter(f => f.staged === "?"), signe: f => "?", verbe: "Indexer", tout: "Tout indexer", m: "git.stage" }].filter(x => x.l.length)
    contentHeight: c.implicitHeight + 40; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
    function git(m, p, suite) { Api.sur(machine, m, Object.assign({ cwd: dossier }, p || {}), suite) }
    function lire() { if (!dossier) return; const d = dossier; git("git.status", {}, (r, e) => { if (d !== dossier) return; if (e) { echec = e; return } st = r; for (const k of Object.keys(diffs)) diff(k); if (vue === 1) journal(true) }) }
    function faire(m, p, dit, suite) { if (occupe) return; occupe = true; echec = ""; git(m, p, (r, e) => { occupe = false; if (e) echec = e; else if (dit) fen.dire(dit); lire(); if (suite && !e) suite() }) }
    function diff(k) { const i = k.indexOf(":"); git("git.diff", { path: k.slice(i + 1), staged: k.slice(0, i) === "staged" }, (r, e) => { const v = Object.assign({}, diffs); if (e) { delete v[k]; echec = e } else v[k] = Object.assign({ hunks: [], empty: !r.diff, gros: r.too_big }, r.diff || {}); diffs = v }) }
    function basculer(k) { const v = Object.assign({}, diffs); if (v[k] !== undefined) { delete v[k]; diffs = v; return } v[k] = null; diffs = v; diff(k) }
    function journal(debut) { git("git.log", { skip: debut || !commits ? 0 : commits.length }, (r, e) => { if (e) { echec = e; return } commits = debut || !commits ? r.commits : [...commits, ...r.commits]; plus = r.more }) }
    function pousser(force) {
        const b = st.branch
        fen.confirmer(force ? { titre: "Push forcé ?", bouton: "Pousser de force", danger: true, corps: "Le dépôt distant sera écrasé par ta branche (avec garde-fou : refusé si quelqu'un a poussé entre-temps)." } : { titre: b.name ? "Pousser « " + b.name + " » ?" : "Pousser ?", bouton: "Pousser", corps: b.upstream ? b.ahead ? Api.s(b.ahead, "commit") + " vers " + b.upstream + "." : "Rien de nouveau à pousser." : "Le premier push crée la branche sur le dépôt distant." }, () => faire("git.push", { force: force }, force ? "Push forcé terminé." : "Push terminé."))
    }
    function valider() {
        const m = message.text; if (!m.trim()) { echec = "Écris le message du commit."; message.forceActiveFocus(); return }
        const go = () => faire("git.commit", { message: m, amend: amend.checked }, amend.checked ? "Commit modifié." : "Commit créé.", () => { message.clear(); amend.checked = false; commits = null })
        if (amend.checked) fen.confirmer({ titre: "Modifier le dernier commit ?", bouton: "Modifier", corps: "Son contenu et son message seront remplacés. Si tu l'as déjà poussé, il faudra un push forcé." }, go); else go()
    }
    onDossierChanged: if (dossier) { st = null; diffs = {}; commits = null; echec = ""; lire() }
    ColumnLayout {
        id: c
        x: 20; width: g.width - 40; spacing: 12
        RowLayout { visible: g.echec !== ""; Layout.fillWidth: true; Texte { text: g.echec; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Fermer"; onClicked: g.echec = "" } }
        Vide { visible: !g.st || !g.st.repo; text: !g.st ? "Lecture…" : "Ce dossier n'est pas un dépôt Git." }
        Flow {
            visible: !!(g.st && g.st.repo); Layout.fillWidth: true; spacing: 8
            Icone { nom: "git-branch"; taille: 18; height: 32; couleur: Theme.encre }
            Texte { height: 32; text: g.st && g.st.branch ? g.st.branch.name || "HEAD détachée" : ""; font.weight: Font.DemiBold; font.family: Theme.mono; font.pixelSize: 14 }
            Texte { height: 32; text: { const b = g.st && g.st.branch; return !b ? "" : b.upstream ? b.upstream + " · " + ([b.ahead ? "↑" + b.ahead : "", b.behind ? "↓" + b.behind : ""].filter(x => x).join(" ") || "à jour") : "pas de suivi distant" } font.pixelSize: 13; color: Theme.discret }
            Bouton { petit: true; text: "Fetch"; enabled: !g.occupe; onClicked: g.faire("git.fetch", {}, "Fetch terminé.") }
            Bouton { petit: true; text: g.st && g.st.branch && g.st.branch.behind ? "Pull ↓" + g.st.branch.behind : "Pull"; enabled: !g.occupe; onClicked: g.faire("git.pull", {}, "Pull terminé.") }
            Bouton { petit: true; text: g.st && g.st.branch && g.st.branch.ahead ? "Push ↑" + g.st.branch.ahead : "Push"; enabled: !g.occupe; onClicked: g.pousser(false) }
            Bouton { petit: true; genre: "plat"; text: "Push forcé…"; enabled: !g.occupe; onClicked: g.pousser(true) }
        }
        RowLayout { visible: !!(g.st && g.st.repo); Onglets { noms: ["Changements", "Historique"]; index: g.vue; onChoisi: i => { g.vue = i; if (i === 1 && !g.commits) g.journal(true) } } Bouton { petit: true; genre: "plat"; icone: "refresh"; text: "Actualiser"; onClicked: g.lire() } }
        Vide { visible: g.vue === 0 && !!(g.st && g.st.repo) && !g.st.files.length; text: "Rien à valider : le dossier est propre." }
        Repeater {
            model: g.vue === 0 ? g.groupes : []
            delegate: ColumnLayout {
                id: gr
                required property var modelData
                Layout.fillWidth: true; spacing: 4
                RowLayout { Layout.fillWidth: true; Texte { text: gr.modelData.titre + " (" + gr.modelData.l.length + ")"; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true } Bouton { petit: true; genre: "plat"; text: gr.modelData.tout; enabled: !g.occupe; onClicked: g.faire(gr.modelData.m, { paths: gr.modelData.l.map(f => f.path) }) } }
                Repeater {
                    model: gr.modelData.l
                    delegate: ColumnLayout {
                        id: fi
                        required property var modelData
                        readonly property string k: gr.modelData.cote + ":" + modelData.path
                        readonly property string signe: gr.modelData.signe(modelData)
                        readonly property var d: g.diffs[k]
                        Layout.fillWidth: true; spacing: 4
                        RowLayout {
                            Layout.fillWidth: true; spacing: 10
                            Texte { text: fi.signe; font.family: Theme.mono; font.weight: Font.Bold; font.pixelSize: 13; color: fi.signe === "D" || fi.signe === "U" ? Theme.erreur : fi.signe === "A" || fi.signe === "?" ? Theme.succes : Theme.attente; Layout.preferredWidth: 14; HoverHandler { id: sh } Bulle { visible: sh.hovered; text: g.lettres[fi.signe] || fi.signe } }
                            Texte { text: fi.modelData.path; font.family: Theme.mono; font.pixelSize: 13; elide: Text.ElideMiddle; Layout.fillWidth: true; HoverHandler { cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: g.basculer(fi.k) } }
                            Bouton { petit: true; text: gr.modelData.verbe; enabled: !g.occupe; onClicked: g.faire(gr.modelData.m, { paths: [fi.modelData.path] }) }
                        }
                        Vide { visible: fi.d !== undefined && (!fi.d || fi.d.gros || fi.d.binary || fi.d.empty || !fi.d.hunks.length); text: !fi.d ? "Lecture du diff…" : fi.d.gros ? "Fichier trop gros pour être montré." : fi.d.binary ? "Fichier binaire : pas de diff." : "Pas de différence à montrer." }
                        Repeater {
                            model: fi.d && !fi.d.gros && !fi.d.binary ? fi.d.hunks : []
                            delegate: Rectangle {
                                id: bl
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true; implicitHeight: bc.implicitHeight; radius: 8; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true
                                Column {
                                    id: bc
                                    width: parent.width
                                    RowLayout { width: parent.width; height: 34; Texte { text: bl.modelData.header; font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; leftPadding: 10; Layout.fillWidth: true } Bouton { petit: true; genre: "plat"; visible: fi.signe !== "?" && !fi.d.new_file && !fi.d.deleted; text: gr.modelData.cote === "staged" ? "Désindexer ce bloc" : "Indexer ce bloc"; enabled: !g.occupe; onClicked: g.faire("git.hunk", { path: fi.modelData.path, index: bl.index, header: bl.modelData.header, action: gr.modelData.cote === "staged" ? "unstage" : "stage" }) } }
                                    Repeater {
                                        model: bl.modelData.lines.slice(0, 400)
                                        delegate: Rectangle { required property var modelData; width: bc.width; height: 20; color: modelData.kind === "+" ? Theme.teinte(Theme.succes, 0.14) : modelData.kind === "-" ? Theme.teinte(Theme.erreur, 0.14) : "transparent"; Texte { x: 8; width: 80; height: 20; text: String(modelData.old_no ?? "").padStart(4) + " " + String(modelData.new_no ?? "").padStart(4); font.family: Theme.mono; font.pixelSize: 11; color: Theme.discret } Texte { x: 84; width: parent.width - 90; height: 20; text: (modelData.kind === " " ? "  " : modelData.kind + " ") + modelData.text.replace(/\t/g, "    "); font.family: Theme.mono; font.pixelSize: 12 } }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        ColumnLayout {
            visible: g.vue === 0 && !!(g.st && g.st.repo); Layout.fillWidth: true; spacing: 8
            ZoneTexte { id: message; Layout.fillWidth: true; Layout.preferredHeight: 96; placeholderText: "Message du commit" }
            Flow {
                Layout.fillWidth: true; spacing: 10
                Interrupteur { id: amend; height: 32; onToggled: if (checked && !message.text.trim() && g.st.last_message) message.text = g.st.last_message }
                Texte { height: 32; text: "Modifier le dernier commit (amend)"; font.pixelSize: 13 }
                Bouton { petit: true; genre: "plat"; visible: !!(g.st && g.st.proposed); text: "Message proposé"; onClicked: message.text = g.st.proposed }
                Bouton { petit: true; genre: "primaire"; text: "Commit"; enabled: !g.occupe && (amend.checked || g.groupes.some(x => x.cote === "staged")); onClicked: g.valider() }
            }
        }
        Repeater { model: g.vue === 1 ? g.commits || [] : []; delegate: ColumnLayout { required property var modelData; Layout.fillWidth: true; spacing: 2; Texte { text: modelData.subject; font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true } Texte { text: modelData.short + " · " + modelData.author + " · " + Api.quand(modelData.time); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true } } }
        Vide { visible: g.vue === 1 && (!g.commits || !g.commits.length); text: g.commits ? "Aucun commit pour l'instant." : "Lecture…" }
        Bouton { visible: g.vue === 1 && g.plus; petit: true; text: "Plus de commits"; onClicked: g.journal(false) }
    }
}
