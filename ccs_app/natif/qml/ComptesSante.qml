import QtQuick
import QtQuick.Layouts

// Bilan de santé (`ccs doctor`) : erreurs et avertissements d'abord.
ComptesCarte {
    id: c
    property var r: null
    property string echec: ""
    property bool court: false
    property bool bons: false
    function lancer() {
        court = true; echec = ""; r = null
        Api.appel("doctor.run", {}, (v, e) => { court = false; echec = e; if (e) return; r = v; if (!v.errors && !v.warnings) fen.dire("Tout va bien.") })
    }
    RowLayout { Layout.fillWidth: true; Texte { text: "Bilan de santé"; font.weight: Font.DemiBold; Layout.fillWidth: true } Bouton { petit: true; text: "Lancer le bilan"; enabled: !c.court; onClicked: c.lancer() } }
    ComptesNote { text: "Vérifie le service, les comptes, Claude Code, le téléphone et le serveur." }
    ComptesNote { visible: c.court; text: "Vérification en cours…" }
    ComptesEtat { visible: c.echec !== ""; texte: c.echec; erreur: true; onReessayer: c.lancer() }
    ComptesNote { visible: !!c.r; text: c.r ? c.r.summary : ""; font.weight: Font.DemiBold; color: c.r && c.r.errors ? Theme.erreur : c.r && c.r.warnings ? Theme.attente : Theme.succes }
    Repeater { model: c.r ? c.r.checks.filter(x => x.statut !== "ok") : []; delegate: ComptesVerif { required property var modelData; verif: modelData } }
    Bouton { readonly property int n: c.r ? c.r.checks.filter(x => x.statut === "ok").length : 0; visible: n > 0; petit: true; genre: "plat"; icone: c.bons ? "chevron-down" : "chevron-right"; text: n + " vérification(s) réussie(s)"; onClicked: c.bons = !c.bons }
    Repeater { model: c.r && c.bons ? c.r.checks.filter(x => x.statut === "ok") : []; delegate: ComptesVerif { required property var modelData; verif: modelData } }
}
