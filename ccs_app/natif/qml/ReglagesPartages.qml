import QtQuick
import QtQuick.Layouts

// Liens de partage encore valides : copier, révoquer.
ReglagesGroupe {
    id: c
    property var liens: null
    property string echec: ""
    ComptesOutils { id: o }
    titre: "Liens de partage"; aide: "Conversations partagées en lecture seule. Un lien révoqué ne s'ouvre plus."
    function lire() { Api.appel("share.list", {}, (v, e) => { echec = e; if (!e) liens = v.shares || [] }) }
    function revoquer(s) {
        const t = s.title || "(sans titre)"
        fen.confirmer({ titre: "Révoquer ce lien ?", corps: "« " + t + " » ne sera plus lisible par ce lien.", bouton: "Révoquer", danger: true },
            () => Api.appel("share.revoke", { token: s.token }, (r, e) => {
                if (e) { fen.dire(e, "error"); return }
                fen.dire(r.revoked === false ? "Ce lien n'existe plus." : "Lien révoqué.", r.revoked === false ? "error" : "info"); lire()
            }))
    }
    ComptesNote { visible: c.echec !== ""; text: c.echec; color: Theme.erreur }
    ComptesNote { visible: !!c.liens && !c.liens.length; text: "Aucun lien de partage actif" }
    Repeater {
        model: c.liens || []
        delegate: RowLayout {
            id: l
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Texte { text: l.modelData.title || "(sans titre)"; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ComptesNote { text: "Expire le " + o.dateLongue(l.modelData.expires) }
            }
            Bouton { petit: true; genre: "plat"; text: "Copier"; onClicked: { pont.copier(l.modelData.url); fen.dire("Lien copié.") } }
            Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Révoquer"; onClicked: c.revoquer(l.modelData) }
        }
    }
}
