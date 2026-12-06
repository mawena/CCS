import SwiftUI

/**
 * Machine cible et envois du Clavier et de la Souris à distance : liste relue toutes les 15 s,
 * choix gardé dans les préférences (commun aux deux écrans), envois dans l'ordre, un à la fois.
 */
@MainActor
@Observable
final class EtatEntree {
    private(set) var machines: [MachineEntree] = []
    private(set) var cible: String? = nil
    private(set) var chargee = false
    private(set) var erreur: String? = nil

    @ObservationIgnored private let genre: Entree.Genre
    @ObservationIgnored private var file: [[Entree.Evenement]] = []
    @ObservationIgnored private var envoiEnCours = false
    @ObservationIgnored private var derniereErreur = Date.distantPast

    init(genre: Entree.Genre) { self.genre = genre }

    func relire(_ client: CcsClient) async {
        do {
            let liste = try await client.appeler("input.list", en: ListeEntree.self)
            machines = Entree.machinesPour(liste.devices, genre)
            cible = Entree.cibleValide(machines, cible ?? Prefs.lire(Entree.cleCible))
            erreur = nil
        } catch {
            if !Task.isCancelled { erreur = texteErreur(error) }
        }
        chargee = true
    }

    func choisir(_ device: String) {
        cible = device
        Prefs.ecrire(Entree.cleCible, device)
    }

    /// Met des événements dans la file d'envoi (ignorés sans machine cible) ; une erreur au plus toutes les 3 s.
    func envoyer(_ evenements: [Entree.Evenement], _ modele: ModeleAppli) {
        guard !evenements.isEmpty, cible != nil else { return }
        file.append(evenements)
        guard !envoiEnCours else { return }
        envoiEnCours = true
        Task { @MainActor in
            while !file.isEmpty {
                let evs = file.removeFirst()
                guard let c = cible else { continue }
                do {
                    for params in Entree.envois(c, evs) { _ = try await modele.client.appeler("input.send", params) }
                } catch {
                    if Date().timeIntervalSince(derniereErreur) >= Entree.ecartErreurs {
                        derniereErreur = Date()
                        modele.avis.dire(texteErreur(error))
                    }
                }
            }
            envoiEnCours = false
        }
    }
}

/// Choix de la machine cible (ou message s'il n'y en a aucune) ; relit la liste tant qu'il est affiché.
@MainActor
struct ChoixCibleEntree: View {
    @Environment(ModeleAppli.self) private var modele
    let etat: EtatEntree

    var body: some View {
        Group {
            if !etat.chargee {
                ProgressView()
            } else if etat.machines.isEmpty {
                Text(etat.erreur ?? Entree.aucuneMachine)
                    .font(.callout)
                    .foregroundStyle(.secondary)
            } else {
                Picker("Machine", selection: Binding(get: { etat.cible ?? "" }, set: { etat.choisir($0) })) {
                    ForEach(etat.machines) { m in
                        Text(Entree.libelle(m)).tag(m.device)
                    }
                }
            }
        }
        .task(id: modele.client.etat.estConnecte) {
            guard modele.client.etat.estConnecte else { return }
            while !Task.isCancelled {
                await etat.relire(modele.client)
                try? await Task.sleep(nanoseconds: Entree.relectureNs)
            }
        }
    }
}
