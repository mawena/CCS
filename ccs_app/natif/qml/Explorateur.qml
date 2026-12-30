import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "ExplorateurOutils.js" as Outils

// Fichiers d'un dossier (files.js, files-manage.js) : arbre ou grille, recherche, gestion, fichier ouvert.
// `etroit` : une seule colonne (liste, puis fichier avec retour). `gestionnaire` : page Fichiers.
Item {
    id: explo
    property string machine: pont.machine
    property string racine: ""
    property bool etroit: false
    property bool grille: false
    property bool gestionnaire: false
    signal entrer(string rel)
    signal ajouterProjet(string chemin)

    property var dossiers: ({})            // rel → { entrees, coupe, echec, cours }
    property var ouverts: ({})
    property var rangs: []
    property string ouvert: ""             // chemin absolu du fichier affiché
    property int ligneVoulue: 0
    property var attendu: null
    property var presse: null
    property var trouves: null             // résultats de la recherche par nom
    property var vignettes: ({})
    property int versionVignettes: 0
    property var file: []
    property int lectures: 0
    property int generation: 0
    readonly property bool deux: !etroit && !grille && width >= 640
    readonly property bool modifie: !!lecteur.item && lecteur.item.modifie
    property alias requete: champ.text

    onRacineChanged: Qt.callLater(reinit)
    onMachineChanged: Qt.callLater(reinit)
    onVisibleChanged: if (visible) presse = Outils.copie()
    Component.onCompleted: Qt.callLater(reinit)

    property string cle: ""
    property bool absent: false
    function reinit() {
        // Racine retirée un moment (onglet quitté, connexion perdue) : on garde l'état, puis on relit.
        if (!racine) { absent = true; return }
        const k = machine + "\n" + racine
        if (k === cle) { if (absent) { absent = false; toutRelire() } return }
        absent = false; cle = k; generation++
        dossiers = ({}); ouverts = ({}); rangs = []; ouvert = ""; trouves = null; vignettes = ({}); file = []; lectures = 0
        champ.clear(); presse = Outils.copie()
        lire("")
        if (attendu) { const a = attendu; attendu = null; ouvrir(a.rel, a.ligne) }
    }
    function abs(rel) { return rel ? racine.replace(/\/$/, "") + "/" + rel : racine }
    function quitter(suite) { if (lecteur.item) lecteur.item.quitter(suite); else suite() }
    // Fichier cité dans le chat : chemin absolu ou relatif ; `ligne` : ligne à montrer.
    function ouvrir(cheminRelatif, ligne) {
        if (!racine || cle !== machine + "\n" + racine) { attendu = { rel: cheminRelatif, ligne: ligne }; if (racine) Qt.callLater(reinit); return }
        const c = cheminRelatif.startsWith("/") ? cheminRelatif : abs(cheminRelatif.replace(/^\.?\/+/, ""))
        quitter(() => { ouvert = ""; ligneVoulue = ligne || 0; ouvert = c })
    }

    function lire(rel) {
        const g = generation
        const avant = dossiers[rel]
        const d = Object.assign({}, dossiers); d[rel] = { entrees: avant ? avant.entrees : [], cours: !avant, echec: "", coupe: false }; dossiers = d; composer()
        Api.sur(machine, "files.list", { root: racine, rel: rel }, (r, e) => {
            if (g !== generation) return
            const n = Object.assign({}, dossiers); n[rel] = { entrees: e ? [] : r.entries, coupe: !e && r.truncated, echec: e, cours: false }; dossiers = n; composer()
        })
    }
    function toutRelire() { const o = Object.keys(ouverts).filter(k => ouverts[k]); dossiers = ({}); lire(""); o.forEach(lire) }
    function composer() {
        const out = []
        const ajouter = (rel, niveau) => {
            const d = dossiers[rel]
            if (!d || d.cours) { out.push({ t: "info", texte: "Lecture…", niveau: niveau }); return }
            if (d.echec) { out.push({ t: "erreur", texte: d.echec, rel: rel, niveau: niveau }); return }
            if (!d.entrees.length) out.push({ t: rel ? "info" : "vide", texte: "Dossier vide.", niveau: niveau })
            for (const e of d.entrees) {
                out.push({ t: "entree", e: e, parent: rel, niveau: niveau })
                if (e.dir && ouverts[e.path]) ajouter(e.path, niveau + 1)
            }
            if (d.coupe) out.push({ t: "info", texte: "(dossier trop long : liste coupée)", niveau: niveau })
        }
        if (racine) ajouter("", 0)
        const y = arbre.contentY - arbre.originY
        rangs = out
        arbre.forceLayout(); arbre.contentY = arbre.originY + Math.max(0, Math.min(y, arbre.contentHeight - arbre.height))
    }
    function deplier(rel, forcer) {
        const o = Object.assign({}, ouverts); o[rel] = forcer || !o[rel]; ouverts = o
        if (o[rel] && (forcer || !dossiers[rel])) lire(rel); else composer()
    }

    // ---- recherche par nom -----------------------------------------------------------------------
    Timer { id: attente; interval: 300; onTriggered: explo.chercher() }
    function chercher() {
        const q = champ.text.trim(), g = generation
        if (!q) { trouves = null; return }
        trouves = { cours: true, q: q, entrees: [] }
        Api.sur(machine, "files.search", { root: racine, query: q }, (r, e) => {
            if (g !== generation || q !== champ.text.trim()) return
            trouves = { q: q, echec: e, entrees: e ? [] : r.entries.filter(f => !f.dir), coupe: !e && r.truncated }
        })
    }

    // ---- vignettes (images) ----------------------------------------------------------------------
    function vignette(e) {
        const c = abs(e.path)
        if (vignettes[c] !== undefined || e.size > 3 * 1024 * 1024) return
        vignettes[c] = ""; file.push(c); pomper()
    }
    function pomper() {
        const g = generation
        while (lectures < 2 && file.length) {
            const c = file.shift(); lectures++
            Api.sur(machine, "files.image", { path: c }, (r, e) => {
                if (g !== generation) return
                lectures--
                if (!e) { vignettes[c] = "data:" + r.mime + ";base64," + r.data; versionVignettes++ }
                pomper()
            })
        }
    }

    // ---- gestion ---------------------------------------------------------------------------------
    function nommer(titre, valeur, bouton, suite) { fen.demander({ titre: titre, valeur: valeur, libelle: "Nom", bouton: bouton }, t => { const n = String(t).trim(); if (n) suite(n) }) }
    // Après un changement dans le dossier `rel` : on le relit (en l'ouvrant s'il le faut).
    function relire(rel) { if (rel && !grille) deplier(rel, true); else if (rel) explo.entrer(rel); else lire("") }
    function creer(rel, sorte) {
        const d = abs(rel)
        nommer(sorte === "dir" ? "Nouveau dossier" : "Nouveau fichier", "", "Créer", n =>
            Api.sur(machine, sorte === "dir" ? "files.mkdir" : "files.create", { dir: d, name: n }, (r, e) => { if (e) fen.dire(e, "error"); else relire(rel) }))
    }
    function envoyer(rel) {
        if (typeof pont.envoyer !== "function") { fen.dire("L'envoi de fichiers n'est pas encore disponible dans cette version.", "error"); return }
        choix.rel = rel; choix.open()
    }
    function preparer(rel, adresses) {
        const d = abs(rel), m = machine, g = generation
        const liste = adresses.map(u => ({ url: String(u), nom: decodeURIComponent(String(u).split("/").pop()) }))
        Api.sur(m, "files.list", { root: d, rel: "" }, (r, e) => {
            if (e) { fen.dire(e, "error"); return }
            const la = r.entries.map(f => f.name), doubles = liste.filter(f => la.indexOf(f.nom) >= 0)
            if (!doubles.length) { transmettre(m, d, rel, g, liste, []); return }
            fen.choisir({ titre: doubles.length === 1 ? "Remplacer « " + doubles[0].nom + " » ?" : "Remplacer " + doubles.length + " fichiers ?",
                corps: "Un fichier de ce nom existe déjà dans ce dossier.",
                choix: [{ value: "passer", label: doubles.length === liste.length ? "Ne rien envoyer" : "Garder l'existant" }, { value: "remplacer", label: "Remplacer", danger: true }] },
                v => transmettre(m, d, rel, g, v === "remplacer" ? liste : liste.filter(f => la.indexOf(f.nom) < 0), v === "remplacer" ? la : []))
        })
    }
    function transmettre(m, d, rel, g, liste, existants) {
        if (!liste.length) return
        const f = liste[0]
        fen.dire("Envoi de « " + f.nom + " »…")
        pont.envoyer(m, d, f.url, existants.indexOf(f.nom) >= 0, erreur => {
            if (erreur) fen.dire(erreur, "error")
            else { fen.dire("« " + f.nom + " » envoyé.", "success"); if (g === generation) relire(rel) }
            transmettre(m, d, rel, g, liste.slice(1), existants)
        })
    }
    function oublier(chemin) { if (ouvert === chemin || ouvert.startsWith(chemin + "/")) ouvert = "" }
    function renommer(e, parent) {
        const c = abs(e.path)
        nommer("Renommer « " + e.name + " »", e.name, "Renommer", n => {
            if (n === e.name) return
            Api.sur(machine, "files.rename", { path: c, name: n, root: racine }, (r, err) => { if (err) { fen.dire(err, "error"); return } oublier(c); relire(parent) })
        })
    }
    function supprimer(e, parent) {
        const c = abs(e.path), m = machine, d = racine
        Api.sur(m, "files.info", { path: c }, (i, err) => {
            if (err) { fen.dire(err, "error"); return }
            const corps = i.dir ? (i.count ? "Ce dossier et les " + i.count + " éléments qu'il contient seront supprimés pour de bon." : "Ce dossier vide sera supprimé.")
                                : "Ce fichier (" + Api.octets(i.size) + ") sera supprimé pour de bon."
            fen.confirmer({ titre: "Supprimer « " + e.name + " » ?", corps: corps, bouton: "Supprimer", danger: true }, () =>
                Api.sur(m, "files.delete", { path: c, root: d }, (r, e2) => { if (e2) { fen.dire(e2, "error"); return } oublier(c); fen.dire("« " + e.name + " » supprimé."); relire(parent) }))
        })
    }
    function retenir(e, mode) {
        Outils.retenir({ machine: machine, chemin: abs(e.path), nom: e.name, mode: mode }); presse = Outils.copie()
        fen.dire("« " + e.name + " » " + (mode === "move" ? "coupé" : "copié") + " : ouvre le menu « ⋯ » d'un dossier, puis « Coller ici ».")
    }
    function coller(rel) {
        const p = Outils.copie()
        if (!p) return
        if (p.machine !== machine) { fen.dire("Cet élément vient d'une autre machine : le collage n'est possible que sur la même.", "error"); return }
        Api.sur(machine, "files.paste", { path: p.chemin, dir: abs(rel), mode: p.mode, root: racine }, (r, e) => {
            if (e) { fen.dire(e, "error"); return }
            fen.dire("« " + p.nom + " » " + (p.mode === "move" ? "déplacé" : "copié") + ".", "success")
            if (p.mode === "move") { Outils.retenir(null); presse = null; oublier(p.chemin); if (grille) lire(""); else { if (rel) { const o = Object.assign({}, ouverts); o[rel] = true; ouverts = o } toutRelire() } }
            else relire(rel)
        })
    }
    function zipper(e) {
        const m = machine
        fen.dire("Archive de « " + e.name + " » en préparation…")
        Api.sur(m, "files.archive", { path: abs(e.path) }, (a, err) => {
            if (err) { fen.dire(err, "error"); return }
            pont.exporter(m, "files.download", JSON.stringify({ archive: a.archive, name: a.name }), (chemin, e2) => fen.dire(e2 || "Enregistré : " + chemin, e2 ? "error" : "success"))
        })
    }
    function actions(e, parent) {
        const p = Outils.copie()
        const communes = [{ label: "Copier", icone: "copy", run: () => retenir(e, "copy") }, { label: "Couper", icone: "scissors", run: () => retenir(e, "move") },
            { label: "Renommer", icone: "pencil", run: () => renommer(e, parent) }, { label: "Supprimer", icone: "trash", danger: true, run: () => supprimer(e, parent) }]
        let l
        if (e.dir) {
            l = [{ label: "Nouveau fichier ici", icone: "file-plus", run: () => creer(e.path, "file") }, { label: "Nouveau dossier ici", icone: "folder-plus", run: () => creer(e.path, "dir") },
                 { label: "Envoyer un fichier ici", icone: "upload", run: () => envoyer(e.path) }]
            if (p) l.push({ label: "Coller « " + p.nom + " » ici", icone: "paste", run: () => coller(e.path) })
            if (gestionnaire) l.push({ label: "Ouvrir ce dossier", icone: "folder-open", run: () => explo.entrer(e.path) }, { label: "Ajouter aux projets de CCS", icone: "folder-plus", run: () => explo.ajouterProjet(abs(e.path)) })
            l.push({ label: "Télécharger (.zip)", icone: "download", run: () => zipper(e) })
        } else l = [{ label: "Télécharger", icone: "download", run: () => pont.telecharger(machine, abs(e.path)) }]
        fen.menu(l.concat([null], communes))
    }
    function voirPleinEcran() {
        visionneuse.montrer(machine, [{ genre: Outils.genre(ouvert), ou: { path: ouvert }, nom: ouvert.split("/").pop() }], 0)
    }

    FileDialog { id: choix; property string rel: ""; title: "Envoyer des fichiers"; fileMode: FileDialog.OpenFiles; onAccepted: explo.preparer(rel, selectedFiles.map(u => String(u))) }
    Visionneuse { id: visionneuse }

    component Marque: Text {
        property string signe: ""
        text: signe; visible: signe !== ""; font.family: Theme.mono; font.pixelSize: 12; font.weight: Font.Bold
        color: signe === "M" || signe === "T" ? Theme.attente : signe === "A" ? Theme.succes : signe === "D" ? Theme.erreur : Theme.discret
        Accessible.name: ({ M: "modifié", A: "ajouté", "?": "nouveau", D: "supprimé" })[signe] || signe
    }
    component Vignette: Item {
        id: vg
        property var entree: null
        property int taille: 16
        readonly property string adresse: { explo.versionVignettes; return entree && !entree.dir ? explo.vignettes[explo.abs(entree.path)] || "" : "" }
        readonly property bool image: !!entree && !entree.dir && Outils.genre(entree.name) === "image"
        implicitWidth: taille; implicitHeight: taille
        onEntreeChanged: if (image) explo.vignette(entree)
        Component.onCompleted: if (image) explo.vignette(entree)
        Icone { anchors.centerIn: parent; visible: img.status !== Image.Ready; nom: vg.entree ? Outils.icone(vg.entree.name, vg.entree.dir) : "file"; taille: vg.taille; couleur: vg.entree && vg.entree.dir ? Theme.encre : Theme.encre2 }
        Image { id: img; anchors.fill: parent; source: vg.adresse; sourceSize: Qt.size(vg.taille * 2, vg.taille * 2); fillMode: Image.PreserveAspectCrop; clip: true; asynchronous: true }
    }

    ColumnLayout {
        id: navig
        visible: explo.deux || explo.ouvert === ""
        width: explo.deux ? Math.min(380, explo.width * 0.4) : explo.width; height: explo.height; spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.topMargin: 4; spacing: 6
            Champ { id: champ; Layout.fillWidth: true; implicitHeight: 36; leftPadding: 34; placeholderText: "Chercher un fichier par nom"; onTextChanged: attente.restart()
                Icone { nom: "search"; taille: 15; x: 11; anchors.verticalCenter: parent.verticalCenter } }
        }
        Flow {
            visible: !champ.text; Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.topMargin: 6; Layout.bottomMargin: 6; spacing: 6
            Bouton { petit: true; icone: "file-plus"; text: "+ Fichier"; enabled: explo.racine !== ""; onClicked: explo.creer("", "file") }
            Bouton { petit: true; icone: "folder-plus"; text: "+ Dossier"; enabled: explo.racine !== ""; onClicked: explo.creer("", "dir") }
            Bouton { petit: true; icone: "upload"; text: "Envoyer"; enabled: explo.racine !== ""; onClicked: explo.envoyer("") }
            Bouton { visible: !!explo.presse; petit: true; icone: "paste"; text: explo.presse ? "Coller « " + explo.presse.nom + " »" : ""; width: Math.min(implicitWidth, navig.width - 24); onClicked: explo.coller("") }
            Bouton { petit: true; genre: "plat"; icone: "refresh"; bulle: "Actualiser"; onClicked: explo.toutRelire() }
        }
        ListView {
            id: resultats
            visible: champ.text !== ""; Layout.fillWidth: true; Layout.fillHeight: true; Layout.topMargin: 6; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            model: explo.trouves ? explo.trouves.entrees : []
            header: Texte {
                width: resultats.width; leftPadding: 20; rightPadding: 20; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: Theme.sm; color: Theme.discret
                height: text === "" ? 0 : contentHeight + 12; clip: true
                text: !explo.trouves || explo.trouves.cours ? "Recherche…" : explo.trouves.echec ? explo.trouves.echec : !explo.trouves.entrees.length ? "Aucun fichier nommé « " + explo.trouves.q + " »." : explo.trouves.coupe ? "Trop de résultats : précise ta recherche." : ""
            }
            delegate: Item {
                id: rt
                required property var modelData
                width: ListView.view.width; height: 46
                Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8 } radius: 6; color: rh.hovered ? Theme.doux : "transparent" }
                Icone { x: 20; anchors.verticalCenter: parent.verticalCenter; nom: Outils.icone(rt.modelData.name, false); taille: 16 }
                Texte { x: 46; y: 5; width: parent.width - 66; text: rt.modelData.name; font.pixelSize: 14; font.weight: Font.DemiBold }
                Texte { x: 46; y: 25; width: parent.width - 66; text: rt.modelData.path.indexOf("/") >= 0 ? rt.modelData.path.slice(0, rt.modelData.path.lastIndexOf("/")) : ""; font.pixelSize: 12; color: Theme.discret }
                HoverHandler { id: rh; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: explo.ouvrir(rt.modelData.path) }
            }
        }
        ListView {
            id: arbre
            visible: champ.text === "" && !explo.grille; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            model: explo.grille ? [] : explo.rangs
            delegate: Item {
                id: en
                required property var modelData
                readonly property var e: modelData.e || null
                readonly property real retrait: modelData.niveau * 18
                readonly property bool la: !!e && explo.ouvert === explo.abs(e.path)
                width: ListView.view.width; height: modelData.t === "vide" ? 150 : modelData.t === "erreur" ? 80 : 36
                Column {
                    visible: en.modelData.t === "vide"; anchors.centerIn: parent; width: parent.width - 32; spacing: 8
                    Icone { nom: "folder"; taille: 36; anchors.horizontalCenter: parent.horizontalCenter }
                    Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "Ce dossier est vide." }
                    Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Theme.discret; font.pixelSize: Theme.sm; text: "Crée un fichier ou envoies-en un avec les boutons ci-dessus." }
                }
                Texte { visible: en.modelData.t === "info"; x: 44 + en.retrait; width: parent.width - x - 8; anchors.verticalCenter: parent.verticalCenter; text: en.modelData.texte || ""; color: Theme.discret; font.pixelSize: Theme.sm }
                Column {
                    visible: en.modelData.t === "erreur"; x: 20 + en.retrait; width: parent.width - x - 16; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                    Texte { width: parent.width; text: en.modelData.texte || ""; color: Theme.erreur; font.pixelSize: Theme.sm }
                    Bouton { petit: true; text: "Réessayer"; icone: "refresh"; onClicked: explo.lire(en.modelData.rel) }
                }
                Item {
                    visible: !!en.e; anchors.fill: parent
                    Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8 } radius: 6; color: en.la ? Theme.surface2 : eh.hovered ? Theme.doux : "transparent" }
                    Icone { visible: !!en.e && en.e.dir; x: 14 + en.retrait; anchors.verticalCenter: parent.verticalCenter; taille: 14; nom: en.e && explo.ouverts[en.e.path] ? "chevron-down" : "chevron-right"; couleur: Theme.discret }
                    Vignette { x: 34 + en.retrait; anchors.verticalCenter: parent.verticalCenter; entree: en.e; taille: 18 }
                    Texte { x: 60 + en.retrait; width: parent.width - x - 100; anchors.verticalCenter: parent.verticalCenter; text: en.e ? en.e.name : ""; font.pixelSize: 14 }
                    HoverHandler { id: eh; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: if (en.e) { if (en.e.dir) explo.deplier(en.e.path); else explo.ouvrir(en.e.path) } }
                    TapHandler { acceptedButtons: Qt.RightButton; onTapped: if (en.e) explo.actions(en.e, en.modelData.parent) }
                    Marque { anchors { right: boutons.left; rightMargin: 6; verticalCenter: parent.verticalCenter } signe: en.e ? en.e.mark || "" : "" }
                    Row {
                        id: boutons
                        anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        Bouton { visible: !!en.e && !en.e.dir; opacity: eh.hovered || en.la ? 1 : 0; petit: true; implicitWidth: 30; implicitHeight: 30; genre: "plat"; icone: "download"; bulle: "Télécharger"; onClicked: pont.telecharger(explo.machine, explo.abs(en.e.path)) }
                        Bouton { petit: true; implicitWidth: 30; implicitHeight: 30; genre: "plat"; icone: "ellipsis"; bulle: "Actions"; onClicked: explo.actions(en.e, en.modelData.parent) }
                    }
                }
            }
        }
        GridView {
            id: tuiles
            readonly property var racineLue: explo.dossiers[""] || ({ cours: true, entrees: [] })
            visible: champ.text === "" && explo.grille; Layout.fillWidth: true; Layout.fillHeight: true; Layout.leftMargin: 8; Layout.rightMargin: 8; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            cellWidth: width / Math.max(2, Math.floor(width / 150)); cellHeight: 132
            model: explo.grille ? racineLue.entrees : []
            Texte { anchors.centerIn: parent; width: parent.width - 32; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Theme.discret; font.pixelSize: Theme.sm
                visible: tuiles.count === 0; text: tuiles.racineLue.cours ? "Lecture…" : tuiles.racineLue.echec || "Ce dossier est vide. Crée un fichier ou envoies-en un avec les boutons ci-dessus." }
            delegate: Item {
                id: tu
                required property var modelData
                width: tuiles.cellWidth; height: tuiles.cellHeight
                Rectangle { anchors { fill: parent; margins: 4 } radius: 12; color: th.hovered ? Theme.surface2 : "transparent"; border.width: 1; border.color: Theme.trait }
                HoverHandler { id: th; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: if (tu.modelData.dir) explo.entrer(tu.modelData.path); else explo.ouvrir(tu.modelData.path) }
                TapHandler { acceptedButtons: Qt.RightButton; onTapped: explo.actions(tu.modelData, "") }
                Vignette { anchors.horizontalCenter: parent.horizontalCenter; y: 18; entree: tu.modelData; taille: 56 }
                Text { x: 10; y: 84; width: parent.width - 20; height: 38; text: tu.modelData.name; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere; maximumLineCount: 2; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter; color: Theme.encre; font.family: Theme.police; font.pixelSize: 13 }
                Marque { x: 12; y: 10; signe: tu.modelData.mark || "" }
                Bouton { anchors { right: parent.right; top: parent.top; margins: 6 } petit: true; implicitWidth: 30; implicitHeight: 30; genre: "plat"; icone: "ellipsis"; bulle: "Actions"; onClicked: explo.actions(tu.modelData, "") }
            }
        }
    }
    Rectangle { visible: explo.deux; x: navig.width; width: 1; height: parent.height; color: Theme.trait }
    Item {
        visible: explo.deux || explo.ouvert !== ""
        x: explo.deux ? navig.width + 1 : 0; width: parent.width - x; height: parent.height
        Texte { anchors.centerIn: parent; visible: explo.ouvert === ""; text: "Choisis un fichier."; color: Theme.discret; font.pixelSize: Theme.sm }
        Loader {
            id: lecteur
            anchors.fill: parent; active: explo.ouvert !== ""
            sourceComponent: Component {
                ExplorateurFichier {
                    machine: explo.machine; chemin: explo.ouvert; ligne: explo.ligneVoulue; retourPossible: !explo.deux
                    onRevenir: explo.ouvert = ""
                    onVoir: explo.voirPleinEcran()
                }
            }
        }
    }
}
