import QtQuick
import QtQuick.Controls.Basic

// Texte avec numéros de ligne (ou diff avant/après), ligne visée et recherche surlignée.
Item {
    id: c
    property string texte: ""
    property var diff: null               // [{ signe|t, texte|s, a, b }] ; remplace `texte`
    property int ligne: 0
    property bool retour: false
    property string cherche: ""
    property int courant: 0
    property int marge: 0
    readonly property var rangs: diff ? numeroter(diff) : decouper(texte)
    readonly property var trouves: trouver(rangs, cherche)
    readonly property int chiffres: String(Math.max(1, rangs.length)).length
    readonly property real largeurCar: mesure.advanceWidth("0")
    readonly property real gouttiere: (diff ? 2 : 1) * (Math.max(3, chiffres) * largeurCar + 12) + (diff ? 18 : 8)
    readonly property int plusLongue: rangs.reduce((n, r) => Math.max(n, r.texte.length), 0)
    FontMetrics { id: mesure; font.family: Theme.mono; font.pixelSize: 13 }
    function decouper(t) {
        const l = t.split("\n"); if (l.length > 1 && l[l.length - 1] === "") l.pop()
        return l.map((s, i) => ({ a: i + 1, b: 0, signe: "", texte: s }))
    }
    function numeroter(d) {
        let a = 1, b = 1
        return d.map(l => {
            const signe = l.signe !== undefined ? l.signe : l.t, s = String((l.texte !== undefined ? l.texte : l.s) || "")
            if (signe === "@") { const m = /-(\d+)(?:,\d+)? \+(\d+)/.exec(s); if (m) { a = Number(m[1]); b = Number(m[2]) } return { a: 0, b: 0, signe: "@", texte: s || "@@" } }
            const r = { a: 0, b: 0, signe: signe, texte: s }
            if (signe !== "+") { r.a = l.a || a; a = r.a + 1 }
            if (signe !== "-") { r.b = l.b || b; b = r.b + 1 }
            return r
        })
    }
    function trouver(lignes, q) {
        const out = [], bas = q.toLowerCase()
        if (!bas) return out
        for (let i = 0; i < lignes.length && out.length < 2000; i++) {
            const t = lignes[i].texte.toLowerCase()
            for (let k = t.indexOf(bas); k >= 0 && out.length < 2000; k = t.indexOf(bas, k + bas.length)) out.push({ rang: i, pos: k })
        }
        return out
    }
    function echapper(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    function surligner(s, i) {
        let out = "", a = 0
        for (let n = 0; n < trouves.length; n++) {
            const m = trouves[n]; if (m.rang !== i) continue
            out += echapper(s.slice(a, m.pos)) + "<span style='background-color:" + (n === courant ? "#e2a336; color:#141416" : "#6b5a2e; color:#ffffff") + "'>" + echapper(s.substr(m.pos, cherche.length)) + "</span>"
            a = m.pos + cherche.length
        }
        return "<span style='white-space:" + (retour ? "pre-wrap" : "pre") + "'>" + out + echapper(s.slice(a)) + "</span>"
    }
    function suivant(d) { if (!trouves.length) return; courant = (courant + d + trouves.length) % trouves.length; allerRang(trouves[courant].rang) }
    function allerRang(rang) { if (vue) vue.positionViewAtIndex(rang, ListView.Center) }
    onTrouvesChanged: { courant = 0; if (trouves.length) allerRang(trouves[0].rang) }
    function viser() { if (ligne > 0 && rangs.length) allerRang(Math.min(ligne, rangs.length) - 1) }
    Timer { id: visee; interval: 0; onTriggered: c.viser() }
    onRangsChanged: visee.restart()
    onLigneChanged: visee.restart()
    Component.onCompleted: visee.restart()

    ListView {
        id: vue
        anchors { fill: parent; margins: c.marge } clip: true; model: c.rangs.length
        boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.HorizontalAndVerticalFlick
        contentWidth: c.retour ? width : Math.max(width, c.gouttiere + c.plusLongue * c.largeurCar + 40)
        ScrollBar.vertical: Barre { }
        ScrollBar.horizontal: ScrollBar { policy: vue.contentWidth > vue.width ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
        delegate: Rectangle {
            id: dl
            required property int index
            readonly property var r: c.rangs[index] || ({ a: 0, b: 0, signe: "", texte: "" })
            width: vue.contentWidth; height: Math.max(20, corps.implicitHeight)
            color: c.ligne === index + 1 && !c.diff ? Theme.teinte(Theme.attente, 0.2) : r.signe === "+" ? Theme.teinte(Theme.succes, 0.13)
                 : r.signe === "-" ? Theme.teinte(Theme.erreur, 0.13) : r.signe === "@" ? Theme.surface2 : "transparent"
            Row {
                x: 4; height: parent.height
                Text { width: Math.max(3, c.chiffres) * c.largeurCar + 12; horizontalAlignment: Text.AlignRight; text: dl.r.a || ""; color: Theme.discret; font.family: Theme.mono; font.pixelSize: 13 }
                Text { visible: !!c.diff; width: Math.max(3, c.chiffres) * c.largeurCar + 12; horizontalAlignment: Text.AlignRight; text: dl.r.b || ""; color: Theme.discret; font.family: Theme.mono; font.pixelSize: 13 }
                Text { visible: !!c.diff; width: 18; horizontalAlignment: Text.AlignHCenter; text: dl.r.signe === "-" ? "−" : dl.r.signe === "+" ? "+" : ""; color: Theme.encre2; font.family: Theme.mono; font.pixelSize: 13 }
            }
            TextEdit {
                id: corps
                x: c.gouttiere + 8; width: dl.width - x - 8
                readonly property bool marque: c.trouves.length > 0 && c.trouves.some(m => m.rang === dl.index)
                text: marque ? c.surligner(dl.r.texte, dl.index) : dl.r.texte
                textFormat: marque ? TextEdit.RichText : TextEdit.PlainText
                wrapMode: c.retour ? TextEdit.WrapAnywhere : TextEdit.NoWrap
                readOnly: true; selectByMouse: true; color: dl.r.signe === "@" ? Theme.discret : Theme.encre
                selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 13
            }
        }
    }
    Texte { anchors.centerIn: parent; visible: !!c.diff && c.rangs.length === 0; text: "Aucune modification."; color: Theme.discret }
}
