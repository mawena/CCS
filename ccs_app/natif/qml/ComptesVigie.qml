import QtQuick
import QtQuick.Layouts

// Santé du serveur (Vigie) : cachée si le serveur refuse.
ComptesCarte {
    id: c
    property bool superAdmin: false
    property var r: null
    property string echec: ""
    property bool refuse: false
    property bool bons: false
    visible: superAdmin && !refuse
    ComptesOutils { id: o }
    readonly property var compte: r && r.compte || ({})
    readonly property bool pret: !!(r && r.installe && !r.erreur)
    readonly property string titreTuile: !pret || !superAdmin ? "" : compte.critique ? o.pluriel(compte.critique, "critique") : compte.attention ? compte.attention + " à surveiller" : "Tout va bien"
    readonly property var disque: pret ? r.sondes.find(s => s.cle === "disque:/") || null : null
    readonly property string texteTuile: !pret ? "" : disque ? "disque " + disque.valeur + " · " + disque.detail : r.sondes.length + " sondes"
    readonly property string niveauTuile: !pret ? "" : ({ critique: "error", attention: "warn", ok: "ok" })[r.niveau] || ""
    function lire(force) {
        if (!superAdmin) return
        Api.appel("entretien.vigie", { refresh: !!force }, (v, e) => {
            b.enabled = true
            // le pont refuse aux comptes simples : la carte se cache
            if (e && /refus|réservé/i.test(e)) { refuse = true; return }
            refuse = false; echec = e; if (!e) r = v
        })
    }
    RowLayout { Layout.fillWidth: true; Texte { text: "Santé du serveur"; font.weight: Font.DemiBold; Layout.fillWidth: true } Bouton { id: b; petit: true; text: "Actualiser"; onClicked: { enabled = false; c.lire(true) } } }
    ComptesNote { text: "Disque, mémoire, charge, services et certificats, relevés par Vigie." }
    ComptesEtat { visible: c.echec !== "" || !!(c.r && c.r.erreur); texte: c.echec || (c.r && c.r.erreur) || ""; erreur: true; onReessayer: c.lire(true) }
    ComptesNote { visible: !c.r && !c.echec; text: "Lecture de Vigie…" }
    ComptesNote { visible: !!c.r && !c.r.installe; color: Theme.encre; text: "Vigie n'est pas installé sur cette machine. Installe le paquet « vigie » pour suivre le disque, la mémoire, les services et les certificats ici." }
    RowLayout {
        visible: c.pret; Layout.fillWidth: true; spacing: 6
        Texte { text: c.titreTuile; font.weight: Font.DemiBold; font.pixelSize: Theme.sm; color: c.r && c.r.niveau === "critique" ? Theme.erreur : c.r && c.r.niveau === "attention" ? Theme.attente : Theme.succes }
        Texte { text: c.pret ? "· " + c.r.sondes.length + " sondes · " + o.depuis(c.r.at) : ""; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
    }
    Repeater { model: c.pret ? c.r.sondes.filter(s => s.niveau !== "ok") : []; delegate: ComptesSonde { required property var modelData; sonde: modelData } }
    Bouton { readonly property int n: c.pret ? c.r.sondes.filter(s => s.niveau === "ok").length : 0; visible: n > 0; petit: true; genre: "plat"; icone: c.bons ? "chevron-down" : "chevron-right"; text: n + " sonde(s) en ordre"; onClicked: c.bons = !c.bons }
    Repeater { model: c.pret && c.bons ? c.r.sondes.filter(s => s.niveau === "ok") : []; delegate: ComptesSonde { required property var modelData; sonde: modelData } }
}
