import QtQuick
import QtQuick.Layouts

// Un groupe de réglages du web : titre puis lignes.
ComptesCarte {
    id: g
    property string titre: ""
    property string aide: ""
    ecart: 8
    Texte { text: g.titre; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true; Accessible.role: Accessible.Heading }
    ComptesNote { visible: g.aide !== ""; text: g.aide }
}
