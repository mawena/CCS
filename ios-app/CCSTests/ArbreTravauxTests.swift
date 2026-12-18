import XCTest
@testable import CCS

/// Décodage de `chat.works` et fonctions pures du volet « Travaux » : la logique sans écran.
final class ArbreTravauxTests: XCTestCase {
    private let reponse = """
    {"state":"busy","engine":"claude","provider":"anthropic","model":"opus","started":1.5,"cost_usd":0.5,"running":1,
     "agents":[{"id":"t1","name":"Explorer","type":"Explore","background":true,"state":"running","started":2.0,"duration":65,"steps":3,
     "last":"Bash · ls -la","summary":"s","children":[{"id":"t2","name":"Fils","type":"general-purpose","background":false,"state":"done",
     "started":null,"duration":null,"steps":1,"last":"","summary":"","children":[]}]}]}
    """

    private func travaux() -> TravauxChat {
        return TravauxChat(json: JSON.lire(reponse)!)
    }

    func testDecodageRecursif() {
        let t = travaux()
        XCTAssertEqual(t.state, "busy")
        XCTAssertEqual(t.costUsd, 0.5, accuracy: 1e-9)
        XCTAssertEqual(t.agents[0].id, "t1")
        XCTAssertTrue(t.agents[0].background)
        XCTAssertEqual(t.agents[0].duration, 65)
        XCTAssertEqual(t.agents[0].children[0].id, "t2")
        XCTAssertNil(t.agents[0].children[0].duration)
    }

    func testDureeLisible() {
        XCTAssertEqual(ArbreTravaux.duree(nil as Int?), "")
        XCTAssertEqual(ArbreTravaux.duree(-3.0), "0 s")
        XCTAssertEqual(ArbreTravaux.duree(Int(42)), "42 s")
        XCTAssertEqual(ArbreTravaux.duree(Int(185)), "3 min 05")
        XCTAssertEqual(ArbreTravaux.duree(Int(3725)), "1 h 02")
    }

    func testComptageEtAplatissement() {
        let t = travaux()
        let c = ArbreTravaux.compter(t.agents)
        XCTAssertEqual(c.tous, 2)
        XCTAssertEqual(c.enCours, 1)
        XCTAssertEqual(ArbreTravaux.compter([]).tous, 0)
        XCTAssertEqual(ArbreTravaux.aplatir(t.agents).map { $0.profondeur }, [1, 2])
    }

    func testLibelles() {
        let t = travaux()
        XCTAssertEqual(ArbreTravaux.faitsRacine(t), "travaille · opus · 0,50 $ depuis l'ouverture · 2 sous-agents, 1 en cours")
        XCTAssertEqual(ArbreTravaux.faitsNoeud(t.agents[0]), "en cours · 1 min 05 · 3 étapes · de fond")
        XCTAssertEqual(ArbreTravaux.typeAffiche(t.agents[0]), "Explore")
        XCTAssertEqual(ArbreTravaux.typeAffiche(t.agents[0].children[0]), "")
        XCTAssertEqual(ArbreTravaux.faitsRacine(TravauxChat()), "au repos · Claude · aucun sous-agent")
        XCTAssertEqual(ArbreTravaux.moteur(TravauxChat(engine: "codex")), "Codex")
        XCTAssertEqual(ArbreTravaux.faitsNoeud(NoeudTravail(state: "done", steps: 1)), "terminé · 1 étape")
    }
}
