import XCTest
@testable import CCS

/// Recherche dans toutes les conversations (phase 76) : décodage, filtre par date, surlignage.
final class RechercheTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    private let exemple = """
    {"results":[
      {"session_id":"s1","cwd":"/home/c/Work/ccs","title":"Pont","path":"/p/s1.jsonl","updated_at":1765100000.5,
       "hits":[{"role":"user","excerpt":"… le pont tombe","marks":[[5,9]],"msg_id":"m1","at":1765100000.0},
               {"role":"assistant","excerpt":"pont","marks":[[0,4]],"msg_id":"m2","at":null}]},
      {"session_id":"s2","cwd":"/x","title":"","path":"/p/s2.jsonl","updated_at":1000.0,"hits":[],"autre":1}],
     "count":2,"partial":true,"scanned":40}
    """

    private func paires(_ l: [(texte: String, surligne: Bool)]) -> [String] {
        l.map { "\($0.surligne ? "+" : "-")\($0.texte)" }
    }

    func testDecodage() {
        let r = ResultatsRecherche(json: json(exemple))
        XCTAssertEqual(r.results.count, 2)
        XCTAssertTrue(r.partial)
        let a = r.results[0]
        XCTAssertEqual(a.sessionId, "s1")
        XCTAssertEqual(a.path, "/p/s1.jsonl")
        XCTAssertEqual(a.id, "/p/s1.jsonl")
        XCTAssertEqual(a.misAJour, 1765100000.5)
        XCTAssertEqual(a.hits[0].marks, [[5, 9]])
        XCTAssertNil(a.hits[1].at)
        XCTAssertEqual(RechercheGlobale.role(a.hits[0].role), "Vous")
        XCTAssertEqual(RechercheGlobale.role(a.hits[1].role), "Claude")
        XCTAssertEqual(RechercheGlobale.note(r),
                       "2 messages trouvés dans 2 conversations · recherche arrêtée avant la fin (précisez les mots)")
        XCTAssertEqual(RechercheGlobale.note(ResultatsRecherche(json: .vide)), "0 message trouvé dans 0 conversation")
    }

    func testFiltreParDate() {
        let paris = TimeZone(identifier: "Europe/Paris")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = paris
        let maintenant = cal.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 15))!.timeIntervalSince1970
        let minuit = cal.date(from: DateComponents(year: 2026, month: 12, day: 7))!.timeIntervalSince1970
        func r(_ ts: Double) -> ResultatRecherche {
            ResultatRecherche(json: json("{\"session_id\":\"\(ts)\",\"updated_at\":\(ts)}"))
        }
        let liste = [r(maintenant - 60), r(minuit - 1), r(maintenant - 6 * 86400), r(maintenant - 20 * 86400), r(maintenant - 40 * 86400)]
        XCTAssertEqual(RechercheGlobale.depuis(.aujourdhui, maintenant: maintenant, fuseau: paris), minuit)
        XCTAssertEqual(RechercheGlobale.filtrer(liste, .aujourdhui, maintenant: maintenant, fuseau: paris).count, 1)
        XCTAssertEqual(RechercheGlobale.filtrer(liste, .semaine, maintenant: maintenant, fuseau: paris).count, 3)
        XCTAssertEqual(RechercheGlobale.filtrer(liste, .mois, maintenant: maintenant, fuseau: paris).count, 4)
        XCTAssertEqual(RechercheGlobale.filtrer(liste, .tout, maintenant: maintenant, fuseau: paris).count, 5)
        XCTAssertNil(RechercheGlobale.depuis(.tout, maintenant: maintenant, fuseau: paris))
    }

    func testSurlignage() {
        XCTAssertEqual(paires(RechercheGlobale.morceaux("… le pont tombe", [[5, 9]])), ["-… le ", "+pont", "- tombe"])
        // indices en points de code : l'émoji compte pour un
        XCTAssertEqual(paires(RechercheGlobale.morceaux("😀 ok", [[2, 4]])), ["-😀 ", "+ok"])
        // marques invalides ignorées : qui recule, vide, qui dépasse, mal formée
        XCTAssertEqual(paires(RechercheGlobale.morceaux("abcdef", [[0, 2], [1, 3], [3, 3], [4, 9], [5]])), ["+ab", "-cdef"])
        XCTAssertEqual(paires(RechercheGlobale.morceaux("abc", [])), ["-abc"])
        XCTAssertTrue(RechercheGlobale.morceaux("", []).isEmpty)
    }

    func testMessagesVides() {
        XCTAssertEqual(RechercheGlobale.vide("a ", nil), "Tapez au moins deux lettres.")
        XCTAssertEqual(RechercheGlobale.vide("pont", ResultatsRecherche(json: .vide)), "Rien trouvé.")
        XCTAssertEqual(RechercheGlobale.vide("pont", ResultatsRecherche(json: json("{\"partial\":true}"))),
                       "Rien trouvé dans les conversations les plus récentes.")
    }
}
