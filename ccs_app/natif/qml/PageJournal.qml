import QtQuick
import QtQuick.Layouts
Page {
    id: p
    property var r: null
    property string echec: ""
    readonly property var icones: ({ compte: "users", synchro: "refresh", root: "shield", coffre: "lock", tache: "cpu" })
    titre: "Journal"; sous: "Bascules, synchronisations, commandes root, coffre et tâches déléguées"
    actions: [ Choix { id: t; implicitWidth: 220; elements: [["", "Tous les types"], ...Object.entries(p.r && p.r.types || {})]; onChoisi: p.lire() }, Bouton { text: "Actualiser"; icone: "refresh"; onClicked: p.lire() } ]
    function lire() { Api.appel("machines.journal", Object.assign({ limit: 200 }, t.valeur ? { type: t.valeur } : {}), (v, e) => { echec = e; if (!e) r = v }) }
    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }
    Vide { visible: !p.r; text: p.echec || "Lecture…" }
    Carte {
        visible: !!p.r
        Vide { visible: !!p.r && !p.r.entries.length; text: "Aucune action." }
        Repeater { model: p.r ? p.r.entries : []; delegate: Ligne { required property var modelData; icone: p.icones[modelData.type] || "dot"; titre: [modelData.action, modelData.name].filter(x => x).join(" · "); detail: [Api.quand(modelData.at), modelData.machine, (modelData.command || modelData.detail || "").replace(/\s+/g, " ")].filter(x => x).join(" · "); etat: modelData.result || "" } }
    }
}
