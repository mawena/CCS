import QtQuick
import QtQuick.Layouts

// Projets et conversations d'une machine (contenu d'un nœud de l'arbre, comme sur le web).
Column {
    id: l
    property string machine: ""
    property string requete: ""
    property bool visibleIci: true
    property var donnees: null
    property string echec: ""
    // plusieurs machines dépliées à la fois : quelques lignes chacune, le reste par « Voir plus »
    readonly property int peu: atelier.arbre && !requete && !favoris ? 6 : 0
    property int nProjets: peu || 40
    property int nConv: peu || 60
    property var plies: Api.memoire("plies", {})
    readonly property var marques: donnees ? donnees.marks || {} : {}
    readonly property bool favoris: atelier.importants
    readonly property var projets: { const epingle = p => (marques[p.cwd] || {}).pinned || 0, t = donnees ? (donnees.entries || []).filter(x => x.cwd && (!favoris || (marques[x.cwd] || {}).important)) : []; return [...t.filter(epingle).sort((a, b) => epingle(a) - epingle(b)), ...t.filter(p => !epingle(p))] }
    readonly property var conversations: donnees ? (donnees.conversations || []).filter(x => !favoris || x.important) : []
    readonly property bool aFavoris: !!donnees && ((donnees.entries || []).some(p => (marques[p.cwd] || {}).important) || (donnees.conversations || []).some(c => c.important))
    readonly property var ouvertes: pont.discussions.filter(c => c.machine === machine).map(c => c.sessionId)
    spacing: 2
    function lire() {
        const q = requete
        Api.sur(machine, "projects.list", q ? { query: q } : {}, (r, e) => { if (typeof requete === "undefined" || q !== requete) return; echec = e; if (!e) donnees = r })
    }
    onRequeteChanged: { nProjets = peu || 40; nConv = peu || 60; lire() }
    Component.onCompleted: lire()
    Connections { target: pont; function onEvenementDe(m, nom, d) { if (m === l.machine && nom === "reconnected") l.lire() } }
    Connections { target: fen; function onRelireListes() { l.lire() } }
    Timer { interval: 60000; repeat: true; running: l.visibleIci && fen.active; onTriggered: l.lire() }
    function plier(cle) { const v = Object.assign({}, plies); v[cle] = !v[cle]; plies = v; Api.retenir("plies", v) }
    function marquer(p, change) { Api.sur(machine, "projects.mark", Object.assign({ cwd: p.cwd }, change), (r, e) => e ? fen.dire(e, "error") : lire()) }
    function menuProjet(p) {
        const m = marques[p.cwd] || {}
        fen.menu([
            { label: "Ouvrir le projet", icone: "folder-open", run: () => atelier.ouvrirProjet(machine, p.cwd) },
            { label: "Nouveau chat", icone: "plus", disabled: !p.exists, run: () => fen.nouvelle(p.cwd, "", machine) },
            { label: "Terminal", icone: "terminal", disabled: !p.exists, run: () => pont.ouvrirTerminal(machine, p.cwd, "", "") },
            { label: "Copier le chemin", icone: "copy", run: () => fen.copier(p.cwd) }, null,
            { label: m.pinned ? "Désépingler" : "Épingler en haut", icone: "pin", run: () => marquer(p, { pinned: !m.pinned }) },
            { label: m.important ? "Ne plus marquer important" : "Marquer important", icone: "star", run: () => marquer(p, { important: !m.important }) },
            { label: "Couleur…", icone: "circle", run: () => fen.choisir({ titre: "Couleur de " + p.name, choix: [...Object.keys(Api.couleurs).map(c => ({ value: c, label: c, primaire: c === m.color })), ...(m.color ? [{ value: "", label: "Aucune" }] : [])] }, v => marquer(p, { color: v })) },
            { label: "Étiquette…", icone: "tag", run: () => fen.demander({ titre: "Étiquette de " + p.name, valeur: m.label || "", libelle: "Étiquette (vide : aucune)", bouton: "Enregistrer", max: 24 }, v => marquer(p, { label: v.trim() })) }, null,
            { label: "Renommer…", icone: "pencil", disabled: !p.exists, run: () => fen.demander({ titre: "Renommer « " + p.name + " »", valeur: p.name, libelle: "Nouveau nom du dossier", bouton: "Renommer", max: 120, verifier: (v, ok) => { const n = v.trim(); if (!n) return ok("Donne un nom au dossier."); if (n === p.name) return ok("", ""); Api.sur(machine, "projects.rename", { path: p.cwd, name: n }, (r, e) => ok(e, r.cwd)) } }, v => { if (v) { fen.dire("Projet renommé : " + Api.base(v)); lire() } }) },
            { label: "Retirer de la liste…", icone: "trash", danger: true, run: () => fen.confirmer({ titre: "Retirer « " + p.name + " » de la liste ?", corps: "Le dossier et ses conversations ne sont pas effacés ; le projet revient dans la liste si une nouvelle conversation y démarre.", bouton: "Retirer", danger: true }, () => Api.sur(machine, "projects.remove", { cwd: p.cwd }, (r, e) => { fen.dire(e || "« " + p.name + " » retiré de la liste.", e ? "error" : "info"); lire() })) }])
    }
    component Titre: Item {
        id: tt
        property string cle: ""
        property string texte: ""
        property int nombre: 0
        property string ajouter: ""
        signal ajout()
        width: l.width; height: 34
        Icone { x: 4; anchors.verticalCenter: parent.verticalCenter; nom: l.plies[tt.cle] ? "chevron-right" : "chevron-down"; taille: 14 }
        Texte { id: tl; x: 24; anchors.verticalCenter: parent.verticalCenter; text: tt.texte.toUpperCase(); font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6; color: Theme.discret }
        Texte { anchors { left: tl.right; leftMargin: 8; verticalCenter: parent.verticalCenter } text: tt.nombre || ""; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.encre2 }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: l.plier(tt.cle) }
        Bouton { visible: tt.ajouter !== ""; petit: true; genre: "plat"; icone: "plus"; bulle: tt.ajouter; anchors { right: parent.right; verticalCenter: parent.verticalCenter } onClicked: tt.ajout() }
    }
    Vide { width: l.width; visible: !l.donnees; text: l.echec || "Lecture…"; leftPadding: 8 }
    Bouton { visible: l.echec !== "" && !l.donnees; petit: true; genre: "plat"; icone: "refresh"; text: "Réessayer"; onClicked: { l.echec = ""; l.lire() } }
    Vide { width: l.width; leftPadding: 8; visible: !!l.donnees && !l.projets.length && !l.conversations.length; text: l.favoris ? "Rien n'est marqué important ici." : l.requete ? "Rien trouvé pour « " + l.requete + " »." : "Aucun projet ni conversation pour l'instant." }
    Titre { visible: !!l.donnees; cle: "projets"; texte: "Projets"; nombre: l.projets.length; ajouter: "Ajouter un projet"; onAjout: fen.ajouterProjet(l.machine, () => l.lire()) }
    Repeater {
        model: l.plies.projets ? [] : l.projets.slice(0, l.nProjets)
        delegate: Item {
            id: pr
            required property var modelData
            readonly property var m: l.marques[modelData.cwd] || {}
            readonly property bool maison: modelData.name === "~"
            readonly property bool la: atelier.projet === modelData.cwd && atelier.projetMachine === l.machine
            width: l.width; height: 52
            Rectangle { anchors.fill: parent; radius: 8; color: pr.la ? Theme.surface2 : ps.hovered ? Theme.doux : "transparent" }
            HoverHandler { id: ps; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: atelier.ouvrirProjet(l.machine, pr.modelData.cwd) }
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: l.menuProjet(pr.modelData) }
            Rectangle {
                x: 6; width: 34; height: 34; radius: 8; anchors.verticalCenter: parent.verticalCenter; color: pr.maison ? Theme.surface2 : Api.couleurs[pr.m.color] || Api.teinteProjet(pr.modelData.name)
                Texte { visible: !pr.maison; anchors.centerIn: parent; text: Api.initiales(pr.modelData.name); color: "#fff"; font.pixelSize: 12; font.weight: Font.Bold }
                Icone { visible: pr.maison; anchors.centerIn: parent; nom: "house"; couleur: Theme.encre }
            }
            Row {
                x: 50; y: 7; spacing: 5; width: parent.width - 50 - (ps.hovered ? actes.width + 6 : 6); clip: true
                Icone { visible: !!pr.m.pinned; nom: "pin"; taille: 13; anchors.verticalCenter: parent.verticalCenter }
                Icone { visible: !!pr.m.important; nom: "star"; taille: 13; couleur: Theme.attente; anchors.verticalCenter: parent.verticalCenter }
                Texte { text: pr.modelData.name; font.weight: Font.DemiBold; font.pixelSize: 14 }
                Rectangle { visible: !!pr.m.label; anchors.verticalCenter: parent.verticalCenter; width: et.implicitWidth + 10; height: 17; radius: 5; color: Theme.surface2; Texte { id: et; anchors.centerIn: parent; text: pr.m.label || ""; font.pixelSize: 11; color: Theme.encre2 } }
            }
            Row {
                x: 50; y: 28; spacing: 8
                Row { spacing: 4; Icone { visible: pr.modelData.total > 0; nom: "message"; taille: 12; anchors.verticalCenter: parent.verticalCenter } Texte { text: pr.modelData.total || "Aucune conversation"; font.pixelSize: 12; color: Theme.discret } }
                Row { visible: pr.modelData.open > 0; spacing: 5; Rectangle { width: 7; height: 7; radius: 4; color: Theme.succes; anchors.verticalCenter: parent.verticalCenter } Texte { text: Api.s(pr.modelData.open, "ouverte"); font.pixelSize: 12 } }
            }
            Row {
                id: actes
                visible: ps.hovered; anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                Bouton { visible: pr.modelData.exists; petit: true; implicitWidth: 28; genre: "plat"; icone: "plus"; bulle: "Nouveau chat"; onClicked: fen.nouvelle(pr.modelData.cwd, "", l.machine) }
                Bouton { visible: pr.modelData.exists; petit: true; implicitWidth: 28; genre: "plat"; icone: "terminal"; bulle: "Terminal dans ce projet"; onClicked: pont.ouvrirTerminal(l.machine, pr.modelData.cwd, "", "") }
                Bouton { petit: true; implicitWidth: 28; genre: "plat"; icone: "ellipsis"; bulle: "Actions"; onClicked: l.menuProjet(pr.modelData) }
            }
        }
    }
    Bouton { visible: !l.plies.projets && l.projets.length > l.nProjets; width: l.width; petit: true; genre: "plat"; text: "Voir plus de projets (" + (l.projets.length - l.nProjets) + ")"; onClicked: l.nProjets += 40 }
    Titre { visible: !!l.donnees; cle: "conversations"; texte: "Conversations récentes"; nombre: l.conversations.length }
    Repeater {
        model: l.plies.conversations ? [] : l.conversations.slice(0, l.nConv)
        delegate: LigneConversation { required property var modelData; width: l.width; c: modelData; machine: l.machine; ouverte: l.ouvertes.includes(modelData.session_id); onChange: l.lire() }
    }
    Bouton { visible: !l.plies.conversations && l.conversations.length > l.nConv; width: l.width; petit: true; genre: "plat"; text: "Voir plus de conversations (" + (l.conversations.length - l.nConv) + ")"; onClicked: l.nConv += 60 }
    Bouton { visible: !!l.donnees; width: l.width; petit: true; genre: "plat"; aGauche: true; icone: "trash"; text: "Corbeille"; onClicked: fen.corbeille(l.machine, () => l.lire()) }
}
