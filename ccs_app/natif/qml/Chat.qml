import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

// Un chat : en-tête, avancement, recherche, sous-agents, volets, fil et saisie (chat.js du web).
Item {
    id: c
    property var chat
    property bool affiche: false
    property bool premier: false             // volet courant (vue partagée)
    signal choisi()
    readonly property var reglages: JSON.parse(chat.options)
    readonly property var taches: JSON.parse(chat.taches)
    readonly property var contexte: JSON.parse(chat.contexte)
    readonly property var pieces: JSON.parse(chat.pieces)
    readonly property var citation: JSON.parse(chat.citation)
    readonly property var agents: JSON.parse(chat.sousAgents)
    readonly property var progres: JSON.parse(chat.avancement)
    readonly property bool occupe: ["busy", "permission", "starting"].includes(chat.etat)
    readonly property int colonne: 760
    readonly property var listeDroits: [["manual", "Demander"], ["acceptEdits", "Modifications acceptées"], ["plan", "Plan"], ["bypassPermissions", "Tout autoriser"]]
    readonly property var listeEfforts: [["", "Effort par défaut"], ["low", "Faible"], ["medium", "Moyen"], ["high", "Élevé"], ["xhigh", "Très élevé"], ["max", "Max"]]
    readonly property var listeModeles: [["", "Modèle par défaut"], ...JSON.parse(chat.modeles).filter(m => m[0])]
    readonly property var volets: ({ files: "Fichiers", works: "Travaux", roadmap: "Feuille de route", git: "Git", changes: "Changements de la session", tags: "Étiquettes" })
    readonly property var actions: [["files", "folder", "Fichiers"], ["works", "network", "Travaux"], ["roadmap", "list", "Feuille de route"], ["git", "git-branch", "Git"], ["changes", "file-pen", "Changements"], ["tags", "tag", "Étiquettes"], ["chercher", "search", "Chercher (Ctrl+F)"], ["galerie", "image", "Galerie"], ["partager", "upload", "Partager"]]
    readonly property string cleBrouillon: "brouillon/" + (chat.sessionId || chat.cwd + "|" + chat.chatId)
    property string volet: ""
    property var voletsOuverts: ({})
    property int largeurVolet: +pont.pref("voletLargeur", "420")
    property string agent: ""                // sous-agent dont on regarde la vue
    property bool finis: false               // liste des sous-agents terminés
    property bool options: false
    property bool cherche: false
    property var touches: []                 // lignes trouvées, la plus récente d'abord
    property int touche: -1
    property bool cible: false               // « trouve » attendu pour un message étiqueté
    property string lueUid: ""
    property var rappel: []
    property int pas: -1
    property string avantRappel: ""

    function action(n) { if (n === "chercher") ouvrirRecherche(); else if (n === "galerie") fen.galerie(chat, (l, i) => ouvrirMedias(l, i)); else if (n === "partager") partager(); else ouvrirVolet(n) }
    function ouvrirVolet(n) { if (volet === n) { volet = ""; return } const v = Object.assign({}, voletsOuverts); v[n] = true; voletsOuverts = v; volet = n }
    function partager() { if (!chat.chemin) fen.dire("Rien à partager pour l'instant : envoie d'abord un message.", "error"); else fen.partager(chat.machine, { path: chat.chemin, title: chat.titre }) }
    function saisir() { saisie.forceActiveFocus() }
    function envoyer() {
        const t = saisie.text
        if (!t.trim() && !pieces.length) return
        const x = JSON.parse(chat.cacheExpire)
        if (x && !/^\s*\/[A-Za-z]/.test(t) && !t.startsWith("!")) {
            fen.choisir({ titre: "Cache expiré", corps: "Ce message relira " + Api.jetons(x.context) + " jetons au prix fort.", choix: [{ value: "compact", label: "Compacter d'abord", primaire: true }, { value: "send", label: "Envoyer quand même" }] }, v => { if (v === "compact") chat.envoyerTexte("/compact"); else partir(t) })
            return
        }
        partir(t)
    }
    function partir(t) { pas = -1; agent = ""; if (fen.dictee === c) fen.dicter(null); chat.envoyer(t); saisie.clear(); fil.positionViewAtBeginning() }
    function modifier(t) { const avant = saisie.text; pas = -1; poser(t); if (avant.trim() && avant !== t) fen.dire("Brouillon remplacé.", "info", { label: "Annuler", run: () => poser(avant) }) }
    function poser(t) { saisie.text = t; saisie.cursorPosition = saisie.length; saisir() }
    function inserer(t) { saisie.insert(saisie.cursorPosition, t); saisir() }
    function revenirAvant(id) {
        Api.sur(chat.machine, "rewind.plan", { chat_id: chat.chatId, message_id: id }, (p, e) => {
            if (e) return fen.dire(e, "error")
            if (!p.steps || !p.steps.length) return fen.dire("Tout est déjà comme avant ce message.")
            const rel = x => x.startsWith(chat.cwd + "/") ? x.slice(chat.cwd.length + 1) : x
            const garde = p.steps.every(s => s.sha256 !== undefined) ? { expected: p.steps.map(s => ({ path: s.path, sha256: s.sha256 })) } : {}
            fen.confirmer({ titre: "Revenir avant ce message ? (" + Api.s(p.steps.length, "fichier") + ")", bouton: "Revenir en arrière", danger: true, corps: p.steps.map(s => rel(s.path) + (s.deleted ? " (supprimé)" : "") + (s.user_edited ? " (modifié depuis par toi ?)" : "")).join("\n") + (p.skipped && p.skipped.length ? "\n\nLaissés tels quels (hors des dossiers permis) :\n" + p.skipped.join("\n") : "") + "\n\nC'est définitif." },
                () => Api.sur(chat.machine, "rewind.apply", Object.assign({ chat_id: chat.chatId, message_id: id }, garde), (r, err) => fen.dire(err || r.count + " fichier(s) remis comme avant ce message.", err ? "error" : "info")))
        })
    }
    function etiqueter(d) { if (!d.uid || !chat.sessionId) fen.dire("Ce message ne peut pas encore être étiqueté : attends que Claude ait commencé la conversation.", "error"); else fen.etiqueter(chat, d) }
    function montrerEtiquette(t) { if (volet !== "tags") ouvrirVolet("tags"); voletEtiquettes.item.choisie = t.toLocaleLowerCase() }
    function allerA(uid) { cible = true; agent = ""; chat.allerA(uid) }
    function montrerAgent(id) { agent = id; finis = false; if (id) vueAgent.model = chat.vueAgent(id) }
    function ouvrirFichier(p, ligne) { if (volet !== "files") ouvrirVolet("files"); voletFichiers.item.ouvrir(p.startsWith(chat.cwd + "/") ? p.slice(chat.cwd.length + 1) : p, ligne || 0) }
    function voirFichier(p, ligne, blocs) {
        const l = [], vus = {}
        const texte = JSON.stringify(blocs || []), motif = /ccs-file:([^\\"#]+)#(\d+)/g      // pas de matchAll dans Qt
        for (let m = motif.exec(texte); m; m = motif.exec(texte)) { const q = decodeURIComponent(m[1]); if (!vus[q]) { vus[q] = true; l.push({ genre: "fichier", ou: { path: chat.cwd + "/" + q }, nom: Api.base(q), ligne: q === p ? ligne : +m[2] }) } }
        ouvrirMedias(l.length ? l : [{ genre: "fichier", ou: { path: chat.cwd + "/" + p }, nom: Api.base(p), ligne: ligne }], Math.max(0, l.findIndex(x => x.ou.path === chat.cwd + "/" + p)))
    }
    function ouvrirMedias(l, i) { fen.visionner(chat.machine, l, i, x => ouvrirFichier(x.ou.path, x.ligne || 0)) }
    function agrandir(ou, d) {
        const l = [...(d.vues || []).map(v => ({ genre: "image", ou: { vue: v }, nom: "Image jointe" })), ...(d.blocs || []).filter(b => b.t === "image").map(b => ({ genre: "image", ou: b.ou, nom: b.alt }))]
        const cle = o => o.vue || o.path || o.url, i = l.findIndex(x => cle(x.ou) === cle(ou))
        ouvrirMedias(i < 0 ? [{ genre: "image", ou: ou, nom: "" }] : l, Math.max(0, i))
    }
    function lireVoix(d) { if (lueUid && lueUid === d.uid) { voix.arreter(); return } lueUid = d.uid; voix.lire(chat.machine, d.texte, d.uid) }
    function ouvrirRecherche() { cherche = true; zoneCherche.forceActiveFocus(); zoneCherche.selectAll() }
    function fermerRecherche() { cherche = false; touches = []; touche = -1; saisir() }
    function sauter(d) { if (!touches.length) return; touche = (touche + d + touches.length) % touches.length; fil.positionViewAtIndex(touches[touche], ListView.Center) }
    function rappeler(haut) {
        if (haut) { if (pas < 0) { rappel = JSON.parse(chat.envoyes()); avantRappel = saisie.text } if (pas + 1 >= rappel.length) return false; pas++ }
        else { if (pas < 0) return false; pas-- }
        const p = pas; saisie.text = p < 0 ? avantRappel : rappel[p]; pas = p; saisie.cursorPosition = haut ? 0 : saisie.length; return true
    }
    function garder() { if (chat) { pont.garder(cleBrouillon, saisie.text); pont.garder("citation/" + chat.chatId, chat.citation) } }
    onPremierChanged: if (premier && affiche) saisir()
    onAfficheChanged: if (affiche && premier) saisir()
    Component.onCompleted: { saisie.text = pont.pref(cleBrouillon, ""); const q = Api.memoire("citation/" + chat.chatId, null); if (q && q.texte) chat.citer(q.auteur, q.texte, true); if (affiche && premier) saisir() }
    Component.onDestruction: garder()
    Timer { id: bientot; interval: 800; onTriggered: c.garder() }

    TapHandler { onPressedChanged: if (pressed) c.choisi() }
    Connections { target: fen; enabled: c.premier && c.affiche; function onRaccourci(nom) { if (nom === "saisie" || nom === "barre") c.saisir(); else if (nom === "chercher") c.ouvrirRecherche() } }
    Connections { target: voix; function onFini(cle) { if (cle === c.lueUid) c.lueUid = "" } }
    Connections {
        target: c.chat
        function onJoints() { bientot.restart() }
        function onLu(texte) { if (c.affiche && c.premier && pont.pref("lireReponses", "") === "1" && !fen.jarvisParle) { c.lueUid = "fin"; voix.lire(c.chat.machine, texte, "fin") } }
        function onTrouve(l) {
            const r = JSON.parse(l)
            if (c.cible) { c.cible = false; if (!r.length) return fen.dire("Ce message n'est plus dans le fil (conversation compactée ou reprise ailleurs).", "error"); fil.eclat = r[0]; fil.positionViewAtIndex(r[0], ListView.Center); eclat.restart(); return }
            c.touches = r; c.touche = r.length ? 0 : -1; if (r.length) fil.positionViewAtIndex(r[0], ListView.Center)
        }
    }
    DropArea { id: depot; anchors.fill: parent; keys: ["text/uri-list"]; onDropped: d => { for (const u of d.urls) c.chat.joindre(String(u)); c.saisir() } }

    ColumnLayout {
        anchors.fill: parent; spacing: 0
        // ---- en-tête ---------------------------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true; Layout.preferredHeight: 56; Layout.leftMargin: 16; Layout.rightMargin: 12; spacing: 2
            ColumnLayout {
                spacing: 2; Layout.fillWidth: true
                Texte { text: c.chat.titre; font.family: Theme.titre; font.weight: Font.DemiBold; Layout.fillWidth: true }
                RowLayout {
                    spacing: 8; Layout.fillWidth: true
                    Rectangle {
                        visible: c.chat.etatTexte !== ""; implicitWidth: et.implicitWidth + 28; implicitHeight: 20; radius: 8
                        readonly property color teinte: c.chat.etat === "permission" ? Theme.attente : c.occupe ? Theme.succes : Theme.discret
                        color: Theme.teinte(teinte, 0.14)
                        Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4; color: parent.teinte; SequentialAnimation on opacity { running: c.occupe && c.affiche; loops: Animation.Infinite; NumberAnimation { to: 0.35; duration: 1000 } NumberAnimation { to: 1; duration: 1000 } } }
                        Texte { id: et; x: 20; anchors.verticalCenter: parent.verticalCenter; text: c.chat.etatTexte; font.pixelSize: 12; font.weight: Font.Medium }
                    }
                    Texte { text: Api.court(c.chat.cwd); font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
                }
            }
            Repeater { model: c.width > 720 ? c.actions : []; delegate: Bouton { required property var modelData; petit: true; implicitWidth: 34; implicitHeight: 34; genre: "plat"; icone: modelData[1]; tailleIcone: 18; bulle: modelData[2]; encre: c.volet === modelData[0] || hovered ? Theme.encre : Theme.encre2; onClicked: c.action(modelData[0]) } }
            Bouton { visible: c.width <= 720; petit: true; genre: "plat"; icone: "ellipsis"; tailleIcone: 18; bulle: "Plus"; onClicked: fen.menu(c.actions.map(a => ({ label: a[2], icone: a[1], run: () => c.action(a[0]) }))) }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
        RowLayout {
            visible: !!c.progres && c.progres.task !== undefined; Layout.fillWidth: true; Layout.preferredHeight: 28; Layout.leftMargin: 16; Layout.rightMargin: 16; spacing: 10
            component Avance: RowLayout { id: av; property string nom; property real v; spacing: 6; Texte { text: av.nom + " " + av.v + " %"; font.pixelSize: 12; color: Theme.encre2 } Rectangle { implicitWidth: 90; implicitHeight: 4; radius: 2; color: Theme.surface2; Rectangle { height: 4; radius: 2; width: parent.width * Math.min(100, av.v) / 100; color: Theme.succes } } }
            Avance { nom: "Tâche"; v: c.progres ? c.progres.task || 0 : 0 }
            Avance { visible: !!c.progres && typeof c.progres.overall === "number"; nom: "Global"; v: c.progres ? c.progres.overall || 0 : 0 }
            Texte { text: c.progres ? c.progres.label || "" : ""; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
        }
        RowLayout {
            visible: c.cherche; Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: 16; spacing: 4
            Champ {
                id: zoneCherche
                implicitHeight: 36; Layout.preferredWidth: 320; placeholderText: "Chercher dans le fil"
                onTextChanged: attenteCherche.restart(); onAccepted: c.sauter(1)
                Keys.onEscapePressed: c.fermerRecherche()
                Keys.onPressed: e => { if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && e.modifiers & Qt.ShiftModifier) { c.sauter(-1); e.accepted = true } }
                Timer { id: attenteCherche; interval: 200; onTriggered: c.chat.chercher(zoneCherche.text) }
            }
            Texte { text: !zoneCherche.text.trim() ? "" : c.touches.length ? c.touches.length - c.touche + " / " + c.touches.length : "Rien trouvé"; font.pixelSize: 13; color: Theme.discret; leftPadding: 6; rightPadding: 6 }
            Bouton { petit: true; genre: "plat"; icone: "chevron-up"; bulle: "Précédent"; onClicked: c.sauter(1) }
            Bouton { petit: true; genre: "plat"; icone: "chevron-down"; bulle: "Suivant"; onClicked: c.sauter(-1) }
            Item { Layout.fillWidth: true }
            Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Fermer la recherche"; onClicked: c.fermerRecherche() }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
            // ---- volet ------------------------------------------------------------------------
            ColumnLayout {
                visible: c.volet !== ""; Layout.fillWidth: false; Layout.preferredWidth: Math.min(c.largeurVolet, c.width * 0.6); Layout.fillHeight: true; spacing: 0
                RowLayout { Layout.fillWidth: true; Layout.preferredHeight: 44; Layout.leftMargin: 16; Layout.rightMargin: 6; Texte { text: c.volets[c.volet] || ""; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true } Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Fermer"; onClicked: c.volet = "" } }
                Item {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    component Volet: Loader { property string cle; anchors.fill: parent; active: !!c.voletsOuverts[cle]; visible: c.volet === cle }
                    Volet { id: voletFichiers; cle: "files"; sourceComponent: Component { Explorateur { machine: c.chat.machine; racine: c.chat.cwd; etroit: true } } }
                    Volet { cle: "works"; sourceComponent: Component { VoletTravaux { chat: c.chat; onOuvrir: id => c.montrerAgent(id) } } }
                    Volet { cle: "roadmap"; sourceComponent: Component { VoletRoute { chat: c.chat; machine: c.chat.machine; dossier: c.chat.cwd } } onVisibleChanged: if (visible && item) item.lire() }
                    Volet { cle: "git"; sourceComponent: Component { VoletGit { machine: c.chat.machine; dossier: c.chat.cwd } } onVisibleChanged: if (visible && item) item.lire() }
                    Volet { cle: "changes"; sourceComponent: Component { VoletChangements { chat: c.chat; onOuvrir: p => c.ouvrirFichier(p, 0); onRevenir: id => c.revenirAvant(id) } } }
                    Volet { id: voletEtiquettes; cle: "tags"; sourceComponent: Component { VoletEtiquettes { chat: c.chat; onAller: uid => c.allerA(uid) } } }
                }
            }
            Rectangle {
                visible: c.volet !== ""; Layout.fillHeight: true; Layout.preferredWidth: 1; color: pv.containsMouse || pv.pressed ? Theme.traitFort : Theme.trait
                MouseArea { id: pv; anchors { fill: parent; leftMargin: -4; rightMargin: -4 } hoverEnabled: true; cursorShape: Qt.SplitHCursor; onPositionChanged: e => { if (pressed) c.largeurVolet = Math.max(240, Math.min(1000, mapToItem(c, e.x, 0).x)) } onReleased: pont.garder("voletLargeur", String(c.largeurVolet)) }
            }
            ColumnLayout {
                id: principal
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
                // ---- sous-agents ----------------------------------------------------------------
                Flow {
                    visible: c.agents.length > 0; Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: 16; spacing: 6
                    component Pilule: AbstractButton {
                        id: pi
                        property bool la: false
                        property bool tourne: false
                        implicitHeight: 32; implicitWidth: Math.min(240, pt.implicitWidth + (tourne ? 40 : 24))
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        background: Rectangle { radius: 8; color: pi.la || pi.hovered ? Theme.surface2 : "transparent"; border.width: 1; border.color: pi.la ? Theme.traitFort : Theme.trait }
                        contentItem: Item { Rectangle { visible: pi.tourne; x: 12; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: Theme.succes; SequentialAnimation on opacity { running: pi.tourne && c.affiche; loops: Animation.Infinite; NumberAnimation { to: 0.3; duration: 700 } NumberAnimation { to: 1; duration: 700 } } } Texte { id: pt; x: pi.tourne ? 28 : 12; anchors.verticalCenter: parent.verticalCenter; width: parent.width - x - 10; text: pi.text; font.pixelSize: 13; font.weight: pi.la ? Font.DemiBold : Font.Normal; color: pi.la ? Theme.encre : Theme.encre2 } }
                    }
                    Pilule { text: "Conversation"; la: c.agent === ""; onClicked: c.montrerAgent("") }
                    Repeater { model: c.agents.filter(a => !a.fini || a.id === c.agent); delegate: Pilule { required property var modelData; text: modelData.nom; tourne: !modelData.fini; la: c.agent === modelData.id; onClicked: c.montrerAgent(modelData.id) } }
                    Pilule { readonly property int n: c.agents.filter(a => a.fini).length; visible: n > 0; text: "Terminés (" + n + ")"; la: c.finis; onClicked: c.finis = !c.finis }
                }
                ListView {
                    visible: c.finis; Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16; Layout.preferredHeight: Math.min(contentHeight, principal.height * 0.4); clip: true; model: c.finis ? c.agents.filter(a => a.fini).reverse() : []; ScrollBar.vertical: Barre { }
                    delegate: Rectangle { id: af; required property var modelData; width: ListView.view.width; height: 40; radius: 8; color: ah.hovered ? Theme.surface2 : "transparent"; HoverHandler { id: ah; cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: c.montrerAgent(af.modelData.id) } Icone { x: 10; anchors.verticalCenter: parent.verticalCenter; taille: 14; nom: af.modelData.arrete ? "square" : "check" } Texte { x: 34; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 120; text: af.modelData.nom; font.pixelSize: 14 } Texte { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } text: af.modelData.statut; font.pixelSize: 12; color: Theme.discret } }
                }
                Rectangle { visible: c.agents.length > 0; Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
                // ---- fil : l'index 0 est le message le plus récent, en bas ----------------------------
                Item {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    component Fil: ListView {
                        id: li
                        property bool lecture: false
                        property int eclat: -1
                        anchors.fill: parent; clip: true; verticalLayoutDirection: ListView.BottomToTop; boundsBehavior: Flickable.StopAtBounds
                        spacing: 24; cacheBuffer: 1200; ScrollBar.vertical: Barre { }
                        header: Component { Item { width: 1; height: 24 } }
                        footer: Component { Item { width: 1; height: 24 } }
                        delegate: Component { Item {
                            id: di
                            required property string brut
                            required property int index
                            width: ListView.view.width; height: me.implicitHeight
                            Rectangle { visible: !li.lecture && (c.touches.includes(di.index) || li.eclat === di.index); anchors { fill: me; margins: -10 } radius: 12; color: Theme.teinte(Theme.attente, c.touches[c.touche] === di.index || li.eclat === di.index ? 0.18 : 0.07); border.width: c.touches[c.touche] === di.index ? 1 : 0; border.color: Theme.attente }
                            Message { id: me; donnees: JSON.parse(di.brut); chat: c.chat; vue: c; lecture: li.lecture; width: Math.min(c.colonne, di.width - 48); x: Math.max(24, (di.width - width) / 2) }
                        } }
                    }
                    Fil { id: fil; visible: c.agent === ""; model: c.chat.messages; Timer { id: eclat; interval: 1600; onTriggered: fil.eclat = -1 } }
                    Fil { id: vueAgent; visible: c.agent !== ""; lecture: true }
                    Texte { anchors.centerIn: parent; visible: c.agent === "" && fil.count === 0; text: "Écris ton premier message."; color: Theme.discret; font.pixelSize: Theme.sm }
                    Bouton { visible: c.agent === "" && !fil.atYEnd; implicitWidth: 38; implicitHeight: 38; icone: "arrow-down"; bulle: "Aller en bas"; petit: true; anchors { bottom: parent.bottom; bottomMargin: 10; horizontalCenter: parent.horizontalCenter } onClicked: fil.positionViewAtBeginning() }
                }
                // ---- saisie --------------------------------------------------------------------------
                Item {
                    Layout.fillWidth: true; implicitHeight: bas.implicitHeight + 16
                  ColumnLayout {
                    id: bas; width: Math.min(c.colonne, parent.width - 48); x: Math.max(24, (parent.width - width) / 2); y: 4; spacing: 8
                    Rectangle {
                        visible: c.chat.etat === "stopped"; Layout.fillWidth: true; implicitHeight: 60; radius: 12; color: Theme.teinte(Theme.attente, 0.12)
                        RowLayout { anchors { fill: parent; leftMargin: 14; rightMargin: 10 } ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: "Ce chat s'est arrêté"; font.pixelSize: 14; font.weight: Font.DemiBold } Texte { text: c.chat.sessionId ? "Le pont a redémarré : Claude n'est plus lancé pour cette conversation." : "Le pont a redémarré et on ne retrouve pas sa conversation : ferme cet onglet."; font.pixelSize: 13; color: Theme.encre2; Layout.fillWidth: true } } Bouton { petit: true; genre: "primaire"; text: "Reprendre la conversation"; visible: c.chat.sessionId !== ""; onClicked: pont.ouvrirSur(c.chat.machine, c.chat.cwd, c.chat.sessionId, c.chat.titre, c.chat.options) } }
                    }
                    RowLayout { visible: ["busy", "starting"].includes(c.chat.etat); spacing: 8; BusyIndicator { running: parent.visible && c.affiche; implicitWidth: 18; implicitHeight: 18; padding: 0; palette.dark: Theme.encre2 } Texte { text: c.chat.etat === "starting" ? "Démarrage…" : c.chat.moteur + " travaille…"; font.pixelSize: 13; color: Theme.encre2 } }
                    ColumnLayout {
                        visible: c.taches.length > 0; Layout.fillWidth: true; spacing: 4
                        Repeater { model: c.taches; delegate: RowLayout { id: tt; required property var modelData; spacing: 8; Icone { nom: tt.modelData.etat === "completed" ? "circle-check" : tt.modelData.etat === "in_progress" ? "circle-play" : "circle"; taille: 14; couleur: tt.modelData.etat === "completed" ? Theme.succes : tt.modelData.etat === "in_progress" ? Theme.encre : Theme.discret } Texte { text: tt.modelData.texte; font.pixelSize: 13; font.strikeout: tt.modelData.etat === "completed"; color: tt.modelData.etat === "in_progress" ? Theme.encre : Theme.discret; Layout.fillWidth: true } } }
                    }
                    Rectangle {
                        visible: !!c.citation; Layout.fillWidth: true; implicitHeight: 50; radius: 8; color: Theme.surface2; clip: true
                        Rectangle { width: 3; height: parent.height; color: Theme.traitFort }
                        ColumnLayout { x: 16; width: parent.width - 60; anchors.verticalCenter: parent.verticalCenter; spacing: 2; Texte { text: c.citation && c.citation.auteur === "claude" ? "Réponse à Claude" : "Réponse à ton message"; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.encre2 } Texte { text: c.citation ? c.citation.texte.replace(/\s+/g, " ").slice(0, 200) : ""; font.pixelSize: 13; color: Theme.encre2; Layout.fillWidth: true } }
                        Bouton { petit: true; genre: "plat"; icone: "x"; bulle: "Annuler la citation"; anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter } onClicked: { c.chat.citer("", "", false); c.saisir() } }
                    }
                    Flow {
                        visible: c.options; Layout.fillWidth: true; spacing: 6
                        Petit { genre: ""; libelles: c.listeModeles; valeur: c.reglages.model || ""; onChoisi: v => c.chat.regler("model", v) }
                        Petit { genre: ""; libelles: c.listeEfforts; valeur: c.reglages.effort || ""; onChoisi: v => c.chat.regler("effort", v) }
                        Petit { genre: ""; libelles: c.listeDroits; valeur: c.reglages.rights || "manual"; alerte: valeur === "bypassPermissions"; onChoisi: v => c.chat.regler("rights", v) }
                        Bouton { visible: !!c.reglages.provider; petit: true; text: "Revenir sur le compte"; onClicked: c.chat.compteClaude() }
                    }
                    Rectangle {
                        Layout.fillWidth: true; implicitHeight: sa.implicitHeight; radius: 16; color: Theme.sombre ? Theme.surface2 : Theme.surface; border.width: 1; border.color: saisie.activeFocus ? Theme.traitFort : Theme.trait
                        ColumnLayout {
                            id: sa
                            anchors { left: parent.left; right: parent.right } spacing: 0
                            Flow {
                                visible: c.pieces.length > 0; Layout.fillWidth: true; Layout.margins: 14; Layout.bottomMargin: 0; spacing: 8
                                Repeater {
                                    model: c.pieces
                                    delegate: Rectangle {
                                        id: vi
                                        required property var modelData
                                        required property int index
                                        readonly property bool image: modelData.genre === "image"
                                        width: image ? 64 : Math.min(260, dn.implicitWidth + 70); height: image ? 64 : 36; radius: 8; color: Theme.surface2; border.width: image ? 0 : 1; border.color: modelData.echec ? Theme.erreur : Theme.trait; clip: true
                                        Image { visible: vi.image; anchors.fill: parent; source: vi.modelData.vue || ""; sourceSize.width: 160; fillMode: Image.PreserveAspectCrop }
                                        Row { visible: !vi.image; x: 10; anchors.verticalCenter: parent.verticalCenter; spacing: 6; Icone { nom: vi.modelData.chemin ? "check" : "file"; taille: 14; anchors.verticalCenter: parent.verticalCenter } Texte { id: dn; width: Math.min(implicitWidth, 180); text: vi.modelData.nom + (vi.modelData.echec ? " · échec" : vi.modelData.chemin ? "" : " · " + vi.modelData.pct + " %"); font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideMiddle } }
                                        HoverHandler { id: vh } Bulle { visible: vh.hovered && !!vi.modelData.echec; text: vi.modelData.echec || "" }
                                        Bouton { petit: true; implicitWidth: 22; implicitHeight: 22; icone: "x"; tailleIcone: 12; bulle: "Retirer"; anchors { right: parent.right; top: parent.top; margins: vi.image ? 2 : 7 } onClicked: c.chat.retirer(vi.index) }
                                    }
                                }
                            }
                            ScrollView {
                                Layout.fillWidth: true; Layout.preferredHeight: Math.min(220, Math.max(52, saisie.implicitHeight))
                                TextArea {
                                    id: saisie
                                    placeholderText: "Écris à " + c.chat.moteur + "… (↑ messages précédents)"; wrapMode: TextArea.Wrap; color: Theme.encre; placeholderTextColor: Theme.discret; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; selectByMouse: true
                                    font.family: Theme.police; font.pixelSize: Theme.md; topPadding: 14; bottomPadding: 8; leftPadding: 16; rightPadding: 16; background: null; textFormat: TextEdit.PlainText
                                    onTextChanged: { c.pas = -1; bientot.restart(); suggere.restart() }
                                    onCursorPositionChanged: suggere.restart()
                                    onActiveFocusChanged: if (activeFocus) c.choisi(); else suggestions.items = []
                                    Accessible.name: "Message"
                                    Keys.onPressed: e => {
                                        const entree = e.key === Qt.Key_Return || e.key === Qt.Key_Enter
                                        if (suggestions.visible) {
                                            if (e.key === Qt.Key_Down || e.key === Qt.Key_Up) { suggestions.a = (suggestions.a + (e.key === Qt.Key_Down ? 1 : suggestions.items.length - 1)) % suggestions.items.length; e.accepted = true; return }
                                            if (entree || e.key === Qt.Key_Tab) { suggestions.prendre(suggestions.a); e.accepted = true; return }
                                            if (e.key === Qt.Key_Escape) { suggestions.items = []; e.accepted = true; return }
                                        }
                                        if (entree && !(e.modifiers & (Qt.ShiftModifier | Qt.ControlModifier))) { c.envoyer(); e.accepted = true }
                                        else if (e.matches(StandardKey.Paste)) e.accepted = c.chat.coller()
                                        else if (e.key === Qt.Key_Escape) { if (c.citation) c.chat.citer("", "", false); else if (!text && c.occupe) c.chat.arreter(); e.accepted = true }
                                        else if (e.key === Qt.Key_Backtab) { const o = ["manual", "acceptEdits", "plan"], v = o[(o.indexOf(c.reglages.rights) + 1) % 3]; c.chat.regler("rights", v); fen.dire("Droits : " + c.listeDroits.find(d => d[0] === v)[1]); e.accepted = true }
                                        else if ((e.key === Qt.Key_Up || e.key === Qt.Key_Down) && !e.modifiers && selectedText === "") { const haut = e.key === Qt.Key_Up; if (haut ? !text.slice(0, cursorPosition).includes("\n") : !text.slice(cursorPosition).includes("\n")) e.accepted = c.rappeler(haut) }
                                    }
                                    Timer { id: suggere; interval: 60; onTriggered: { if (!saisie.activeFocus) return; const r = JSON.parse(c.chat.completer(saisie.text.slice(0, saisie.cursorPosition))); suggestions.debut = r.debut; suggestions.items = r.items; suggestions.a = 0 } }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true; Layout.margins: 8; Layout.topMargin: 2; spacing: 2
                                component Outil: Bouton { petit: true; implicitWidth: 36; implicitHeight: 36; genre: "plat"; tailleIcone: 18 }
                                Outil { icone: "paperclip"; bulle: "Joindre une image ou un document"; onClicked: choixFichier.open() }
                                Outil { icone: "star"; bulle: "Messages enregistrés"; onClicked: fen.enregistres(c.chat, saisie.text, t => c.inserer(t)) }
                                Outil { icone: "mic"; bulle: fen.dictee === c ? "Arrêter la dictée" : "Dicter"; encre: fen.dictee === c ? Theme.erreur : hovered ? Theme.encre : Theme.encre2; onClicked: fen.dicter(fen.dictee === c ? null : c) }
                                Outil { icone: "waves"; bulle: "Parler à Jarvis de cette session"; encre: fen.jarvisChat === c.chat ? Theme.succes : hovered ? Theme.encre : Theme.encre2; onClicked: fen.parlerJarvis(fen.jarvisChat === c.chat ? null : c.chat) }
                                Rectangle { implicitWidth: 1; implicitHeight: 20; color: Theme.trait; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                                Bouton { petit: true; implicitHeight: 36; genre: "plat"; text: "Options"; encre: c.options || hovered ? Theme.encre : Theme.encre2; onClicked: c.options = !c.options }
                                Texte { text: [c.reglages.provider || "", c.reglages.model ? (c.listeModeles.find(m => m[0] === c.reglages.model) || ["", c.reglages.model])[1] : "", c.reglages.effort ? (c.listeEfforts.find(m => m[0] === c.reglages.effort) || ["", c.reglages.effort])[1] : "", (c.listeDroits.find(d => d[0] === (c.reglages.rights === "default" ? "manual" : c.reglages.rights || "manual")) || ["", ""])[1]].filter(x => x).join(" · "); font.pixelSize: 12; color: c.reglages.rights === "bypassPermissions" ? Theme.attente : Theme.discret; Layout.fillWidth: true }
                                Texte { visible: text !== ""; text: c.chat.secours; font.pixelSize: 12; font.weight: Font.Medium; color: Theme.attente }
                                Texte {
                                    visible: !!c.contexte && !!(c.contexte.pct || c.contexte.total); font.pixelSize: 12; rightPadding: 4
                                    text: c.contexte ? (principal.width > 620 ? "Contexte " : "") + [c.contexte.pct ? c.contexte.pct + " %" : "", c.contexte.total && principal.width > 480 ? Api.jetons(c.contexte.total) : ""].filter(x => x).join(" · ") : ""
                                    color: !c.contexte || !c.contexte.total ? Theme.discret : c.contexte.total >= c.contexte.seuil ? Theme.erreur : c.contexte.total >= c.contexte.seuil / 2 ? Theme.attente : Theme.succes
                                }
                                Outil { icone: "help"; bulle: "Raccourcis clavier"; onClicked: fen.raccourcis() }
                                Bouton { visible: c.occupe; implicitWidth: 36; implicitHeight: 36; petit: true; genre: "primaire"; icone: "stop"; bulle: "Arrêter (Échap)"; onClicked: c.chat.arreter() }
                                Bouton { visible: !c.occupe || saisie.text.trim() !== ""; implicitWidth: 36; implicitHeight: 36; petit: true; genre: "primaire"; icone: "arrow-up"; tailleIcone: 18; enabled: saisie.text.trim() !== "" || c.pieces.length > 0; bulle: "Envoyer (Entrée)"; onClicked: c.envoyer() }
                            }
                        }
                        Rectangle {
                            id: suggestions
                            property var items: []
                            property int debut: 0
                            property int a: 0
                            function prendre(i) { const it = items[i], p = saisie.cursorPosition, d = debut; items = []; saisie.remove(d, p); saisie.insert(d, it.texte); c.saisir() }
                            visible: items.length > 0; anchors { left: parent.left; right: parent.right; bottom: parent.top; bottomMargin: 6 } height: sl.implicitHeight + 12; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.traitFort
                            Column {
                                id: sl
                                x: 6; y: 6; width: parent.width - 12
                                Repeater { model: suggestions.items; delegate: Rectangle { id: su; required property var modelData; required property int index; width: sl.width; height: 36; radius: 8; color: index === suggestions.a ? Theme.surface2 : uh.hovered ? Theme.doux : "transparent"; HoverHandler { id: uh; cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: suggestions.prendre(su.index) } Texte { id: sut; x: 10; anchors.verticalCenter: parent.verticalCenter; text: su.modelData.titre; font.pixelSize: 14; font.weight: Font.DemiBold } Texte { x: sut.width + 22; width: parent.width - x - 10; anchors.verticalCenter: parent.verticalCenter; text: su.modelData.sous; font.pixelSize: 13; color: Theme.discret } } }
                            }
                        }
                    }
                  }
                }
            }
        }
    }
    Rectangle { visible: depot.containsDrag; anchors { fill: parent; margins: 8 } radius: 16; color: Theme.teinte(Theme.surface2, 0.94); border.width: 2; border.color: Theme.traitFort; Row { anchors.centerIn: parent; spacing: 10; Icone { nom: "paperclip"; taille: 20; couleur: Theme.encre } Texte { text: "Dépose pour joindre"; font.weight: Font.DemiBold } } }
    FileDialog { id: choixFichier; title: "Joindre des fichiers"; fileMode: FileDialog.OpenFiles; onAccepted: { for (const u of selectedFiles) c.chat.joindre(String(u)); c.saisir() } }
}
