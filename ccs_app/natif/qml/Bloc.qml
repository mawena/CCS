import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Un bloc d'une réponse de Claude : texte, titre, puce, code, tableau…
Loader {
    id: l
    property var bloc: ({})
    readonly property int retrait: (bloc.niveau || 0) * 22
    sourceComponent: ({ texte: texte, titre: titre, puce: puce, code: code, tableau: tableau, ligne: ligne, citation: citation, image: image })[bloc.t] || null
    Component { id: texte; Item { implicitHeight: r.implicitHeight; Riche { id: r; x: l.retrait; width: parent.width - x; source: "<p style='line-height:150%;margin:0'>" + l.bloc.html + "</p>" } } }
    Component { id: titre; Riche { source: l.bloc.html; topPadding: 10; font.family: Theme.titre; font.weight: Font.DemiBold; font.pixelSize: [26, 21, 17, 15][l.bloc.n - 1] || 15 } }
    Component {
        id: puce
        Item {
            implicitHeight: pr.implicitHeight
            Texte { x: l.retrait + 4; y: -2; width: 24; text: l.bloc.marque; color: Theme.discret; font.weight: Font.DemiBold; height: 23 }
            Riche { id: pr; x: l.retrait + 28; width: parent.width - x; source: "<p style='line-height:150%;margin:0'>" + l.bloc.html + "</p>" }
        }
    }
    Component { id: ligne; Item { implicitHeight: 17; Rectangle { y: 8; width: parent.width; height: 1; color: Theme.trait } } }
    Component { id: citation; Item { implicitHeight: cr.implicitHeight + 12; Rectangle { width: 3; height: parent.height; color: Theme.traitFort } Riche { id: cr; x: 18; y: 6; width: parent.width - 18; source: l.bloc.html; color: Theme.encre2 } } }
    Component {
        id: image
        Item {
            readonly property bool distante: /^https:\/\//.test(l.bloc.src)
            implicitHeight: distante && ig.status === Image.Ready ? Math.min(420, ig.sourceSize.height * Math.min(1, width / ig.sourceSize.width)) : it.implicitHeight
            Image { id: ig; anchors.fill: parent; source: parent.distante ? l.bloc.src : ""; fillMode: Image.PreserveAspectFit; horizontalAlignment: Image.AlignLeft; asynchronous: true; mipmap: true }
            Texte { id: it; visible: ig.status !== Image.Ready; width: parent.width; text: "Image : " + (l.bloc.alt || l.bloc.src); color: Theme.discret; font.pixelSize: Theme.sm }
        }
    }
    Component {
        id: code
        Rectangle {
            implicitHeight: 36 + Math.min(ct.implicitHeight + 24, 520); radius: 12; color: Theme.sombre ? "#0e0e10" : "#f7f7f8"; border.width: 1; border.color: Theme.trait; clip: true
            Texte { x: 14; height: 36; text: l.bloc.lang || "texte"; font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret }
            Bouton { id: cp; petit: true; implicitHeight: 28; genre: "plat"; icone: "copy"; tailleIcone: 13; text: "Copier"; anchors { right: parent.right; rightMargin: 6 } y: 4; onClicked: { pont.copier(l.bloc.texte); cp.text = "Copié"; cp.icone = "check"; rc.restart() } Timer { id: rc; interval: 1500; onTriggered: { cp.text = "Copier"; cp.icone = "copy" } } }
            Rectangle { y: 36; width: parent.width; height: 1; color: Theme.trait }
            Flickable {
                x: 14; y: 37; width: parent.width - 28; height: parent.height - 38; contentWidth: ct.implicitWidth; contentHeight: ct.implicitHeight + 22; clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.horizontal: ScrollBar { policy: ct.implicitWidth > parent.width ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff } ScrollBar.vertical: Barre { }
                TextEdit { id: ct; y: 12; text: l.bloc.texte; textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 13 }
            }
        }
    }
    Component {
        id: tableau
        Rectangle {
            id: tb
            readonly property int n: Math.max(1, l.bloc.tete.length)
            implicitHeight: tc.implicitHeight; radius: 8; color: "transparent"; border.width: 1; border.color: Theme.trait; clip: true
            Column {
                id: tc
                width: parent.width
                Repeater {
                    model: [l.bloc.tete, ...l.bloc.lignes]
                    delegate: Rectangle {
                        id: li
                        required property var modelData
                        required property int index
                        width: tc.width; height: rl.implicitHeight; color: index === 0 ? Theme.surface2 : "transparent"
                        RowLayout {
                            id: rl
                            width: parent.width; spacing: 0
                            Repeater { model: li.modelData; delegate: Riche { required property string modelData; source: modelData; padding: 9; leftPadding: 12; font.pixelSize: li.index === 0 ? 13 : 14; font.weight: li.index === 0 ? Font.DemiBold : Font.Normal; color: li.index === 0 ? Theme.encre2 : Theme.encre; Layout.fillWidth: true; Layout.preferredWidth: tb.width / tb.n; Layout.alignment: Qt.AlignTop } }
                        }
                        Rectangle { visible: li.index < l.bloc.lignes.length; anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.trait }
                    }
                }
            }
        }
    }
}
