import XCTest
@testable import CCS

final class AccueilTests: XCTestCase {
    private func lire(_ t: String) throws -> JSON { return try XCTUnwrap(JSON.lire(t)) }

    func testSessionsRangeesEtPhrase() throws {
        let p = EtatParc(json: try lire("""
        {"machines":[{"id":"vps","name":"VPS","online":true,"reachable":true,"load":3,"cores":6,"mem_used":1,"mem_total":4},{"id":"pc","online":false}],
         "sessions":[{"name":"a","state":"idle","started":1},{"name":"b","state":"working"},{"name":"c","state":"waiting"},
                     {"name":"d","state":"idle","started":5},{"name":"e","state":"suspended"}],
         "errors":[{"machine":"pc","message":"en panne"}]}
        """))
        let r = Accueil.ranger(p.sessions, max: 1)
        XCTAssertEqual(r.montrees.map { $0.name }, ["c", "b", "d"])
        XCTAssertEqual(r.reste, 2)
        XCTAssertEqual(p.machines.map { Accueil.charge($0) }, ["processeur 50 % · mémoire 25 %", "hors ligne"])
        XCTAssertEqual(p.erreurs, ["pc : en panne"])
        XCTAssertEqual(Accueil.phrase(p, nil), "1 session attend ta réponse · 1 au travail")
        XCTAssertEqual(Accueil.phrase(nil, nil), "")
    }

    func testBriefDeJarvis() throws {
        let b = BriefAccueil(json: try lire("""
        {"rendez_vous":[{"titre":"Dentiste","debut":"2026-12-27 15:00"},{"titre":"Congé","debut":"2026-12-27","journee_entiere":true}],
         "rappels":[{"texte":"Appeler","quand":"2026-12-27 09:00"}],"non_lus":5,"a_lire":2,
         "messages_a_lire":[{"par":"courriel","de":"\\"Ama K\\" <a@x>","sujet":"Devis","boite":"perso"},{"par":"WhatsApp","de":"Kossi","messages":[{"texte":"ok ?"}]}],
         "ecartes":{"messages_sans_suite":3},"travaux":[{"projet":"Depot","etat":"échec"}]}
        """))
        XCTAssertEqual(b.journee.map { $0.titre }, ["Congé", "Appeler", "Dentiste"])
        XCTAssertEqual(b.messages.map { $0.detail }, ["Ama K · perso", "ok ?"])
        XCTAssertEqual(b.ecartes, 3)
        XCTAssertEqual(b.travaux.first?.etat, "échec")
    }

    func testExpediteurEtSalut() {
        XCTAssertEqual(["<a@b>", "ama", ""].map(Accueil.expediteur), ["a@b", "ama", "Inconnu"])
        XCTAssertEqual([8, 20, 3].map(Accueil.salut), ["Bonjour", "Bonsoir", "Bonsoir"])
    }
}
