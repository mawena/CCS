import XCTest
@testable import CCS

/// Graphique des coûts par projet et par jour (phase 77) : décodage, séries, regroupement, formats.
final class CoutsTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    private let exemple = """
    {"days":2,"dates":["2026-12-06","2026-12-07"],"projects":["a","b","c"],
     "subscription":{"total":6.0,"by_project":{"a":4.0,"b":2.0},"by_day":{"2026-12-06":{"a":1.0},"2026-12-07":{"a":3.0,"b":2.0}},"responses":12,"unknown":false},
     "api":{"total":0.5,"by_project":{"c":0.5},"by_day":{"2026-12-07":{"c":0.5}},"responses":1,"unknown":true}}
    """

    func testDecodageEtSeries() {
        let r = CoutsParJour(json: json(exemple))
        XCTAssertEqual(r.dates, ["2026-12-06", "2026-12-07"])
        XCTAssertTrue(r.api.unknown)
        let g = Couts.graphique(r, .abonnement)
        XCTAssertEqual(g.series.map(\.nom), ["a", "b"])
        XCTAssertEqual(g.series[0].couleur, Couts.couleurs[0])
        XCTAssertEqual(g.series[0].total, 4.0)
        XCTAssertEqual(g.jours[0].valeurs, [1.0, 0.0])
        XCTAssertEqual(g.jours[1].total, 5.0)
        XCTAssertEqual(g.pic, 5.0)
        let api = Couts.graphique(r, .api)
        XCTAssertEqual(api.series.map(\.nom), ["c"])
        XCTAssertEqual(api.jours[0].total, 0.0)
        let vide = CoutsParJour(json: json("{\"days\":7,\"dates\":[],\"projects\":[]}"))
        XCTAssertTrue(Couts.graphique(vide, .api).series.isEmpty)
        XCTAssertFalse(vide.subscription.unknown)
    }

    func testRegroupementAutres() {
        let noms = (1...8).map { "p\($0)" }
        let montants = noms.enumerated().map { i, p in "\"\(p)\":\(10.0 - Double(i))" }.joined(separator: ",")
        let r = CoutsParJour(json: json("""
        {"days":1,"dates":["2026-12-07"],"projects":[\(noms.map { "\"\($0)\"" }.joined(separator: ",")),"zero"],
         "subscription":{"by_project":{\(montants),"zero":0.0},"by_day":{"2026-12-07":{\(montants)}}}}
        """))
        let g = Couts.graphique(r, .abonnement)
        XCTAssertEqual(g.series.map(\.nom), ["p1", "p2", "p3", "p4", "p5", "Autres"])
        XCTAssertEqual(g.series.last?.couleur, Couts.autres)
        XCTAssertEqual(g.series.last?.total ?? 0, 5.0 + 4.0 + 3.0, accuracy: 1e-9)
        XCTAssertEqual(g.jours[0].valeurs.last ?? 0, 5.0 + 4.0 + 3.0, accuracy: 1e-9)
        XCTAssertEqual(g.jours[0].total, (3...10).reduce(0.0) { $0 + Double($1) }, accuracy: 1e-9)
    }

    func testFormats() {
        XCTAssertEqual(Couts.dollars(12.346), "12,35 $")
        XCTAssertEqual(Couts.dollars(0.0042), "0,0042 $")
        XCTAssertEqual(Couts.dollars(0.0), "0,00 $")
        XCTAssertEqual(Couts.dollars(1234.5), "1 234,50 $")
        XCTAssertEqual(Couts.jourCourt("2026-12-07"), "07/12")
        let r = CoutsParJour(json: json(exemple))
        XCTAssertEqual(Couts.note(r.api, .api),
                       "dépenses réelles des fournisseurs passés par le proxy · 1 réponse · certains tarifs inconnus (comptés 0 $)")
        XCTAssertEqual(Couts.note(r.subscription, .abonnement),
                       "ce que l'abonnement aurait coûté au tarif de l'API · 12 réponses")
    }
}
