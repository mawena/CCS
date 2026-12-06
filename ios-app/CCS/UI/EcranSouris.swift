import SwiftUI
import UIKit

/**
 * Souris à distance (phase 69) : pavé tactile (glisser = déplacer, toucher = clic gauche, toucher à
 * deux doigts = clic droit, glisser à deux doigts = défiler), boutons gauche, milieu et droit.
 * Les mouvements sont regroupés (~30 envois par seconde) avec une légère accélération.
 */
@MainActor
struct EcranSouris: View {
    @Environment(ModeleAppli.self) private var modele
    @State private var etat = EtatEntree(genre: .souris)
    @State private var sensibilite = Entree.bornerSensibilite(Prefs.lire(Entree.cleSensibilite).flatMap { Double($0) })
    @State private var regroupeur = Entree.Regroupeur()
    @State private var differe: Task<Void, Never>? = nil
    @State private var resteDefil = 0.0

    var body: some View {
        VStack(spacing: 12) {
            ChoixCibleEntree(etat: etat)
                .frame(maxWidth: .infinity, alignment: .leading)
            PaveTactile(
                deplacer: { dx, dy in deplacer(dx, dy) },
                defiler: { dy in defiler(dy) },
                toucher: { doigts in envoyer([Entree.clic(doigts == 2 ? "right" : "left")]) }
            )
            .background(Color(.secondarySystemBackground))
            .clipShape(RoundedRectangle(cornerRadius: 14))
            .overlay {
                Text("Pavé tactile").foregroundStyle(.secondary).allowsHitTesting(false)
            }
            HStack {
                ForEach([("left", "Gauche"), ("middle", "Milieu"), ("right", "Droit")], id: \.0) { bouton, libelle in
                    Button(libelle) { envoyer([Entree.clic(bouton)]) }
                        .buttonStyle(.bordered)
                        .frame(maxWidth: .infinity)
                }
            }
            HStack {
                Text("Sensibilité")
                Slider(value: $sensibilite, in: Entree.sensibiliteMin...Entree.sensibiliteMax)
                    .onChange(of: sensibilite) { _, s in Prefs.ecrire(Entree.cleSensibilite, String(s)) }
            }
        }
        .padding()
        .navigationTitle("Souris")
        .navigationBarTitleDisplayMode(.inline)
        .onDisappear {
            differe?.cancel()
            differe = nil
        }
    }

    private func envoyer(_ evs: [Entree.Evenement]) { etat.envoyer(evs, modele) }

    /// Mouvement accéléré puis regroupé ; ce qui reste est envoyé à la fin de l'intervalle.
    private func deplacer(_ dx: Double, _ dy: Double) {
        if let ev = regroupeur.ajouter(Entree.accelerer(dx, sensibilite), Entree.accelerer(dy, sensibilite)) {
            envoyer([ev])
            return
        }
        guard differe == nil else { return }
        let attente = UInt64(max(regroupeur.delaiRestant(), 1)) * 1_000_000
        differe = Task { @MainActor in
            try? await Task.sleep(nanoseconds: attente)
            differe = nil
            if Task.isCancelled { return }
            if let ev = regroupeur.vider() { envoyer([ev]) }
        }
    }

    /// Défilement naturel : glisser vers le haut fait descendre la page.
    private func defiler(_ dy: Double) {
        resteDefil -= dy
        let (n, reste) = Entree.crans(resteDefil)
        resteDefil = reste
        if n != 0 { envoyer([.defilement(0, n)]) }
    }
}

/// Pavé tactile UIKit : glissers à un et deux doigts, touchers à un et deux doigts.
private struct PaveTactile: UIViewRepresentable {
    let deplacer: (Double, Double) -> Void
    let defiler: (Double) -> Void
    let toucher: (Int) -> Void

    func makeCoordinator() -> Coordinateur { Coordinateur() }

    func makeUIView(context: Context) -> UIView {
        let vue = UIView()
        vue.backgroundColor = .clear
        vue.isMultipleTouchEnabled = true
        let c = context.coordinator
        c.pave = self

        let glisser = UIPanGestureRecognizer(target: c, action: #selector(Coordinateur.glisser(_:)))
        glisser.minimumNumberOfTouches = 1
        glisser.maximumNumberOfTouches = 1
        let glisser2 = UIPanGestureRecognizer(target: c, action: #selector(Coordinateur.glisserDeux(_:)))
        glisser2.minimumNumberOfTouches = 2
        glisser2.maximumNumberOfTouches = 2
        let toucher1 = UITapGestureRecognizer(target: c, action: #selector(Coordinateur.toucherUn(_:)))
        let toucher2 = UITapGestureRecognizer(target: c, action: #selector(Coordinateur.toucherDeux(_:)))
        toucher2.numberOfTouchesRequired = 2
        toucher1.require(toFail: toucher2)
        for g in [glisser, glisser2, toucher1, toucher2] { vue.addGestureRecognizer(g) }
        return vue
    }

    func updateUIView(_ uiView: UIView, context: Context) { context.coordinator.pave = self }

    @MainActor
    final class Coordinateur: NSObject {
        var pave: PaveTactile? = nil

        @objc func glisser(_ g: UIPanGestureRecognizer) {
            guard g.state == .changed, let v = g.view else { return }
            let t = g.translation(in: v)
            g.setTranslation(.zero, in: v)
            pave?.deplacer(Double(t.x), Double(t.y))
        }

        @objc func glisserDeux(_ g: UIPanGestureRecognizer) {
            guard g.state == .changed, let v = g.view else { return }
            let t = g.translation(in: v)
            g.setTranslation(.zero, in: v)
            pave?.defiler(Double(t.y))
        }

        @objc func toucherUn(_ g: UITapGestureRecognizer) {
            if g.state == .ended { pave?.toucher(1) }
        }

        @objc func toucherDeux(_ g: UITapGestureRecognizer) {
            if g.state == .ended { pave?.toucher(2) }
        }
    }
}
