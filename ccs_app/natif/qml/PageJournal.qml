import QtQuick
import QtQuick.Layouts

// Journal (journal.js) : bascules, synchronisations, commandes root, coffre et tâches déléguées,
// une demande par machine. Filtres par type, machine et date.
Page {
    id: p
    property var entrees: ({})            // machine interrogée → entrées
    property var bandeau: []              // [{id, name, etat, texte}]
    property int attente: 0
    property string echec: ""
    property string machine: ""
    property int numero: 0
    property string dernieres: ""
    ComptesOutils { id: o }
    readonly property var types: ({ compte: ["Bascule de compte", "refresh"], synchro: ["Synchronisation", "arrow-right-left"],
        root: ["Commande root", "shield"], coffre: ["Coffre", "lock"], tache: ["Tâche déléguée", "list-checks"] })
    readonly property int limite: 300
    readonly property bool etroit: width - 96 < 820
    titre: "Journal"
    actions: Bouton { petit: true; icone: "refresh"; text: "Actualiser"; onClicked: p.lire() }

    readonly property var tout: Object.values(entrees).reduce((a, x) => a.concat(x), []).sort((a, b) => b.at - a.at)
    readonly property var noms: [...new Set([...tout.map(e => e.machine), machine].filter(x => x))].sort()
    readonly property var montrees: tout.filter(e => !machine || e.machine === machine).slice(0, limite)
    readonly property bool filtre: type.valeur !== "" || machine !== "" || du.text !== "" || au.text !== ""

    // « JJ/MM/AAAA » (ou « AAAA-MM-JJ ») → secondes ; `demain` : début du lendemain.
    function debut(texte, demain) {
        let m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(texte.trim()), a, mo, j
        if (m) { j = +m[1]; mo = +m[2]; a = +m[3] }
        else { m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(texte.trim()); if (!m) return null; a = +m[1]; mo = +m[2]; j = +m[3] }
        return new Date(a, mo - 1, j + (demain ? 1 : 0)).getTime() / 1000
    }
    function poser(m, etat, texte) {
        const l = bandeau.slice(), i = l.findIndex(x => x.id === m.id), v = { id: m.id, name: m.name, etat: etat, texte: texte }
        if (i < 0) l.push(v); else l[i] = v
        bandeau = l
    }
    function lire() {
        const n = ++numero
        entrees = {}; echec = ""; bandeau = []; attente = 0
        const params = { limit: limite }
        if (type.valeur) params.type = type.valeur
        if (debut(du.text) !== null) params.since = debut(du.text)
        if (debut(au.text, true) !== null) params.until = debut(au.text, true)
        const toutes = JSON.parse(pont.machines)
        dernieres = toutes.map(m => m.id + ":" + m.online).sort().join()
        const ici = toutes.find(m => m.id === "")
        const cibles = [{ id: "", name: "Ce serveur", online: true, ici: true }, ...toutes.filter(m => m.id && !m.shared_by)]
        for (const m of cibles) {
            const c = { id: m.id, name: m.name || m.id }
            if (!m.ici && !m.online) { poser(c, "absente", "hors ligne"); continue }
            if (!m.ici && m.tunnel !== undefined && !m.tunnel && !m.mesh_ip) { poser(c, "absente", "sans SSH"); continue }
            attente++
            poser(c, "attente", "lecture…")
            Api.sur("", "machines.journal", Object.assign({ machine: m.id }, params), (r, e) => {
                if (n !== numero) return
                attente--
                if (e) { if (!c.id) echec = e; poser(c, "erreur", e); return }
                const trouvees = (r.entries || []).filter(x => isFinite(x.at))
                const v = Object.assign({}, entrees); v[c.id] = trouvees; entrees = v
                poser(c, "ok", trouvees.length + " action" + (trouvees.length > 1 ? "s" : ""))
            })
        }
    }
    function jour(at) { return new Date(at * 1000).toLocaleDateString(Qt.locale("fr_FR"), "dddd d MMMM yyyy") }
    function ton(res) { return /^(échec|refusé)/.test(res) ? Theme.erreur : /^(en attente|arrêté|annulée)/.test(res) ? Theme.attente : Theme.encre2 }

    Component.onCompleted: if (!!pont && pont.etat === "pret") lire()
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") { pont.lireMachines(); lire() }
    Connections {
        target: pont
        function onEtatChange() { if (!!pont && pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") { p.entrees = ({}); p.bandeau = [] } }
        function onMachinesChange() { if (p.visible && !!pont && pont.etat === "pret" && JSON.parse(pont.machines).map(m => m.id + ":" + m.online).sort().join() !== p.dernieres) p.lire() }
    }

    Flow {
        Layout.fillWidth: true; spacing: 12
        Column { spacing: 4
            Texte { text: "Type"; font.pixelSize: Theme.xs; color: Theme.discret }
            Choix { id: type; implicitWidth: 210; implicitHeight: 36; elements: [["", "Tous les types"], ...Object.entries(p.types).map(x => [x[0], x[1][0]])]; onChoisi: p.lire() } }
        Column { spacing: 4
            Texte { text: "Machine"; font.pixelSize: Theme.xs; color: Theme.discret }
            Choix { implicitWidth: 210; implicitHeight: 36; elements: [["", "Toutes les machines"], ...p.noms.map(n => [n, n])]; valeur: p.machine; onChoisi: v => p.machine = v } }
        Column { spacing: 4
            Texte { text: "Du"; font.pixelSize: Theme.xs; color: Theme.discret }
            Champ { id: du; implicitWidth: 140; implicitHeight: 36; placeholderText: "JJ/MM/AAAA"; Accessible.name: "Du"; onEditingFinished: p.lire() } }
        Column { spacing: 4
            Texte { text: "Au"; font.pixelSize: Theme.xs; color: Theme.discret }
            Champ { id: au; implicitWidth: 140; implicitHeight: 36; placeholderText: "JJ/MM/AAAA"; Accessible.name: "Au"; onEditingFinished: p.lire() } }
        Column { spacing: 4
            Item { width: 1; height: 16 }
            Bouton { petit: true; genre: "plat"; text: "Effacer les filtres"; onClicked: { type.valeur = ""; p.machine = ""; du.text = ""; au.text = ""; p.lire() } } }
    }
    Flow {
        Layout.fillWidth: true; spacing: 8
        Accessible.name: "Machines interrogées"
        Repeater {
            model: p.bandeau
            delegate: Rectangle {
                required property var modelData
                height: 28; width: r.implicitWidth + 24; radius: 14; color: Theme.surface2
                Row {
                    id: r; anchors.centerIn: parent; spacing: 8
                    Rectangle { width: 7; height: 7; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: modelData.etat === "ok" ? Theme.succes : modelData.etat === "erreur" ? Theme.erreur : modelData.etat === "attente" ? Theme.attente : Theme.traitFort }
                    Texte { text: modelData.name; font.pixelSize: Theme.xs; font.weight: Font.DemiBold }
                    Texte { text: modelData.texte; font.pixelSize: Theme.xs; color: Theme.discret; width: Math.min(implicitWidth, 260) }
                }
            }
        }
    }
    ComptesNote { visible: !p.montrees.length && p.attente > 0; text: "Lecture du journal…" }
    ComptesEtat { visible: !p.montrees.length && !p.attente && p.echec !== "" && !p.tout.length; texte: p.echec; erreur: true; onReessayer: p.lire() }
    ComptesCarte {
        visible: !p.montrees.length && !p.attente && !(p.echec !== "" && !p.tout.length)
        ComptesNote { text: p.filtre ? "Aucune action avec ces filtres." : "Rien au journal pour l'instant. Les bascules de compte, synchronisations, commandes root, accès au coffre et tâches déléguées apparaîtront ici." }
    }
    ComptesCarte {
        visible: p.montrees.length > 0; ecart: 0
        Repeater {
            model: p.montrees
            delegate: ColumnLayout {
                id: l
                required property var modelData
                required property int index
                readonly property var t: p.types[modelData.type] || [modelData.type, "dot"]
                readonly property bool nouveauJour: index === 0 || p.jour(p.montrees[index - 1].at) !== p.jour(modelData.at)
                Layout.fillWidth: true; spacing: 0
                Texte { visible: l.nouveauJour; text: p.jour(l.modelData.at); font.family: Theme.titre; font.weight: Font.DemiBold; Layout.topMargin: l.index ? 16 : 0; Layout.bottomMargin: 6; Layout.fillWidth: true }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
                RowLayout {
                    Layout.fillWidth: true; Layout.topMargin: 8; Layout.bottomMargin: 8; spacing: 12
                    Texte { text: o.heure(l.modelData.at); font.family: Theme.mono; font.pixelSize: 13; color: Theme.discret; Layout.preferredWidth: 46; Layout.alignment: Qt.AlignTop }
                    Row {
                        visible: !p.etroit; Layout.preferredWidth: 170; Layout.alignment: Qt.AlignTop; spacing: 8
                        Icone { nom: l.t[1]; taille: 16 }
                        Texte { text: l.t[0]; font.pixelSize: Theme.sm; width: 146 }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; spacing: 3
                        RowLayout { visible: p.etroit; spacing: 8; Icone { nom: l.t[1]; taille: 16 } Texte { text: l.t[0]; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.fillWidth: true } }
                        Texte { text: [l.modelData.action, l.modelData.name].filter(x => x).join(" · "); font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                        Texte { visible: !!l.modelData.command; text: l.modelData.command || ""; font.family: Theme.mono; font.pixelSize: 12; color: Theme.encre2; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone; Layout.fillWidth: true }
                        ComptesNote { visible: !!l.modelData.detail; text: l.modelData.detail || "" }
                        RowLayout { visible: p.etroit; spacing: 10; Texte { visible: !!l.modelData.result; text: l.modelData.result || ""; font.pixelSize: Theme.sm; color: p.ton(l.modelData.result || "") } Texte { text: l.modelData.machine || ""; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true } }
                    }
                    Texte { visible: !p.etroit; text: l.modelData.result || ""; font.pixelSize: Theme.sm; color: p.ton(l.modelData.result || ""); Layout.preferredWidth: 130; horizontalAlignment: Text.AlignRight; Layout.alignment: Qt.AlignTop }
                    Texte { visible: !p.etroit; text: l.modelData.machine || ""; font.pixelSize: Theme.sm; color: Theme.discret; Layout.preferredWidth: 120; horizontalAlignment: Text.AlignRight; Layout.alignment: Qt.AlignTop }
                }
            }
        }
    }
}
