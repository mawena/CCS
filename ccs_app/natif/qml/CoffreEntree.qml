import QtQuick
import QtQuick.Layouts

// Une entrée du coffre. La valeur révélée reste ici 10 s, « Copier » ne l'affiche pas.
Rectangle {
    id: c
    property var e: ({})
    property var page: null
    property string valeur: ""
    property bool montree: false
    property bool occupe: false
    readonly property string nom: String(e.nom || "")
    implicitHeight: col.implicitHeight + 24; radius: 12; color: "transparent"; border.width: 1; border.color: Theme.trait
    CoffreOutils { id: o }
    function chercher(suite) {
        occupe = true
        o.appel("coffre.reveler", { nom: nom }, (r, err) => {
            occupe = false
            const code = r.error || ""
            if (code === "ferme") { page.lire(); return }
            if (err || code) { fen.dire(err || o.erreur(code), "error"); return }
            suite(typeof r.valeur === "string" ? r.valeur : "")
        })
    }
    function cacher() { fin.stop(); valeur = ""; montree = false }
    function voir() { if (montree) cacher(); else chercher(v => { valeur = v; montree = true; fin.restart() }) }
    function copier() { chercher(v => { pont.copier(v); fen.dire("Copié.") }) }
    function supprimer() {
        const n = nom, pg = page
        fen.confirmer({ titre: "Supprimer « " + n + " » ?", corps: "L'entrée sera effacée du coffre.", bouton: "Supprimer", danger: true },
            () => o.appel("coffre.supprimer", { nom: n }, (r, err) => { if (err) fen.dire(err, "error"); else if (r.ok === false) fen.dire(o.erreur(r.error), "error"); else { fen.dire("Entrée supprimée."); pg.lire() } }))
    }
    Timer { id: fin; interval: 10000; onTriggered: c.cacher() }
    onVisibleChanged: if (!visible) cacher()
    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 } spacing: 8
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            ColumnLayout {
                spacing: 2; Layout.fillWidth: true
                Texte { text: c.nom; font.family: Theme.mono; font.weight: Font.DemiBold; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone; Layout.fillWidth: true }
                Texte { text: [o.type(c.e.type), c.e.identifiant ? String(c.e.identifiant) : "", c.e.utilise ? "utilisé " + o.ilya(c.e.utilise) : "jamais utilisé"].filter(x => x).join(" · "); font.pixelSize: Theme.sm; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                Texte { visible: !!c.e.note; text: String(c.e.note || ""); font.pixelSize: Theme.sm; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            }
            Bouton { petit: true; icone: "eye"; text: "Voir"; enabled: !c.occupe; onClicked: c.voir() }
            Bouton { petit: true; icone: "copy"; text: "Copier"; enabled: !c.occupe; onClicked: c.copier() }
            Bouton { petit: true; genre: "danger"; icone: "trash"; text: "Supprimer"; enabled: !c.occupe; onClicked: c.supprimer() }
        }
        Rectangle {
            visible: c.montree; Layout.fillWidth: true; implicitHeight: vt.implicitHeight + 16; radius: 8; color: Theme.surface2
            Texte { id: vt; x: 12; y: 8; width: parent.width - 24; text: c.valeur; font.family: Theme.mono; font.pixelSize: Theme.sm; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone }
        }
    }
}
