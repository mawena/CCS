import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Feuille de route : phases, cases à cocher, « Faire… » (ce chat, nouveau chat, cette nuit).
Flickable {
    id: v
    property string machine: ""
    property string dossier: ""
    property var chat: null                  // volet d'un chat : « Dans ce chat »
    property var r: null
    property string echec: ""
    contentHeight: c.implicitHeight + 40; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
    function lire() { if (!dossier) return; const d = dossier; Api.sur(machine, "roadmap.read", { cwd: d }, (x, e) => { if (d === dossier) { echec = e; if (!e) r = x } }) }
    onDossierChanged: if (dossier) { r = null; lire() }
    function cocher(t) { Api.sur(machine, "roadmap.toggle", { path: r.path, line: t.line, text: t.text, done: !t.done }, (x, e) => { if (e) fen.dire(e, "error"); else if (x.changed === false) fen.dire("La feuille de route avait déjà changé : elle est rechargée."); lire() }) }
    function faire(t, phase) {
        const info = { path: r.path, text: t.text, phase: phase.title }, avec = suite => Api.sur(machine, "roadmap.prompt", info, (x, e) => e ? fen.dire(e, "error") : suite(x.prompt))
        fen.menu([...(chat ? [{ label: "Dans ce chat", icone: "message", run: () => avec(p => chat.envoyer(p, "[]")) }] : []), { label: "Nouveau chat", icone: "plus", run: () => avec(p => fen.nouvelle(dossier, p, machine)) },
            { label: "Cette nuit", icone: "activity", run: () => avec(p => fen.confirmer({ titre: "Faire cette tâche cette nuit ?", corps: t.text, bouton: "Programmer" }, () => Api.sur(machine, "tasks.add", { message: p, cwd: dossier, when: "nuit", roadmap: info }, (x, e) => fen.dire(e || "Tâche ajoutée pour cette nuit.", e ? "error" : "info")))) }])
    }
    ColumnLayout {
        id: c
        x: 20; width: v.width - 40; spacing: 12
        Vide { visible: !v.r || !v.r.path || !v.r.phases.length; text: v.echec || (!v.r ? "Lecture…" : !v.r.path ? "Pas de ROADMAP.md dans ce projet." : "Rien en cours : aucune tâche à faire dans ROADMAP.md.") }
        Repeater {
            model: v.r && v.r.phases ? v.r.phases : []
            delegate: Rectangle {
                id: ph
                required property var modelData
                readonly property int faites: modelData.tasks.filter(t => t.done).length
                property bool ouvert: modelData.tasks.some(t => !t.done)
                Layout.fillWidth: true; implicitHeight: pc.implicitHeight + 24; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.trait
                ColumnLayout {
                    id: pc
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 } spacing: 8
                    RowLayout { Layout.fillWidth: true; Icone { nom: ph.ouvert ? "chevron-down" : "chevron-right"; taille: 16 } Texte { text: ph.modelData.title; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone } Texte { text: ph.faites + "/" + ph.modelData.tasks.length; font.pixelSize: 12; color: Theme.discret } TapHandler { onTapped: ph.ouvert = !ph.ouvert } HoverHandler { cursorShape: Qt.PointingHandCursor } }
                    Rectangle { Layout.fillWidth: true; implicitHeight: 4; radius: 2; color: Theme.surface2; Rectangle { height: 4; radius: 2; width: parent.width * (ph.modelData.tasks.length ? ph.faites / ph.modelData.tasks.length : 0); color: Theme.succes } }
                    Repeater {
                        model: ph.ouvert ? ph.modelData.tasks : []
                        delegate: RowLayout {
                            id: ta
                            required property var modelData
                            Layout.fillWidth: true; Layout.leftMargin: Math.min(modelData.depth || 0, 3) * 20; spacing: 10
                            Icone { nom: ta.modelData.done ? "circle-check" : "circle"; taille: 18; couleur: ta.modelData.done ? Theme.succes : Theme.discret; Layout.alignment: Qt.AlignTop; HoverHandler { cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: v.cocher(ta.modelData) } }
                            Texte { text: ta.modelData.text; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: 14; color: ta.modelData.done ? Theme.discret : Theme.encre; Layout.fillWidth: true }
                            Bouton { visible: !ta.modelData.done; petit: true; genre: "plat"; text: "Faire…"; onClicked: v.faire(ta.modelData, ph.modelData) }
                        }
                    }
                }
            }
        }
        Texte { visible: !!(v.r && v.r.archive && v.r.archive.length); text: v.r && v.r.archive ? "Phases terminées (" + v.r.archive.length + ")\n" + v.r.archive.map(x => "· " + x.title).join("\n") : ""; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true; lineHeight: 1.4 }
    }
}
