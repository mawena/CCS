import QtQuick
// Texte enrichi sélectionnable à la souris, liens cliquables.
TextEdit {
    property string source: ""
    text: Theme.html(source); textFormat: TextEdit.RichText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap
    color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.police; font.pixelSize: Theme.md
    onLinkActivated: l => pont.lien(l)
    HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
}
