import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Machines et connexions (pages-connections.js) : machines × fournisseurs, avec les alertes.
ColumnLayout {
    id: c
    property bool superAdmin: false
    property var b: null
    property bool lu: false
    Layout.fillWidth: true; spacing: 12
    ComptesOutils { id: o }

    readonly property var alertes: b ? b.alerts || [] : []
    readonly property int graves: alertes.filter(a => a.level !== "info").length
    readonly property string valeur: !b ? "En attente" : graves ? o.pluriel(graves, "alerte") : "En ordre"
    readonly property string detail: !b ? "premier relevé sous 3 min" : o.pluriel((b.machines || []).length, "machine") + ((b.unreachable || []).length ? ", " + o.pluriel(b.unreachable.length, "injoignable") : "") + " · " + o.depuis(b.at)
    readonly property string genre: !b ? "" : alertes.some(a => a.level === "error") ? "error" : graves ? "warn" : "ok"
    readonly property var cles: b ? b.providers || [] : []
    readonly property var colonnes: ["Machine", "Claude", "Codex", ...cles.map(k => "Clé " + k)]

    function lire() { if (superAdmin) Api.appel("connections.board", {}, (v, e) => { if (!e) { b = v.board || null; lu = true } }) }
    function etat(state, det) {
        const l = { ok: ["ok", "connecté"], dead: ["error", "morte"], absent: ["off", "absent"], unreachable: ["off", "injoignable"] }[state] || ["off", state || "?"]
        return { k: l[0], texte: l[1], det: det || "" }
    }
    function expire(ts) { if (!ts) return ""; const d = Math.round((ts * 1000 - Date.now()) / 86400000); return d < 0 ? "expirée" : d === 0 ? "expire aujourd'hui" : "expire dans " + d + " j" }
    readonly property var lignes: !b ? [] : (b.machines || []).map(m => ({ id: m.id, away: false, cases: [
            etat(m.claude.state, [m.claude.account, expire(m.claude.expires)].filter(x => x).join(" · ")),
            etat(m.codex.state, m.codex.state === "ok" && m.codex.refreshed ? "renouvelée " + o.depuis(m.codex.refreshed) : ""),
            ...cles.map(k => etat(m.keys && m.keys[k] ? "ok" : "absent"))] }))
        .concat((b.unreachable || []).map(u => ({ id: u.id, away: true, cases: [etat("unreachable", u.why)] })))

    ComptesBloc {
        titre: "Machines et connexions"; aide: "Comptes Claude, Codex et clés présents sur chaque machine."
        Texte { visible: !!c.b; text: c.b ? "relevé " + o.depuis(c.b.at) : ""; font.pixelSize: Theme.sm; color: Theme.discret }
    }
    ComptesCarte {
        visible: !c.b
        ComptesNote { text: "Pas encore de relevé : il arrive avec la prochaine synchronisation des machines (3 min au plus)." }
    }
    ComptesCarte {
        visible: !!c.b
        Repeater {
            model: c.alertes
            delegate: Rectangle {
                required property var modelData
                Layout.fillWidth: true; implicitHeight: at.implicitHeight + 16; radius: 6; color: Theme.surface2
                Rectangle { width: 3; height: parent.height; color: modelData.level === "error" ? Theme.erreur : modelData.level === "warn" ? Theme.attente : Theme.trait }
                Texte { id: at; x: 14; y: 8; width: parent.width - 24; text: modelData.text; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone }
            }
        }
        Texte { visible: !c.alertes.length; text: "Toutes les connexions sont en ordre."; color: Theme.succes; font.pixelSize: Theme.sm }
        Flickable {
            Layout.fillWidth: true; implicitHeight: table.implicitHeight + 6; contentWidth: table.width; clip: true
            boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.HorizontalFlick
            ScrollBar.horizontal: Barre { }
            Column {
                id: table
                readonly property real colonne: Math.max(190, (parent.parent.width) / Math.max(1, c.colonnes.length))
                width: colonne * c.colonnes.length
                Row {
                    Repeater { model: c.colonnes; delegate: Texte { required property var modelData; width: table.colonne; height: 34; leftPadding: 12; text: modelData; font.pixelSize: Theme.sm; font.weight: Font.Medium; color: Theme.discret } }
                }
                Repeater {
                    model: c.lignes
                    delegate: Item {
                        id: li
                        required property var modelData
                        width: table.width; height: 44
                        Rectangle { width: parent.width; height: 1; color: Theme.trait }
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            Texte { width: table.colonne; leftPadding: 12; rightPadding: 8; text: li.modelData.id; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; color: li.modelData.away ? Theme.discret : Theme.encre }
                            Repeater {
                                model: li.modelData.cases
                                delegate: Item {
                                    required property var modelData
                                    width: li.modelData.away ? table.width - table.colonne : table.colonne; height: 30
                                    Row {
                                        x: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                                        Rectangle { width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: modelData.k === "ok" ? Theme.succes : modelData.k === "error" ? Theme.erreur : Theme.discret; opacity: modelData.k === "off" ? 0.5 : 1 }
                                        Texte { text: modelData.texte; font.pixelSize: Theme.sm; color: modelData.k === "error" ? Theme.erreur : Theme.encre }
                                        Texte { width: Math.min(implicitWidth, parent.parent.width - 100); text: modelData.det; font.pixelSize: Theme.xs; color: Theme.discret; anchors.verticalCenter: parent.verticalCenter }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
