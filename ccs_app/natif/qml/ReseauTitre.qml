import QtQuick
import QtQuick.Layouts

// En-tête de section (« net-h2 ») : icône et petites capitales grises.
RowLayout {
    property string icone: ""
    property string text: ""
    spacing: 8; Layout.fillWidth: true; Layout.bottomMargin: 4
    Icone { visible: parent.icone !== ""; nom: parent.icone; taille: 18 }
    Texte { text: parent.text.toUpperCase(); font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.5; color: Theme.encre2; Layout.fillWidth: true }
}
