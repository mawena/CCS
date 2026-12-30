import QtQuick
import QtQuick.Layouts

// Modèles de chat : renommer et supprimer (la création se fait depuis « Nouvelle session »).
ReglagesGroupe {
    id: c
    property var modeles: null
    property string resultat: ""
    titre: "Modèles de chat"
    aide: "Enregistrés depuis « Nouvelle session » : un clic sur un modèle ouvre le chat et envoie son message de départ."
    function resume(t) { return [Api.court(t.cwd), t.machine, t.account, t.options && t.options.model].filter(x => x).join(" · ") }
    function appel(m, params, dit) { resultat = ""; Api.appel(m, params, (v, e) => { if (e) { resultat = e; return } modeles = v.templates; if (dit) fen.dire(dit) }) }
    function lire() { appel("templates.list", {}) }
    function renommer(t) {
        fen.demander({ titre: "Renommer le modèle", valeur: t.name, max: 80, bouton: "Renommer" }, n => {
            if (n && n.trim() && n.trim() !== t.name) appel("templates.save", { template: Object.assign({}, t, { name: n.trim() }) }, "Modèle renommé.")
        })
    }
    function supprimer(t) {
        fen.confirmer({ titre: "Supprimer « " + t.name + " » ?", corps: "Les chats déjà ouverts ne sont pas touchés.", bouton: "Supprimer", danger: true },
            () => appel("templates.delete", { id: t.id }, "Modèle supprimé."))
    }
    ComptesNote { visible: !!c.modeles && !c.modeles.length; text: "Aucun modèle pour l'instant." }
    Repeater {
        model: c.modeles || []
        delegate: RowLayout {
            id: m
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            Texte { text: m.modelData.name; font.pixelSize: 14; font.weight: Font.DemiBold }
            Texte { text: "· " + c.resume(m.modelData); font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
            Bouton { petit: true; text: "Renommer"; Accessible.name: "Renommer " + m.modelData.name; onClicked: c.renommer(m.modelData) }
            Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Supprimer"; Accessible.name: "Supprimer " + m.modelData.name; onClicked: c.supprimer(m.modelData) }
        }
    }
    ComptesNote { visible: c.resultat !== ""; text: c.resultat; color: Theme.erreur }
}
