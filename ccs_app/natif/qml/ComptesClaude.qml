import QtQuick
import QtQuick.Layouts

// Comptes Claude : jauges, statut, détails repliables, bascule, suppression et ajout.
ColumnLayout {
    id: c
    property var page
    property var ouverts: ({})                   // « Détails » ouverts, gardés d'un rafraîchissement à l'autre
    readonly property var cartes: page.r ? page.r.cards : []
    readonly property int courants: page.r && page.r.running_chats || 0
    Layout.fillWidth: true; spacing: 12

    function basculer(k) {
        fen.confirmer({ titre: "Basculer sur « " + k.name + " » ?", bouton: "Basculer",
            corps: courants ? courants + " chat(s) tournent en ce moment : ils risquent d'être perturbés par le changement de compte." : "Les nouveaux chats et le terminal utiliseront ce compte." }, () => faireBascule(k.name))
    }
    function faireBascule(nom) {
        Api.appel("accounts.switch", { name: nom }, (v, e) => {
            if (e || v.ok === false) fen.dire(e || "La bascule a échoué.", "error", { label: "Réessayer", run: () => c.faireBascule(nom) })
            else fen.dire("Compte actif : " + nom + ".")
            page.lire(); fen.lireQuota()
        })
    }
    function supprimer(k) {
        fen.confirmer({ titre: "Supprimer « " + k.name + " » ?", danger: true, bouton: "Supprimer",
            corps: (k.active ? "C'est le compte actif : CCS bascule sur un autre compte, ou déconnecte Claude Code si c'est le dernier. " : "") + "Le compte disparaît de CCS sur toutes les machines. Il reste valide chez Anthropic : « ccs add » le remet." },
            () => Api.appel("accounts.remove", { name: k.name }, (v, e) => { fen.dire(e || "Compte « " + k.name + " » supprimé.", e ? "error" : "info"); page.lire() }))
    }

    ComptesBloc { titre: "Comptes Claude"; aide: "Abonnements Claude : utilisation de chaque compte, compte actif et bascule." }
    ComptesEtat { visible: !page.r; texte: page.echec ? "Comptes indisponibles : " + page.echec : "Chargement des comptes…"; erreur: page.echec !== ""; onReessayer: page.lire() }
    GridLayout {
        visible: !!page.r; Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
        columns: Math.max(1, Math.floor((page.width - 96 + 16) / 320))
        Repeater {
            model: c.cartes
            delegate: ComptesCarte {
                id: k
                required property var modelData
                readonly property var extra: modelData.others.length + (modelData.details || []).length + (modelData.error_raw ? 1 : 0)
                readonly property bool ouvert: !!c.ouverts[modelData.name]
                barre: modelData.color || Theme.discret; actif: !!modelData.active; ecart: 12
                Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
                RowLayout {
                    Layout.fillWidth: true; spacing: 12
                    Rectangle { implicitWidth: 10; implicitHeight: 10; radius: 5; color: k.barre }
                    ColumnLayout {
                        spacing: 2; Layout.fillWidth: true
                        Texte { text: k.modelData.name; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        Texte { text: [k.modelData.email, k.modelData.org].filter(x => x).join(" · "); font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true }
                    }
                    ComptesPilule { visible: !!k.modelData.plan; texte: k.modelData.plan || "" }
                    ComptesPilule { visible: !!k.modelData.active; texte: "Actif"; genre: "done" }
                }
                Repeater { model: k.modelData.main; delegate: ComptesJauge { required property var modelData; libelle: modelData.label; pourcent: modelData.percent; detail: modelData.reset || ""; couleur: k.modelData.color || Theme.accent } }
                ComptesNote { visible: !k.modelData.has_data && !k.modelData.status; text: "Pas encore de relevé pour ce compte." }
                ComptesNote { visible: !!k.modelData.status; text: k.modelData.status ? k.modelData.status.text : ""; color: !k.modelData.status ? Theme.discret : k.modelData.status.kind === "error" ? Theme.erreur : k.modelData.status.kind === "warning" ? Theme.attente : k.modelData.status.kind === "success" ? Theme.succes : Theme.encre2 }
                Bouton {
                    visible: k.extra > 0; genre: "plat"; petit: true; icone: k.ouvert ? "chevron-down" : "chevron-right"; text: "Détails"
                    onClicked: { const v = Object.assign({}, c.ouverts); v[k.modelData.name] = !v[k.modelData.name]; c.ouverts = v }
                }
                Repeater { model: k.ouvert ? k.modelData.others : []; delegate: ComptesJauge { required property var modelData; libelle: modelData.label; pourcent: modelData.percent; detail: modelData.reset || ""; couleur: k.modelData.color || Theme.accent } }
                Repeater { model: k.ouvert ? k.modelData.details || [] : []; delegate: ComptesNote { required property var modelData; text: modelData } }
                ComptesNote { visible: k.ouvert && !!k.modelData.error_raw; text: "Message d'origine : " + (k.modelData.error_raw || "") }
                Item { Layout.fillHeight: true }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Bouton { visible: !k.modelData.active; petit: true; text: "Basculer sur ce compte"; onClicked: c.basculer(k.modelData) }
                    Item { Layout.fillWidth: true }
                    Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Supprimer"; onClicked: c.supprimer(k.modelData) }
                }
            }
        }
        // ---- ajout d'un compte -------------------------------------------------------
        ComptesCarte {
            id: ajout
            property string erreur: ""
            pointille: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
            function ouvrir() {
                erreur = ""
                if (!/^[A-Za-z0-9_-]{1,32}$/.test(nom.text)) { erreur = "Nom : lettres, chiffres, - et _ seulement."; return }
                pont.ouvrirTerminal(pont.machine, c.page.st && c.page.st.home || "~", nom.text, JSON.stringify("ccs add"))
                nom.text = ""
            }
            Texte { text: "Ajouter un compte Claude"; font.weight: Font.DemiBold; Layout.fillWidth: true }
            ComptesNote { text: "Ouvre un terminal avec « ccs add » : ouvre le lien de connexion sur ton téléphone ou ton PC, puis colle le code dans le terminal." }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Champ { id: nom; Layout.fillWidth: true; implicitHeight: 36; maximumLength: 32; placeholderText: "Nom du compte (ex. perso2)"; onAccepted: ajout.ouvrir() }
                Bouton { petit: true; text: "Ouvrir le terminal"; onClicked: ajout.ouvrir() }
            }
            ComptesNote { visible: ajout.erreur !== ""; text: ajout.erreur; color: Theme.erreur }
        }
    }
}
