import QtQuick
import QtQuick.Layouts

// Ligne de réglage (settingRow du web) : bool, number, time, text ou liste [[valeur, texte]] ;
// enregistrée à chaque changement, l'erreur s'affiche dessous.
ColumnLayout {
    id: l
    property var reglages: null
    property string chemin: ""
    property string libelle: ""
    property var genre: "bool"
    property string aide: ""
    property var valeur: undefined
    property string erreur: ""
    readonly property bool liste: Array.isArray(genre) || typeof genre === "object"
    Layout.fillWidth: true; spacing: 4

    function lue() { let v = reglages; for (const k of chemin.split(".")) v = v ? v[k] : undefined; return v }
    function texte(v) { return v === undefined || v === null ? "" : String(v) }
    function mettre(v) {
        erreur = ""
        Api.appel("settings.set", { path: chemin, value: v }, (x, e) => {
            if (e) { erreur = e; bascule.checked = valeur === true; champ.text = texte(valeur); return }
            valeur = v; fen.dire("Enregistré.")
        })
    }
    Component.onCompleted: valeur = lue()

    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
    RowLayout {
        Layout.fillWidth: true; spacing: 16; Layout.minimumHeight: 38
        ColumnLayout {
            Layout.fillWidth: true; spacing: 2
            Texte { text: l.libelle; font.pixelSize: 14; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            ComptesNote { visible: l.aide !== ""; text: l.aide; font.pixelSize: Theme.xs }
        }
        Interrupteur { id: bascule; visible: l.genre === "bool"; checked: l.valeur === true; Accessible.name: l.libelle; onToggled: l.mettre(checked) }
        Champ {
            id: champ
            visible: l.genre === "number" || l.genre === "time" || l.genre === "text"
            implicitWidth: l.genre === "text" ? 320 : 120; implicitHeight: 36
            text: l.texte(l.valeur); placeholderText: l.genre === "time" ? "HH:MM" : ""; Accessible.name: l.libelle
            onEditingFinished: {
                if (text === l.texte(l.valeur)) return
                if (l.genre === "number") {
                    const n = Number(text.trim().replace(",", "."))
                    if (text.trim() === "" || isNaN(n)) { l.erreur = "Entre un nombre."; return }
                    l.mettre(n)
                } else l.mettre(text)
            }
        }
        Choix { visible: l.liste; implicitWidth: 320; implicitHeight: 38; elements: l.liste ? l.genre : []; valeur: l.texte(l.valeur); Accessible.name: l.libelle; onChoisi: v => l.mettre(v) }
    }
    ComptesNote { visible: l.erreur !== ""; text: l.erreur; color: Theme.erreur }
}
