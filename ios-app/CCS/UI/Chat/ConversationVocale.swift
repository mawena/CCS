import Foundation
import Observation
import SwiftUI

/**
 * Conversation vocale façon ChatGPT : on parle, le message part quand on se tait (arrêt de la
 * dictée après ~2 s de silence), la réponse est lue à voix haute, puis l'écoute reprend toute
 * seule. Réutilise `Dictee` (reconnaissance d'iOS) et `Lecteur` (voix française d'iOS).
 */
@MainActor
@Observable
final class ConversationVocale {
    enum Phase { case ecoute, reflexion, parole, pause }

    private(set) var phase: Phase = .pause
    /// Ce qui est reconnu pendant l'écoute en cours.
    private(set) var entendu = ""
    /// Vrai de l'ouverture de l'écran à sa fermeture.
    @ObservationIgnored private(set) var actif = false

    @ObservationIgnored private let dictee = Dictee()
    @ObservationIgnored private weak var modele: ModeleChat? = nil
    /// Numéro de l'étape en cours : les attentes d'une étape précédente sont ignorées.
    @ObservationIgnored private var tour = 0

    func ouvrir(_ m: ModeleChat) {
        modele = m
        actif = true
        ecouter()
    }

    func terminer() {
        guard actif else { return }
        actif = false
        tour += 1
        dictee.abandonner()
        Lecteur.partage.arreter()
        phase = .pause
    }

    // MARK: écoute et envoi

    func ecouter() {
        guard actif else { return }
        dictee.abandonner()
        tour += 1
        let n = tour
        entendu = ""
        phase = .ecoute
        dictee.surFin = { [weak self] in self?.ecouteFinie(n) }
        dictee.basculer(depuis: "", ecrire: { [weak self] t in
            if let s = self, s.tour == n { s.entendu = t }
        }, dire: { [weak self] t in self?.erreur(n, t) })
    }

    private func ecouteFinie(_ n: Int) {
        guard n == tour, phase == .ecoute, let m = modele else { return }
        let texte = entendu.trimmingCharacters(in: .whitespacesAndNewlines)
        if texte.isEmpty {
            Task { @MainActor [weak self] in
                try? await Task.sleep(nanoseconds: 400_000_000)
                guard let s = self, s.tour == n, s.phase == .ecoute else { return }
                s.ecouter()
            }
            return
        }
        phase = .reflexion
        m.saisir(texte)
        m.envoyer()
        // Message pas parti (cache expiré, chat fermé…) : on ne reste pas bloqué à « réfléchit ».
        Task { @MainActor [weak self] in
            try? await Task.sleep(nanoseconds: 10_000_000_000)
            guard let s = self, s.tour == n, s.phase == .reflexion, let m = s.modele else { return }
            let e = m.vue.etat
            if e != "busy" && e != "permission" && e != "starting" {
                m.dire("Message non envoyé : on reprend l'écoute.")
                s.ecouter()
            }
        }
    }

    private func erreur(_ n: Int, _ texte: String) {
        if texte.hasPrefix("Rien entendu") { return }            // l'écoute reprend toute seule
        guard n == tour else { return }
        modele?.dire(texte)
        tour += 1
        phase = .pause
    }

    // MARK: réponse

    /// Fin d'un tour : lire la réponse puis réécouter ; sans réponse (outils seuls, arrêt), réécouter.
    func tourFini(reponse: (cle: String, texte: String)?) {
        guard actif, phase == .reflexion else { return }
        guard let r = reponse else { ecouter(); return }
        tour += 1
        let n = tour
        phase = .parole
        Lecteur.partage.lire(r.cle, r.texte)
        Task { @MainActor [weak self] in
            while Lecteur.partage.enCours != nil {
                try? await Task.sleep(nanoseconds: 300_000_000)
                guard let s = self, s.tour == n else { return }
            }
            guard let s = self, s.tour == n, s.actif else { return }
            s.ecouter()
        }
    }

    // MARK: gestes

    /// Appui sur la bulle : couper la parole de CCS (l'écoute reprend), ou reprendre après une pause.
    func toucher() {
        switch phase {
        case .parole: Lecteur.partage.arreter()
        case .pause: ecouter()
        default: break
        }
    }

    func basculerPause() {
        if phase == .pause { ecouter(); return }
        tour += 1
        dictee.abandonner()
        Lecteur.partage.arreter()
        phase = .pause
    }
}

/// Écran plein cadre de la conversation : une bulle, l'état en clair, deux boutons.
struct EcranVocal: View {
    let conversation: ConversationVocale
    let mc: ModeleChat
    @Environment(\.dismiss) private var fermer

    private var libelle: String {
        switch conversation.phase {
        case .ecoute: return "Je t'écoute…"
        case .reflexion:
            return mc.vue.etat == "permission" ? "\(mc.vue.moteur) attend ton accord : touche Terminer pour répondre" : "Je réfléchis…"
        case .parole: return "Je réponds…"
        case .pause: return "Micro coupé"
        }
    }

    private var couleur: Color {
        switch conversation.phase {
        case .ecoute: return .green
        case .reflexion: return mc.vue.etat == "permission" ? .orange : .secondary
        case .parole: return .primary
        case .pause: return .secondary
        }
    }

    var body: some View {
        VStack(spacing: 20) {
            Spacer()
            Button { conversation.toucher() } label: {
                ZStack {
                    Circle().fill(Color.carte)
                    Circle().stroke(couleur, lineWidth: 2)
                    if conversation.phase == .reflexion {
                        ProgressView().controlSize(.large)
                    } else {
                        Image(systemName: conversation.phase == .parole ? "speaker.wave.3.fill" : "mic.fill")
                            .font(.system(size: 52))
                            .foregroundStyle(couleur)
                            .symbolEffect(.pulse, isActive: conversation.phase == .ecoute || conversation.phase == .parole)
                    }
                }
                .frame(width: 180, height: 180)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(conversation.phase == .parole ? "Interrompre et parler" : "Bulle de la conversation vocale")
            Text(libelle).font(.title3.weight(.semibold)).multilineTextAlignment(.center)
            Text(conversation.entendu)
                .font(.body).foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
                .frame(minHeight: 80, alignment: .top)
            Spacer()
            HStack(spacing: 12) {
                Button { conversation.basculerPause() } label: {
                    Label(conversation.phase == .pause ? "Réactiver le micro" : "Couper le micro",
                          systemImage: conversation.phase == .pause ? "mic" : "mic.slash")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.bordered)
                Button { fermer() } label: {
                    Label("Terminer", systemImage: "xmark").frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .tint(Color.accentCcs)
            }
            .controlSize(.large)
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(.systemBackground))
    }
}
