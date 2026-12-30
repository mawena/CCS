import QtQuick
import QtQuick.Layouts
Page {
    id: p
    property var r: null
    property string echec: ""
    titre: "Comptes"; sous: r && r.best ? "Meilleur choix : " + r.best.name + " (" + r.best.reason + ")" : "Abonnements Claude et leur utilisation"
    actions: Bouton { id: ac; text: "Actualiser"; icone: "refresh"; onClicked: { enabled = false; Api.appel("accounts.refresh", {}, (v, e) => { ac.enabled = true; if (e) fen.dire(e, "error"); p.lire() }) } }
    function lire() { Api.appel("accounts.cards", {}, (v, e) => { echec = e; if (!e) r = v }) }
    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }
    Vide { visible: !p.r; text: p.echec || "Lecture…" }
    GridLayout {
        Layout.fillWidth: true; columns: Math.max(1, Math.floor((p.width - 96) / 420)); columnSpacing: 16; rowSpacing: 16
        Repeater {
            model: p.r ? p.r.cards : []
            delegate: Carte {
                id: k
                required property var modelData
                pleine: true; Layout.preferredWidth: 1; Layout.maximumWidth: 720; Layout.alignment: Qt.AlignTop
                RowLayout {
                    Layout.fillWidth: true; Layout.bottomMargin: 12; spacing: 10
                    Rectangle { implicitWidth: 10; implicitHeight: 10; radius: 5; color: k.modelData.color || Theme.discret }
                    ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: k.modelData.name; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true } Texte { text: [k.modelData.email, k.modelData.plan].filter(x => x).join(" · "); font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true } }
                    Texte { visible: k.modelData.active; text: "actif"; color: Theme.succes; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Bouton { visible: !k.modelData.active; petit: true; text: "Basculer"; onClicked: { bascule.nom = k.modelData.name; bascule.open() } }
                }
                Repeater {
                    model: [...k.modelData.main, ...k.modelData.others]
                    delegate: ColumnLayout {
                        id: j
                        required property var modelData
                        readonly property color teinte: modelData.percent >= 90 ? Theme.erreur : modelData.percent >= 70 ? Theme.attente : Theme.succes
                        Layout.fillWidth: true; Layout.bottomMargin: 14; spacing: 6
                        RowLayout { Layout.fillWidth: true; Texte { text: j.modelData.label; font.pixelSize: Theme.sm; Layout.fillWidth: true } Texte { text: Math.round(j.modelData.percent) + " %"; font.pixelSize: Theme.sm; font.weight: Font.DemiBold } }
                        Rectangle { Layout.fillWidth: true; implicitHeight: 6; radius: 3; color: Theme.surface2; Rectangle { width: parent.width * Math.min(1, j.modelData.percent / 100); height: 6; radius: 3; color: j.teinte } }
                        Texte { text: j.modelData.reset || ""; font.pixelSize: 12; color: Theme.discret }
                    }
                }
                Texte { visible: !!k.modelData.status; text: k.modelData.status ? k.modelData.status.text : ""; wrapMode: Text.Wrap; font.pixelSize: Theme.sm; color: Theme.encre2; Layout.fillWidth: true }
                Texte { visible: !!k.modelData.error_raw; text: "Message d'origine : " + String(k.modelData.error_raw || "").replace(/\s+/g, " "); wrapMode: Text.Wrap; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
            }
        }
    }
    Feuille {
        id: bascule
        property string nom: ""
        titre: "Basculer sur « " + nom + " » ?"; large: 440
        Texte { text: "Toutes les sessions ouvertes passeront sur ce compte."; wrapMode: Text.Wrap; font.pixelSize: Theme.sm; color: Theme.encre2; Layout.fillWidth: true }
        boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: bascule.close() }, Bouton { genre: "primaire"; text: "Basculer"; onClicked: { bascule.close(); Api.appel("accounts.switch", { name: bascule.nom }, (v, e) => { fen.dire(e || (v.ok === false ? "La bascule a échoué." : "Compte actif : " + bascule.nom + "."), e || v.ok === false ? "error" : "info"); p.lire(); fen.lireQuota() }) } } ]
    }
}
