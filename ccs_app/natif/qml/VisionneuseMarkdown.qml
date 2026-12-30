import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Markdown rendu par Qt, sans image ni HTML du fichier (rien n'est chargé depuis le réseau).
Flickable {
    id: m
    property string source: ""
    property string cherche: ""
    property int courant: 0
    property int marge: 24
    // Avec `pont.blocs`, mêmes blocs que le chat ; sinon (et pendant une recherche) le Markdown de Qt.
    readonly property var blocs: !cherche && pont && typeof pont.blocs === "function"
        ? JSON.parse(pont.blocs(source)).filter(b => ["image", "media", "ccs"].indexOf(b.t) < 0) : null
    readonly property var trouves: blocs ? [] : trouver(t.text, cherche)
    function sain(s) {
        return s.split(/(^```[\s\S]*?^```|`[^`\n]*`)/m).map((p, i) => i % 2 ? p : p.replace(/<(?=[A-Za-z\/!?])/g, "&lt;").replace(/!\[/g, "[")).join("")
    }
    function trouver(rendu, q) {
        const out = [], bas = q.toLowerCase()
        if (!bas) return out
        const s = t.getText(0, t.length).toLowerCase()
        for (let k = s.indexOf(bas); k >= 0 && out.length < 2000; k = s.indexOf(bas, k + bas.length)) out.push(k)
        return out
    }
    function choisir() {
        if (!trouves.length) { t.deselect(); return }
        t.select(trouves[courant], trouves[courant] + cherche.length)
        const r = t.positionToRectangle(trouves[courant])
        contentY = Math.max(0, Math.min(r.y + marge - height / 2, contentHeight - height))
    }
    function suivant(d) { if (!trouves.length) return; courant = (courant + d + trouves.length) % trouves.length; choisir() }
    onTrouvesChanged: { courant = 0; Qt.callLater(choisir) }
    clip: true; contentHeight: (blocs ? colonne.implicitHeight : t.implicitHeight) + marge * 2; contentWidth: width; boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: Barre { }
    ColumnLayout {
        id: colonne
        visible: !!m.blocs; x: m.marge; y: m.marge; width: t.width; spacing: 10
        Repeater { model: m.blocs || []; delegate: Bloc { required property var modelData; bloc: modelData; Layout.fillWidth: true } }
    }
    TextEdit {
        id: t
        visible: !m.blocs; x: m.marge; y: m.marge; width: Math.min(m.width - m.marge * 2, 760)
        text: m.sain(m.source); textFormat: TextEdit.MarkdownText; wrapMode: TextEdit.Wrap; readOnly: true; selectByMouse: true
        color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.police; font.pixelSize: Theme.md
        onLinkActivated: l => pont.lien(l)
        HoverHandler { cursorShape: t.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
    }
}
