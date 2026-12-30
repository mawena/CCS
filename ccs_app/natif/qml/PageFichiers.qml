import QtQuick
import QtQuick.Layouts
ColumnLayout {
    id: p
    property var racines: []
    property string racine: ""
    spacing: 0
    function lire() { Api.appel("files.roots", {}, (r, e) => { if (e) { fen.dire(e, "error"); return } racines = r.roots || []; racine = r.home || racines[0] || "" }) }
    Component.onCompleted: if (pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret" && !p.racine) p.lire(); else if (pont.etat === "connexion") p.racine = "" } }
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 24; Layout.leftMargin: 48; Layout.rightMargin: 48; spacing: 12
        Texte { text: "Fichiers"; font.family: Theme.titre; font.pixelSize: Theme.xxl; font.weight: Font.DemiBold; font.letterSpacing: -0.7; Layout.fillWidth: true }
        Choix { visible: p.racines.length > 1; implicitWidth: 300; elements: p.racines.map(r => [r, Api.court(r)]); valeur: p.racine; onChoisi: v => p.racine = v }
    }
    Rectangle { Layout.fillWidth: true; Layout.fillHeight: true; Layout.leftMargin: 48; Layout.rightMargin: 48; Layout.bottomMargin: 24; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true; Explorateur { anchors { fill: parent; topMargin: 8; bottomMargin: 8 } racine: p.racine } }
}
