import SwiftUI
import UIKit
import WebKit

/// Un fichier et l'appareil où il se trouve.
struct FichierDistant: Equatable {
    var appareil: String
    var chemin: String
    var ligne: Int?
}

/// État de l'appli : adresse du serveur, identifiants gardés, connexion, thème, avis.
@MainActor
@Observable
final class ModeleAppli {
    let client: CcsClient
    let avis: Avis
    /// Terminaux ouverts dans l'appli (ils survivent à la navigation).
    let terminaux: Terminaux
    /// Veille des chats : notifications locales (fin de tour, demande en attente).
    let veille: Veille
    /// Mot de passe root demandé par la machine pilotée (`root.*`) : feuille, bandeau, avis.
    let root: GardienRoot
    /// Coffre-fort de secrets (`coffre.*`) : état, entrées, demande d'ouverture au premier plan.
    let coffre: GardienCoffre
    /// Appareil ouvert dans l'onglet Fichiers et sa connexion à part (autre que la machine pilotée).
    let fichiers: ConnexionFichiers
    /// Son partagé sur le réseau maillé : annonce, réception, envoi (écran Plus → Son).
    let son: SonPartage
    /// L'écran Son est à ouvrir (notification « Touchez pour envoyer le son vers X »).
    var ouvrirSon = false
    /// L'onglet Sessions est à ouvrir (toucher du widget, `ccs://sessions`).
    var ouvrirSessions = false
    /// L'écran Coffre est à ouvrir (`ccs://coffre`).
    var ouvrirCoffre = false
    /// Sous-onglet ouvert dans l'onglet Réseau (Réseau, Son, Clavier, Souris).
    var sousOngletReseau: SousOngletReseau = .reseau
    /// Partage reçu (« Ouvrir dans CCS », `ccs://partager`) : la feuille de partage s'ouvre.
    var partage: Partage? = nil
    /// Chat à ouvrir (toucher sur une notification, partage livré).
    var aOuvrir: DestChat? = nil
    /// Projet à ouvrir dans l'onglet Sessions (touché dans la liste d'une autre machine).
    var projetAOuvrir: String? = nil
    /// Fichier à ouvrir dans l'onglet Fichiers, sur l'appareil où il a été trouvé (vide : le serveur).
    var fichierAOuvrir: FichierDistant? = nil
    /// Autres machines connues (dernière liste reçue, gardée si la connexion est coupée).
    private(set) var machines: [Machine] = ModeleAppli.lireMachines()
    /// Feuille « Machine pilotée » ouverte (bandeau, Sessions, Plus).
    var choixMachine = false
    /// Projets et sessions des autres machines, chacune par sa connexion (écran Sessions).
    let parc = ParcSessions()
    /// Comptes qu'un administrateur peut regarder (« Voir en tant que ») ; vide pour les autres.
    private(set) var comptes: [String] = []
    /// Feuille « Voir en tant que » ouverte (bandeau, Sessions, Plus).
    var choixCompte = false
    @ObservationIgnored private var arrierePlanDepuis: Date? = nil

    private(set) var adresse: String
    private(set) var identifiants: Identifiants? = nil
    /// Pourquoi on est revenu à l'écran de connexion (jeton révoqué…), affiché une fois.
    var avisConnexion: String? = nil
    private(set) var theme: Theme

    /// Coûts des conversations déjà lus (clé : chemin + date), demandés un à la fois.
    @ObservationIgnored var couts: [String: String] = [:]
    @ObservationIgnored private var fileCouts: Task<Void, Never>? = nil

    init() {
        let c = CcsClient()
        let av = Avis()
        client = c
        avis = av
        terminaux = Terminaux(client: c, dire: { m in av.dire(m) })
        veille = Veille(client: c)
        root = GardienRoot(client: c, dire: { m in av.dire(m) })
        coffre = GardienCoffre(client: c, dire: { m in av.dire(m) })
        fichiers = ConnexionFichiers(principal: c)
        son = SonPartage(client: c, dire: { m in av.dire(m) })
        let a = Prefs.adresse
        adresse = a
        theme = Prefs.theme
        let i = Coffre.lire()
        identifiants = (i?.serveur == a) ? i : nil
        PartageWidget.copierConfig(identifiants)
        client.surRefus = { [weak self] raison in
            self?.oublier()
            self?.avisConnexion = raison + " Reconnecte-toi."
        }
        client.surCible = { [weak self] c in self?.cibleChange(c) }
        client.surAvis = { [weak self] m in self?.avis.dire(m, long: true) }
        parc.identifiants = { [weak self] in self?.identifiants }
        veille.ouvrir = { [weak self] d in
            self?.regarder("")          // une notification parle toujours de son propre compte
            self?.aOuvrir = d
        }
        veille.ouvrirSon = { [weak self] in
            self?.ouvrirSon = true
            self?.son.demanderDiffusion()
        }
        fichiers.identifiants = { [weak self] in self?.identifiants }
        fichiers.partagee = { [weak self] id in self?.partagee(id) ?? false }
        if let i = identifiants { demarrer(i) }
    }

    private func demarrer(_ i: Identifiants) {
        guard i.portier else {
            client.demarrer(i)
            veille.demarrer()
            son.demarrer()
            return
        }
        // connexion Portier sans jeton d'appareil : on le demande une fois, avant le WebSocket
        Task { @MainActor in
            let jeton = await ApiHttp.jetonAppli(i, nom: ModeleAppli.nomModele())
            var j = i
            if let t = jeton {
                j.jeton = t
                Coffre.ecrire(j)
                self.identifiants = j
                PartageWidget.copierConfig(j)
            }
            if self.identifiants != nil, case .arrete = self.client.etat { self.client.demarrer(j); self.veille.demarrer(); self.son.demarrer() }
        }
    }

    func changerTheme(_ t: Theme) {
        theme = t
        Prefs.theme = t
    }

    func connecte(_ i: Identifiants) {
        Coffre.ecrire(i)
        identifiants = i
        PartageWidget.copierConfig(i)
        avisConnexion = nil
        client.demarrer(i)
        veille.demarrer()
        son.demarrer()
    }

    func deconnecter() {
        let portier = identifiants?.viaPortier == true
        PageJarvis.partage.fermer()
        // le pont oublie l'iPhone comme sortie et source audio (`audio.forget`, 2 s au plus)
        Task { @MainActor in
            await son.quitter()
            oublier()
            if portier {
                let magasin = WKWebsiteDataStore.default()
                magasin.removeData(ofTypes: WKWebsiteDataStore.allWebsiteDataTypes(), modifiedSince: Date.distantPast) {}
            }
        }
    }

    nonisolated private static let cleMachines = "machines"

    nonisolated private static func lireMachines() -> [Machine] {
        guard let t = Prefs.lire(cleMachines), let d = t.data(using: .utf8) else { return [] }
        return (try? JSONDecoder().decode([Machine].self, from: d)) ?? []
    }

    /// Le choix de machine n'a de sens que s'il existe une autre machine (ou qu'on en pilote une).
    var choixMachinePossible: Bool { return !client.machine.isEmpty || !machines.isEmpty }

    /// Relit `machines.list` ; rend le message du serveur (ou nil). Garde l'ancienne liste en cas d'échec.
    @discardableResult
    func rafraichirMachines() async -> String? {
        let compte = client.compte
        guard let r = try? await client.appeler("machines.list", delai: 15, en: ListeMachines.self) else { return nil }
        guard client.compte == compte else { return nil }          // compte changé pendant l'appel
        // chez un autre compte, le serveur ajoute les machines prêtées à celui qui demande : pas les siennes
        let autres = compte.isEmpty ? r.autres : r.autres.filter { $0.sharedBy == nil }
        if autres != machines { machines = autres }
        if !compte.isEmpty { return r.message }
        if let d = try? JSONEncoder().encode(autres) { Prefs.ecrire(ModeleAppli.cleMachines, String(decoding: d, as: UTF8.self)) }
        return r.message
    }

    /// Machine privée prêtée par un autre compte ?
    func partagee(_ id: String) -> Bool {
        return machines.first { $0.id == id }?.sharedBy != nil
    }

    /**
     * Ouvre un chat d'une autre machine : elle devient la machine pilotée, puis le chat s'ouvre dès
     * que la connexion relayée est prête (20 s au plus ; sinon un avis).
     */
    func ouvrirSurMachine(_ id: String, nom: String, _ dest: DestChat) {
        piloterPuis(id, nom, sinon: "le chat n'a pas pu s'ouvrir") { $0.aOuvrir = dest }
    }

    /// Même chose pour un projet.
    func ouvrirProjetSurMachine(_ id: String, nom: String, _ cwd: String) {
        piloterPuis(id, nom, sinon: "le projet n'a pas pu s'ouvrir") { $0.projetAOuvrir = cwd }
    }

    private func piloterPuis(_ id: String, _ nom: String, sinon: String, _ faire: @escaping @MainActor (ModeleAppli) -> Void) {
        choisirMachine(id, nom: nom)
        let visee = client.cible
        Task { @MainActor in
            for _ in 0..<80 {
                if self.client.cible != visee { return }          // autre choix entre-temps
                if self.client.etat.estConnecte {
                    faire(self)
                    return
                }
                try? await Task.sleep(nanoseconds: 250_000_000)
            }
            if self.client.cible == visee { self.avis.dire("« \(nom) » ne répond pas : \(sinon).") }
        }
    }

    /// Pilote `id` (vide : ce serveur) ; ce qui était ouvert sur l'ancienne est oublié (`cibleChange`).
    func choisirMachine(_ id: String, nom: String) {
        if id == client.machine { return }
        client.changerMachine(id, nom: nom, partagee: partagee(id))
    }

    /// Juste avant de changer de machine ou de compte : rien de l'ancienne cible ne doit rester.
    private func cibleChange(_ nouvelle: Cible) {
        terminaux.oublier()
        veille.oublierChats()
        root.vider()
        coffre.vider()
        fichiers.fermer()
        guard nouvelle.compte != client.compte else { return }
        couts = [:]
        parc.vider()
        machines = nouvelle.compte.isEmpty ? ModeleAppli.lireMachines() : []
        fichiers.changerCompte(nouvelle.compte)
    }

    // MARK: voir en tant que (administrateurs)

    /// Comptes que l'utilisateur peut regarder : lus à la connexion, vides s'il n'est pas administrateur.
    func lireComptes() async {
        guard let i = identifiants, let s = try? await ApiHttp.session(i) else { return }
        guard identifiants == i else { return }
        if s.autresComptes != comptes { comptes = s.autresComptes }
        if !client.compte.isEmpty && !comptes.contains(client.compte) { client.changerCompte("") }
    }

    /// Regarde les sessions de `compte` (vide : retour aux siennes).
    func regarder(_ compte: String) {
        client.changerCompte(compte)
    }

    /// Resté plus de 5 min en arrière-plan : on revient à son compte, pour ne pas agir chez un autre par mégarde.
    func premierPlan(_ devant: Bool) {
        if !devant {
            if arrierePlanDepuis == nil { arrierePlanDepuis = Date() }
            return
        }
        if let d = arrierePlanDepuis, Date().timeIntervalSince(d) > 300, !client.compte.isEmpty { regarder("") }
        arrierePlanDepuis = nil
    }

    private func oublier() {
        client.arreter()
        client.changerCompte("")
        parc.vider()
        comptes = []
        choixCompte = false
        Coffre.ecrire(nil)
        identifiants = nil
        PartageWidget.vider()
        couts = [:]
        terminaux.oublier()
        veille.arreter()
        root.vider()
        coffre.vider()
        fichiers.oublier()
        son.arreter()
    }

    /// Coût court d'une conversation (« 0,42 $ ») ; le coût est un plus : un échec est tu.
    func cout(chemin: String, cle: String) async -> String? {
        if let c = couts[cle] { return c }
        let precedent = fileCouts
        let t = Task { @MainActor () -> String? in
            _ = await precedent?.value
            if let c = self.couts[cle] { return c }
            guard let r = try? await self.client.appeler("conversations.cost", ["path": .chaine(chemin)], en: Cout.self) else { return nil }
            self.couts[cle] = r.short
            return r.short
        }
        fileCouts = Task { @MainActor in _ = await t.value }
        return await t.value
    }

    /// Rend false si l'adresse est invalide.
    func changerAdresse(_ texte: String) -> Bool {
        guard let a = Prefs.changerAdresse(texte) else { return false }
        adresse = a
        return true
    }

    /// Modèle de l'appareil (`iPhone14,2`), pour nommer le jeton d'appareil.
    static func identifiantMateriel() -> String {
        var u = utsname()
        uname(&u)
        let brut = withUnsafeBytes(of: &u.machine) { (p: UnsafeRawBufferPointer) -> String in
            let octets = p.prefix { $0 != 0 }
            return String(decoding: octets, as: UTF8.self)
        }
        return brut.isEmpty ? UIDevice.current.model : brut
    }

    /// Nom du jeton demandé après Portier.
    static func nomModele() -> String {
        return String("\(UIDevice.current.model) \(identifiantMateriel())".prefix(60))
    }

    /// Nom de l'appareil donné à l'appairage.
    static func nomAppareil() -> String {
        return String("Appli iOS (\(UIDevice.current.model) \(identifiantMateriel()))".prefix(60))
    }
}

/// Sous-onglets de l'onglet Réseau (comme la version web).
enum SousOngletReseau: String, CaseIterable, Hashable {
    case reseau, son, clavier, souris

    var titre: String {
        switch self {
        case .reseau: return "Réseau"
        case .son: return "Son"
        case .clavier: return "Clavier"
        case .souris: return "Souris"
        }
    }
}
