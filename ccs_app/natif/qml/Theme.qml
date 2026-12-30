pragma Singleton
import QtQuick

// Jetons « Graphite », repris de web/style.css (mêmes valeurs, clair et sombre).
QtObject {
    property string choix: "auto"
    readonly property SystemPalette systeme: SystemPalette { }
    readonly property bool sombre: choix === "sombre" || (choix !== "clair" && systeme.window.hslLightness < 0.5)

    readonly property color fond: sombre ? "#0e0e10" : "#f7f7f8"
    readonly property color surface: sombre ? "#161618" : "#ffffff"
    readonly property color surface2: sombre ? "#1c1c1f" : "#efeff1"
    readonly property color encre: sombre ? "#ececee" : "#18181b"
    readonly property color encre2: sombre ? "#a1a1aa" : "#52525b"
    readonly property color discret: sombre ? "#8a8a93" : "#71717a"
    readonly property color trait: sombre ? Qt.rgba(1, 1, 1, 0.08) : "#e4e4e7"
    readonly property color traitFort: sombre ? Qt.rgba(1, 1, 1, 0.14) : "#d4d4d8"
    readonly property color doux: sombre ? Qt.rgba(1, 1, 1, 0.05) : Qt.rgba(0, 0, 0, 0.04)
    readonly property color accent: encre
    readonly property color accentSur: sombre ? "#ffffff" : "#000000"
    readonly property color accentEncre: sombre ? "#111113" : "#ffffff"
    readonly property color succes: sombre ? "#4caf7a" : "#2f7d4f"
    readonly property color attente: sombre ? "#d9a03f" : "#b26b00"
    readonly property color erreur: sombre ? "#e5685c" : "#c0392b"

    readonly property string police: "Inter"
    readonly property string titre: "Inter Display"
    readonly property string mono: "JetBrains Mono"
    readonly property int xs: 12
    readonly property real sm: 13.5
    readonly property int md: 15
    readonly property int lg: 17
    readonly property int xl: 26
    readonly property int xxl: 34
    readonly property int duree: 140

    function teinte(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function etat(nom) { return nom === "warn" ? attente : nom === "ok" ? succes : nom === "danger" ? erreur : traitFort }
    function html(texte) {
        const code = "font-family:'" + mono + "';font-size:13px;background-color:" + (sombre ? "#26262a" : "#ececef") + ";"
        return String(texte || "").replace(/@code@/g, code).replace(/@lien@/g, "color:" + encre + ";")
    }
}
