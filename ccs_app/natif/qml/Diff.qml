import QtQuick
// Lignes d'un diff : { signe: "+" | "-" | " " | "@", texte }.
Column {
    id: f
    property var lignes: []
    Repeater {
        model: f.lignes
        delegate: Rectangle {
            id: dl
            required property var modelData
            readonly property string s: modelData.signe
            width: f.width; height: dt.implicitHeight; color: s === "+" ? Theme.teinte(Theme.succes, 0.13) : s === "-" ? Theme.teinte(Theme.erreur, 0.13) : s === "@" ? Theme.surface2 : "transparent"
            Text { id: dt; x: 6; width: parent.width - 12; text: (dl.s === "@" ? "" : dl.s === "-" ? "− " : dl.s + " ") + dl.modelData.texte; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere; font.family: Theme.mono; font.pixelSize: 12; color: dl.s === "@" ? Theme.discret : dl.s === " " ? Theme.encre2 : Theme.encre }
        }
    }
}
