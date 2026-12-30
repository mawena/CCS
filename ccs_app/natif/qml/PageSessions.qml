import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Sessions : « En cours », toutes les machines en arbre, onglets de plusieurs machines côte à côte,
// vue partagée et écran Projet. Même organisation que le web (sessions.js).
Item {
    id: atelier
    property var courant: null
    property var paire: null                 // [gauche, droite] : vue partagée
    property real part: Number(pont.pref("partage", "0.5")) || 0.5
    property string projet: ""
    property string projetMachine: ""
    property bool importants: false
    property bool liste: true
    property int largeurListe: Number(pont.pref("listeLargeur", "330")) || 330
    property string tri: pont.pref("tri", "manuel")
    property var rang: Api.memoire("ordre", [])
    property var archives: Api.memoire("archives", [])
    property var deplies: Api.memoire("arbre", {})
    property bool archivesOuvertes: false
    property var depenses: ({})
    property int coup: 0                     // un chat a changé : tri et états relus
    readonly property var machines: JSON.parse(pont.machines)
    readonly property bool arbre: machines.length > 1
    readonly property bool etroit: width < 780
    readonly property var tous: { coup; return ranger(pont.discussions) }
    readonly property var onglets: tous.filter(c => !archive(c) || c === courant)
    readonly property var etats: ({ permission: 0, busy: 1, starting: 2, idle: 3, suspended: 4, term: 5, stopped: 6 })
    onEtroitChanged: liste = !etroit

    // ---- ordre, archives -------------------------------------------------------------------
    function cles(c) { return c.sessionId ? [c.sessionId, c.cle] : [c.cle] }
    function infos(c) { return JSON.parse(c.infosTexte) }
    function archive(c) { return cles(c).some(k => archives.includes(k)) }
    function archiver(c, oui) {
        const k = cles(c), reste = archives.filter(x => !k.includes(x)); archives = (oui ? [...reste, ...k] : reste).slice(-200); Api.retenir("archives", archives)
        if (oui) { if (paire && paire.includes(c)) paire = null; if (courant === c) montrer(onglets.filter(x => x !== c)[0] || null); fen.dire("Session archivée : elle reste ouverte, dans « Archivées ».", "info", { label: "Annuler", run: () => archiver(c, false) }) }
    }
    function ranger(l) {
        const ouverture = new Map(l.map((c, i) => [c, i])), lien = (a, b) => ouverture.get(a) - ouverture.get(b), nom = (a, b) => a.localeCompare(b, "fr", { numeric: true })
        const place = c => { const p = cles(c).map(k => rang.indexOf(k)).filter(i => i >= 0); return p.length ? Math.min(...p) : 1e9 }
        const par = { nom: (a, b) => nom(a.titre, b.titre) || lien(a, b), projet: (a, b) => nom(Api.base(a.cwd), Api.base(b.cwd)) || nom(a.titre, b.titre) || lien(a, b), etat: (a, b) => (etats[a.etat] ?? 9) - (etats[b.etat] ?? 9) || lien(a, b), recent: (a, b) => b.activite - a.activite || lien(a, b), manuel: (a, b) => place(a) - place(b) || lien(a, b) }
        const t = [...l].sort(par[tri] || par.manuel), epingle = c => !!infos(c).pinned
        return [...t.filter(epingle), ...t.filter(c => !epingle(c))]
    }
    function deplacer(c, cible, apres) {
        const l = tous.filter(x => x !== c), i = l.indexOf(cible); if (i < 0) return; l.splice(i + (apres ? 1 : 0), 0, c); garderOrdre(l)
    }
    function decaler(c, d) { const l = [...tous], i = l.indexOf(c), j = i + d; if (i < 0 || j < 0 || j >= l.length) return; l.splice(i, 1); l.splice(j, 0, c); garderOrdre(l) }
    function garderOrdre(l) { const k = l.reduce((t, c) => t.concat(cles(c)), []); rang = [...k, ...rang.filter(x => !k.includes(x))].slice(0, 400); Api.retenir("ordre", rang); trier("manuel") }
    function trier(v) { tri = v; pont.garder("tri", v) }

    // ---- affichage -------------------------------------------------------------------------
    function montrer(c) {
        projet = ""
        if (c && archive(c)) archiver(c, false)
        if (paire && c && !paire.includes(c)) { const p = [...paire]; p[Math.max(0, p.indexOf(courant))] = c; paire = p[0] === p[1] ? null : p }
        courant = c; if (c) pont.suivre(c)
        Qt.callLater(() => { rafraichir(); const i = vusOnglets.indexOf(c); if (i >= 0) barre.positionViewAtIndex(i, ListView.Contain) })
    }
    function aCote(c) { const m = c && c !== courant ? c : onglets.filter(x => x !== courant)[0]; if (!courant || !m) return; pont.suivre(m); paire = [courant, m] }
    function partager() { if (paire) paire = null; else aCote(null) }
    function voisin(d) { const l = onglets; if (l.length < 2) return; const i = l.indexOf(courant); montrer(l[((i < 0 ? 0 : i + d) + l.length) % l.length]) }
    function deposer(c, zone) {
        if (paire) { const i = zone === "a" ? 0 : 1, p = [...paire]; if (p[1 - i] === c) p.reverse(); else p[i] = c; paire = p }
        else if (zone !== "c" && courant) { const m = c === courant ? onglets.filter(x => x !== c)[0] : courant; if (m) { pont.suivre(m); paire = zone === "a" ? [c, m] : [m, c] } }
        courant = c; pont.suivre(c); projet = ""
    }
    function ouvrirProjet(machine, cwd) { projetMachine = machine; projet = cwd }
    function fermer(c) {
        const nom = "« " + c.titre + " »"
        fen.confirmer(c.genre === "term" ? { titre: "Fermer le terminal " + nom + " ?", corps: "Ce qui y tourne est arrêté.", bouton: "Fermer", danger: true } : { titre: "Fermer le chat " + nom + " ?", corps: "Claude s'arrête. La conversation reste dans l'historique : tu pourras la rouvrir.", bouton: "Fermer le chat", danger: true }, () => pont.fermer(c))
    }
    function fermerAutres(c) {
        const l = tous.filter(x => x !== c); if (!l.length) return
        fen.confirmer({ titre: "Fermer " + (l.length > 1 ? "les " + l.length + " autres onglets" : "l'autre onglet") + " ?", corps: "Claude s'arrête dans ces chats (leurs conversations restent dans l'historique) ; ce qui tourne dans ces terminaux est arrêté.", bouton: "Fermer", danger: true }, () => { montrer(c); for (const x of l) pont.fermer(x) })
    }
    function marquer(c, m) { Api.sur(c.machine, "conversations.mark", Object.assign({ session_id: c.sessionId }, m), (r, e) => { if (e) return fen.dire(e, "error"); pont.synchroniser(); fen.relireListes() }) }
    function renommer(c) {
        if (c.genre === "term") return fen.demander({ titre: "Renommer le terminal", valeur: c.titre, bouton: "Renommer", max: 80 }, v => c.renommer(v))
        if (!c.sessionId || !c.chemin) return fen.dire("Cette conversation n'a pas encore commencé : envoie d'abord un message.", "error")
        fen.renommerConversation(c.machine, { session_id: c.sessionId, path: c.chemin, title: c.titre })
    }
    function menu(c) {
        const i = infos(c), term = c.genre === "term", at = tous.indexOf(c)
        fen.menu([{ label: "Renommer…", icone: "pencil", run: () => renommer(c) }, null,
            ...(term ? [] : [{ label: i.pinned ? "Désépingler" : "Épingler en haut", icone: "pin", disabled: !c.sessionId, run: () => marquer(c, { pinned: !i.pinned }) }, { label: i.important ? "Ne plus marquer importante" : "Marquer importante", icone: "star", disabled: !c.sessionId, run: () => marquer(c, { important: !i.important }) }, null]),
            { label: "Ouvrir à côté", icone: "columns", disabled: !courant || c === courant, run: () => aCote(c) }, { label: "Fermer la vue partagée", icone: "square", disabled: !paire, run: () => paire = null }, null,
            { label: "Monter", icone: "arrow-up", disabled: at <= 0, run: () => decaler(c, -1) }, { label: "Descendre", icone: "arrow-down", disabled: at >= tous.length - 1, run: () => decaler(c, 1) },
            { label: archive(c) ? "Désarchiver" : "Archiver l'onglet", icone: "archive", run: () => archiver(c, !archive(c)) }, null,
            { label: "Nouveau chat dans ce projet", icone: "plus", disabled: !c.cwd, run: () => fen.nouvelle(c.cwd, "", c.machine) }, { label: "Terminal dans ce projet", icone: "terminal", disabled: !c.cwd, run: () => pont.ouvrirTerminal(c.machine, c.cwd, "", "") },
            { label: "Ouvrir le projet", icone: "folder-open", disabled: !c.cwd, run: () => ouvrirProjet(c.machine, c.cwd) }, { label: "Copier le chemin", icone: "copy", disabled: !c.cwd, run: () => fen.copier(c.cwd) }, null,
            { label: term ? "Fermer le terminal" : "Fermer le chat", icone: "x", danger: true, run: () => fermer(c) }, { label: "Fermer les autres onglets", icone: "x", danger: true, disabled: tous.length < 2, run: () => fermerAutres(c) }])
    }
    // ---- arbre des machines -----------------------------------------------------------------
    // un administrateur voit tout d'emblée : chaque machine en ligne est reliée et dépliée, sauf repli voulu
    function depliee(m) { return deplies[m.id] === undefined ? m.pilotee || (!!fen.admin.admin && (!!m.server || !!m.joignable)) : deplies[m.id] }
    function joignable(m) { return m.pilotee || (m.server || (m.online !== false && m.joignable !== false)) && !["coupe", "refuse"].includes(m.etat) }
    function etatMachine(m) {
        if (m.etat === "coupe") return m.raison ? "injoignable : " + m.raison : "connexion coupée"
        if (m.etat === "connexion") return "connexion…"
        if (m.server || m.id === "") return m.pilotee ? "machine pilotée" : "le serveur"
        if (m.pilotee) return "machine pilotée"
        if (!m.online) return "hors ligne"
        const x = ["en ligne"]; if (m.shared_by) x.push("partagée par " + m.shared_by); if (m.cores) x.push("processeur " + Math.round((m.load || 0) / m.cores * 100) + " %"); if (m.joignable === false) x.push("SSH non activé")
        return x.join(" · ")
    }
    function basculer(m) { const v = Object.assign({}, deplies); v[m.id] = !depliee(m); deplies = v; Api.retenir("arbre", v); if (v[m.id]) pont.relier(m.id) }
    // machines dépliées : reliées d'office, leurs sessions rejoignent les onglets
    function rattacher() { if (pont.etat !== "pret") return; for (const m of machines) if (!m.pilotee && (depliee(m) || fen.admin.admin) && !m.etat && (m.server || m.joignable)) pont.relier(m.id) }
    onMachinesChanged: Qt.callLater(rattacher)
    readonly property bool toutVoir: !!fen.admin.admin
    onToutVoirChanged: Qt.callLater(rattacher)
    Component.onCompleted: { const c = pont.montre(); if (c) montrer(c) }
    Connections {
        target: pont
        function onEtatChange() { if (pont.etat === "connexion") { atelier.courant = null; atelier.paire = null; atelier.projet = "" } }
        function onOuvert(c) { atelier.montrer(c) }
        function onRemue() { remue.restart() }
        function onEvenementDe(m, nom, d) { if (nom === "natif.depenses") { const v = Object.assign({}, atelier.depenses); v[m] = JSON.parse(d); atelier.depenses = v } }
        function onChatsChange() {
            const la = pont.discussions
            if (atelier.paire && !atelier.paire.every(c => la.includes(c))) { const reste = atelier.paire.find(c => la.includes(c)); atelier.paire = null; if (reste) atelier.courant = reste }
            if (!atelier.courant || !la.includes(atelier.courant)) { atelier.courant = null; const p = atelier.projet; atelier.montrer(pont.montre() && la.includes(pont.montre()) ? pont.montre() : atelier.onglets[0] || null); atelier.projet = p }
        }
    }
    Connections { target: fen; function onRaccourci(nom) { if (nom === "precedent" || nom === "suivant") { fen.aller("sessions"); atelier.voisin(nom === "suivant" ? 1 : -1) } else if (nom === "fermer" && atelier.visible && atelier.courant) atelier.fermer(atelier.courant) } }
    Timer { id: remue; interval: 200; onTriggered: atelier.coup++ }
    Timer { interval: 20000; repeat: true; running: atelier.visible && fen.active; onTriggered: pont.lireMachines() }

    // ---- glisser un onglet : sur un autre (ordre), ou sur le chat (vue partagée) -----------------
    property var glisse: null                // chat glissé
    property var cible: null
    property bool apres: false
    property string zone: ""
    property bool appui: false               // bouton enfoncé : listes figées, sinon le geste est perdu
    property point ou: Qt.point(0, 0)
    property int defile: 0
    // Listes affichées : remplacées seulement si leur contenu change (sinon Qt recrée chaque onglet).
    property var vusOnglets: []
    property var vusCours: []
    property var vusArchives: []
    function pareil(a, b) { return a.length === b.length && a.every((c, i) => c === b[i]) }
    function rafraichir() {
        const l = tous
        if (appui && [...vusOnglets, ...vusCours, ...vusArchives].every(c => l.includes(c))) return
        if (appui) lacher()
        const cours = l.filter(c => !archive(c)), rangees = l.filter(c => archive(c))
        if (!pareil(vusOnglets, onglets)) { const x = barre.contentX; vusOnglets = onglets; barre.forceLayout(); barre.contentX = Math.max(0, Math.min(x, barre.contentWidth - barre.width)) }
        if (!pareil(vusCours, cours)) vusCours = cours
        if (!pareil(vusArchives, rangees)) vusArchives = rangees
    }
    function lacher() { appui = false; glisse = null; zone = ""; cible = null; defile = 0; Qt.callLater(rafraichir) }
    onOngletsChanged: Qt.callLater(rafraichir)
    onArchivesChanged: Qt.callLater(rafraichir)
    function viser(chat, p) {
        const s = mapToItem(scene, p.x, p.y), b = mapToItem(barre, p.x, p.y)
        ou = p; cible = null; zone = ""; defile = 0
        if (s.x > 0 && s.y > 0 && s.x < scene.width && s.y < scene.height) { const f = s.x / scene.width; zone = paire ? (f < part ? "a" : "b") : f < 1 / 3 ? "a" : f > 2 / 3 ? "b" : "c"; return }
        if (b.y >= 0 && b.y < barre.height && b.x > -30 && b.x < barre.width + 30) {
            defile = b.x < 24 ? -1 : b.x > barre.width - 24 ? 1 : 0
            const x = Math.max(0, Math.min(b.x, barre.width)) + barre.contentX, n = vusOnglets.length
            for (let i = 0; i < n; i++) {
                const it = barre.itemAtIndex(i); if (!it || (x > it.x + it.width + barre.spacing && i < n - 1)) continue
                if (vusOnglets[i] !== chat) { cible = vusOnglets[i]; apres = x > it.x + it.width / 2 }
                return
            }
            return
        }
        const q = mapToItem(encours, p.x, p.y), it = encours.childAt(q.x, q.y) || encours.childAt(q.x, q.y + encours.spacing)
        if (it && it.modelData && it.modelData !== chat) { cible = it.modelData; apres = q.y > it.y + it.height / 2 }
    }
    Timer {
        interval: 16; repeat: true; running: atelier.defile !== 0 && atelier.glisse !== null
        onTriggered: { barre.contentX = Math.max(0, Math.min(Math.max(0, barre.contentWidth - barre.width), barre.contentX + 8 * atelier.defile)); atelier.viser(atelier.glisse, atelier.ou) }
    }
    component Poignee: MouseArea {
        id: pg
        property var chat
        property bool horizontal: false
        property point depart
        hoverEnabled: true; cursorShape: Qt.PointingHandCursor; acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton; preventStealing: true
        onPressed: e => { depart = Qt.point(e.x, e.y); atelier.appui = true }
        onPositionChanged: e => {
            if (!(pressedButtons & Qt.LeftButton)) return
            if (!atelier.glisse && Math.abs(e.x - depart.x) + Math.abs(e.y - depart.y) < 10) return
            atelier.glisse = chat; atelier.viser(chat, mapToItem(atelier, e.x, e.y))
        }
        onReleased: e => {
            const c = atelier.glisse, z = atelier.zone, ci = atelier.cible, ap = atelier.apres, moi = chat
            atelier.lacher()
            if (c) { if (z) atelier.deposer(c, z); else if (ci) atelier.deplacer(c, ci, ap) }
            else if (!containsMouse) return
            else if (e.button === Qt.RightButton) atelier.menu(moi); else if (e.button === Qt.MiddleButton) atelier.fermer(moi); else atelier.montrer(moi)
        }
        onCanceled: atelier.lacher()
    }
    Rectangle {                              // l'onglet suit la souris
        z: 50; visible: atelier.glisse !== null; x: atelier.ou.x + 12; y: atelier.ou.y + 10; width: Math.min(220, fantome.implicitWidth + 24); height: 32; radius: 8
        color: Theme.surface2; border.width: 1; border.color: Theme.traitFort; opacity: 0.95
        Texte { id: fantome; x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; text: atelier.glisse ? atelier.glisse.titre : ""; font.pixelSize: 13 }
    }
    function teinte(e) { return Theme.etat(e === "permission" ? "warn" : e === "busy" || e === "starting" ? "ok" : "") }
    component Session: Item {
        id: se
        required property var modelData
        readonly property var i: { atelier.coup; return JSON.parse(modelData.infosTexte) }
        readonly property var prog: i.progress || null
        readonly property bool la: atelier.courant === modelData && !atelier.projet
        width: parent ? parent.width : 0; height: prog && prog.percent !== undefined ? 58 : 50
        Rectangle { anchors.fill: parent; radius: 8; color: se.la ? Theme.surface2 : sp.containsMouse || sa.containsMouse ? Theme.doux : "transparent" }
        Rectangle { visible: atelier.cible === se.modelData; width: parent.width; height: 2; radius: 1; y: atelier.apres ? parent.height - 1 : -1; color: Theme.encre }
        Rectangle { x: 10; y: 14; width: 8; height: 8; radius: 4; color: atelier.teinte(se.modelData.etat) }
        Row {
            x: 28; y: 7; spacing: 5; width: parent.width - 34 - (sa.la ? 60 : 0); clip: true
            Icone { visible: !!se.i.pinned; nom: "pin"; taille: 13; anchors.verticalCenter: parent.verticalCenter }
            Icone { visible: !!se.i.important; nom: "star"; taille: 13; couleur: Theme.attente; anchors.verticalCenter: parent.verticalCenter }
            Icone { visible: se.modelData.genre === "term"; nom: "terminal"; taille: 14; anchors.verticalCenter: parent.verticalCenter }
            Texte { width: Math.min(implicitWidth, se.width - 50); text: se.modelData.titre.replace(/\s+/g, " "); font.pixelSize: 14; font.weight: se.la ? Font.DemiBold : Font.Medium }
        }
        Row {
            x: 28; y: 27; spacing: 6; width: parent.width - 36
            Pastille { visible: se.modelData.machine !== pont.machine; nom: se.modelData.machineNom; anchors.verticalCenter: parent.verticalCenter }
            Texte { text: [se.modelData.etatTexte || "Au repos", Api.base(se.modelData.cwd), se.i.cost ? Api.dollars(se.i.cost) : ""].filter(x => x).join(" · "); font.pixelSize: 12; color: se.modelData.etat === "permission" ? Theme.attente : Theme.discret }
        }
        Rectangle { visible: !!se.prog && se.prog.percent !== undefined; x: 28; y: 47; width: parent.width - 40; height: 4; radius: 2; color: Theme.surface2; Rectangle { height: 4; radius: 2; width: parent.width * Math.min(100, se.prog ? se.prog.percent || 0 : 0) / 100; color: Theme.succes } }
        Poignee { id: sp; anchors.fill: parent; chat: se.modelData }
        MouseArea {
            id: sa
            readonly property bool la: containsMouse || sp.containsMouse || ba.hovered || bf.hovered
            anchors { right: parent.right; top: parent.top; bottom: parent.bottom } width: 64; acceptedButtons: Qt.NoButton; hoverEnabled: true
            Row { visible: sa.la; anchors { right: parent.right; rightMargin: 4 } y: 9; Bouton { id: ba; petit: true; implicitWidth: 28; genre: "plat"; icone: "archive"; tailleIcone: 15; bulle: atelier.archive(se.modelData) ? "Désarchiver" : "Archiver (le chat reste ouvert)"; onClicked: atelier.archiver(se.modelData, !atelier.archive(se.modelData)) } Bouton { id: bf; petit: true; implicitWidth: 28; genre: "plat"; icone: "x"; bulle: "Fermer"; onClicked: atelier.fermer(se.modelData) } }
        }
        Accessible.role: Accessible.ListItem; Accessible.name: modelData.titre + ", " + modelData.etatTexte
    }

    RowLayout {
        anchors { fill: parent; margins: 12 } spacing: 0
        // ---- liste -------------------------------------------------------------------------
        Rectangle {
            visible: atelier.liste; Layout.fillHeight: true; Layout.preferredWidth: atelier.largeurListe; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait
            Flickable {
                anchors { fill: parent; margins: 12; rightMargin: 4 } contentHeight: col.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
                Column {
                    id: col
                    width: parent.width - 10; spacing: 8
                    Bouton { width: parent.width; genre: "primaire"; text: "Nouvelle session"; onClicked: fen.nouvelle(atelier.projet, "", atelier.projet ? atelier.projetMachine : pont.machine) }
                    RowLayout {
                        visible: atelier.tous.length > 0; width: parent.width; spacing: 6
                        Texte { text: "EN COURS"; font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6; color: Theme.discret; leftPadding: 4 }
                        Texte { readonly property var d: atelier.depenses[pont.machine] || {}; visible: text !== ""; text: [d.jour ? Api.dollars(d.jour) + " auj." : "", ...Object.entries(d.soldes || {}).map(x => x[0] + " " + Api.dollars(x[1]))].filter(x => x).join(" · "); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
                        Item { Layout.fillWidth: true }
                        Petit { libelles: [["manuel", "Ordre manuel"], ["recent", "Activité récente"], ["nom", "Nom"], ["projet", "Projet"], ["etat", "État"]]; valeur: atelier.tri; onChoisi: v => atelier.trier(v) }
                    }
                    Column {
                        id: encours
                        width: parent.width; spacing: 2
                        Repeater { model: atelier.vusCours; delegate: Session { } }
                    }
                    Bouton { readonly property int n: atelier.tous.filter(c => atelier.archive(c)).length; visible: n > 0; petit: true; genre: "plat"; aGauche: true; width: parent.width; icone: atelier.archivesOuvertes ? "chevron-down" : "chevron-right"; text: "Archivées (" + n + ")"; onClicked: atelier.archivesOuvertes = !atelier.archivesOuvertes }
                    Column { width: parent.width; visible: atelier.archivesOuvertes; Repeater { model: atelier.archivesOuvertes ? atelier.vusArchives : []; delegate: Session { } } }
                    Champ { id: cherche; width: parent.width; placeholderText: "Rechercher une conversation"; onTextChanged: frappe.restart(); onAccepted: fen.chercher(text) }
                    Timer { id: frappe; interval: 300; onTriggered: col.requete = cherche.text.trim() }
                    property string requete: ""
                    RowLayout {
                        width: parent.width
                        Bouton { petit: true; genre: "plat"; icone: "search"; text: "Chercher partout"; onClicked: fen.chercher(cherche.text.trim()) }
                        Item { Layout.fillWidth: true }
                        Bouton { petit: true; genre: "plat"; icone: "star"; text: "Importants"; encre: atelier.importants ? Theme.attente : Theme.encre2; onClicked: atelier.importants = !atelier.importants }
                    }
                    Repeater {
                        model: atelier.machines.length
                        delegate: Column {
                            id: nd
                            required property int index
                            readonly property var m: atelier.machines[index] || ({ id: "?", name: "" })
                            readonly property bool ouvert: !atelier.arbre || atelier.depliee(m)
                            readonly property bool vive: atelier.joignable(m)
                            readonly property int nb: atelier.tous.filter(c => c.machine === m.id).length
                            width: col.width; spacing: 4
                            Item {
                                visible: atelier.arbre; width: parent.width; height: 48; opacity: nd.vive ? 1 : 0.6
                                Rectangle { anchors.fill: parent; radius: 8; color: nh.hovered ? Theme.surface2 : Theme.doux }
                                HoverHandler { id: nh; cursorShape: Qt.PointingHandCursor }
                                TapHandler { onTapped: atelier.basculer(nd.m) }
                                TapHandler { acceptedButtons: Qt.RightButton; onTapped: fen.menu([{ label: "Nouvelle session ici", icone: "plus", disabled: !nd.vive, run: () => fen.nouvelle("", "", nd.m.id) }, { label: "Terminal ici", icone: "terminal", disabled: !nd.vive, run: () => pont.ouvrirTerminal(nd.m.id, "~", "", "") }, { label: "Piloter cette machine", icone: "monitor", disabled: !nd.vive || nd.m.pilotee, run: () => pont.choisir(pont.source, nd.m.id, nd.m.name) }]) }
                                Icone { x: 8; anchors.verticalCenter: parent.verticalCenter; nom: nd.ouvert ? "chevron-down" : "chevron-right"; taille: 16 }
                                Icone { x: 30; anchors.verticalCenter: parent.verticalCenter; nom: nd.m.server ? "cloud" : "monitor"; taille: 18; couleur: Theme.encre }
                                Texte { x: 58; y: 6; width: parent.width - 96; text: nd.m.name || nd.m.id; font.weight: Font.DemiBold; font.pixelSize: 14 }
                                Texte { x: 58; y: 26; width: parent.width - 96; text: atelier.etatMachine(nd.m) + (nd.nb ? " · " + Api.s(nd.nb, "ouvert") : ""); font.pixelSize: 12; color: Theme.discret }
                                Bouton { petit: true; genre: "plat"; icone: "plus"; tailleIcone: 18; enabled: nd.vive; bulle: "Nouvelle session sur " + nd.m.name; anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter } onClicked: fen.nouvelle("", "", nd.m.id) }
                            }
                            Loader { width: parent.width; active: nd.ouvert && (nd.m.pilotee ? pont.etat !== "connexion" : nd.vive || nd.m.etat !== ""); visible: active; sourceComponent: Component { ListeMachine { width: col.width; machine: nd.m.id; requete: col.requete; visibleIci: atelier.visible } } }
                        }
                    }
                }
            }
        }
        Item {
            visible: atelier.liste; Layout.preferredWidth: 12; Layout.fillHeight: true
            Rectangle { anchors.centerIn: parent; width: 3; height: 40; radius: 2; color: pl.containsMouse || pl.pressed ? Theme.traitFort : "transparent" }
            MouseArea { id: pl; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.SplitHCursor; property real d; property int w; onPressed: e => { d = mapToItem(atelier, e.x, 0).x; w = atelier.largeurListe } onPositionChanged: e => { if (pressed) atelier.largeurListe = Math.max(240, Math.min(600, w + mapToItem(atelier, e.x, 0).x - d)) } onReleased: pont.garder("listeLargeur", String(atelier.largeurListe)) }
        }
        // ---- onglets et scène ------------------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true
            ColumnLayout {
                anchors { fill: parent; margins: 1 } spacing: 0
                RowLayout {
                    Layout.fillWidth: true; Layout.fillHeight: false; Layout.preferredHeight: 44; Layout.leftMargin: 6; Layout.rightMargin: 6; spacing: 2
                    Bouton { petit: true; genre: "plat"; icone: "panel-left"; tailleIcone: 18; bulle: atelier.liste ? "Masquer la liste" : "Afficher la liste"; onClicked: atelier.liste = !atelier.liste }
                    ListView {
                        id: barre
                        Layout.fillWidth: true; Layout.fillHeight: true; orientation: ListView.Horizontal; clip: true; spacing: 2; model: atelier.vusOnglets; interactive: false; cacheBuffer: 20000
                        WheelHandler { acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad; onWheel: e => { const d = e.angleDelta.y || e.angleDelta.x; barre.contentX = Math.max(0, Math.min(Math.max(0, barre.contentWidth - barre.width), barre.contentX - d)) } }
                        delegate: Item {
                            id: og
                            required property var modelData
                            readonly property bool la: atelier.courant === modelData && !atelier.projet
                            readonly property bool autre: !!atelier.paire && atelier.paire.includes(modelData) && !la
                            readonly property bool dehors: modelData.machine !== pont.machine
                            width: Math.min(ot.implicitWidth + 62 + (dehors ? sigle.width + 6 : 0), 230); height: ListView.view.height
                            Rectangle { anchors { fill: parent; topMargin: 6; bottomMargin: 6 } radius: 8; color: og.la ? Theme.surface2 : oz.containsMouse ? Theme.doux : "transparent"; border.width: og.autre ? 1 : 0; border.color: Theme.traitFort }
                            Rectangle { visible: atelier.cible === og.modelData; width: 2; height: 28; radius: 1; y: 8; x: atelier.apres ? parent.width - 1 : -1; color: Theme.encre }
                            Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4; color: atelier.teinte(og.modelData.etat); visible: og.modelData.genre !== "term" }
                            Icone { x: 7; visible: og.modelData.genre === "term"; nom: "terminal"; taille: 13; anchors.verticalCenter: parent.verticalCenter }
                            Pastille { id: sigle; visible: og.dehors; x: 24; nom: og.modelData.machineNom; anchors.verticalCenter: parent.verticalCenter }
                            Texte { id: ot; x: og.dehors ? sigle.x + sigle.width + 6 : 24; width: parent.width - x - 30; anchors.verticalCenter: parent.verticalCenter; text: og.modelData.titre; font.pixelSize: 13; color: og.la ? Theme.encre : Theme.encre2; font.weight: og.la ? Font.DemiBold : Font.Normal }
                            Poignee { id: oz; anchors.fill: parent; chat: og.modelData }
                            Bouton { petit: true; implicitWidth: 24; implicitHeight: 24; genre: "plat"; icone: "x"; tailleIcone: 14; bulle: "Fermer l'onglet"; anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter } onClicked: atelier.fermer(og.modelData) }
                            Accessible.role: Accessible.PageTab; Accessible.name: modelData.titre
                        }
                    }
                    Bouton { petit: true; genre: "plat"; icone: "columns"; tailleIcone: 18; enabled: atelier.onglets.length > 1; encre: atelier.paire ? Theme.encre : Theme.encre2; bulle: atelier.paire ? "Fermer la vue partagée" : "Vue partagée (deux onglets côte à côte)"; onClicked: atelier.partager() }
                    Bouton { petit: true; genre: "plat"; icone: fen.pleinEcran ? "minimize" : "maximize"; tailleIcone: 18; bulle: "Plein écran (F11)"; onClicked: fen.basculerPleinEcran() }
                }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
                Item {
                    id: scene
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Repeater {
                        model: pont.vues
                        delegate: Loader {
                            id: vu
                            required property var chat
                            readonly property int cote: atelier.paire ? atelier.paire.indexOf(chat) : -1
                            readonly property bool la: !atelier.projet && (atelier.paire ? cote >= 0 : atelier.courant === chat)
                            property bool charge: false
                            onLaChanged: if (la) charge = true
                            Component.onCompleted: if (la) charge = true
                            visible: la; active: charge; height: scene.height
                            x: cote === 1 ? Math.round(scene.width * atelier.part) + 5 : 0
                            width: cote < 0 ? scene.width : cote === 0 ? Math.round(scene.width * atelier.part) - 5 : scene.width - Math.round(scene.width * atelier.part) - 5
                            sourceComponent: chat && chat.genre === "term" ? vt : vc
                            Component { id: vc; Chat { chat: vu.chat; affiche: vu.la; premier: atelier.courant === vu.chat; onChoisi: if (atelier.courant !== vu.chat) atelier.courant = vu.chat } }
                            Component { id: vt; Shell { chat: vu.chat; premier: vu.la && atelier.courant === vu.chat; onChoisi: if (atelier.courant !== vu.chat) atelier.courant = vu.chat } }
                        }
                    }
                    Item {
                        visible: !!atelier.paire && !atelier.projet; x: Math.round(scene.width * atelier.part) - 5; width: 10; height: parent.height
                        Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: 1; height: parent.height; color: Theme.trait }
                        Rectangle { anchors.centerIn: parent; width: 4; height: 44; radius: 2; color: Theme.traitFort }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.SplitHCursor; onPositionChanged: e => { if (pressed) atelier.part = Math.max(0.2, Math.min(0.8, mapToItem(scene, e.x, 0).x / scene.width)) } onReleased: pont.garder("partage", String(atelier.part)); onDoubleClicked: { atelier.part = 0.5; pont.garder("partage", "0.5") } }
                    }
                    Projet { anchors.fill: parent; visible: atelier.projet !== ""; dossier: atelier.projet; machine: atelier.projetMachine; onFermer: atelier.projet = "" }
                    ColumnLayout {
                        visible: !atelier.courant && !atelier.projet; anchors.centerIn: parent; spacing: 12
                        Texte { text: pont.etat === "connexion" ? "Connexion à " + pont.sourceNom + "…" : "Aucun chat ouvert. Choisis un projet ou une conversation."; color: Theme.discret; font.pixelSize: Theme.sm }
                        Bouton { visible: pont.etat !== "connexion"; genre: "primaire"; text: "Nouvelle session"; Layout.alignment: Qt.AlignHCenter; onClicked: fen.nouvelle() }
                    }
                    Rectangle {
                        visible: atelier.glisse !== null && atelier.zone !== ""; height: parent.height; color: Theme.teinte(Theme.encre, 0.1); border.width: 2; border.color: Theme.traitFort; radius: 12
                        x: atelier.zone === "b" ? parent.width * (atelier.paire ? atelier.part : 0.5) : 0; width: atelier.zone === "c" ? parent.width : atelier.zone === "b" ? parent.width - x : parent.width * (atelier.paire ? atelier.part : 0.5)
                    }
                }
            }
        }
    }
}
