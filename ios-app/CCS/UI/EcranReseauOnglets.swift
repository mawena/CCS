import SwiftUI

/// Onglet Réseau : sous-onglets Réseau, Son, Clavier et Souris (comme la version web).
@MainActor
struct EcranReseauOnglets: View {
    @Environment(ModeleAppli.self) private var modele

    var body: some View {
        VStack(spacing: 0) {
            Picker("Sous-onglet", selection: Binding(get: { modele.sousOngletReseau }, set: { modele.sousOngletReseau = $0 })) {
                ForEach(SousOngletReseau.allCases, id: \.self) { s in
                    Text(s.titre).tag(s)
                }
            }
            .pickerStyle(.segmented)
            .padding(.horizontal)
            .padding(.vertical, 8)
            switch modele.sousOngletReseau {
            case .reseau: EcranReseau()
            case .son: EcranSon()
            case .clavier: EcranClavier()
            case .souris: EcranSouris()
            }
        }
    }
}
