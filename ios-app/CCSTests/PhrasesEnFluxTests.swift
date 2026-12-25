import XCTest
@testable import CCS

final class PhrasesEnFluxTests: XCTestCase {
    func testPiegesDeDecoupage() {
        XCTAssertEqual(PhrasesEnFlux.phrases("La version 2.31 sort. Voir M. Dupont, p. ex. demain etc. et après."),
                       ["La version 2.31 sort.", "Voir M. Dupont, p. ex. demain etc. et après."])
        XCTAssertEqual(PhrasesEnFlux.phrases("Lis https://a.fr/b.c?x=1. Puis `git add . && git commit` ici."),
                       ["Lis lien.", "Puis git add . && git commit ici."])
        XCTAssertEqual(PhrasesEnFlux.phrases("## Titre\n- un. deux\n2. trois\n> cité\n---\n| a | b |\n|---|---|"),
                       ["Titre", "un. deux", "trois", "cité", "a, b"])
        XCTAssertEqual(PhrasesEnFlux.phrases("Avant.\n```ccs\n{}. Non. \n```\n~~~~\n```\nnon\n~~~~\nAprès."),
                       ["Avant.", "Après."])
        XCTAssertEqual(PhrasesEnFlux.phrases("Vraiment ?! Oui... « Fini. » **Gras.** Voir [la doc](https://x.fr)."),
                       ["Vraiment ?!", "Oui...", "« Fini. »", "Gras.", "Voir la doc."])
    }

    func testFluxCaractereParCaractere() {
        let texte = "M. Martin a 2.31 ans. Voir https://a.fr/x.y ici !\n```py\nprint('a. B')\n```\n1. Un point. Deux\n| c | d |\nOui. Oui."
        var f = PhrasesEnFlux()
        var avant: [String] = []
        for c in texte { avant += f.morceau("m", String(c)) }
        let fin = f.complet("m", texte)
        XCTAssertEqual(avant + fin, PhrasesEnFlux.phrases(texte))
        XCTAssertEqual(fin, ["Oui."])
        XCTAssertEqual(f.complet("m", texte), [])
    }

    func testSecondBlocDuMemeMessage() {
        var f = PhrasesEnFlux()
        XCTAssertEqual(f.morceau("m", "Un. "), [])
        XCTAssertEqual(f.complet("m", "Un."), ["Un."])
        XCTAssertEqual(f.morceau("m", "Deux. Tr"), ["Deux."])
        XCTAssertEqual(f.complet("m", "Deux. Trois."), ["Trois."])
        XCTAssertEqual(f.morceau("x", "Reste sans fin"), [])
        XCTAssertEqual(f.reste(), ["Reste sans fin"])
    }
}
