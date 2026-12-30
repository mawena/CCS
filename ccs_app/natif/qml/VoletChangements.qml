import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Fichiers changés pendant la session : diff, annulation d'un fichier, retour avant un message.
Flickable {
    id: v
    property var chat
    property var d: null
    property string echec: ""
    signal ouvrir(string chemin)
    signal revenir(string message)
    readonly property var genres: ({ created: "créé", deleted: "supprimé", modified: "modifié" })
    contentHeight: c.implicitHeight + 32; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
    function lire() { d = null; Api.sur(chat.machine, "work.changes", { chat_id: chat.chatId }, (r, e) => { echec = e; if (!e) d = r }) }
    function lignes(t) { const o = []; for (const l of String(t || "").split("\n")) { if (l.startsWith("--- ") || l.startsWith("+++ ")) continue; if (l.startsWith("@@")) o.push({ signe: "@", texte: l }); else if (/^[-+ ]/.test(l)) o.push({ signe: l[0], texte: l.slice(1) }) } return o }
    function annuler(f) {
        fen.confirmer({ titre: "Annuler les changements de " + Api.base(f.path) + " ?", bouton: "Annuler ce fichier", danger: true, corps: (f.kind === "created" ? "Le fichier sera supprimé (Claude l'a créé)." : "Le fichier reviendra à son état d'avant la session.") + " C'est définitif." },
            () => Api.sur(chat.machine, "work.undo", Object.assign({ chat_id: chat.chatId, path: f.path }, f.sha256 !== undefined ? { expected: f.sha256 } : {}), (r, e) => { fen.dire(e || "Fichier remis comme avant la session.", e ? "error" : "info"); lire() }))
    }
    onVisibleChanged: if (visible) lire()
    Component.onCompleted: lire()
    ColumnLayout {
        id: c
        x: 16; y: 8; width: v.width - 32; spacing: 10
        RowLayout { Layout.fillWidth: true; Texte { text: "Fichiers changés"; font.weight: Font.DemiBold; Layout.fillWidth: true } Bouton { petit: true; text: "Actualiser"; onClicked: v.lire() } }
        Vide { visible: !v.d || v.d.unknown || !v.d.files.length; text: v.echec || (!v.d ? "Lecture…" : v.d.unknown ? "Le format de l'historique des fichiers de Claude Code n'est pas reconnu : rien ne peut être annulé d'ici." : "Aucun fichier n'a changé depuis le début de la session.") }
        Repeater {
            model: v.d && !v.d.unknown ? v.d.files : []
            delegate: Rectangle {
                id: f
                required property var modelData
                property bool ouvert: false
                readonly property var l: modelData.binary || modelData.too_big ? [] : v.lignes(modelData.diff)
                Layout.fillWidth: true; implicitHeight: fc.implicitHeight; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true
                ColumnLayout {
                    id: fc
                    width: parent.width; spacing: 0
                    Resume { nom: Api.base(f.modelData.path); icone: "file-pen"; cible: v.genres[f.modelData.kind] || ""; fini: true; ouvert: f.ouvert; compte: f.l.length ? { plus: f.l.filter(x => x.signe === "+").length, moins: f.l.filter(x => x.signe === "-").length } : null; onBasculer: f.ouvert = !f.ouvert }
                    ColumnLayout {
                        visible: f.ouvert; Layout.fillWidth: true; Layout.margins: 12; Layout.topMargin: 4; spacing: 8
                        Texte { text: Api.court(f.modelData.path); font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; elide: Text.ElideLeft; Layout.fillWidth: true }
                        Texte { visible: !f.l.length; text: f.modelData.too_big ? "Fichier trop gros pour être montré" : "Fichier binaire : pas de diff."; font.pixelSize: 13; color: Theme.discret }
                        Diff { Layout.fillWidth: true; lignes: f.ouvert ? f.l.slice(0, 600) : [] }
                        Flow { Layout.fillWidth: true; spacing: 8; Bouton { visible: f.l.length > 0; petit: true; text: "Voir en grand"; onClicked: fen.visionner(v.chat.machine, [{ genre: "diff", nom: Api.base(f.modelData.path), lignes: f.l }], 0) } Bouton { visible: f.modelData.kind !== "deleted"; petit: true; text: "Ouvrir le fichier"; onClicked: v.ouvrir(f.modelData.path) } Bouton { petit: true; text: "Annuler ce fichier"; encre: Theme.erreur; onClicked: v.annuler(f.modelData) } }
                    }
                }
            }
        }
        Texte { visible: pts.count > 0; text: "Revenir avant un message"; font.weight: Font.DemiBold; topPadding: 8 }
        Texte { visible: pts.count > 0; text: "Remet les fichiers dans l'état où ils étaient avant ce message."; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; Layout.fillWidth: true }
        Repeater { id: pts; model: v.d && v.d.points ? v.d.points.slice().reverse() : []; delegate: RowLayout { id: pt; required property var modelData; Layout.fillWidth: true; spacing: 8; Texte { text: pt.modelData.text.replace(/\s+/g, " "); font.pixelSize: 14; Layout.fillWidth: true } Bouton { petit: true; text: "Revenir ici"; onClicked: v.revenir(pt.modelData.message_id) } } }
    }
}
