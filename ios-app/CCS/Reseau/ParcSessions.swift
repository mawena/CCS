import Foundation
import Observation

/// Une machine à montrer à côté de celle pilotée ; `absente` : raison de ne pas la joindre.
struct MachineSuivie: Equatable {
    var cible: Cible
    var nom: String
    var absente: String? = nil
}

/// Ce qu'on sait d'une machine : sessions ouvertes, projets et conversations (nul : pas encore lus).
struct MachineVue: Identifiable, Equatable {
    var machine: MachineSuivie
    var connectee = false
    var chats: [ChatOuvert] = []
    var liste: ListeProjets? = nil
    var erreur: String? = nil

    var id: String { return machine.cible.machine }
    var nom: String { return machine.nom }
}

/**
 * Projets et sessions de toutes les autres machines à la fois, chacune par sa propre connexion
 * (`machines-pages.js` du web) : lente ou éteinte, une machine ne retient pas les autres. Les
 * connexions ne vivent que le temps de l'écran Sessions (`suivre` puis `fermer`) ; les dernières
 * données restent, pour un retour immédiat.
 */
@MainActor
@Observable
final class ParcSessions {
    private struct Lien {
        let client: CcsClient
        var tache: Task<Void, Never>?
    }

    /// Projets relus un tour sur trois (une minute), les sessions à chaque tour.
    nonisolated private static let toursProjets = 3
    nonisolated private static let pas: UInt64 = 20_000_000_000

    private(set) var vues: [MachineVue] = []
    /// Machines repliées dans la liste (gardé quand on change de machine pilotée).
    var repliees: Set<String> = []

    @ObservationIgnored private var liens: [Cible: Lien] = [:]
    /// Écran qui suit le parc : un écran recréé ne perd pas ses connexions quand l'ancien disparaît.
    @ObservationIgnored private var jeton: UUID? = nil
    @ObservationIgnored private var recherche = ""
    @ObservationIgnored var identifiants: () -> Identifiants? = { nil }

    /// Toutes les machines sauf celle pilotée, le serveur d'abord s'il ne l'est pas.
    nonisolated static func machines(connues: [Machine], pilotee: Cible) -> [MachineSuivie] {
        var l: [MachineSuivie] = []
        if !pilotee.machine.isEmpty {
            l.append(MachineSuivie(cible: Cible(compte: pilotee.compte), nom: CcsClient.ceServeur))
        }
        var vus: Set<String> = [pilotee.machine, ""]
        for m in connues where !m.local && vus.insert(m.id).inserted {
            let c = Cible(compte: pilotee.compte, machine: m.id, partagee: m.sharedBy != nil)
            l.append(MachineSuivie(cible: c, nom: m.nom, absente: Parc.absente(m)))
        }
        return l
    }

    /// Machines à montrer, dans cet ordre : ouvre les connexions qui manquent, ferme les autres.
    func suivre(_ machines: [MachineSuivie], pour jeton: UUID) {
        guard let ids = identifiants() else { return }
        self.jeton = jeton
        var connues: [Cible: MachineVue] = [:]
        for v in vues { connues[v.machine.cible] = v }
        let nouvelles = machines.map { (m: MachineSuivie) -> MachineVue in
            var v = connues[m.cible] ?? MachineVue(machine: m)
            v.machine = m
            return v
        }
        if nouvelles != vues { vues = nouvelles }
        let voulues = Set(machines.filter { $0.absente == nil }.map { $0.cible })
        for c in Array(liens.keys) where !voulues.contains(c) { couper(c) }
        for c in voulues where liens[c] == nil { ouvrir(c, ids) }
    }

    /// Écran quitté : connexions fermées, dernières données gardées.
    func fermer(_ jeton: UUID) {
        if self.jeton == jeton { fermerTout() }
    }

    func fermerTout() {
        jeton = nil
        for c in Array(liens.keys) { couper(c) }
    }

    /// Autre compte, déconnexion : tout est oublié.
    func vider() {
        fermerTout()
        recherche = ""
        repliees = []
        vues = []
    }

    func chercher(_ texte: String) {
        if texte == recherche { return }
        recherche = texte
        relire()
    }

    /// Relit tout sur les machines connectées ; les autres réessaient tout de suite.
    func relire() {
        for (c, l) in liens {
            if l.client.etat.estConnecte {
                let client = l.client
                Task { @MainActor [weak self] in
                    await self?.lireChats(c, client)
                    await self?.lireProjets(c, client)
                }
            } else {
                l.client.reessayer()
            }
        }
    }

    // MARK: connexions

    private func ouvrir(_ c: Cible, _ ids: Identifiants) {
        let client = CcsClient(cibleFixe: c)
        liens[c] = Lien(client: client, tache: nil)
        client.surEtat = { [weak self] e in self?.etatChange(c, e) }
        client.ecouter("chat.event", pour: self) { [weak self] d in self?.evenement(c, d) }
        client.demarrer(ids)
    }

    private func couper(_ c: Cible) {
        guard let l = liens.removeValue(forKey: c) else { return }
        l.tache?.cancel()
        l.client.surEtat = nil
        l.client.arreter()
        changer(c) { $0.connectee = false }
    }

    private func etatChange(_ c: Cible, _ e: EtatConnexion) {
        guard let l = liens[c] else { return }
        l.tache?.cancel()
        liens[c]?.tache = nil
        switch e {
        case .connecte:
            changer(c) { $0.connectee = true; $0.erreur = nil }
            let client = l.client
            liens[c]?.tache = Task { @MainActor [weak self] in
                var tour = 0
                while !Task.isCancelled {
                    await self?.lireChats(c, client)
                    if tour % ParcSessions.toursProjets == 0 { await self?.lireProjets(c, client) }
                    tour += 1
                    try? await Task.sleep(nanoseconds: ParcSessions.pas)
                }
            }
        case .horsLigne(let raison, _):
            changer(c) { $0.connectee = false; $0.erreur = raison }
        case .refuse(let raison):
            changer(c) { $0.connectee = false; $0.erreur = raison }
        default:
            changer(c) { $0.connectee = false }
        }
    }

    private func evenement(_ c: Cible, _ d: JSON) {
        guard let ev = d["event"], ev.texte("type") == "StateChanged" else { return }
        let id = d.texte("chat_id")
        let etat = ev.texte("state")
        guard !id.isEmpty, !etat.isEmpty, let l = liens[c] else { return }
        if vues.first(where: { $0.machine.cible == c })?.chats.contains(where: { $0.chatId == id }) == true {
            changer(c) { v in
                for i in v.chats.indices where v.chats[i].chatId == id { v.chats[i].state = etat }
            }
        } else {
            let client = l.client
            Task { @MainActor [weak self] in await self?.lireChats(c, client) }
        }
    }

    /// N'écrit que si quelque chose change : la liste ne se redessine pas pour rien.
    private func changer(_ c: Cible, _ f: (inout MachineVue) -> Void) {
        guard let i = vues.firstIndex(where: { $0.machine.cible == c }) else { return }
        var v = vues[i]
        f(&v)
        if v != vues[i] { vues[i] = v }
    }

    private func lireChats(_ c: Cible, _ client: CcsClient) async {
        // un échec est tu : la prochaine lecture réessaie
        guard let r = try? await client.appeler("chat.list", en: ListeChats.self), liens[c]?.client === client else { return }
        changer(c) { $0.chats = r.chats.epinglesDabord }
    }

    private func lireProjets(_ c: Cible, _ client: CcsClient) async {
        let q = recherche
        do {
            let r = try await client.appeler("projects.list", ["query": .chaine(q)], en: ListeProjets.self)
            guard q == recherche, liens[c]?.client === client else { return }
            changer(c) { $0.liste = r; $0.erreur = nil }
        } catch {
            guard q == recherche, liens[c]?.client === client, client.etat.estConnecte else { return }
            changer(c) { $0.erreur = texteErreur(error) }
        }
    }
}
