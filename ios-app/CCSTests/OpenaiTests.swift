import XCTest
@testable import CCS

/// OpenAI et Codex (phase 105) : décodage tolérant et formats.
final class OpenaiTests: XCTestCase {
    private func lire(_ t: String) -> ResumeOpenai {
        return ResumeOpenai(json: JSON.lire(t)!)
    }

    func testDecodeLeResume() {
        let s = lire("""
        {"month":"2026-12","codex":{"today":{"input":1,"cached":2,"output":3,"total":183000},
         "month":{"total":4200000},"sessions":3,
         "limits":[{"name":"5 h","used_pct":63.0,"resets_at":1000000,"window_min":300}],"plan":"plus","at":5},
         "api":{"key":true,"month":12.5,"today":null,"days":[[1,0.5]],"error":null,"at":7},
         "budget":{"monthly":50,"pct":25.0,"alert_pcts":[80,100]}}
        """)
        XCTAssertEqual(s.codex.today.total, 183000)
        XCTAssertEqual(s.codex.month.total, 4_200_000)
        XCTAssertEqual(s.codex.limits.count, 1)
        XCTAssertEqual(s.codex.limits[0].usedPct, 63.0)
        XCTAssertEqual(s.codex.limits[0].windowMin, 300)
        XCTAssertTrue(s.api.key)
        XCTAssertNil(s.api.today)
        XCTAssertEqual(s.budget.monthly, 50.0)
        XCTAssertEqual(s.budget.alertPcts, [80, 100])
    }

    func testChampsAbsentsPrennentLeursValeursParDefaut() {
        let s = lire("{}")
        XCTAssertEqual(s.codex.sessions, 0)
        XCTAssertTrue(s.codex.limits.isEmpty)
        XCTAssertFalse(s.api.key)
        XCTAssertNil(s.budget.monthly)
    }

    func testFormatsDesJetonsEtDollars() {
        XCTAssertEqual(Openai.jetons(950), "950")
        XCTAssertEqual(Openai.jetons(183_000), "183.0 k")
        XCTAssertEqual(Openai.jetons(4_200_000), "4.20 M")
        XCTAssertEqual(Openai.jetons(0), "0")
        XCTAssertEqual(Openai.dollars(12.5), "12.50 $")
        XCTAssertEqual(Openai.dollars(nil), "—")
        XCTAssertEqual(Openai.pourcent(63.0), "63 %")
        XCTAssertEqual(Openai.pourcent(nil), "—")
    }

    func testNiveauxDeJauge() {
        XCTAssertEqual(Openai.niveau(nil), .normal)
        XCTAssertEqual(Openai.niveau(79.9), .normal)
        XCTAssertEqual(Openai.niveau(80), .avertissement)
        XCTAssertEqual(Openai.niveau(99), .avertissement)
        XCTAssertEqual(Openai.niveau(100), .erreur)
        XCTAssertEqual(Openai.part(-5), 0)
        XCTAssertEqual(Openai.part(250), 1)
        XCTAssertEqual(Openai.part(63), 0.63, accuracy: 0.0001)
    }

    func testTexteDeRemiseAZero() {
        // 1970-01-12 13:46:40 UTC
        let t = Openai.remise(1_000_000, fuseau: TimeZone(identifier: "UTC")!)
        XCTAssertTrue(t.hasPrefix("remise à zéro "))
        XCTAssertTrue(t.hasSuffix("13:46"))
        XCTAssertEqual(Openai.remise(nil), "")
        XCTAssertEqual(Openai.remise(0), "")
    }

    func testSessionsEtBudget() {
        XCTAssertEqual(Openai.sessions(1), "1 session")
        XCTAssertEqual(Openai.sessions(3), "3 sessions")
        XCTAssertEqual(Openai.budget(" 50 "), .montant(50))
        XCTAssertEqual(Openai.budget("12,5"), .montant(12.5))
        XCTAssertEqual(Openai.budget(""), .retirer)
        XCTAssertEqual(Openai.budget("0"), .retirer)
        XCTAssertEqual(Openai.budget("abc"), .invalide)
        XCTAssertEqual(Openai.budget("-3"), .invalide)
        XCTAssertEqual(Openai.champBudget(50), "50")
        XCTAssertEqual(Openai.champBudget(12.5), "12.5")
        XCTAssertEqual(Openai.champBudget(nil), "")
    }
}
