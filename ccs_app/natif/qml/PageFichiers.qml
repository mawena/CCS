import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Gestionnaire de fichiers de tous les appareils (files-browser.js).
ColumnLayout {
    id: p
    property string appareil: ""
    property var racines: []
    property string maison: ""
    property string chemin: ""
    property string echec: ""
    property int demande: 0
    property bool grille: Api.memoire("fichiers_vue", "list") === "grid"
    readonly property var appareils: [{ id: "", name: "Serveur CCS", server: true, ok: true, pourquoi: "" }].concat(
        !pont ? [] : JSON.parse(pont.machines).filter(m => m.id && !m.local).map(m => ({ id: m.id, name: m.name || m.id, server: false,
            ok: !!(m.online && (m.mesh_ip || m.tunnel)), pourquoi: !m.online ? "hors ligne" : "ni réseau maillé ni tunnel" })))
    spacing: 0

    function sous(c, r) { return c === r || c.startsWith(r.replace(/\/$/, "") + "/") }
    readonly property string base: racines.find(r => sous(chemin, r)) || maison
    readonly property var miettes: {
        const parts = chemin.slice(base.length).split("/").filter(s => s)
        let ou = base.replace(/\/$/, "")
        return parts.map(n => { ou = ou + "/" + n; return { nom: n, chemin: ou } })
    }
    // Ouvre un appareil (ses racines), puis le dossier demandé.
    function ouvrirAppareil(id, voulu, suite) {
        const n = ++demande
        appareil = id; racines = []; chemin = ""; maison = ""; echec = ""
        Api.retenir("fichiers_machine", id)
        Api.sur(id, "files.roots", {}, (r, e) => {
            if (n !== demande) return
            if (e) { echec = id ? pont.nomMachine(id) + " injoignable : " + e : e; return }
            maison = r.home; racines = r.roots || []
            chemin = voulu && racines.some(x => sous(voulu, x)) ? voulu.replace(/(.)\/+$/, "$1") : maison
            if (suite) suite()
        })
    }
    function aller(c) { explorateur.quitter(() => { chemin = c }) }
    function ajouter(c) {
        Api.sur(appareil, "projects.add", { cwd: c }, (r, e) => {
            if (e) { fen.dire(e, "error"); return }
            fen.relireListes()
            fen.dire("« " + Api.base(r.cwd) + " » ajouté aux projets.", "success", { label: "Ouvrir", run: () => fen.aller("sessions") })
        })
    }
    // Fichier choisi dans la recherche : son dossier de projet est ouvert, puis lui.
    function reprendre() {
        const v = Api.memoire("ouvrir_fichier", null)
        if (!v || !v.root) return false
        Api.retenir("ouvrir_fichier", null)
        const ensuite = () => { chemin = v.root; Qt.callLater(() => explorateur.ouvrir(v.rel, v.line || 0)) }
        explorateur.quitter(() => { if (v.machine === appareil && racines.length) ensuite(); else ouvrirAppareil(v.machine, v.root, ensuite) })
        return true
    }
    function commencer() {
        pont.lireMachines()
        if (!reprendre() && !racines.length) ouvrirAppareil(Api.memoire("fichiers_machine", pont.machine), "")
    }
    Component.onCompleted: if (pont.etat === "pret") commencer()
    onVisibleChanged: if (visible && pont.etat === "pret") commencer()
    Connections { target: pont; function onEtatChange() { if (!pont) return; if (pont.etat === "pret" && !p.racines.length) p.commencer(); else if (pont.etat === "connexion") { p.demande++; p.racines = []; p.chemin = "" } } }

    Texte { text: "Fichiers"; font.family: Theme.titre; font.pixelSize: Theme.xxl; font.weight: Font.DemiBold; font.letterSpacing: -0.7; Layout.fillWidth: true; Layout.leftMargin: 48; Layout.rightMargin: 48; Layout.topMargin: 24 }
    Flow {
        visible: p.appareils.length > 1; Layout.fillWidth: true; Layout.leftMargin: 48; Layout.rightMargin: 48; Layout.topMargin: 16; spacing: 8
        Repeater {
            model: p.appareils
            delegate: Bouton {
                required property var modelData
                enabled: modelData.ok; petit: true; genre: modelData.id === p.appareil ? "primaire" : ""
                icone: modelData.server ? "cloud" : "monitor"; text: modelData.name + (modelData.ok ? "" : " · " + modelData.pourquoi)
                onClicked: if (modelData.id !== p.appareil) explorateur.quitter(() => p.ouvrirAppareil(modelData.id, ""))
            }
        }
    }
    Rectangle {
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.leftMargin: 48; Layout.rightMargin: 48; Layout.topMargin: 16; Layout.bottomMargin: 24
        radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true
        ColumnLayout {
            anchors.fill: parent; spacing: 0
            RowLayout {
                Layout.fillWidth: true; Layout.margins: 10; Layout.leftMargin: 14; spacing: 8
                Choix { visible: p.racines.length > 1; implicitWidth: 200; implicitHeight: 34; elements: p.racines.map(r => [r, r === p.maison ? "Personnel" : r]); valeur: p.base; onChoisi: v => p.aller(v) }
                Bouton { visible: p.racines.length === 1; petit: true; genre: "plat"; icone: "house"; text: "Personnel"; onClicked: p.aller(p.base) }
                Flickable {
                    id: fil
                    Layout.fillWidth: true; Layout.preferredHeight: 34; clip: true; contentWidth: rang.width; flickableDirection: Flickable.HorizontalFlick; boundsBehavior: Flickable.StopAtBounds
                    onContentWidthChanged: contentX = Math.max(0, contentWidth - width)
                    onWidthChanged: contentX = Math.max(0, contentWidth - width)
                    Row {
                        id: rang
                        height: 34; spacing: 2
                        Repeater {
                            model: p.miettes
                            delegate: Row {
                                required property var modelData
                                required property int index
                                height: 34; spacing: 2
                                Icone { nom: "chevron-right"; taille: 14; couleur: Theme.discret; anchors.verticalCenter: parent.verticalCenter }
                                Bouton { petit: true; genre: "plat"; text: modelData.nom; encre: index === p.miettes.length - 1 ? Theme.encre : Theme.encre2; onClicked: if (index < p.miettes.length - 1) p.aller(modelData.chemin) }
                            }
                        }
                    }
                }
                Bouton {
                    petit: true; genre: "plat"; icone: p.grille ? "list" : "layout-grid"; bulle: p.grille ? "Afficher en liste" : "Afficher en grille"
                    onClicked: explorateur.quitter(() => { p.grille = !p.grille; Api.retenir("fichiers_vue", p.grille ? "grid" : "list") })
                }
                Bouton { petit: true; icone: "folder-plus"; text: p.width > 760 ? "Ajouter aux projets" : ""; bulle: p.width > 760 ? "" : "Ajouter aux projets"; enabled: p.chemin !== ""; onClicked: p.ajouter(p.chemin) }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
            Item {
                Layout.fillWidth: true; Layout.fillHeight: true
                Explorateur {
                    id: explorateur
                    anchors { fill: parent; topMargin: 8; bottomMargin: 8 }
                    visible: p.chemin !== ""
                    machine: p.appareil; racine: p.chemin; grille: p.grille; gestionnaire: true; etroit: width < 700
                    onEntrer: rel => p.aller(p.chemin.replace(/\/$/, "") + "/" + rel)
                    onAjouterProjet: c => p.ajouter(c)
                }
                Column {
                    visible: p.chemin === ""; anchors.centerIn: parent; spacing: 10; width: Math.min(parent.width - 32, 480)
                    Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; color: p.echec ? Theme.erreur : Theme.discret; font.pixelSize: Theme.sm; text: p.echec || "Lecture…" }
                    Bouton { visible: p.echec !== ""; anchors.horizontalCenter: parent.horizontalCenter; petit: true; text: "Réessayer"; icone: "refresh"; onClicked: p.ouvrirAppareil(p.appareil, "") }
                }
            }
        }
    }
}
