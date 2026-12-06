import Foundation

/// Une machine pilotable au clavier ou à la souris (`input.list` : `devices`).
struct MachineEntree: LisibleJSON, Hashable, Identifiable {
    var device = ""
    var label = ""
    /// linux | autre
    var system = "autre"
    var keyboard = true
    var mouse = true
    /// Secondes depuis la dernière annonce.
    var age: Double = 0

    var id: String { return device }
    /// Nom affiché : le libellé, sinon l'identifiant.
    var nom: String { return label.isEmpty ? device : label }

    init(device: String = "", label: String = "", system: String = "autre", keyboard: Bool = true, mouse: Bool = true, age: Double = 0) {
        self.device = device; self.label = label; self.system = system
        self.keyboard = keyboard; self.mouse = mouse; self.age = age
    }

    init(json j: JSON) {
        device = j.texte("device"); label = j.texte("label"); system = j.texteOuNul("system") ?? "autre"
        keyboard = j.bool("keyboard", true); mouse = j.bool("mouse", true); age = j.double("age")
    }
}

/// Réponse de `input.list`.
struct ListeEntree: LisibleJSON {
    var devices: [MachineEntree] = []
    init(devices: [MachineEntree] = []) { self.devices = devices }
    init(json j: JSON) { devices = j.liste("devices").map { MachineEntree(json: $0) } }
}
