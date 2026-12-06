import SwiftUI

/**
 * Clavier à distance (phase 69) : saisie directe (chaque lettre part aussitôt), bloc de texte envoyé
 * d'un coup, touches spéciales et flèches, modificateurs collants (relâchés après la touche suivante).
 */
@MainActor
struct EcranClavier: View {
    @Environment(ModeleAppli.self) private var modele
    @State private var etat = EtatEntree(genre: .clavier)
    @State private var direct = ""
    @State private var bloc = ""
    @State private var modsActifs: Set<String> = []

    var body: some View {
        List {
            Section("Machine") { ChoixCibleEntree(etat: etat) }
            Section {
                TextField("Saisie directe", text: $direct)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .onChange(of: direct) { avant, apres in
                        envoyer(Entree.saisie(avant, apres))
                    }
                    .onSubmit {
                        envoyer([Entree.touche("Enter")])
                        direct = ""
                    }
            } header: {
                Text("Saisie directe")
            } footer: {
                Text("Chaque lettre tapée part aussitôt sur la machine choisie.")
            }
            Section("Modificateurs") {
                HStack {
                    ForEach(Entree.libellesMods, id: \.0) { nom, libelle in
                        let actif = modsActifs.contains(nom)
                        Button(libelle) {
                            if actif { modsActifs.remove(nom) } else { modsActifs.insert(nom) }
                        }
                        .buttonStyle(.bordered)
                        .tint(actif ? .accentColor : .secondary)
                        .frame(maxWidth: .infinity)
                    }
                }
            }
            Section("Touches") {
                HStack {
                    ForEach(Entree.speciales, id: \.0) { nom, libelle in
                        Button(libelle) { envoyer([Entree.touche(nom)]) }
                            .buttonStyle(.bordered)
                            .frame(maxWidth: .infinity)
                    }
                }
                HStack {
                    ForEach(Entree.fleches, id: \.0) { nom, libelle in
                        Button(libelle) { envoyer([Entree.touche(nom)]) }
                            .buttonStyle(.bordered)
                            .frame(maxWidth: .infinity)
                    }
                }
            }
            Section("Texte") {
                TextEditor(text: $bloc)
                    .frame(minHeight: 90)
                    .textInputAutocapitalization(.never)
                Button("Envoyer") {
                    envoyer([.texte(bloc)], mods: false)
                    bloc = ""
                }
                .disabled(bloc.isEmpty || etat.cible == nil)
            }
        }
        .buttonStyle(.borderless)
        .navigationTitle("Clavier")
        .navigationBarTitleDisplayMode(.inline)
    }

    /// Envoie en appliquant les modificateurs collants au premier événement, puis les relâche.
    private func envoyer(_ evs: [Entree.Evenement], mods: Bool = true) {
        guard !evs.isEmpty else { return }
        var liste = evs
        if mods, !modsActifs.isEmpty {
            liste[0] = Entree.avecMods(liste[0], Array(modsActifs))
            modsActifs = []
        }
        etat.envoyer(liste, modele)
    }
}
