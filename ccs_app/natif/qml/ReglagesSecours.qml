import QtQuick
import QtQuick.Layouts

// Secours quand Claude est plein : chaîne ordonnée de fournisseurs. La clé collée n'est jamais gardée.
ReglagesGroupe {
    id: c
    property var st: null
    property string resultat: ""
    property string ajout: ""
    titre: "Secours quand Claude est plein"
    aide: "Quand aucun compte n'est libre, la conversation continue sur le premier maillon prêt, dans cet ordre, puis revient à l'abonnement dès qu'un compte se libère. Liste vide : secours désactivé."
    readonly property var chaine: st ? st.chain.map(l => l.link) : []
    readonly property var libres: st ? st.choices.filter(x => !chaine.includes(x.name)) : []
    readonly property var conseil: st && st.recommended || []
    function appel(m, params, dit) {
        resultat = ""
        Api.appel(m, params, (v, e) => { if (e) { resultat = e; return } st = v; ajout = ""; if (dit) fen.dire(dit) })
    }
    function lire() { appel("fallback.state", {}) }
    function ranger(suite, dit) { appel("fallback.set", { chain: suite }, dit) }
    function deplacer(i, a) { const s = chaine.slice(); s.splice(a, 0, s.splice(i, 1)[0]); ranger(s) }
    function etatTexte(m) {
        const t = ({ pret: "Prêt", epuise: "Épuisé", sans_cle: "Sans clé" })[m.state] || "Sans clé"
        return m.state === "epuise" && m.until ? t + " jusqu'à " + Qt.formatTime(new Date(m.until * 1000), "HH:mm") : t
    }

    ComptesNote { visible: !!c.st && !c.st.chain.length; text: "Secours désactivé." }
    Repeater {
        model: c.st ? c.st.chain : []
        delegate: ColumnLayout {
            id: m
            required property var modelData
            required property int index
            Layout.fillWidth: true; spacing: 6
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Rectangle { implicitWidth: 24; implicitHeight: 24; radius: 12; color: Theme.surface2; Texte { anchors.centerIn: parent; text: m.index + 1; font.pixelSize: Theme.xs; font.weight: Font.DemiBold } }
                Texte { text: m.modelData.label; font.pixelSize: 14; font.weight: Font.DemiBold }
                Texte { text: m.modelData.free ? "· gratuit" : "· facturé"; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
                ComptesPilule { texte: c.etatTexte(m.modelData); genre: ({ pret: "done", epuise: "waiting", sans_cle: "failed" })[m.modelData.state] || "failed" }
                Bouton { petit: true; icone: "arrow-up"; bulle: "Monter"; Accessible.name: "Monter " + m.modelData.label; enabled: m.index > 0; onClicked: c.deplacer(m.index, m.index - 1) }
                Bouton { petit: true; icone: "arrow-down"; bulle: "Descendre"; Accessible.name: "Descendre " + m.modelData.label; enabled: m.index < c.chaine.length - 1; onClicked: c.deplacer(m.index, m.index + 1) }
                Bouton { petit: true; text: "Retirer"; Accessible.name: "Retirer " + m.modelData.label; onClicked: c.ranger(c.chaine.filter(n => n !== m.modelData.link), "Maillon retiré.") }
            }
            RowLayout {
                visible: m.modelData.state === "epuise" || (m.modelData.state === "sans_cle" && !!m.modelData.free); Layout.fillWidth: true; spacing: 8
                function garder() {
                    const k = cle.text.trim(); cle.text = ""
                    if (!k) { c.resultat = "Colle la clé."; return }
                    c.appel("fallback.key", { name: m.modelData.name, key: k }, "Clé enregistrée.")
                }
                Bouton { visible: m.modelData.state === "epuise"; petit: true; text: "Remettre à prêt"; onClicked: c.appel("fallback.clear", { name: m.modelData.name }, "Remis à prêt.") }
                Champ { id: cle; visible: m.modelData.state === "sans_cle"; implicitWidth: 320; implicitHeight: 34; echoMode: TextInput.Password; placeholderText: "Clé"; Accessible.name: "Clé de " + m.modelData.label; onAccepted: parent.garder() }
                Bouton { visible: m.modelData.state === "sans_cle"; petit: true; genre: "primaire"; text: "Enregistrer la clé"; onClicked: parent.garder() }
                Bouton { visible: m.modelData.state === "sans_cle" && !!m.modelData.key_url; petit: true; text: "Créer une clé"; onClicked: pont.lien(m.modelData.key_url) }
                Item { Layout.fillWidth: true }
            }
        }
    }
    RowLayout {
        visible: c.libres.length > 0; spacing: 8
        Choix { id: pick; implicitWidth: 320; implicitHeight: 36; elements: c.libres.map(x => [x.name, x.label + (x.free ? " (gratuit)" : " (facturé)")]); valeur: c.ajout || (c.libres.length ? c.libres[0].name : ""); Accessible.name: "Fournisseur à ajouter"; onChoisi: v => c.ajout = v }
        Bouton { petit: true; text: "Ajouter"; onClicked: c.ranger([...c.chaine, pick.valeur], "Maillon ajouté.") }
    }
    RowLayout {
        visible: c.conseil.length > 0 && c.chaine.join() !== c.conseil.join(); Layout.fillWidth: true; spacing: 8
        Bouton { petit: true; text: "Ordre recommandé"; onClicked: c.appel("fallback.reset", {}, "Ordre recommandé rétabli.") }
        ComptesNote { text: "Toutes les IA gratuites, de la plus performante à la moins performante, puis l'API." }
    }
    ComptesNote { visible: c.resultat !== ""; text: c.resultat; color: Theme.erreur }
}
