import QtQuick
import QtQuick.Layouts

// Appareils connectés (jetons) : révocables. Aucun jeton n'est affiché.
ReglagesGroupe {
    id: c
    property var jetons: null
    property string echec: ""
    titre: "Appareils"; aide: "Navigateurs, appareils retenus et applications (bureau, ccs tui) connectés à ton compte."
    readonly property var genres: ({ session: "Navigateur", device: "Appareil retenu (sans code)", app: "Application" })
    function lire() { Api.http("GET", "/api/tokens", null, (v, e) => { echec = e; jetons = e ? null : v.tokens || [] }) }
    function revoquer(t) {
        fen.confirmer({ titre: "Révoquer cet accès ?", corps: "L'appareil devra se reconnecter.", bouton: "Révoquer", danger: true },
            () => Api.http("POST", "/api/revoke", { token_id: t.id }, (r, e) => {
                if (e || r.status === "error" || r.revoked === false) { fen.dire(e || r.message || "Révocation impossible : cet accès n'existe plus.", "error"); return }
                fen.dire("Accès révoqué."); lire()
            }))
    }
    ComptesNote { visible: c.echec !== ""; text: c.echec === "Disponible avec un serveur CCS." ? c.echec : "Liste indisponible."; color: Theme.erreur }
    Repeater {
        model: c.jetons || []
        delegate: RowLayout {
            id: l
            required property var modelData
            readonly property string genre: c.genres[modelData.kind] || modelData.kind
            Layout.fillWidth: true; spacing: 8
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Texte { text: l.modelData.name || l.genre; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ComptesNote { text: l.genre + " · utilisé le " + new Date(l.modelData.last_used * 1000).toLocaleString(Qt.locale("fr_FR"), "dd/MM/yyyy HH:mm:ss") }
            }
            Bouton { petit: true; genre: "plat"; text: "Révoquer"; onClicked: c.revoquer(l.modelData) }
        }
    }
}
