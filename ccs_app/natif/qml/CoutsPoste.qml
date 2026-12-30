import QtQuick
import QtQuick.Layouts

// Une ligne « Par poste » : nom, montant, part du total, détail.
ColumnLayout {
    id: l
    property var poste: ({})
    readonly property bool connu: poste.usd !== null && poste.usd !== undefined
    readonly property var etats: ({ attente: "Relevé en cours…", non_configure: "À renseigner", vide: "Rien à relever", erreur: "Indisponible" })
    ComptesOutils { id: o }
    Layout.fillWidth: true; spacing: 4
    opacity: poste.indicatif ? 0.8 : 1
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Texte { text: l.poste.nom || ""; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; color: l.poste.etat === "ok" ? Theme.encre : Theme.encre2 }
        ComptesPilule { visible: l.poste.etat === "erreur"; texte: "Indisponible"; genre: "failed" }
        ComptesPilule { visible: !!l.poste.indicatif; texte: "Indicatif" }
        Texte { text: l.poste.groupe || ""; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
        Texte { text: l.connu ? o.montant(l.poste.usd) : l.etats[l.poste.etat] || "—"; font.pixelSize: Theme.sm; font.weight: l.connu ? Font.DemiBold : Font.Normal; color: l.connu ? Theme.encre : Theme.discret }
        Texte { visible: l.connu && l.poste.devise !== "USD"; text: l.connu && l.poste.devise !== "USD" ? Number(l.poste.montant).toFixed(2) + " " + l.poste.devise : ""; font.pixelSize: Theme.sm; color: Theme.discret }
    }
    RowLayout {
        visible: l.poste.part !== null && l.poste.part !== undefined; Layout.fillWidth: true; spacing: 8
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 6; radius: 3; color: Theme.doux
            Rectangle { width: parent.width * Math.min(100, l.poste.part || 0) / 100; height: 6; radius: 3; color: Theme.accent }
            Accessible.role: Accessible.ProgressBar; Accessible.name: "Part de " + l.poste.nom
        }
        Texte { text: Number(l.poste.part || 0).toFixed(0) + " %"; font.pixelSize: Theme.xs; color: Theme.discret; horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 40 }
    }
    ComptesNote { visible: !!l.poste.detail; text: l.poste.detail || ""; font.pixelSize: Theme.xs }
}
