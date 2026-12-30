import QtQuick
import QtQuick.Layouts

// Page « Coffre » (web/coffre.js) : création, ouverture, entrées, journal.
Page {
    id: p
    titre: "Coffre"
    property string vue: "lecture"               // lecture | erreur | creer | ferme | ouvert
    property string echec: ""
    property var st: null
    property double jusque: 0
    property string onglet: "entrees"
    property var entrees: null
    property var journal: null
    property string echecCorps: ""
    property int gen: 0
    property string reste: ""
    property bool occupe: false
    property string souci: ""                    // erreur du formulaire affiché

    CoffreOutils { id: o }

    function vider() { maitre.text = ""; maitre2.text = ""; ouvrirChamp.text = ""; ajValeur.text = "" }
    function lire() {
        const g = ++gen
        vider(); entrees = null; journal = null; echecCorps = ""; souci = ""; vue = "lecture"
        o.appel("coffre.status", {}, (r, e) => {
            if (g !== gen) return
            if (e) { echec = e; vue = "erreur"; return }
            st = r
            jusque = r.ouvert && !r.permanent ? o.echeance(r.expire_a, 3600000) : 0
            if (!r.initialise) vue = "creer"
            else if (!r.ouvert) vue = "ferme"
            else { vue = "ouvert"; compter(); corps(g) }
        })
    }
    function corps(g) {
        if (onglet === "journal") o.appel("coffre.journal", { limite: 100 }, (r, e) => { if (g !== gen) return; if (e) echecCorps = e; else journal = r.journal || [] })
        else o.appel("coffre.lister", {}, (r, e) => {
            if (g !== gen) return
            if (r.error === "ferme") { lire(); return }
            if (e) echecCorps = e; else entrees = r.entrees || []
        })
    }
    function compter() {
        const ms = jusque - Date.now()
        reste = st && st.permanent ? "Ouvert en permanence" : ms > 0 ? "Ouvert, " + o.horloge(ms) : "Ouvert"
    }
    function creer() {
        if (occupe) return
        const a = maitre.text, b = maitre2.text
        maitre.text = ""; maitre2.text = ""
        if (a.length < 8) { souci = o.erreur("court"); return }
        if (a !== b) { souci = o.erreur("differents"); return }
        occupe = true
        o.secret("coffre.creer", { maitre: a }, (r, e) => { occupe = false; if (e) souci = e; else if (r.ok === false) souci = o.erreur(r.error); else { fen.dire("Coffre créé et ouvert."); lire() } })
    }
    function ouvrir() {
        if (occupe) return
        const v = ouvrirChamp.text
        ouvrirChamp.text = ""
        if (!v) { souci = "Saisis le mot de passe maître."; return }
        occupe = true
        o.secret("coffre.ouvrir", { maitre: v }, (r, e) => { occupe = false; if (e) souci = e; else if (r.ok === false) souci = o.erreur(r.error); else lire() })
    }
    function fermer() { occupe = true; o.appel("coffre.fermer", {}, (r, e) => { occupe = false; if (e) fen.dire(e, "error"); else lire() }) }
    function permanent() {
        const actif = !st.permanent
        occupe = true
        o.appel("coffre.permanent", { actif: actif }, (r, e) => {
            occupe = false
            if (e) { fen.dire(e, "error"); return }
            if (r.ok === false) fen.dire(o.erreur(r.error), "error")
            else fen.dire(actif ? "Coffre gardé ouvert en permanence." : "Mode permanent retiré.")
            lire()
        })
    }
    function ajouter() {
        if (occupe) return
        const params = { nom: ajNom.text.trim(), type: ajType.valeur, valeur: ajValeur.text }
        if (ajIdent.text.trim()) params.identifiant = ajIdent.text.trim()
        if (ajNote.text.trim()) params.note = ajNote.text.trim()
        ajValeur.text = ""
        if (!/^[A-Za-z0-9@._-]{1,64}$/.test(params.nom)) { souci = o.erreur("nom"); return }
        if (!params.valeur) { souci = "Saisis la valeur."; return }
        occupe = true
        o.secret("coffre.ajouter", params, (r, e) => {
            occupe = false; params.valeur = ""
            if (e) { souci = e; return }
            if (r.ok === false) { souci = o.erreur(r.error); return }
            ajNom.text = ""; ajIdent.text = ""; ajNote.clear(); ajType.valeur = "motdepasse"; souci = ""
            fen.dire("Entrée ajoutée.")
            lire()
        })
    }

    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible) { if (pont.etat === "pret") lire() } else { gen += 1; vider(); entrees = null; vue = "lecture" }
    Connections {
        target: pont
        function onEtatChange() { if (p.visible && pont.etat === "pret") p.lire() }
        function onSourceChange() { p.gen += 1; p.vider(); p.entrees = null; p.st = null; p.vue = "lecture" }
        function onEvenement(nom, d) {
            if (!p.visible) return
            if (nom === "coffre.locked" && p.st && p.st.ouvert) {
                const r = JSON.parse(d).reason
                fen.dire(r === "expired" ? "Coffre refermé (1 h passée)." : r === "revoke" ? "Coffre refermé (révoqué)." : r === "stop" ? "Coffre refermé (pont arrêté)." : "Coffre fermé.")
            }
            if (nom === "coffre.changed" || nom === "coffre.locked" || nom === "coffre.unlocked" || nom === "reconnected" || nom === "machines.ready") p.lire()
        }
    }
    Timer { interval: 1000; repeat: true; running: p.visible && p.vue === "ouvert"; onTriggered: p.compter() }

    actions: [
        Texte { visible: p.vue === "ouvert"; text: p.reste; font.pixelSize: Theme.sm; color: Theme.encre2; height: 44 },
        Bouton { visible: p.vue === "ouvert"; icone: "lock"; text: "Fermer"; enabled: !p.occupe; onClicked: p.fermer() }
    ]

    Vide { visible: p.vue === "lecture"; text: "Chargement…" }
    RowLayout {
        visible: p.vue === "erreur"; Layout.fillWidth: true
        Texte { text: p.echec; color: Theme.erreur; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        Bouton { petit: true; text: "Réessayer"; onClicked: p.lire() }
    }
    // ---- création ----------------------------------------------------------------------
    Carte {
        visible: p.vue === "creer"
        ColumnLayout {
            Layout.fillWidth: true; spacing: 12
            Texte { text: "Choisis le mot de passe maître (8 caractères au moins). Il ne peut pas être retrouvé."; font.pixelSize: Theme.sm; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Texte { text: "Mot de passe maître"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            CoffreSecret { id: maitre; Layout.fillWidth: true; placeholderText: "Mot de passe maître"; onAccepted: maitre2.forceActiveFocus() }
            Texte { text: "Confirmer"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            CoffreSecret { id: maitre2; Layout.fillWidth: true; placeholderText: "Confirmer"; Accessible.name: "Confirmer le mot de passe maître"; onAccepted: p.creer() }
            Texte { visible: p.souci !== ""; text: p.souci; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Bouton { genre: "primaire"; text: "Créer le coffre"; enabled: !p.occupe; Layout.alignment: Qt.AlignRight; onClicked: p.creer() }
        }
    }
    // ---- fermé -------------------------------------------------------------------------
    Carte {
        visible: p.vue === "ferme"
        ColumnLayout {
            Layout.fillWidth: true; spacing: 12
            Row {
                spacing: 8
                Icone { nom: "lock"; taille: 18; anchors.verticalCenter: parent.verticalCenter }
                Texte { text: "Coffre fermé" + (p.st && p.st.nb ? " · " + p.st.nb + " entrée" + (p.st.nb > 1 ? "s" : "") : ""); font.pixelSize: Theme.sm; color: Theme.encre2 }
            }
            Texte { text: "Mot de passe maître"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            CoffreSecret { id: ouvrirChamp; Layout.fillWidth: true; placeholderText: "Mot de passe maître"; onAccepted: p.ouvrir() }
            Texte { visible: p.souci !== ""; text: p.souci; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Bouton { genre: "primaire"; text: "Ouvrir"; enabled: !p.occupe; Layout.alignment: Qt.AlignRight; onClicked: p.ouvrir() }
        }
    }
    // ---- ouvert ------------------------------------------------------------------------
    ColumnLayout {
        visible: p.vue === "ouvert"; Layout.fillWidth: true; spacing: 16
        Bouton {
            icone: "lock"; text: p.st && p.st.permanent ? "Retirer le mode permanent" : "Garder ouvert en permanence"; enabled: !p.occupe
            bulle: p.st && p.st.permanent ? "Le coffre ne s'ouvrira plus seul : il faudra le mot de passe maître."
                : "Le coffre s'ouvre seul au démarrage et reste ouvert : plus de mot de passe à donner, CCS range et réutilise les secrets (sudo des machines, sites…)."
            onClicked: p.permanent()
        }
        Onglets { noms: ["Entrées", "Journal"]; index: p.onglet === "journal" ? 1 : 0; onChoisi: i => { const t = i ? "journal" : "entrees"; if (p.onglet !== t) { p.onglet = t; p.lire() } } }
        RowLayout {
            visible: p.echecCorps !== ""; Layout.fillWidth: true
            Texte { text: p.echecCorps; color: Theme.erreur; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Bouton { petit: true; text: "Réessayer"; onClicked: p.lire() }
        }
        Vide { visible: !p.echecCorps && (p.onglet === "journal" ? p.journal === null : p.entrees === null); text: "Chargement…" }
        Vide { visible: p.onglet === "entrees" && !!p.entrees && !p.entrees.length; text: "Aucune entrée pour l'instant." }
        ColumnLayout {
            visible: p.onglet === "entrees" && !!p.entrees && p.entrees.length > 0; Layout.fillWidth: true; spacing: 8
            Repeater {
                model: p.onglet === "entrees" ? p.entrees || [] : []
                delegate: CoffreEntree { required property var modelData; e: modelData; page: p; Layout.fillWidth: true }
            }
        }
        Carte {
            visible: p.onglet === "entrees" && !!p.entrees
            ColumnLayout {
                Layout.fillWidth: true; spacing: 8
                Texte { text: "Ajouter"; font.family: Theme.titre; font.pixelSize: Theme.md; font.weight: Font.DemiBold }
                Texte { text: "Nom"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
                Champ { id: ajNom; Layout.fillWidth: true; placeholderText: "root@machine"; maximumLength: 64; inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText }
                Texte { text: "Type"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
                Choix { id: ajType; Layout.fillWidth: true; elements: o.types; valeur: "motdepasse" }
                Texte { text: "Identifiant (facultatif)"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
                Champ { id: ajIdent; Layout.fillWidth: true; inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText }
                Texte { text: "Valeur"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
                CoffreSecret { id: ajValeur; Layout.fillWidth: true; onAccepted: p.ajouter(); Accessible.name: "Valeur" }
                Texte { text: "Note (facultative)"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
                ZoneTexte { id: ajNote; Layout.fillWidth: true; Layout.preferredHeight: 64 }
                Texte { visible: p.souci !== ""; text: p.souci; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                Bouton { genre: "primaire"; icone: "plus"; text: "Ajouter"; enabled: !p.occupe; Layout.alignment: Qt.AlignRight; onClicked: p.ajouter() }
            }
        }
        Vide { visible: p.onglet === "journal" && !!p.journal && !p.journal.length; text: "Journal vide." }
        ColumnLayout {
            visible: p.onglet === "journal" && !!p.journal && p.journal.length > 0; Layout.fillWidth: true; spacing: 0
            Repeater {
                model: p.onglet === "journal" ? p.journal || [] : []
                delegate: ColumnLayout {
                    id: l
                    required property var modelData
                    readonly property bool rate: modelData.action === "echec" || modelData.action === "refuse"
                    Layout.fillWidth: true; spacing: 0
                    RowLayout {
                        Layout.fillWidth: true; Layout.topMargin: 8; Layout.bottomMargin: 8; spacing: 8
                        Rectangle {
                            Layout.alignment: Qt.AlignTop; implicitWidth: at.implicitWidth + 16; implicitHeight: 20; radius: 10
                            color: l.rate ? Theme.teinte(Theme.erreur, 0.14) : Theme.surface2; border.width: 1; border.color: l.rate ? Theme.teinte(Theme.erreur, 0.3) : Theme.trait
                            Texte { id: at; anchors.centerIn: parent; text: o.action(l.modelData.action); font.pixelSize: 12; font.weight: Font.DemiBold; color: l.rate ? Theme.erreur : Theme.encre2 }
                        }
                        ColumnLayout {
                            spacing: 2; Layout.fillWidth: true
                            Texte { text: String(l.modelData.nom || ""); font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.fillWidth: true }
                            Texte { visible: !!l.modelData.commande; text: String(l.modelData.commande || ""); font.family: Theme.mono; font.pixelSize: 12; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone; Layout.fillWidth: true }
                            Texte { text: [o.ilya(l.modelData.at), l.modelData.source].filter(x => x).join(" · "); font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
                }
            }
        }
    }
}
