import QtQuick
import QtQuick.Layouts

// Sous-onglet Clavier (web/clavier.js) : saisie au fil de l'eau ou d'un bloc, touches et raccourcis.
ColumnLayout {
    id: k
    spacing: 16
    property var actives: []                     // modificateurs à bascule
    property bool bloc: false
    property bool envoiBloc: false
    readonly property var ordre: ["ctrl", "shift", "alt", "meta"]
    readonly property bool sansCible: cible.cible === ""

    function normaliser(mods) { return ordre.filter(m => mods.includes(m)) }
    function touche(key, mods) { return { t: "key", key: key, mods: normaliser(mods || []) } }
    function envoyer(ev) {
        if (!ev) return
        let fin = ev
        const m = normaliser(actives)
        if (m.length) {
            if (ev.t === "key") fin = touche(ev.key, [...ev.mods, ...m])
            else if (ev.t === "text" && [...ev.text].length === 1) fin = touche(ev.text, m)
        }
        if (fin !== ev || ev.t === "key") actives = []
        cible.envoyer([fin])
    }
    // Touche Qt → événement, ou null (modificateur seul, composition : le texte arrivera par le champ).
    function depuisTouche(e) {
        const noms = {}
        noms[Qt.Key_Escape] = "Escape"; noms[Qt.Key_Tab] = "Tab"; noms[Qt.Key_Backtab] = "Tab"; noms[Qt.Key_Return] = "Enter"; noms[Qt.Key_Enter] = "Enter"
        noms[Qt.Key_Backspace] = "Backspace"; noms[Qt.Key_Delete] = "Delete"; noms[Qt.Key_Insert] = "Insert"; noms[Qt.Key_Home] = "Home"; noms[Qt.Key_End] = "End"
        noms[Qt.Key_PageUp] = "PageUp"; noms[Qt.Key_PageDown] = "PageDown"; noms[Qt.Key_Up] = "ArrowUp"; noms[Qt.Key_Down] = "ArrowDown"
        noms[Qt.Key_Left] = "ArrowLeft"; noms[Qt.Key_Right] = "ArrowRight"
        noms[Qt.Key_VolumeUp] = "AudioVolumeUp"; noms[Qt.Key_VolumeDown] = "AudioVolumeDown"; noms[Qt.Key_VolumeMute] = "AudioVolumeMute"
        for (let i = 1; i <= 12; i++) noms[Qt.Key_F1 + i - 1] = "F" + i
        const mods = []
        if (e.modifiers & Qt.ControlModifier) mods.push("ctrl")
        if (e.modifiers & Qt.ShiftModifier) mods.push("shift")
        if (e.modifiers & Qt.AltModifier) mods.push("alt")
        if (e.modifiers & Qt.MetaModifier) mods.push("meta")
        if (noms[e.key]) return touche(noms[e.key], mods)
        const combine = mods.includes("ctrl") || mods.includes("alt") || mods.includes("meta")
        if (!combine) return e.text && e.text.charCodeAt(0) >= 32 && e.text.charCodeAt(0) !== 127 ? { t: "text", text: e.text } : null
        if (e.key >= 32 && e.key < 127) return touche(String.fromCharCode(e.key).toLowerCase(), mods)
        return null
    }
    function envoyerBloc() {
        if (!zone.text || envoiBloc) return
        envoiBloc = true
        cible.envoyer([{ t: "text", text: zone.text }], "", ok => { envoiBloc = false; if (ok) zone.clear() })
    }

    Carte {
        ReseauTitre { icone: "keyboard"; text: "Clavier" }
        ReseauCible { id: cible; genre: "keyboard"; Layout.bottomMargin: 12 }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 10; enabled: !k.sansCible; opacity: enabled ? 1 : 0.45
            Onglets { noms: ["Au fil de l'eau", "D'un bloc"]; index: k.bloc ? 1 : 0; onChoisi: i => { k.bloc = i === 1; (i === 1 ? zone.zone : live).forceActiveFocus() } }
            ColumnLayout {
                visible: !k.bloc; Layout.fillWidth: true; spacing: 8
                Champ {
                    id: live
                    Layout.fillWidth: true; implicitHeight: 52; font.pixelSize: Theme.md; placeholderText: "Touchez ici et tapez…"; Accessible.name: "Taper au fil de l'eau"
                    Keys.onPressed: e => { const ev = k.depuisTouche(e); if (ev) { e.accepted = true; k.envoyer(ev) } }
                    // Méthode de saisie (accents composés, clavier à l'écran) : le mot validé part d'un coup.
                    onTextChanged: if (text !== "" && !inputMethodComposing) { const t = text; clear(); k.envoyer({ t: "text", text: t }) }
                }
                ReseauNote { text: "Chaque touche part aussitôt. Les bascules Ctrl, Alt, Maj et Super s'appliquent à la touche suivante." }
            }
            ColumnLayout {
                visible: k.bloc; Layout.fillWidth: true; spacing: 8
                ZoneTexte { id: zone; Layout.fillWidth: true; Layout.preferredHeight: 110; placeholderText: "Texte à envoyer d'un coup…"; Accessible.name: "Texte à envoyer" }
                Bouton { Layout.alignment: Qt.AlignRight; petit: true; genre: "primaire"; icone: "play"; tailleIcone: 14; text: "Envoyer le texte"; enabled: !k.envoiBloc; onClicked: k.envoyerBloc() }
            }
        }
    }
    Carte {
        ReseauTitre { icone: "key"; text: "Touches" }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 8; enabled: !k.sansCible; opacity: enabled ? 1 : 0.45
            ReseauTouches {
                touches: [["ctrl", "Ctrl"], ["alt", "Alt"], ["shift", "Maj"], ["meta", "Super"]].map(m => ({ label: m[1], id: m[0], coche: k.actives.includes(m[0]) }))
                onTouche: t => k.actives = k.actives.includes(t.id) ? k.actives.filter(x => x !== t.id) : [...k.actives, t.id]
            }
            ReseauTouches {
                touches: [["Escape", "Échap", "Échap"], ["Tab", "Tab ⇥", "Tabulation"], ["Enter", "Entrée ⏎", "Entrée"], ["Backspace", "⌫", "Effacer à gauche"], ["Delete", "Suppr", "Supprimer"],
                    ["Home", "Début", "Début"], ["End", "Fin", "Fin"], ["PageUp", "PgPréc", "Page précédente"], ["PageDown", "PgSuiv", "Page suivante"]].map(x => ({ key: x[0], label: x[1], nom: x[2] }))
                onTouche: t => k.envoyer(k.touche(t.key))
            }
            Grid {
                Layout.alignment: Qt.AlignHCenter; columns: 3; spacing: 6
                Item { width: 60; height: 44 }
                ReseauTouche { width: 60; text: "↑"; nom: "Haut"; onClicked: k.envoyer(k.touche("ArrowUp")) }
                Item { width: 60; height: 44 }
                ReseauTouche { width: 60; text: "←"; nom: "Gauche"; onClicked: k.envoyer(k.touche("ArrowLeft")) }
                ReseauTouche { width: 60; text: "↓"; nom: "Bas"; onClicked: k.envoyer(k.touche("ArrowDown")) }
                ReseauTouche { width: 60; text: "→"; nom: "Droite"; onClicked: k.envoyer(k.touche("ArrowRight")) }
            }
            Bouton { id: fn; property bool ouvert: false; genre: "plat"; petit: true; text: "Touches F1 à F12"; icone: ouvert ? "chevron-down" : "chevron-right"; onClicked: ouvert = !ouvert }
            ReseauTouches { visible: fn.ouvert; touches: Array.from({ length: 12 }, (_, i) => ({ key: "F" + (i + 1), label: "F" + (i + 1) })); onTouche: t => k.envoyer(k.touche(t.key)) }
        }
    }
    Carte {
        ReseauTitre { icone: "zap"; text: "Raccourcis" }
        ReseauTouches {
            enabled: !k.sansCible; opacity: enabled ? 1 : 0.45; mini: 108
            touches: [["Ctrl+C", "Copier", "c", ["ctrl"]], ["Ctrl+V", "Coller", "v", ["ctrl"]], ["Ctrl+Z", "Annuler", "z", ["ctrl"]], ["Alt+Tab", "Changer de fenêtre", "Tab", ["alt"]],
                ["Volume −", "Baisser le volume", "AudioVolumeDown", []], ["Volume +", "Monter le volume", "AudioVolumeUp", []], ["Muet", "Couper le son", "AudioVolumeMute", []]].map(x => ({ label: x[0], nom: x[1], key: x[2], mods: x[3] }))
            onTouche: t => k.envoyer(k.touche(t.key, t.mods))
        }
    }
}
