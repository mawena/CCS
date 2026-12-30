import QtQuick
import QtQuick.Layouts

// Projets (projets.js) : les dépôts git d'un coup d'œil, et la release en un clic (`ccs release`).
// Une release tourne côté serveur : fermer la feuille ne l'arrête pas, on la retrouve ensuite.
Page {
    id: p
    property var donnees: null
    property string filtre: "tous"
    property string echec: ""
    property bool refus: false
    titre: "Projets"; sous: donnees ? vus.length + " projet" + (vus.length > 1 ? "s" : "") : ""
    actions: Bouton { id: act; petit: true; text: "Actualiser"; onClicked: p.charger(true) }

    function filtrer(liste, f, texte) {
        const t = (texte || "").trim().toLowerCase()
        return liste.filter(x => {
            if (t && !(x.nom + " " + x.phase + " " + x.branche).toLowerCase().includes(t)) return false
            if (f === "publier") return x.a_publier
            if (f === "modifies") return x.modifies > 0 || x.non_pousses > 0
            if (f === "retard") return x.deploiement === "en_retard"
            return true
        })
    }
    readonly property var vus: filtrer(donnees || [], filtre, recherche.text)
    readonly property var filtres: [["tous", "Tous"], ["publier", "À publier"], ["modifies", "Non commités"], ["retard", "En retard"]]
    readonly property bool large: width - 96 >= 900
    function charger(force) {
        act.enabled = false; echec = ""
        Api.appel("projets.list", { refresh: !!force }, (r, e) => {
            act.enabled = true
            if (e) { refus = /refus|réservé/i.test(e); echec = e; donnees = null; return }
            refus = false; donnees = r.projets || []
        })
    }
    Component.onCompleted: {
        if (pont.etat !== "pret") return
        charger()
        reprendre()
    }
    function reprendre() {
        const s = Api.memoire("release_en_cours", null)
        if (s && s.id) publication.reprendre(s)
    }
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") charger()
    Connections { target: pont; function onEtatChange() { if (!!pont && pont.etat === "pret") { p.charger(); p.reprendre() } else if (pont.etat === "connexion") p.donnees = null } }

    RowLayout {
        Layout.fillWidth: true; spacing: 12
        Onglets {
            noms: p.filtres.map(f => f[1] + "  " + (f[0] === "tous" ? (p.donnees || []).length : p.filtrer(p.donnees || [], f[0], "").length))
            index: p.filtres.findIndex(f => f[0] === p.filtre)
            onChoisi: i => p.filtre = p.filtres[i][0]
        }
        Item { Layout.fillWidth: true; visible: p.large }
        Champ { id: recherche; Layout.fillWidth: true; Layout.maximumWidth: 320; Layout.minimumWidth: 100; implicitHeight: 40; placeholderText: "Chercher un projet"; Accessible.name: "Chercher un projet" }
    }
    ComptesNote { visible: !p.donnees && !p.echec; text: "Lecture des dépôts…" }
    ComptesEtat { visible: p.echec !== "" && !p.refus; texte: p.echec; erreur: true; onReessayer: p.charger(true) }
    ComptesCarte { visible: p.refus; ComptesNote { text: "Cette page est réservée au super-admin." } }
    ComptesCarte {
        visible: !!p.donnees && !p.vus.length
        ComptesNote { text: p.donnees && p.donnees.length ? "Aucun projet ne correspond à ce filtre." : "Aucun dépôt git trouvé dans ~/Work/perso, ~/Work/pro ni ~/Work/Mawena." }
        Bouton { visible: !!p.donnees && p.donnees.length > 0; petit: true; text: "Tout afficher"; onClicked: { p.filtre = "tous"; recherche.text = "" } }
    }
    ComptesCarte {
        visible: p.vus.length > 0; ecart: 0; marge: 0
        Rectangle {
            visible: p.large; Layout.fillWidth: true; implicitHeight: 34; color: Theme.surface2; radius: 16
            RowLayout {
                anchors { fill: parent; leftMargin: 14; rightMargin: 14 } spacing: 12
                Repeater {
                    model: [["Projet", 0], ["Branche", 130], ["Dernier tag", 170], ["État", 320], ["", 100]]
                    delegate: Texte { required property var modelData; text: modelData[0]; font.pixelSize: Theme.xs; font.weight: Font.DemiBold; color: Theme.discret; Layout.fillWidth: modelData[1] === 0; Layout.preferredWidth: modelData[1] || 100; Layout.maximumWidth: modelData[1] || 100000 }
                }
            }
        }
        Repeater {
            model: p.vus
            delegate: ProjetsLigne { required property var modelData; projet: modelData; large: p.large; onPublier: publication.ouvrir(modelData) }
        }
    }
    ProjetsRelease { id: publication; onFini: p.charger(true) }
}
