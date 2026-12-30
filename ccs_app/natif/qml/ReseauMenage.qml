import QtQuick
import QtQuick.Layouts

// Ménage de la mémoire (`ccs menage`) ; section cachée si le serveur le refuse.
Carte {
    id: m
    property var api: appels
    ReseauAppel { id: appels }
    property var res: null
    property bool occupe: false
    readonly property var items: res ? res.items || [] : []
    visible: res !== null; pleine: true
    function memoire(ko) { const mo = (ko || 0) / 1024; return mo < 1024 ? Math.round(mo) + " Mo" : (mo / 1024).toFixed(1).replace(".", ",") + " Go" }
    function age(s) {
        if (s >= 86400) return Math.floor(s / 86400) + " j " + Math.floor((s % 86400) / 3600) + " h"
        if (s >= 3600) return Math.floor(s / 3600) + " h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0")
        return Math.max(Math.floor(s / 60), 1) + " min"
    }
    function arreter(pids) {
        occupe = true
        appels.appel("menage.stop", pids ? { pids: pids } : {}, (r, e) => {
            occupe = false
            if (e) { fen.dire(e || "Arrêt impossible.", "error"); return }
            const rendu = (r.arretes || []).reduce((n, x) => n + (x.mem_ko || 0), 0)
            fen.dire(rendu ? memoire(rendu) + " rendus." : "Rien à arrêter.")
            res = r
        })
    }
    Component.onCompleted: appels.appel("menage.list", {}, (r, e) => { if (!e) res = r })
    Connections { target: pont; function onSourceChange() { m.res = null } }

    Texte { text: "Ménage de la mémoire"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true; Layout.bottomMargin: 8 }
    Texte { visible: !m.items.length; text: "Rien ne traîne : " + m.memoire(m.res ? m.res.libre_ko : 0) + " libres."; font.pixelSize: Theme.sm }
    RowLayout {
        visible: m.items.length > 0; Layout.fillWidth: true; spacing: 12
        Texte { text: m.items.length + " processus oublié" + (m.items.length > 1 ? "s" : "") + " : " + m.memoire(m.res ? m.res.total_ko : 0) + " à rendre."; color: Theme.attente; font.weight: Font.DemiBold; Layout.fillWidth: true }
        Bouton { petit: true; genre: "danger"; text: "Tout arrêter"; enabled: !m.occupe; onClicked: m.arreter(null) }
    }
    Repeater {
        model: m.items
        delegate: ColumnLayout {
            id: l
            required property var modelData
            required property int index
            Layout.fillWidth: true; spacing: 0
            Rectangle { visible: l.index > 0; Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
            RowLayout {
                Layout.fillWidth: true; Layout.topMargin: 12; Layout.bottomMargin: 12; spacing: 12
                ColumnLayout {
                    spacing: 2; Layout.fillWidth: true
                    Texte { text: l.modelData.nom + " · PID " + l.modelData.pid; font.weight: Font.Medium; Layout.fillWidth: true }
                    ReseauNote { text: m.memoire(l.modelData.mem_ko) + " · " + m.age(l.modelData.age_s) + " · " + l.modelData.raison }
                    ReseauCommande { visible: !!l.modelData.commande; text: l.modelData.commande || "" }
                }
                Bouton { petit: true; text: "Arrêter"; bulle: "Arrêter " + l.modelData.nom + " (PID " + l.modelData.pid + ")"; enabled: !m.occupe; onClicked: m.arreter([l.modelData.pid]) }
            }
        }
    }
}
