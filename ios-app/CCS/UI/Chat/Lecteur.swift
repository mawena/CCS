import Foundation
import AVFoundation
import Observation

/**
 * Lecture à voix haute des réponses de Claude (`AVSpeechSynthesizer`, voix française) : une seule
 * à la fois pour toute l'appli. « Lire » dans le menu d'un message, ou chaque réponse terminée
 * quand le réglage « Lire les réponses à voix haute » est actif (`Prefs.lireReponses`).
 * La conversation vocale lit, elle, une file de phrases qui s'allonge (`ouvrirFlux`).
 */
@MainActor
@Observable
final class Lecteur {
    static let partage = Lecteur()

    /// Clé (`ElementFil`) du message en cours de lecture.
    private(set) var enCours: String? = nil

    @ObservationIgnored private let synthe = AVSpeechSynthesizer()
    @ObservationIgnored private let delegue = Delegue()
    @ObservationIgnored private var phrase: AVSpeechUtterance? = nil

    /// Pont CCS pour la voix neuronale (`voice.speak`) ; sans lui (ou s'il échoue), voix d'iOS.
    @ObservationIgnored var pont: CcsClient? = nil
    @ObservationIgnored private var neuronal: Bool? = nil
    @ObservationIgnored private var tache: Task<Void, Never>? = nil
    @ObservationIgnored private var joueur: AVAudioPlayer? = nil
    @ObservationIgnored private var suite: CheckedContinuation<Void, Never>? = nil
    @ObservationIgnored private let delegueAudio = DelegueAudio()

    /// File de phrases lue au fil de la réponse (conversation vocale).
    /// `parle` : on parle ; `attend` : file vide, la suite n'est pas là ; `fini` : tout lu, ou coupé.
    enum SignalFlux { case parle, attend, fini }
    private struct Morceau { let texte: String; let son: Task<Data?, Never>? }
    @ObservationIgnored private var file: [String] = []
    @ObservationIgnored private var fluxFini = false
    @ObservationIgnored private var signal: ((SignalFlux) -> Void)? = nil
    @ObservationIgnored private var prochain: Morceau? = nil
    @ObservationIgnored private var enLecture = false
    @ObservationIgnored private var reveil: CheckedContinuation<Void, Never>? = nil
    @ObservationIgnored private var suiteVoix: CheckedContinuation<Void, Never>? = nil

    private init() {
        synthe.delegate = delegue
        delegue.fini = { [weak self] u in self?.fini(u) }
        delegueAudio.fini = { [weak self] in self?.finAudio() }
    }

    func lit(_ cle: String) -> Bool { return enCours == cle }

    /// Second appui sur le même message : la lecture s'arrête.
    func basculer(_ cle: String, _ texte: String) {
        if lit(cle) { arreter() } else { lire(cle, texte) }
    }

    func lire(_ cle: String, _ markdown: String) {
        let texte = TexteParle.nettoyer(markdown)
        guard !texte.isEmpty else { return }
        let coupee = signal
        signal = nil
        coupe()
        prendreSon()
        enCours = cle
        defer { coupee?(.fini) }
        if let pont, neuronal != false {
            tache = Task { await lireNeuronal(texte, pont, cle) }
        } else {
            parlerSysteme(texte)
        }
    }

    func arreter() {
        guard enCours != nil || synthe.isSpeaking else { return }
        let coupee = signal
        signal = nil
        enCours = nil
        coupe()
        relacher()
        coupee?(.fini)
    }

    private func prendreSon() {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
        try? session.setActive(true)
    }

    // MARK: file de phrases

    func ouvrirFlux(_ cle: String, _ signaler: @escaping (SignalFlux) -> Void) {
        arreter()
        prendreSon()
        enCours = cle
        signal = signaler
        fluxFini = false
        tache = Task { await lireFlux(cle) }
    }

    func ajouterFlux(_ phrases: [String]) {
        guard signal != nil, !phrases.isEmpty else { return }
        file += phrases
        if enLecture && prochain == nil { prochain = preparer() }
        reveiller()
    }

    /// Plus aucune phrase ne viendra : `fini` sera signalé une fois la file lue.
    func terminerFlux() {
        fluxFini = true
        reveiller()
    }

    private func reveiller() {
        let c = reveil
        reveil = nil
        c?.resume()
    }

    /// Le prochain morceau : les phrases déjà là sont regroupées, leur son préparé d'avance.
    private func preparer() -> Morceau? {
        guard !file.isEmpty else { return nil }
        var texte = file.removeFirst()
        while let p = file.first, texte.count + p.count < 300 { texte += " " + p; file.removeFirst() }
        var son: Task<Data?, Never>? = nil
        if let pont, neuronal != false {
            let t = texte
            son = Task { await self.audio(t, pont) }
        }
        return Morceau(texte: texte, son: son)
    }

    private func lireFlux(_ cle: String) async {
        var parle = false
        while !Task.isCancelled && enCours == cle {
            guard let m = prochain ?? preparer() else {
                if fluxFini { break }
                if parle { signal?(.attend) }
                await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in reveil = c }
                continue
            }
            prochain = nil
            enLecture = true
            parle = true
            signal?(.parle)
            if let son = m.son {
                let data = await son.value
                guard !Task.isCancelled, enCours == cle else { return }
                prochain = preparer()
                if let data {
                    neuronal = true
                    await jouer(data)
                } else {
                    // voix neuronale injoignable : ce morceau par la voix d'iOS
                    if neuronal == nil { neuronal = false }
                    await direSysteme(m.texte)
                }
            } else {
                await direSysteme(m.texte)
            }
            guard !Task.isCancelled, enCours == cle else { return }
            enLecture = false
        }
        guard !Task.isCancelled, enCours == cle else { return }
        enCours = nil
        relacher()
        let fin = signal
        signal = nil
        fin?(.fini)
    }

    private func direSysteme(_ texte: String) async {
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
            suiteVoix = c
            parlerSysteme(texte)
        }
    }

    private func finVoix() {
        let c = suiteVoix
        suiteVoix = nil
        c?.resume()
    }

    /// Coupe tout ce qui parle (voix neuronale et voix d'iOS), sans toucher à `enCours`.
    private func coupe() {
        tache?.cancel()
        tache = nil
        joueur?.stop()
        finAudio()
        phrase = nil
        if synthe.isSpeaking { synthe.stopSpeaking(at: .immediate) }
        file = []
        prochain?.son?.cancel()
        prochain = nil
        enLecture = false
        finVoix()
        reveiller()
    }

    private func parlerSysteme(_ texte: String) {
        let u = AVSpeechUtterance(string: texte)
        u.voice = AVSpeechSynthesisVoice(language: "fr-FR")
        u.rate = AVSpeechUtteranceDefaultSpeechRate
        phrase = u
        synthe.speak(u)
    }

    // MARK: voix neuronale du pont, phrase par phrase

    private func lireNeuronal(_ texte: String, _ pont: CcsClient, _ cle: String) async {
        let morceaux = Lecteur.morceaux(texte)
        var prochain: Task<Data?, Never>? = Task { await self.audio(morceaux[0], pont) }
        for i in morceaux.indices {
            let data = await prochain?.value
            guard !Task.isCancelled, enCours == cle else { return }
            prochain = i + 1 < morceaux.count ? Task { await self.audio(morceaux[i + 1], pont) } : nil
            guard let data else {
                // voix neuronale injoignable : la suite est lue par la voix d'iOS
                if i == 0 { neuronal = false }
                prochain?.cancel()
                parlerSysteme(morceaux[i...].joined(separator: " "))
                return
            }
            neuronal = true
            await jouer(data)
            guard !Task.isCancelled, enCours == cle else { return }
        }
        enCours = nil
        relacher()
    }

    /// Le son MP3 d'un morceau de texte (livré par blocs), nil en cas d'échec.
    private func audio(_ texte: String, _ pont: CcsClient) async -> Data? {
        var tout = Data()
        var decalage = 0
        while !Task.isCancelled {
            guard let r = try? await pont.appeler("voice.speak",
                                                  ["text": .chaine(texte), "offset": .nombre(Double(decalage))], delai: 30),
                  let b64 = r["data"]?.chaine, let bloc = Data(base64Encoded: b64) else { return nil }
            tout.append(bloc)
            decalage += bloc.count
            if r["done"]?.booleen == true || bloc.isEmpty { return tout.isEmpty ? nil : tout }
        }
        return nil
    }

    private func jouer(_ data: Data) async {
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
            guard let p = try? AVAudioPlayer(data: data) else { c.resume(); return }
            p.delegate = delegueAudio
            joueur = p
            suite = c
            if !p.play() { finAudio() }
        }
    }

    private func finAudio() {
        let c = suite
        suite = nil
        joueur = nil
        c?.resume()
    }

    /// Phrases regroupées : un premier morceau court pour démarrer vite, puis des morceaux plus longs.
    nonisolated static func morceaux(_ texte: String) -> [String] {
        var phrases: [String] = []
        var cur = ""
        for c in texte {
            cur.append(c)
            if ".!?\n".contains(c) {
                let p = cur.trimmingCharacters(in: .whitespacesAndNewlines)
                if !p.isEmpty { phrases.append(p) }
                cur = ""
            }
        }
        let reste = cur.trimmingCharacters(in: .whitespacesAndNewlines)
        if !reste.isEmpty { phrases.append(reste) }
        var out: [String] = []
        var acc = ""
        for p in phrases {
            let limite = out.isEmpty ? 80 : 300
            if !acc.isEmpty, acc.count + 1 + p.count > limite { out.append(acc); acc = p }
            else { acc = acc.isEmpty ? p : acc + " " + p }
        }
        if !acc.isEmpty { out.append(acc) }
        return out.isEmpty ? [texte] : out
    }

    /// Fin (ou annulation) d'une phrase : seule la phrase en cours compte (une nouvelle lecture remplace l'ancienne).
    private func fini(_ u: AVSpeechUtterance) {
        guard let p = phrase, p === u else { return }
        phrase = nil
        if suiteVoix != nil { finVoix(); return }       // une phrase de la file : la suite s'enchaîne
        enCours = nil
        relacher()
    }

    /// Rend la main à l'audio des autres applis (la musique reprend son volume).
    private func relacher() {
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    private final class DelegueAudio: NSObject, AVAudioPlayerDelegate {
        var fini: @MainActor () -> Void = {}

        func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
            let f = fini
            Task { @MainActor in f() }
        }

        func audioPlayerDecodeErrorDidOccur(_ player: AVAudioPlayer, error: Error?) {
            let f = fini
            Task { @MainActor in f() }
        }
    }

    private final class Delegue: NSObject, AVSpeechSynthesizerDelegate {
        var fini: @MainActor (AVSpeechUtterance) -> Void = { _ in }

        func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
            signaler(utterance)
        }

        func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
            signaler(utterance)
        }

        private func signaler(_ u: AVSpeechUtterance) {
            let f = fini
            Task { @MainActor in f(u) }
        }
    }
}
