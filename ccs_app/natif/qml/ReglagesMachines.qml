import QtQuick
import QtQuick.Layouts

// Super-administrateur : machines privées ouvertes à d'autres comptes. Cachée pour un simple compte.
ReglagesGroupe {
    id: c
    property var r: null
    property var machines: []
    property string machine: ""
    property string compte: ""
    visible: !!r
    titre: "Machines partagées"
    aide: "Une machine ajoutée est privée. Ici, tu l'ouvres à un autre compte : il y travaille avec tes identifiants. Retire l'accès quand tu veux."
    function lire() {
        Api.http("GET", "/api/grants", null, (v, e) => {
            if (e) { r = null; return }
            r = v
            Api.sur("", "machines.list", {}, (m, e2) => { if (!e2) machines = (m.machines || []).filter(x => !x.local && !x.shared_by) })
        })
    }
    function retirer(g) {
        fen.confirmer({ titre: "Retirer l'accès ?", corps: g.user + " ne verra plus « " + (g.name || g.machine) + " ».", bouton: "Retirer", danger: true },
            () => Api.http("POST", "/api/grants", { remove: true, machine: g.machine, user: g.user }, (x, e) => { fen.dire(e || "Accès retiré.", e ? "error" : "info"); lire() }))
    }
    function partager() {
        const m = machines.find(x => x.id === choixM.valeur), u = choixU.valeur
        Api.http("POST", "/api/grants", { machine: choixM.valeur, name: m && m.name || "", user: u }, (x, e) => {
            if (e || x.status === "error") { fen.dire(e || x.message || "Partage impossible.", "error"); return }
            fen.dire("« " + (m && m.name || choixM.valeur) + " » ouverte à " + u + "."); lire()
        })
    }
    Repeater {
        model: c.r ? c.r.grants || [] : []
        delegate: RowLayout {
            id: l
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Texte { text: l.modelData.name || l.modelData.machine; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ComptesNote { text: "Ouverte à " + l.modelData.user }
            }
            Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Retirer"; onClicked: c.retirer(l.modelData) }
        }
    }
    ComptesNote { visible: !!c.r && !(c.r.grants || []).length; text: "Aucune machine partagée." }
    RowLayout {
        visible: c.machines.length > 0 && !!c.r && (c.r.users || []).length > 0; spacing: 8
        Choix { id: choixM; implicitWidth: 260; implicitHeight: 36; elements: c.machines.map(m => [m.id, m.name || m.id]); valeur: c.machine || (c.machines.length ? c.machines[0].id : ""); Accessible.name: "Machine"; onChoisi: v => c.machine = v }
        Choix { id: choixU; implicitWidth: 220; implicitHeight: 36; elements: c.r ? (c.r.users || []).map(u => [u, u]) : []; valeur: c.compte || (c.r && c.r.users && c.r.users.length ? c.r.users[0] : ""); Accessible.name: "Compte"; onChoisi: v => c.compte = v }
        Bouton { petit: true; text: "Partager"; onClicked: c.partager() }
    }
}
