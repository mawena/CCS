import QtQuick
import QtQuick.Layouts
Page {
    id: p
    property var r: null
    property string echec: ""
    titre: "Projets"; sous: "Branche, version et déploiement de chaque dépôt"
    actions: Bouton { text: "Actualiser"; icone: "refresh"; onClicked: p.lire(true) }
    function lire(force) { Api.appel("projets.list", { refresh: !!force }, (v, e) => { echec = e; if (!e) r = v }) }
    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }
    Champ { id: f; Layout.fillWidth: true; placeholderText: "Filtrer les projets" }
    Vide { visible: !p.r; text: p.echec || "Lecture…" }
    Carte {
        visible: !!p.r
        Repeater {
            model: p.r ? (p.r.projets || []).filter(x => !f.text.trim() || (x.nom + " " + (x.phase || "")).toLowerCase().includes(f.text.trim().toLowerCase())) : []
            delegate: Ligne {
                required property var modelData
                active: true; icone: "git-branch"; titre: modelData.nom; detail: [modelData.branche, modelData.phase].filter(x => x).join(" · ")
                etat: [modelData.a_publier ? "à publier" : "", modelData.modifies ? Api.s(modelData.modifies, "modifié") : "", modelData.non_pousses ? modelData.non_pousses + " à pousser" : "", modelData.deploiement === "en_retard" ? "déploiement en retard" : "", modelData.tag || ""].filter(x => x).join(" · ")
                onOuvrir: fen.nouvelle(modelData.chemin)
            }
        }
    }
}
