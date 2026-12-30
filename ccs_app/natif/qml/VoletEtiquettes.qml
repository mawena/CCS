import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Messages étiquetés, groupés par étiquette ; un clic ramène au message.
Flickable {
    id: v
    property var chat
    property string choisie: ""
    signal aller(string uid)
    readonly property var groupes: {
        const g = {}; const m = JSON.parse(chat.etiquettes).messages
        for (const [id, e] of Object.entries(m).sort((a, b) => (a[1].ts || 0) - (b[1].ts || 0))) for (const t of e.tags || []) { const k = t.toLocaleLowerCase(); if (!g[k]) g[k] = { nom: t, l: [] }; g[k].l.push(Object.assign({ id: id }, e)) }
        return Object.values(g).sort((a, b) => a.nom.localeCompare(b.nom))
    }
    contentHeight: c.implicitHeight + 32; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
    ColumnLayout {
        id: c
        x: 16; y: 8; width: v.width - 32; spacing: 10
        Vide { visible: !v.groupes.length; text: "Aucun message étiqueté. Survole un message puis choisis « Étiqueter »." }
        Flow { visible: v.groupes.length > 0; Layout.fillWidth: true; spacing: 6; Etiquette { text: "Toutes"; onClicked: v.choisie = "" } Repeater { model: v.groupes; delegate: Etiquette { required property var modelData; text: modelData.nom + " · " + modelData.l.length; opacity: !v.choisie || v.choisie === modelData.nom.toLocaleLowerCase() ? 1 : 0.5; onClicked: v.choisie = modelData.nom.toLocaleLowerCase() } } }
        Repeater {
            model: v.groupes.filter(g => !v.choisie || g.nom.toLocaleLowerCase() === v.choisie)
            delegate: ColumnLayout {
                id: g
                required property var modelData
                Layout.fillWidth: true; spacing: 4
                Texte { text: g.modelData.nom; font.weight: Font.DemiBold; font.pixelSize: 14 }
                Repeater {
                    model: g.modelData.l
                    delegate: Rectangle { id: li; required property var modelData; Layout.fillWidth: true; implicitHeight: lc.implicitHeight + 16; radius: 8; color: lh.hovered ? Theme.surface2 : Theme.doux; HoverHandler { id: lh; cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: v.aller(li.modelData.id) } ColumnLayout { id: lc; x: 12; y: 8; width: parent.width - 24; spacing: 2; Texte { text: li.modelData.role === "user" ? "Toi" : "Claude"; font.pixelSize: 12; color: Theme.discret } Texte { text: li.modelData.excerpt || ""; font.pixelSize: 14; maximumLineCount: 3; wrapMode: Text.Wrap; Layout.fillWidth: true } } }
                }
            }
        }
    }
}
