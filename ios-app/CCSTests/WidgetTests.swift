import XCTest
@testable import CCS

/// Widget d'avancement (phase 71) : mêmes règles que `WidgetTest.kt` d'Android.
final class WidgetTests: XCTestCase {
    private func s(_ cwd: String, _ state: String, _ tache: Int? = nil, _ global: Int? = nil, _ libelle: String = "") -> SessionWidget {
        return SessionWidget(cwd: cwd, state: state, tache: tache, global: global, libelle: libelle)
    }

    func testAvancementDAbordPuisAttentePuisTravailPuisPret() {
        let d = WidgetAvancement.depuis([
            s("/w/pret", "idle"),
            s("/w/occupe", "busy"),
            s("/w/arrete", "stopped"),
            s("/w/attente", "permission"),
            s("/w/barres", "idle", 40),
        ], maintenant: 1000)
        XCTAssertEqual(d.lignes.map { $0.titre }, ["barres", "attente", "occupe", "pret"])
        XCTAssertEqual(d.total, 5)
        XCTAssertEqual(d.misAJour, 1000)
    }

    func testOrdreDuPontGardeAEgalite() {
        let d = WidgetAvancement.depuis([s("/a", "busy"), s("/b", "busy"), s("/c", "starting")], maintenant: 0)
        XCTAssertEqual(d.lignes.map { $0.titre }, ["a", "b", "c"])
    }

    func testQuatreAuPlus() {
        let sessions = (1...6).map { s("/w/\($0)", "busy") }
        XCTAssertEqual(WidgetAvancement.depuis(sessions, maintenant: 0).lignes.count, 4)
        XCTAssertEqual(WidgetAvancement.depuis(sessions, maintenant: 0, max: 2).lignes.count, 2)
        XCTAssertEqual(WidgetAvancement.depuis(sessions, maintenant: 0, max: -1).lignes.count, 0)
    }

    func testLigneSansTacheSansBarresNiLibelle() {
        let l = WidgetAvancement.ligne(s("", "permission", nil, 70, "orphelin"))
        XCTAssertEqual(l.titre, "(sans dossier)")
        XCTAssertEqual(l.etat, "attend ta réponse")
        XCTAssertFalse(l.aBarres)
        XCTAssertNil(l.global)
        XCTAssertEqual(l.libelle, "")
        XCTAssertEqual(WidgetAvancement.sousTitre(l), "attend ta réponse")
    }

    func testLigneAvecBarres() {
        let l = WidgetAvancement.ligne(s("/home/x/Work/CCS", "busy", 60, 35, "Widget"))
        XCTAssertEqual(l.titre, "CCS")
        XCTAssertTrue(l.aBarres)
        XCTAssertEqual(l.tache, 60)
        XCTAssertEqual(l.global, 35)
        XCTAssertEqual(WidgetAvancement.sousTitre(l), "Claude travaille · Widget")
    }

    func testBornes() {
        let x = s("/a", "busy", 140, -5)
        XCTAssertEqual(x.tache, 100)
        XCTAssertEqual(x.global, 0)
        XCTAssertEqual(WidgetAvancement.texteBarre("Tâche", 250), "Tâche 100 %")
        XCTAssertEqual(WidgetAvancement.texteBarre("Global", 75), "Global 75 %")
    }

    func testLectureDeChatList() {
        let j = JSON.lire("""
        {"chats": [
          {"chatId": "1", "cwd": "/w/a", "state": "busy", "progress": {"task": 40, "overall": 120, "label": "  Tests  "}},
          {"chatId": "2", "cwd": "/w/b", "state": "idle", "progress": {"overall": 50, "label": "sans tâche"}},
          {"chatId": "3", "cwd": "/w/c", "state": "idle", "progress": "40"},
          {"chatId": "4", "cwd": "/w/d", "state": "idle"}
        ]}
        """)!
        let l = WidgetAvancement.sessions(json: j)
        XCTAssertEqual(l.count, 4)
        XCTAssertEqual(l[0], s("/w/a", "busy", 40, 100, "Tests"))
        XCTAssertNil(l[1].tache)
        XCTAssertNil(l[1].global)
        XCTAssertEqual(l[1].libelle, "")
        XCTAssertNil(l[2].tache)
        XCTAssertNil(l[3].tache)
        XCTAssertEqual(WidgetAvancement.sessions(json: JSON.lire("{}")!), [])
    }

    func testMessageVide() {
        XCTAssertEqual(WidgetAvancement.messageVide(nil), WidgetAvancement.ouvreCCS)
        XCTAssertEqual(WidgetAvancement.messageVide(DonneesWidget()), WidgetAvancement.aucune)
        XCTAssertNil(WidgetAvancement.messageVide(WidgetAvancement.depuis([s("/a", "busy")], maintenant: 1)))
    }

    func testPied() {
        let utc = TimeZone(identifier: "UTC")!
        // 14:05 UTC
        let t: Double = 14 * 3600 + 5 * 60
        XCTAssertEqual(WidgetAvancement.pied(nil, fuseau: utc), "")
        XCTAssertEqual(WidgetAvancement.pied(DonneesWidget(), fuseau: utc), "")
        let six = WidgetAvancement.depuis((1...6).map { s("/\($0)", "busy") }, maintenant: t)
        XCTAssertEqual(WidgetAvancement.pied(six, fuseau: utc), "+2 autres · à 14:05")
        XCTAssertEqual(WidgetAvancement.pied(six, montrees: 2, fuseau: utc), "+4 autres · à 14:05")
        let cinq = WidgetAvancement.depuis((1...5).map { s("/\($0)", "busy") }, maintenant: t)
        XCTAssertEqual(WidgetAvancement.pied(cinq, fuseau: utc), "+1 autre · à 14:05")
        let deux = WidgetAvancement.depuis([s("/a", "busy"), s("/b", "idle")], maintenant: t)
        XCTAssertEqual(WidgetAvancement.pied(deux, fuseau: utc), "à 14:05")
        XCTAssertEqual(WidgetAvancement.pied(deux, montrees: 4, fuseau: utc), "à 14:05")
    }

    func testAllerRetour() {
        let d = WidgetAvancement.depuis([s("/a", "busy", 10, 20, "x"), s("/b", "idle")], maintenant: 42)
        XCTAssertEqual(WidgetAvancement.decoder(WidgetAvancement.encoder(d)), d)
        XCTAssertNil(WidgetAvancement.decoder(nil))
        XCTAssertNil(WidgetAvancement.decoder(Data("pas du json".utf8)))
    }

    func testARelire() {
        let d = DonneesWidget(lignes: [], total: 0, misAJour: 1000)
        XCTAssertTrue(WidgetAvancement.aRelire(nil, maintenant: 0))
        XCTAssertFalse(WidgetAvancement.aRelire(d, maintenant: 1000 + 1799))
        XCTAssertTrue(WidgetAvancement.aRelire(d, maintenant: 1000 + 1800))
    }

    func testARedessiner() {
        let a = WidgetAvancement.depuis([s("/a", "busy", 10)], maintenant: 1000)
        XCTAssertTrue(WidgetAvancement.aRedessiner(avant: nil, apres: a))
        XCTAssertFalse(WidgetAvancement.aRedessiner(avant: a, apres: WidgetAvancement.depuis([s("/a", "busy", 10)], maintenant: 1060)))
        XCTAssertTrue(WidgetAvancement.aRedessiner(avant: a, apres: WidgetAvancement.depuis([s("/a", "busy", 11)], maintenant: 1060)))
        XCTAssertTrue(WidgetAvancement.aRedessiner(avant: a, apres: WidgetAvancement.depuis([s("/a", "busy", 10), s("/b", "idle")], maintenant: 1060)))
        XCTAssertTrue(WidgetAvancement.aRedessiner(avant: a, apres: WidgetAvancement.depuis([s("/a", "busy", 10)], maintenant: 1600)))
    }

    func testConfigAuthentifie() {
        var r = URLRequest(url: URL(string: "https://ccs.exemple/api/ws")!)
        ConfigWidget(serveur: "https://ccs.exemple", jeton: "abc", cookies: "s=1").authentifier(&r)
        XCTAssertEqual(r.value(forHTTPHeaderField: "Authorization"), "Bearer abc")
        XCTAssertEqual(r.value(forHTTPHeaderField: "Cookie"), "s=1")
        XCTAssertFalse(r.httpShouldHandleCookies)
        var nu = URLRequest(url: URL(string: "https://ccs.exemple/api/ws")!)
        ConfigWidget(serveur: "https://ccs.exemple").authentifier(&nu)
        XCTAssertNil(nu.value(forHTTPHeaderField: "Authorization"))
        XCTAssertNil(nu.value(forHTTPHeaderField: "Cookie"))
    }
}
