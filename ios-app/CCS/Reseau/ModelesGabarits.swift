import Foundation

// MARK: modèles de chat (phase 75) : « Nouveau chat depuis un modèle »
// Nommés « gabarits » ici pour ne pas les confondre avec les modèles Claude (opus, sonnet…).

/// Réglages d'un modèle de chat (`options` de `templates.list`) ; vides quand non fixés.
struct OptionsGabarit: LisibleJSON, Equatable {
    var model = ""
    var effort = ""
    var rights = ""
    var provider = ""

    init(json j: JSON) {
        model = j.texte("model")
        effort = j.texte("effort")
        rights = j.texte("rights")
        provider = j.texte("provider")
    }
}

/// Un modèle de chat : dossier, machine ("" : ce serveur), compte, premier message et réglages.
struct GabaritChat: LisibleJSON, Equatable, Identifiable {
    var id = ""
    var name = ""
    var message = ""
    var cwd = ""
    var machine = ""
    var account = ""
    var options: OptionsGabarit

    init(json j: JSON) {
        id = j.texte("id")
        name = j.texte("name")
        message = j.texte("message")
        cwd = j.texte("cwd")
        machine = j.texte("machine")
        account = j.texte("account")
        options = OptionsGabarit(json: j["options"] ?? .objet([:]))
    }

    /// Résumé sur une ligne, comme le web (`summary` de `chat-templates.js`) :
    /// dossier · machine · compte · modèle, champs vides omis.
    var resume: String {
        return [cwd, machine, account, options.model].filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

/// Réponse de `templates.list`.
struct ListeGabarits: LisibleJSON {
    var templates: [GabaritChat] = []

    init(json j: JSON) {
        templates = j.liste("templates").map { GabaritChat(json: $0) }
    }
}

/// Réponse de `templates.start` : le chat ouvert ; `machine` vaut "" quand il tourne sur ce serveur.
struct GabaritLance: LisibleJSON, Equatable {
    var chatId = ""
    var cwd = ""
    var project: String?
    var machine = ""
    var local = true
    var sent = false

    init(json j: JSON) {
        chatId = j.texte("chat_id")
        cwd = j.texte("cwd")
        project = j.texteOuNul("project")
        machine = j.texte("machine")
        local = j.bool("local", true)
        sent = j.bool("sent")
    }

    /// Machine où ouvrir le chat : "" (ce serveur) quand il tourne en local.
    var machineCible: String { return local ? "" : machine }

    /// Avis montré après le lancement, comme le web.
    func avis(nom: String) -> String {
        return sent ? "« \(nom) » lancé, message envoyé." : "« \(nom) » lancé."
    }
}
