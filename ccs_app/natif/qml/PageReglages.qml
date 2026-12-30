import QtQuick
import QtQuick.Layouts
Page {
    id: p
    property var r: null
    property string echec: ""
    titre: "Réglages"; sous: "CCS " + pont.version + " · application native Qt"
    readonly property var listeDroits: [["manual", "Demander"], ["acceptEdits", "Modifications acceptées"], ["plan", "Plan"], ["bypassPermissions", "Tout autoriser"]]
    readonly property var groupes: [
        ["Chat et sessions", [["chat.rights", "Droits des nouveaux chats", listeDroits], ["limit_resume.enabled", "Relancer les conversations bloquées quand la limite est levée", "bool"], ["chat.auto_clear", "Effacement automatique : Claude vide la conversation en fin de sujet", "bool"], ["chat.progress", "Avancement des sessions", "bool"], ["chat.idle_suspend_min", "Mise en veille d'un chat inactif (minutes, 0 = jamais)", "number"]]],
        ["Bascule automatique", [["auto_switch.enabled", "Basculer avant la limite", "bool"], ["auto_switch.threshold", "Seuil de bascule (%)", "number"], ["auto_switch.target_max_session", "Session maximale du compte visé (%)", "number"]]],
        ["Alertes", [["alerts.enabled", "Alertes", "bool"], ["alerts.waiting_reminder", "Rappel quand une session attend ma réponse", "bool"], ["alerts.waiting_reminder_min", "Rappel après (minutes)", "number"], ["context_alert.enabled", "Alerte de contexte lourd", "bool"], ["context_alert.auto_compact", "Compacter automatiquement au-delà du seuil", "bool"]]],
        ["Ne pas déranger", [["alerts.quiet.enabled", "Plage de silence", "bool"], ["alerts.quiet.start", "Début", "time"], ["alerts.quiet.end", "Fin", "time"]]]]
    function lire() { Api.appel("settings.get", {}, (v, e) => { echec = e; if (!e) r = v.settings }) }
    function valeur(c) { let v = r; for (const k of c.split(".")) v = v ? v[k] : undefined; return v }
    function mettre(c, v) { Api.appel("settings.set", { path: c, value: v }, (x, e) => { fen.dire(e || "Enregistré.", e ? "error" : "info"); lire() }) }
    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }
    Carte {
        titre: "Apparence"
        Onglets { noms: ["Automatique", "Clair", "Sombre"]; index: Math.max(0, ["auto", "clair", "sombre"].indexOf(Theme.choix)); onChoisi: i => { Theme.choix = ["auto", "clair", "sombre"][i]; pont.garder("theme", Theme.choix) } }
    }
    Vide { visible: !p.r; text: p.echec || "Lecture…" }
    Repeater {
        model: p.r ? p.groupes : []
        delegate: Carte {
            id: g
            required property var modelData
            titre: modelData[0]
            Repeater {
                model: g.modelData[1]
                delegate: RowLayout {
                    id: l
                    required property var modelData
                    readonly property var v: p.valeur(modelData[0])
                    readonly property var genre: modelData[2]
                    Layout.fillWidth: true; Layout.preferredHeight: 52; spacing: 16
                    Texte { text: l.modelData[1]; font.pixelSize: 14; Layout.fillWidth: true }
                    Interrupteur { visible: l.genre === "bool"; checked: l.v === true; onToggled: p.mettre(l.modelData[0], checked) }
                    Champ { visible: l.genre === "number" || l.genre === "time"; implicitWidth: 110; implicitHeight: 38; text: l.v === undefined || l.v === null ? "" : String(l.v); onEditingFinished: { if (text === String(l.v)) return; if (l.genre === "time") p.mettre(l.modelData[0], text); else if (text.trim() !== "" && !isNaN(+text.replace(",", "."))) p.mettre(l.modelData[0], +text.replace(",", ".")); else text = String(l.v) } }
                    Choix { visible: Array.isArray(l.genre) || typeof l.genre === "object"; implicitWidth: 240; implicitHeight: 40; elements: visible ? l.genre : []; valeur: String(l.v || ""); onChoisi: v => p.mettre(l.modelData[0], v) }
                }
            }
        }
    }
}
