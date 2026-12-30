import QtQuick
import QtQuick.Layouts

// Choix de la machine pilotée et envoi des événements (web/entree.js). `genre` : "keyboard", "mouse" ou "".
ColumnLayout {
    id: c
    property var api: appels
    ReseauAppel { id: appels }
    property string genre: ""
    property var machines: []
    property string cible: ""
    property string echec: ""
    property string vues: "?"
    property double derniere: 0
    readonly property var machine: machines.find(m => m.device === cible) || null
    signal changee(string cible)
    spacing: 6; Layout.fillWidth: true

    function ranger(devices) {
        machines = (devices || []).filter(d => d && d.device && (genre ? d[genre] !== false : true)).sort((a, b) => String(a.label || a.device).localeCompare(String(b.label || b.device)))
        const retenue = cible || Api.memoire("ccs.entree.cible", "")
        cible = machines.some(m => m.device === retenue) ? retenue : machines.length ? machines[0].device : ""
        const l = machines.map(m => [m.device, (m.label || m.device) + (Number(m.age) > 120 ? " (inactive)" : "")])
        const s = JSON.stringify(l)
        if (s !== vues) { vues = s; choix.elements = l }
        changee(cible)
    }
    function lire() {
        appels.appel("input.list", {}, (r, e) => {
            if (e) { machines = []; cible = ""; vues = "?"; echec = "Machines indisponibles : " + e; changee(""); return }
            echec = ""; ranger(r.devices)
        })
    }
    // Envoi sans attendre ; une erreur s'affiche au plus une fois toutes les 3 s.
    function envoyer(events, vers, suite) {
        const t = vers || cible
        if (!t || !events || !events.length) { if (suite) suite(false); return }
        appels.appel("input.send", { target: t, events: events }, (r, e) => {
            if (e && Date.now() - derniere > 3000) { derniere = Date.now(); fen.dire("Envoi impossible : " + e, "error") }
            if (suite) suite(!e)
        })
    }
    Component.onCompleted: lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") c.lire() } }
    Timer { interval: 15000; running: true; repeat: true; onTriggered: c.lire() }

    Texte { visible: c.machines.length > 0; text: "Machine"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
    Choix {
        id: choix
        visible: c.machines.length > 0; enabled: c.machines.length > 1; implicitWidth: 320; valeur: c.cible
        onChoisi: v => { c.cible = v; Api.retenir("ccs.entree.cible", v); c.changee(v) }
        Accessible.name: "Machine pilotée"
    }
    Rectangle {
        visible: !c.machines.length; Layout.fillWidth: true; implicitHeight: v.implicitHeight + 24; radius: 8; color: Theme.surface2; border.width: 1; border.color: Theme.trait
        Texte { id: v; x: 16; y: 12; width: parent.width - 32; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Theme.encre2; font.pixelSize: Theme.sm
            text: c.echec || "Aucune machine pilotable : sur le PC, installez ccs-desktop et ajoutez ce serveur dans les paramètres de CCS" }
    }
}
