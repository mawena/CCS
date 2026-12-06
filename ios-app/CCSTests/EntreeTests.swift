import XCTest
@testable import CCS

/// Clavier et souris à distance (phase 69) : machines, événements, saisie, accélération, regroupement.
final class EntreeTests: XCTestCase {
    private func m(_ device: String, _ label: String = "", clavier: Bool = true, souris: Bool = true, age: Double = 0) -> MachineEntree {
        return MachineEntree(device: device, label: label, keyboard: clavier, mouse: souris, age: age)
    }

    func testDecodageInputList() {
        let j = JSON.lire("""
        {"devices":[
          {"device":"pc-bureau","label":"PC bureau","system":"linux","keyboard":true,"mouse":false,"age":3.5,"inconnu":1},
          {"device":"vps"}
        ]}
        """)!
        let l = ListeEntree(json: j)
        XCTAssertEqual(l.devices.count, 2)
        let pc = l.devices[0]
        XCTAssertEqual(pc.nom, "PC bureau")
        XCTAssertEqual(pc.system, "linux")
        XCTAssertTrue(pc.keyboard)
        XCTAssertFalse(pc.mouse)
        XCTAssertEqual(pc.age, 3.5)
        let vps = l.devices[1]
        XCTAssertEqual(vps.nom, "vps")
        XCTAssertTrue(vps.keyboard && vps.mouse)
        XCTAssertEqual(vps.system, "autre")
        XCTAssertEqual(ListeEntree(json: JSON.lire("{}")!).devices.count, 0)
    }

    func testMachinesTrieesEtFiltrees() {
        let liste = [m("b", "Zed"), m("a", "Alpha", souris: false), m("", "Sans id"), m("c", "Alpha")]
        XCTAssertEqual(Entree.machinesPour(liste, .clavier).map { $0.device }, ["a", "c", "b"])
        XCTAssertEqual(Entree.machinesPour(liste, .souris).map { $0.device }, ["c", "b"])
    }

    func testCibleValide() {
        let liste = [m("a"), m("b")]
        XCTAssertEqual(Entree.cibleValide(liste, "b"), "b")
        XCTAssertEqual(Entree.cibleValide(liste, "disparue"), "a")
        XCTAssertEqual(Entree.cibleValide(liste, nil), "a")
        XCTAssertNil(Entree.cibleValide([], "a"))
    }

    func testLibelleInactive() {
        XCTAssertEqual(Entree.libelle(m("pc", "PC", age: 120)), "PC")
        XCTAssertEqual(Entree.libelle(m("pc", "PC", age: 121)), "PC (inactive)")
        XCTAssertEqual(Entree.libelle(m("pc")), "pc")
    }

    func testEvenementsJson() {
        XCTAssertEqual(Entree.Evenement.texte("é").json, .objet(["t": .chaine("text"), "text": .chaine("é")]))
        XCTAssertEqual(Entree.touche("c", ["shift", "ctrl", "inconnu", "ctrl"]).json,
                       .objet(["t": .chaine("key"), "key": .chaine("c"), "mods": .tableau([.chaine("ctrl"), .chaine("shift")])]))
        XCTAssertEqual(Entree.Evenement.mouvement(-3, 4).json, .objet(["t": .chaine("move"), "dx": .nombre(-3), "dy": .nombre(4)]))
        XCTAssertEqual(Entree.clic("right").json, .objet(["t": .chaine("click"), "button": .chaine("right"), "count": .nombre(1)]))
        XCTAssertEqual(Entree.Evenement.bouton("left", true).json, .objet(["t": .chaine("button"), "button": .chaine("left"), "down": .booleen(true)]))
        XCTAssertEqual(Entree.Evenement.defilement(0, -2).json, .objet(["t": .chaine("scroll"), "dx": .nombre(0), "dy": .nombre(-2)]))
    }

    func testModificateursCollants() {
        XCTAssertEqual(Entree.avecMods(.texte("c"), ["ctrl"]), .touche("c", ["ctrl"]))
        XCTAssertEqual(Entree.avecMods(.touche("Tab", ["alt"]), ["shift"]), .touche("Tab", ["shift", "alt"]))
        XCTAssertEqual(Entree.avecMods(.texte("ab"), ["ctrl"]), .texte("ab"))
        XCTAssertEqual(Entree.avecMods(.texte("c"), []), .texte("c"))
    }

    func testEnvoisParPaquets() {
        let evs = [Entree.Evenement](repeating: .mouvement(1, 0), count: 450)
        let envois = Entree.envois("pc", evs)
        XCTAssertEqual(envois.map { $0["events"]?.tableau?.count ?? -1 }, [200, 200, 50])
        XCTAssertEqual(envois[0]["target"], .chaine("pc"))
        XCTAssertEqual(envois[2]["events"]?.tableau?.first?["t"], .chaine("move"))
        XCTAssertTrue(Entree.envois("pc", []).isEmpty)
    }

    func testSaisieDirecte() {
        XCTAssertEqual(Entree.saisie("", "bonjour"), [.texte("bonjour")])
        XCTAssertEqual(Entree.saisie("abc", "ab"), [.touche("Backspace", [])])
        XCTAssertEqual(Entree.saisie("abcd", "abxy"), [.touche("Backspace", []), .touche("Backspace", []), .texte("xy")])
        XCTAssertTrue(Entree.saisie("abc", "abc").isEmpty)
    }

    func testSensibiliteEtAcceleration() {
        XCTAssertEqual(Entree.bornerSensibilite(nil), 1.2)
        XCTAssertEqual(Entree.bornerSensibilite(.nan), 1.2)
        XCTAssertEqual(Entree.bornerSensibilite(0.1), 0.5)
        XCTAssertEqual(Entree.bornerSensibilite(9), 3.0)
        XCTAssertEqual(Entree.accelerer(0, 1), 0, accuracy: 1e-9)
        XCTAssertEqual(Entree.accelerer(2, 1), 2.25, accuracy: 1e-9)      // 2 × (1 + 2/16)
        XCTAssertEqual(Entree.accelerer(-40, 1), -100, accuracy: 1e-9)    // plafond : 1 + 24/16
        XCTAssertEqual(Entree.accelerer(2, 2), 4.5, accuracy: 1e-9)
    }

    func testCrans() {
        XCTAssertTrue(Entree.crans(50) == (2, 2.0))
        XCTAssertTrue(Entree.crans(-30) == (-1, -6.0))
        XCTAssertTrue(Entree.crans(10) == (0, 10.0))
    }

    func testRegroupement() {
        var t = 1_000
        let r = Entree.Regroupeur(33, horloge: { t })
        XCTAssertEqual(r.ajouter(2.5, 0.4), .mouvement(2, 0))     // premier envoi immédiat
        XCTAssertNil(r.ajouter(3, 0))                              // trop tôt : cumulé
        t += 10
        XCTAssertEqual(r.delaiRestant(), 23)
        XCTAssertNil(r.ajouter(1, 0.3))
        t += 23
        XCTAssertEqual(r.delaiRestant(), 0)
        XCTAssertEqual(r.ajouter(0, 0), .mouvement(4, 0))         // 0.5 + 3 + 1 ; dy 0.7 gardé
        t += 33
        XCTAssertEqual(r.ajouter(0, 0.4), .mouvement(0, 1))       // 0.5 ; 1.1
        XCTAssertNil(r.vider())                                    // moins d'un pixel
        XCTAssertEqual(Entree.Regroupeur(1, horloge: { t }).pas, 16)
        XCTAssertEqual(Entree.Regroupeur(500, horloge: { t }).pas, 100)
    }
}
