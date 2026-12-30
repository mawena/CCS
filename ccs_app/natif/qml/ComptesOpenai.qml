import QtQuick
import QtQuick.Layouts

// OpenAI et Codex (pages-openai.js). La clé d'administration n'est jamais réaffichée.
ColumnLayout {
    id: c
    property bool superAdmin: false
    property var r: null
    property bool occupe: false
    Layout.fillWidth: true; spacing: 12
    ComptesOutils { id: o }

    // tuiles de synthèse (home.js)
    readonly property var limiteHaute: r ? r.codex.limits.reduce((m, l) => (l.used_pct ?? 0) > (m ? m.used_pct ?? -1 : -1) ? l : m, null) : null
    readonly property string codexValeur: r ? o.jetons(r.codex.today.total) + " jetons" : "—"
    readonly property string codexDetail: limiteHaute ? "aujourd'hui · limite " + limiteHaute.name + " : " + Math.round(limiteHaute.used_pct ?? 0) + " %" : "aujourd'hui"
    readonly property string codexGenre: !limiteHaute ? "" : (limiteHaute.used_pct ?? 0) >= 90 ? "error" : (limiteHaute.used_pct ?? 0) >= 70 ? "warn" : "ok"
    readonly property var codexJours: r ? (r.codex.by_day || []).map(x => x[1]) : []
    readonly property real codexTotal: codexJours.reduce((a, b) => a + b, 0)
    readonly property string apiValeur: !r ? "—" : !r.api.key ? "Pas de clé" : o.dollars(r.api.month)
    readonly property string apiDetail: !r ? "" : !r.api.key ? "ajoute une clé d'administration" : r.budget.monthly ? "ce mois · " + Math.round(r.budget.pct ?? 0) + " % du budget de " + o.dollars(r.budget.monthly) : "ce mois · sans budget"
    readonly property string apiGenre: !r || !r.api.key ? "" : r.api.error ? "error" : r.budget.monthly ? (r.budget.pct >= 100 ? "error" : r.budget.pct >= 80 ? "warn" : "ok") : ""
    readonly property var apiJours: {
        if (!r || !r.api.key) return []
        const out = [], n = new Date()
        for (let i = 6; i >= 0; i--) {
            const cle = new Date(n.getFullYear(), n.getMonth(), n.getDate() - i).toDateString()
            out.push((r.api.days || []).filter(x => new Date(x[0] * 1000).toDateString() === cle).reduce((a, x) => a + (Number(x[1]) || 0), 0))
        }
        return out
    }
    readonly property real apiTotal: apiJours.reduce((a, b) => a + b, 0)

    function lire() { if (superAdmin) Api.appel("openai.usage", {}, (v, e) => { if (!e) r = v }) }
    function appel(m, p, dit) { occupe = true; Api.appel(m, p, (v, e) => { occupe = false; if (e) { fen.dire(e, "error"); return } r = v; if (dit) fen.dire(dit) }) }
    function garderCle() {
        const k = cle.text; cle.text = ""
        if (!k.trim()) { fen.dire("Colle d'abord la clé.", "error"); return }
        appel("openai.key", { key: k }, "Clé enregistrée.")
    }
    function fixer() {
        const v = budget.text.trim() === "" ? null : Number(budget.text.trim().replace(",", "."))
        if (v !== null && !(v >= 0)) { fen.dire("Montant invalide.", "error"); return }
        appel("openai.budget", { amount: v || null }, v ? "Budget enregistré." : "Budget retiré.")
    }
    property bool reglagesOuverts: false
    onRChanged: if (r && !budget.activeFocus) budget.text = r.budget.monthly ?? ""

    ComptesBloc {
        titre: "OpenAI et Codex"; aide: "Abonnement Codex et dépenses de l'API OpenAI, côte à côte."
        Bouton { petit: true; text: "Actualiser"; enabled: !c.occupe; onClicked: c.appel("openai.usage", { refresh: true }, "Relevé OpenAI à jour.") }
    }
    GridLayout {
        Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
        columns: c.width >= 700 ? 2 : 1
        ComptesCarte {
            Layout.preferredWidth: 1; Layout.fillHeight: true
            RowLayout { Layout.fillWidth: true; Texte { text: "Codex"; font.weight: Font.DemiBold; Layout.fillWidth: true } ComptesPilule { texte: c.r && c.r.codex.plan ? "Abonnement " + c.r.codex.plan : "Abonnement" } }
            ComptesNote { text: "Jetons consommés par Codex avec ton compte ChatGPT, et limites de l'abonnement." }
            RowLayout {
                Layout.fillWidth: true; spacing: 24
                Repeater {
                    model: c.r ? [["Aujourd'hui", o.jetons(c.r.codex.today.total), "jetons"], ["Ce mois", o.jetons(c.r.codex.month.total), "jetons · " + o.pluriel(c.r.codex.sessions, "session")]] : []
                    delegate: ColumnLayout { required property var modelData; spacing: 2; Layout.fillWidth: true; Layout.preferredWidth: 1
                        Texte { text: modelData[0]; font.pixelSize: Theme.sm; color: Theme.discret }
                        Texte { text: modelData[1]; font.family: Theme.titre; font.pixelSize: Theme.xl; font.weight: Font.DemiBold }
                        Texte { text: modelData[2]; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true } }
                }
            }
            ComptesNote { visible: !!c.r && !c.r.codex.limits.length; text: "Limites de l'abonnement inconnues : elles apparaissent après une première session Codex." }
            Repeater { model: c.r ? c.r.codex.limits : []; delegate: ComptesJauge { required property var modelData; libelle: "Limite " + modelData.name; pourcent: modelData.used_pct === undefined ? null : modelData.used_pct; detail: modelData.resets_at ? "remise à zéro " + o.jourHeure(modelData.resets_at) : ""; orange: 80; rouge: 100 } }
            Item { Layout.fillHeight: true }
        }
        ComptesCarte {
            id: api
            readonly property bool aCle: !!(c.r && c.r.api.key)
            Layout.preferredWidth: 1; Layout.fillHeight: true
            RowLayout { Layout.fillWidth: true; Texte { text: "API OpenAI"; font.weight: Font.DemiBold; Layout.fillWidth: true } ComptesPilule { texte: "À l'usage" } }
            ComptesNote { text: "Dépenses de l'API OpenAI, payée au jeton." }
            ComptesNote { visible: !api.aCle; color: Theme.encre2; text: "Pas encore de clé. Crée une clé d'administration sur platform.openai.com (Organisation → Admin keys) et colle-la ici : elle reste sur le serveur." }
            RowLayout {
                visible: api.aCle; Layout.fillWidth: true; spacing: 24
                Repeater {
                    model: api.aCle ? [["Ce mois", o.dollars(c.r.api.month)], ["Aujourd'hui", o.dollars(c.r.api.today)]] : []
                    delegate: ColumnLayout { required property var modelData; spacing: 2; Layout.fillWidth: true; Layout.preferredWidth: 1
                        Texte { text: modelData[0]; font.pixelSize: Theme.sm; color: Theme.discret }
                        Texte { text: modelData[1]; font.family: Theme.titre; font.pixelSize: Theme.xl; font.weight: Font.DemiBold } }
                }
            }
            ComptesJauge { visible: api.aCle && !!c.r.budget.monthly; libelle: "Budget du mois"; pourcent: api.aCle ? c.r.budget.pct ?? null : null; detail: api.aCle ? o.dollars(c.r.api.month) + " sur " + o.dollars(c.r.budget.monthly) : ""; orange: 80; rouge: 100 }
            ComptesNote { visible: api.aCle && !c.r.budget.monthly; text: "Aucun budget fixé : ajoute-en un pour être alerté." }
            ComptesNote { visible: api.aCle && !!c.r.api.error; text: api.aCle ? c.r.api.error || "" : ""; color: Theme.erreur }
            ComptesNote { visible: api.aCle && !!c.r.api.at; text: api.aCle ? "Relevé " + o.depuis(c.r.api.at) + " (toutes les heures)." : "" }
            Bouton { visible: api.aCle; petit: true; genre: "plat"; icone: c.reglagesOuverts ? "chevron-down" : "chevron-right"; text: "Clé et budget"; onClicked: c.reglagesOuverts = !c.reglagesOuverts }
            ColumnLayout {
                visible: !api.aCle || c.reglagesOuverts; Layout.fillWidth: true; spacing: 8
                Texte { text: "Clé d'administration"; font.pixelSize: Theme.sm; color: Theme.discret }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Champ { id: cle; Layout.fillWidth: true; implicitHeight: 36; echoMode: TextInput.Password; placeholderText: api.aCle ? "Nouvelle clé (sk-admin-…)" : "sk-admin-…"; Accessible.name: "Clé d'administration OpenAI"; onAccepted: c.garderCle() }
                    Bouton { petit: true; text: api.aCle ? "Remplacer" : "Enregistrer"; enabled: !c.occupe; onClicked: c.garderCle() }
                    Bouton { visible: api.aCle; petit: true; genre: "plat"; encre: Theme.erreur; text: "Effacer"; enabled: !c.occupe; onClicked: c.appel("openai.key", { key: "" }, "Clé effacée.") }
                }
                Texte { text: "Budget mensuel (dollars, vide pour aucun)"; font.pixelSize: Theme.sm; color: Theme.discret }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Champ { id: budget; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "Budget mensuel en $"; Accessible.name: "Budget mensuel en dollars"; onAccepted: c.fixer() }
                    Bouton { petit: true; text: "Fixer"; enabled: !c.occupe; onClicked: c.fixer() }
                }
                ComptesNote { text: "Alerte à 80 % et 100 % du budget, et quand une limite Codex dépasse 90 %." }
            }
            Item { Layout.fillHeight: true }
        }
    }
}
