import QtQuick
import QtQuick.Layouts

// Réglages (settings.js) et première configuration (premiers-pas.js).
Page {
    id: p
    property var r: null
    property string echec: ""
    property string vue: ""                // « » ou « configuration »
    titre: vue ? "Première configuration" : "Réglages"; sous: vue ? "" : "CCS " + pont.version + " · application native Qt"
    actions: Bouton { visible: p.vue !== ""; petit: true; genre: "plat"; icone: "arrow-left"; text: "Réglages"; onClicked: p.vue = "" }

    readonly property var droits: [["manual", "Manuel"], ["acceptEdits", "Accepter les modifications"], ["plan", "Plan"], ["auto", "Auto"], ["dontAsk", "Sans question"], ["bypassPermissions", "Aucune vérification"]]
    readonly property var groupes: [
        ["Bascule automatique", [["auto_switch.enabled", "Basculer avant la limite", "bool"], ["auto_switch.threshold", "Seuil de bascule (%)", "number"], ["auto_switch.target_max_session", "Session maximale du compte visé (%)", "number"], ["auto_switch.target_max_weekly", "Semaine maximale du compte visé (%)", "number"]]],
        ["Orchestrateur", [["orchestrator.enabled", "Orchestrateur des fenêtres de 5 h", "bool"], ["orchestrator.active_hours.start", "Début de la plage active", "time"], ["orchestrator.active_hours.end", "Fin de la plage active", "time"], ["orchestrator.reserve_points", "Réserve (points)", "number"]]],
        ["Alertes", [["alerts.enabled", "Alertes", "bool"], ["alerts.eta_minutes", "Prévenir avant la limite (minutes)", "number"], ["alerts.weekly_forecast", "Prévision de la semaine", "bool"], ["alerts.waiting_reminder", "Rappel quand une session attend ma réponse", "bool"], ["alerts.waiting_reminder_min", "Rappel après (minutes)", "number"], ["context_alert.enabled", "Alerte de contexte lourd", "bool"], ["context_alert.threshold_tokens", "Seuil du contexte lourd (jetons)", "number"], ["context_alert.auto_compact", "Compacter automatiquement les chats au-delà du seuil", "bool"], ["budget.enabled", "Budgets par projet", "bool"]]],
        ["Ne pas déranger", [["alerts.quiet.enabled", "Plage de silence", "bool"], ["alerts.quiet.start", "Début", "time"], ["alerts.quiet.end", "Fin", "time"], ["alerts.quiet.allow_waiting", "Prévenir quand même si une session attend ma réponse", "bool"]]],
        ["Chat et sessions", [["chat.rights", "Droits des nouveaux chats", droits], ["limit_resume.enabled", "Relancer les conversations bloquées quand la limite est levée", "bool"], ["limit_resume.outside", "Conversation fermée hors de CCS, à la levée", [["notify", "Notification"], ["resume", "Relance en arrière-plan"]]], ["chat.auto_clear", "Effacement automatique : Claude vide la conversation (/clear) en fin de sujet", "bool"], ["chat.progress", "Avancement des sessions : % de la tâche et du travail global", "bool"], ["chat.idle_suspend_min", "Mise en veille d'un chat inactif (minutes, 0 = jamais)", "number"], ["sessions.idle_hours", "Session inactive après (heures)", "number"]]],
        ["Git", [["git.fetch_minutes", "Fetch automatique (minutes, 0 = jamais)", "number"], ["git.layout", "Disposition de la page Git (bureau)", [["A", "A"], ["B", "B"], ["C", "C"]]], ["git.avatars", "Avatars des auteurs (bureau)", "bool"]]],
        ["Tâches de nuit", [["tasks.enabled", "Lancer les tâches", "bool"], ["tasks.night.start", "Début de la nuit", "time"], ["tasks.night.end", "Fin de la nuit", "time"], ["tasks.max_attempts", "Relances après une limite atteinte", "number"]]],
        ["Archive des conversations", [["archive.enabled", "Archiver les conversations", "bool"], ["archive.idle_days", "Archiver après (jours inactifs)", "number"], ["archive.max_age_days", "Supprimer après (jours, 0 = jamais)", "number"]]],
        ["Mises à jour", [["updates.enabled", "Chercher les nouvelles versions", "bool"]]]]

    // Les réglages ne sont relus qu'à l'arrivée sur la page (les champs en cours ne sont pas écrasés).
    function lireReglages() { Api.appel("settings.get", {}, (v, e) => { echec = e; if (!e) r = v.settings }) }
    function lire() {
        if (Api.memoire("reglages_vue", "") === "configuration") { Api.retenir("reglages_vue", ""); vue = "configuration" }
        lireReglages(); secours.lire(); modeles.lire(); partages.lire(); partagees.lire(); appareils.lire()
    }
    Component.onCompleted: if (!!pont && pont.etat === "pret") lire()
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") lire()
    onVueChanged: contentY = 0
    Connections { target: pont; function onEtatChange() { if (!!pont && pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }

    ReglagesPremiers { visible: p.vue === "configuration"; onQuitter: p.vue = "" }

    ColumnLayout {
        visible: p.vue === ""; Layout.fillWidth: true; spacing: 24
        ReglagesGroupe {
            titre: "Apparence"; aide: "Gardé sur cet appareil : chaque appareil a le sien."
            Onglets { noms: ["Automatique", "Clair", "Sombre"]; index: Math.max(0, ["auto", "clair", "sombre"].indexOf(Theme.choix)); onChoisi: i => { Theme.choix = ["auto", "clair", "sombre"][i]; pont.garder("theme", Theme.choix); fen.dire("Enregistré.") } }
        }
        ReglagesGroupe {
            titre: "Cette application"
            Repeater {
                model: [["notifications", "1", "Prévenir sur le bureau quand Claude attend ou a terminé"], ["lireReponses", "", "Lire les réponses à voix haute dans le chat affiché"], ["jarvisAnnonces", "1", "Jarvis dit ses annonces à voix haute sur ce PC"]]
                delegate: RowLayout {
                    id: ici
                    required property var modelData
                    Layout.fillWidth: true; spacing: 12
                    Texte { text: ici.modelData[2]; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                    Interrupteur { checked: pont.pref(ici.modelData[0], ici.modelData[1]) === "1"; Accessible.name: ici.modelData[2]; onToggled: pont.garder(ici.modelData[0], checked ? "1" : "") }
                }
            }
        }
        ReglagesGroupe {
            titre: "Première configuration"; aide: "Outils, compte, réseau et première session : ce qui est prêt et ce qui reste à faire."
            Bouton { petit: true; text: "Ouvrir l'assistant"; onClicked: p.vue = "configuration" }
        }
        ComptesNote { visible: !p.r; text: p.echec || "Lecture…"; color: p.echec ? Theme.erreur : Theme.discret }
        Loader {
            Layout.fillWidth: true; active: !!p.r; visible: active
            sourceComponent: Component { ReglagesTelephone { reglages: p.r; onRelire: { p.r = null; p.lireReglages() } } }
        }
        ReglagesSecours { id: secours }
        ReglagesModeles { id: modeles }
        Repeater {
            model: p.r ? p.groupes : []
            delegate: ReglagesGroupe {
                id: g
                required property var modelData
                titre: modelData[0]
                Repeater { model: g.modelData[1]; delegate: ReglagesLigne { required property var modelData; reglages: p.r; chemin: modelData[0]; libelle: modelData[1]; genre: modelData[2] } }
            }
        }
        ReglagesPartages { id: partages }
        ReglagesMachines { id: partagees }
        ReglagesAppareils { id: appareils }
    }
}
