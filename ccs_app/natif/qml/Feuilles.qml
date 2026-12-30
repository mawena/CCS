import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Feuilles communes aux conversations et aux projets : aperçu, partage, corbeille, ajout d'un projet, raccourcis.
Item {
    id: g
    property var couts: ({})
    function cout(machine, c, suite) {
        const k = machine + c.path + c.updated_at
        if (couts[k] !== undefined) return suite(couts[k])
        Api.sur(machine, "conversations.cost", { path: c.path }, (r, e) => { if (!e) { couts[k] = r.short || ""; suite(couts[k]) } })
    }
    function titre(c) { return c.title || c.first_prompt || "(sans titre)" }
    function renommer(machine, c, suite) {
        fen.demander({ titre: "Renommer la conversation", valeur: titre(c), libelle: "Nouveau titre", bouton: "Renommer", verifier: (v, ok) => Api.sur(machine, "conversations.rename", { session_id: c.session_id, title: v, path: c.path }, (r, e) => ok(e, r.title)) }, t => { fen.dire("Conversation renommée."); pont.synchroniser(); fen.relireListes(); if (suite) suite(t) })
    }
    function supprimer(machine, c, suite) {
        fen.confirmer({ titre: "Supprimer cette conversation ?", corps: "« " + titre(c) + " » part dans la corbeille de CCS : tu peux la restaurer pendant 30 jours.", bouton: "Supprimer", danger: true }, () => Api.sur(machine, "conversations.trash", { path: c.path, session_id: c.session_id, cwd: c.cwd, title: titre(c) }, (r, e) => {
            if (e) return fen.dire(e, "error")
            suite(); fen.dire("Conversation mise à la corbeille.", "info", { label: "Annuler", run: () => Api.sur(machine, "trash.restore", { trash_id: r.trash_id }, (x, err) => { fen.dire(err || "Conversation restaurée.", err ? "error" : "info"); suite() }) })
        }))
    }
    function exporter(machine, c, format) { fen.dire("Export de « " + titre(c) + " »…"); pont.exporter(machine, "conversations.export", JSON.stringify({ path: c.path, format: format }), (chemin, e) => e ? fen.dire(e, "error") : fen.dire("Enregistré : " + Api.court(chemin), "info", { label: "Ouvrir", run: () => pont.ouvrirFichier(chemin) })) }
    function apercu(machine, c) { fa.machine = machine; fa.c = c; fa.messages = null; fa.echec = ""; fa.open(); Api.sur(machine, "conversations.messages", { path: c.path, limit: 36 }, (r, e) => { if (fa.c !== c) return; fa.echec = e; fa.messages = (r.messages || []).filter(m => /^(user|assistant)$/i.test(m.role || "") && m.text).slice(-12) }) }
    function partager(machine, c) { fp.c = c; fp.machine = machine; fp.lien = ""; fp.echec = ""; fp.open() }
    function corbeille(machine, suite) { fc.machine = machine; fc.suite = suite; fc.lire(); fc.open() }
    function ajouterProjet(machine, suite) { fj.machine = machine; fj.suite = suite; fj.echec = ""; fj.neuf = false; fj.open() }
    function raccourcis() { fr.open() }

    Feuille {
        id: fa
        property var c: ({})
        property string machine: ""
        property var messages: null
        property string echec: ""
        titre: g.titre(c); large: 720
        Vide { visible: !fa.messages || !fa.messages.length; text: fa.echec || (fa.messages ? "Rien à afficher dans cette conversation." : "Lecture…") }
        Repeater {
            model: fa.messages || []
            delegate: ColumnLayout {
                required property var modelData
                readonly property bool toi: modelData.role.toLowerCase() === "user"
                Layout.fillWidth: true; spacing: 4
                Texte { text: parent.toi ? "Toi" : "Claude"; font.pixelSize: 12; color: Theme.discret }
                Rectangle { Layout.fillWidth: true; implicitHeight: pt.implicitHeight + 20; radius: 10; color: parent.toi ? Theme.surface2 : Theme.doux; Texte { id: pt; x: 12; y: 10; width: parent.width - 24; text: parent.parent.modelData.text.slice(0, 700) + (parent.parent.modelData.text.length > 700 ? "…" : ""); wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: 14 } }
            }
        }
        boutons: [ Bouton { genre: "plat"; text: "Fermer"; onClicked: fa.close() }, Bouton { genre: "primaire"; text: "Reprendre"; enabled: fa.c.folder_exists !== false; onClicked: { fa.close(); pont.ouvrirSur(fa.machine, fa.c.cwd, fa.c.session_id, g.titre(fa.c), "{}") } } ]
    }
    Feuille {
        id: fp
        property var c: ({})
        property string machine: ""
        property string lien: ""
        property string echec: ""
        property int heures: 24
        titre: "Partager la conversation"; large: 520
        Texte { text: "« " + g.titre(fp.c) + " » : lien public en lecture seule. Qui a le lien peut lire la conversation jusqu'à son expiration."; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: Theme.sm; color: Theme.encre2; Layout.fillWidth: true }
        Texte { visible: !fp.lien; text: "Durée du lien"; font.pixelSize: Theme.sm; color: Theme.encre2 }
        Onglets { visible: !fp.lien; noms: ["1 h", "24 h", "7 jours", "30 jours"]; index: [1, 24, 168, 720].indexOf(fp.heures); onChoisi: i => fp.heures = [1, 24, 168, 720][i] }
        RowLayout { visible: !!fp.lien; Layout.fillWidth: true; Champ { readOnly: true; text: fp.lien; Layout.fillWidth: true } Bouton { text: "Copier"; icone: "copy"; onClicked: fen.copier(fp.lien) } }
        Texte { visible: !!fp.echec; text: fp.echec; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        boutons: [ Bouton { genre: "plat"; text: "Fermer"; onClicked: fp.close() }, Bouton { visible: !fp.lien; genre: "primaire"; text: "Créer le lien"; onClicked: Api.sur(fp.machine, "share.create", { conversation: fp.c.path, hours: fp.heures }, (r, e) => { fp.echec = e; fp.lien = r.url || "" }) } ]
    }
    Feuille {
        id: fc
        property string machine: ""
        property var suite: null
        property var items: null
        property string echec: ""
        property int jours: 30
        titre: "Corbeille"; large: 620
        function lire() { items = null; Api.sur(machine, "trash.list", {}, (r, e) => { echec = e; jours = r.days || 30; items = (r.items || []).sort((a, b) => (b.trashed_at || 0) - (a.trashed_at || 0)) }) }
        Texte { text: fc.echec || "Les conversations supprimées y restent " + fc.jours + " jours, puis sont effacées."; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
        Vide { visible: !fc.items || !fc.items.length; text: fc.items ? "La corbeille est vide." : "Lecture…" }
        Repeater {
            model: fc.items || []
            delegate: RowLayout {
                id: ci
                required property var modelData
                Layout.fillWidth: true; spacing: 12
                ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: ci.modelData.title || "(sans titre)"; font.weight: Font.Medium; font.pixelSize: 14; Layout.fillWidth: true } Texte { text: Api.base(ci.modelData.cwd) + (ci.modelData.trashed_at ? " · supprimée " + Api.quand(ci.modelData.trashed_at) : ""); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true } }
                Bouton { petit: true; text: "Restaurer"; onClicked: Api.sur(fc.machine, "trash.restore", { trash_id: ci.modelData.trash_id }, (r, e) => { fen.dire(e || "Conversation restaurée.", e ? "error" : "info"); fc.lire(); if (fc.suite) fc.suite() }) }
            }
        }
        boutons: Bouton { text: "Fermer"; onClicked: fc.close() }
    }
    Feuille {
        id: fj
        property string machine: ""
        property var suite: null
        property bool neuf: false
        property string echec: ""
        titre: "Ajouter un projet"; large: 520
        function valider() {
            const p = neuf ? { parent: jp.text.trim(), name: jn.text.trim(), git: jg.checked } : { cwd: jd.text.trim() }
            if (neuf ? !p.name : !p.cwd) { echec = neuf ? "Donne un nom au dossier." : "Choisis ou tape un dossier."; return }
            Api.sur(machine, "projects.add", p, (r, e) => { echec = e; if (!e) { close(); fen.dire("Projet ajouté : " + Api.base(r.cwd)); if (suite) suite() } })
        }
        Onglets { noms: ["Dossier existant", "Nouveau dossier"]; index: fj.neuf ? 1 : 0; onChoisi: i => fj.neuf = i === 1 }
        Champ { id: jd; visible: !fj.neuf; Layout.fillWidth: true; placeholderText: "~/Work/mon-projet"; onAccepted: fj.valider() }
        Champ { id: jp; visible: fj.neuf; Layout.fillWidth: true; text: "~/Work"; placeholderText: "Dossier parent" }
        Champ { id: jn; visible: fj.neuf; Layout.fillWidth: true; placeholderText: "Nom : mon-projet"; onAccepted: fj.valider() }
        RowLayout { visible: fj.neuf; Interrupteur { id: jg; checked: true } Texte { text: "Initialiser un dépôt git"; font.pixelSize: Theme.sm } }
        Texte { visible: !!fj.echec; text: fj.echec; color: Theme.erreur; font.pixelSize: Theme.sm; Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone }
        boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: fj.close() }, Bouton { genre: "primaire"; text: "Ajouter"; onClicked: fj.valider() } ]
    }
    Feuille {
        id: fr
        titre: "Raccourcis clavier"; large: 560
        Repeater {
            model: [["Ctrl K", "Palette : pages, chats, actions"], ["/", "Aller à la saisie du chat, ou ouvrir la palette"], ["Alt ←  /  Alt →", "Onglet précédent ou suivant"], ["Ctrl N", "Nouvelle session"], ["Ctrl W", "Fermer l'onglet"], ["Ctrl Échap", "Aller à la saisie"], ["Entrée", "Envoyer le message"], ["Maj Entrée", "Aller à la ligne"], ["Maj Tab", "Changer les droits de Claude"], ["↑  /  ↓", "Messages déjà envoyés (saisie vide ou bord du texte)"], ["Échap", "Arrêter Claude (saisie vide)"], ["Ctrl F", "Chercher dans la conversation"], ["Ctrl /", "Cette aide"], ["F11", "Plein écran"], ["Ctrl Q", "Quitter CCS"]]
            delegate: RowLayout { required property var modelData; Layout.fillWidth: true; Touche { text: parent.modelData[0]; Layout.preferredWidth: Math.max(130, implicitWidth) } Texte { text: parent.modelData[1]; font.pixelSize: 14; Layout.fillWidth: true; Layout.leftMargin: 8 } }
        }
        boutons: Bouton { genre: "primaire"; text: "Fermer"; onClicked: fr.close() }
    }
}
