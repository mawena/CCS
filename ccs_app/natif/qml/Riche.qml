import QtQuick
// Texte enrichi sélectionnable à la souris, liens cliquables ; `message` : l'élément du fil qui le contient.
TextEdit {
    id: r
    property string source: ""
    property var message: null
    text: Theme.html(source); textFormat: TextEdit.RichText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap
    color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.police; font.pixelSize: Theme.md
    onLinkActivated: l => { if (/^ccs-(file|dl):/.test(l)) { if (message) message.suivre(l) } else pont.lien(l) }
    onSelectedTextChanged: if (message) message.selection = selectedText.replace(/[\u2028\u2029]/g, "\n")
    HoverHandler { cursorShape: r.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
}
