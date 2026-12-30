import QtQuick
import QtQuick.Window
Image {
    property string nom: ""
    property color couleur: Theme.encre2
    property int taille: 18
    width: taille; height: taille
    sourceSize: Qt.size(taille * Screen.devicePixelRatio, taille * Screen.devicePixelRatio)
    source: nom ? "image://ico/" + nom + "/" + String(couleur).slice(-6) : ""
    opacity: couleur.a
    Accessible.ignored: true
}
