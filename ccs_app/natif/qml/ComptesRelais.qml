import QtQuick
import QtQuick.Layouts

// Relais : profils « API Anthropic » (api, api-2…). La clé collée n'est jamais réaffichée.
ColumnLayout {
    id: c
    property real large: 800
    property var profils: null
    property string echec: ""
    Layout.fillWidth: true; spacing: 12

    function lire() { Api.appel("apikey.state", {}, (v, e) => { echec = e; if (!e) profils = v.profiles || [v] }) }
    function appel(m, params, dit, suite) {
        Api.appel(m, params, (v, e) => {
            if (e) fen.dire(e, "error"); else { if (dit) fen.dire(dit); if (suite) suite(v); if (m !== "apikey.test") lire() }
        })
    }

    ComptesBloc {
        titre: "Relais : clés API Anthropic"
        aide: "Prennent le relais, dans l'ordre, quand tous les comptes Claude sont à leur limite, et rendent la main dès qu'un compte se libère."
        Bouton { visible: !!c.profils; petit: true; text: "Ajouter une clé"; onClicked: c.appel("apikey.add", {}, "Profil ajouté : colle sa clé.") }
    }
    ComptesEtat { visible: !c.profils; texte: c.echec ? "API Anthropic indisponible : " + c.echec : "Lecture…"; erreur: c.echec !== ""; onReessayer: c.lire() }
    GridLayout {
        Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
        columns: Math.max(1, Math.floor((c.large + 16) / 380))
        Repeater {
            model: c.profils || []
            delegate: ComptesCarte {
                id: k
                required property var modelData
                property bool forme: false
                Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; Layout.maximumWidth: c.large
                function enregistrer() {
                    const cleLue = cle.text; cle.text = ""
                    c.appel("apikey.set", { name: modelData.name, key: cleLue, workspace: espace.text.trim() }, "Enregistré.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 12
                    ColumnLayout { spacing: 2; Layout.fillWidth: true
                        Texte { text: k.modelData.label; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        Texte { text: "Sans session, payé au jeton"; font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true } }
                    ComptesPilule { texte: k.modelData.configured ? "Prête" : "À configurer" }
                }
                ComptesNote {
                    color: k.modelData.problem ? Theme.erreur : k.modelData.configured ? Theme.succes : Theme.encre2
                    text: k.modelData.problem || (k.modelData.configured ? "Clé enregistrée (" + k.modelData.hint + ")" + (k.modelData.workspace ? ", espace " + k.modelData.workspace : "") + ", payée au jeton." : "Aucune clé : colle une clé créée sur la Console Anthropic.")
                }
                Bouton { visible: !!k.modelData.configured; petit: true; genre: "plat"; icone: k.forme ? "chevron-down" : "chevron-right"; text: "Changer la clé ou l'espace de travail"; onClicked: k.forme = !k.forme }
                ColumnLayout {
                    visible: !k.modelData.configured || k.forme; Layout.fillWidth: true; spacing: 8
                    Champ { id: cle; Layout.fillWidth: true; implicitHeight: 36; echoMode: TextInput.Password; placeholderText: k.modelData.configured ? "Nouvelle clé (laisser vide pour garder " + k.modelData.hint + ")" : "sk-ant-…"; Accessible.name: "Clé d'API (" + k.modelData.label + ")"; onAccepted: k.enregistrer() }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 8
                        Champ { id: espace; Layout.fillWidth: true; implicitHeight: 36; text: k.modelData.workspace || ""; placeholderText: "Workspace ID (wrkspc_…), si la clé l'exige"; Accessible.name: "Workspace ID" }
                        Bouton { petit: true; text: k.modelData.configured ? "Enregistrer" : "Ajouter la clé"; onClicked: k.enregistrer() }
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Bouton { visible: !!k.modelData.configured; petit: true; text: "Tester la clé"; onClicked: { enabled = false; const b = this; c.appel("apikey.test", { name: k.modelData.name }, "", v => fen.dire(v.text, v.ok ? "info" : "error")); b.enabled = true } }
                    Bouton { petit: true; genre: "plat"; text: "Console Anthropic"; onClicked: pont.lien(k.modelData.console) }
                    Bouton { visible: !!k.modelData.configured || k.modelData.name !== "api"; petit: true; genre: "plat"; encre: Theme.erreur; text: "Supprimer"
                        onClicked: { const d = k.modelData; fen.confirmer({ titre: "Supprimer « " + d.label + " » ?", danger: true, bouton: "Supprimer", corps: "La clé est effacée de cette machine. Elle reste valide sur la Console." }, () => c.appel("apikey.remove", { name: d.name }, "Supprimé.")) } }
                }
            }
        }
    }
}
