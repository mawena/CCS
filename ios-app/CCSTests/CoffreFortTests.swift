import XCTest
@testable import CCS

/// Coffre-fort (phase 89) : décodage des `coffre.*`, entrées, journal et suivi de la demande.
final class CoffreFortTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }
    private let t0: Double = 1_800_000_000

    private func ask(_ id: String = "abc", expire: Double? = nil) -> JSON {
        let x = JSON.texteNombre(expire ?? t0 + 300)
        return json("""
        {"id": "\(id)", "noms": ["root@lp-work", " ", "github"], "commande": "ccs root", "expires_at": \(x)}
        """)
    }

    private func demande(_ id: String = "abc", expire: Double? = nil) -> DemandeCoffre {
        return DemandeCoffre.lire(ask(id, expire: expire), maintenant: t0)!
    }

    func testDecodageDemande() {
        let d = demande()
        XCTAssertEqual(d.id, "abc")
        XCTAssertEqual(d.noms, ["root@lp-work", "github"])
        XCTAssertEqual(d.commande, "ccs root")
        XCTAssertEqual(d.expire, t0 + 300)
        XCTAssertEqual(d.titre, "ccs root demande : root@lp-work, github")
        XCTAssertEqual(d.restant(maintenant: t0 + 55.5), 245)
        XCTAssertEqual(d.restant(maintenant: t0 + 400), 0)
        XCTAssertNil(DemandeCoffre.lire(json("{\"noms\": [\"x\"]}"), maintenant: t0))
        let vide = DemandeCoffre.lire(json("{\"id\": \"z\"}"), maintenant: t0)!
        XCTAssertEqual(vide.titre, "Une commande demande : le coffre")
        XCTAssertEqual(vide.expire, t0 + 300)
    }

    func testHorlogeDecaleeDuServeur() {
        XCTAssertEqual(demande(expire: t0 - 10).expire, t0 + 300)
        XCTAssertEqual(demande(expire: t0 + 3600).expire, t0 + 300)
        XCTAssertEqual(demande(expire: t0 + 320).expire, t0 + 320)   // dans la marge de 30 s
        XCTAssertEqual(demande(expire: t0 + 120).expire, t0 + 120)
        XCTAssertEqual(CoffreFort.echeance(nil, maintenant: t0, defaut: 3600), t0 + 3600)
        XCTAssertEqual(CoffreFort.echeance(t0 + 5000, maintenant: t0, defaut: 3600), t0 + 3600)
    }

    func testEtat() {
        let e = EtatCoffreFort(json: json("""
        {"initialise": true, "ouvert": true, "expire_a": 1800001800, "restant": 1800, "nb": 4, "demande": null}
        """))
        XCTAssertTrue(e.initialise)
        XCTAssertTrue(e.ouvert)
        XCTAssertEqual(e.expireA, t0 + 1800)
        XCTAssertEqual(e.restant, 1800)
        XCTAssertEqual(e.nb, 4)
        XCTAssertNil(e.demande)
        let f = EtatCoffreFort(json: json("""
        {"initialise": false, "ouvert": false, "expire_a": null, "restant": 0, "nb": null,
         "demande": {"id": "q", "noms": [], "commande": "ccs coffre lancer", "expires_at": 1800000100}}
        """))
        XCTAssertFalse(f.initialise)
        XCTAssertNil(f.expireA)
        XCTAssertNil(f.nb)
        XCTAssertEqual(f.demande?.texte("id"), "q")
    }

    func testEntrees() {
        let l = EntreeCoffre.lireListe(json("""
        {"entrees": [
          {"nom": "github", "type": "jeton", "identifiant": " mawena ", "note": "", "utilise": 1799999700, "usages": 3},
          {"nom": "root@vps", "type": "root", "identifiant": "", "note": "VPS", "utilise": null, "usages": 0},
          {"type": "note"}
        ]}
        """))!
        XCTAssertEqual(l.count, 2)
        XCTAssertEqual(l[0].id, "github")
        XCTAssertEqual(l[0].identifiant, "mawena")
        XCTAssertEqual(l[0].usages, 3)
        XCTAssertEqual(l[0].meta(maintenant: t0), "Jeton · mawena · utilisé il y a 5 min")
        XCTAssertNil(l[1].utilise)
        XCTAssertEqual(l[1].note, "VPS")
        XCTAssertEqual(l[1].meta(maintenant: t0), "Root · jamais utilisé")
        XCTAssertNil(EntreeCoffre.lireListe(json("{\"error\": \"ferme\", \"entrees\": []}")))
        XCTAssertEqual(EntreeCoffre.lireListe(json("{\"entrees\": []}")), [])
        XCTAssertEqual(CoffreFort.libelleType("inconnu"), "inconnu")
    }

    func testJournal() {
        let j = LigneJournalCoffre.lireJournal(json("""
        {"journal": [
          {"at": 1799999820, "nom": "github", "action": "utilise", "commande": "ccs coffre lancer git push", "source": "lp-work"},
          {"at": 1799999990, "nom": "root@vps", "action": "refuse", "commande": " ", "source": ""},
          {"at": 1799990000, "nom": "*", "action": "echec"}
        ]}
        """))
        XCTAssertEqual(j.count, 3)
        XCTAssertEqual(j.map(\.id), [0, 1, 2])
        XCTAssertEqual(j[0].libelle, "Utilisé")
        XCTAssertFalse(j[0].enErreur)
        XCTAssertEqual(j[0].commande, "ccs coffre lancer git push")
        XCTAssertEqual(j[0].detail(maintenant: t0), "il y a 3 min · lp-work")
        XCTAssertEqual(j[1].libelle, "Refusé")
        XCTAssertTrue(j[1].enErreur)
        XCTAssertNil(j[1].commande)
        XCTAssertNil(j[1].source)
        XCTAssertEqual(j[1].detail(maintenant: t0), "à l'instant")
        XCTAssertEqual(j[2].libelle, "Échec")
        XCTAssertTrue(j[2].enErreur)
        XCTAssertEqual(LigneJournalCoffre.lireJournal(.vide), [])
    }

    func testDecodageEvenements() {
        if case .demande(let d)? = EvCoffre.lire("coffre.ask", ask(), maintenant: t0) { XCTAssertEqual(d.id, "abc") } else { XCTFail() }
        XCTAssertEqual(EvCoffre.lire("coffre.resolved", json("{\"id\": \"abc\", \"ok\": false}"), maintenant: t0), .reglee(id: "abc", ok: false))
        XCTAssertNil(EvCoffre.lire("coffre.resolved", json("{\"ok\": true}"), maintenant: t0))
        XCTAssertEqual(EvCoffre.lire("coffre.unlocked", json("{\"expires_at\": 1800003600}"), maintenant: t0), .ouvert(expire: t0 + 3600))
        XCTAssertEqual(EvCoffre.lire("coffre.locked", json("{\"reason\": \"expired\"}"), maintenant: t0), .ferme(raison: "expired"))
        XCTAssertEqual(EvCoffre.lire("coffre.changed", .vide, maintenant: t0), .change)
        XCTAssertEqual(EvCoffre.lire("coffre.used", json("{\"nom\": \"github\"}"), maintenant: t0), .utilise(nom: "github"))
        XCTAssertNil(EvCoffre.lire("coffre.autre", .vide, maintenant: t0))
        XCTAssertEqual(SuiviCoffreFort.noms.count, 6)
    }

    func testDemandePuisReglee() {
        var s = SuiviCoffreFort()
        XCTAssertFalse(s.aMontrer)
        XCTAssertNil(s.recevoir(.demande(demande()), maintenant: t0))
        XCTAssertTrue(s.aMontrer)
        XCTAssertEqual(s.prochaineEcheance, t0 + 300)
        // une autre demande réglée ne touche pas la nôtre
        _ = s.recevoir(.reglee(id: "autre", ok: true), maintenant: t0)
        XCTAssertTrue(s.aMontrer)
        _ = s.recevoir(.reglee(id: "abc", ok: true), maintenant: t0)
        XCTAssertFalse(s.aMontrer)
        XCTAssertNil(s.prochaineEcheance)
        // demande déjà finie à l'arrivée : ignorée
        _ = s.recevoir(.demande(demande()), maintenant: t0 + 400)
        XCTAssertFalse(s.aMontrer)
    }

    func testExpiration() {
        var s = SuiviCoffreFort()
        _ = s.recevoir(.demande(demande(expire: t0 + 120)), maintenant: t0)
        _ = s.recevoir(.ouvert(expire: t0 + 3600), maintenant: t0)
        XCTAssertEqual(s.prochaineEcheance, t0 + 120)
        s.expirer(maintenant: t0 + 60)
        XCTAssertTrue(s.aMontrer)
        s.expirer(maintenant: t0 + 120)
        XCTAssertFalse(s.aMontrer)
        XCTAssertTrue(s.ouvert)
        XCTAssertEqual(s.restantOuvert(maintenant: t0 + 600), 3000)
        s.expirer(maintenant: t0 + 3600)
        XCTAssertFalse(s.ouvert)
        XCTAssertNil(s.restantOuvert(maintenant: t0 + 3600))
        XCTAssertNil(s.prochaineEcheance)
    }

    func testOuvertureEtFermeture() {
        var s = SuiviCoffreFort()
        XCTAssertNil(s.initialise)
        XCTAssertNil(s.recevoir(.ouvert(expire: nil), maintenant: t0))
        XCTAssertEqual(s.initialise, true)
        XCTAssertTrue(s.ouvert)
        XCTAssertEqual(s.jusqua, t0 + 3600)
        // l'avis n'est dit que si le coffre était ouvert
        XCTAssertEqual(s.recevoir(.ferme(raison: "revoke"), maintenant: t0), "Coffre refermé (révoqué).")
        XCTAssertFalse(s.ouvert)
        XCTAssertNil(s.jusqua)
        XCTAssertNil(s.recevoir(.ferme(raison: "revoke"), maintenant: t0))
        XCTAssertNil(s.recevoir(.change, maintenant: t0))
        XCTAssertEqual(CoffreFort.texteFermeture("expired"), "Coffre refermé (1 h passée).")
        XCTAssertEqual(CoffreFort.texteFermeture("stop"), "Coffre refermé (pont arrêté).")
        XCTAssertEqual(CoffreFort.texteFermeture(""), "Coffre fermé.")
    }

    func testEtatDuServeur() {
        var s = SuiviCoffreFort()
        let ouvert = EtatCoffreFort(json: json("""
        {"initialise": true, "ouvert": true, "expire_a": 1800001800, "restant": 1800, "nb": 2,
         "demande": {"id": "q", "commande": "ccs root", "expires_at": 1800000100}}
        """))
        s.etat(ouvert, maintenant: t0)
        XCTAssertEqual(s.initialise, true)
        XCTAssertTrue(s.ouvert)
        XCTAssertEqual(s.jusqua, t0 + 1800)
        XCTAssertEqual(s.nb, 2)
        XCTAssertEqual(s.demande?.id, "q")
        XCTAssertEqual(s.demande?.expire, t0 + 100)
        // plus de demande : la feuille se ferme, sauf pendant un envoi
        let ferme = EtatCoffreFort(json: json("{\"initialise\": true, \"ouvert\": false, \"restant\": 0, \"nb\": 3}"))
        s.etat(ferme, maintenant: t0, envoiEnCours: true)
        XCTAssertEqual(s.demande?.id, "q")
        XCTAssertFalse(s.ouvert)
        XCTAssertNil(s.nb)
        s.etat(ferme, maintenant: t0)
        XCTAssertNil(s.demande)
        s.fermer()
        XCTAssertFalse(s.ouvert)
    }

    func testModePermanent() {
        var s = SuiviCoffreFort()
        XCTAssertEqual(EvCoffre.lire("coffre.unlocked", json("{\"expires_at\": null}"), maintenant: t0), .ouvertPermanent)
        _ = s.recevoir(.ouvertPermanent, maintenant: t0)
        XCTAssertTrue(s.ouvert)
        XCTAssertTrue(s.permanent)
        XCTAssertNil(s.jusqua)
        s.expirer(maintenant: t0 + 100_000)
        XCTAssertTrue(s.ouvert)
        s.etat(EtatCoffreFort(json: json("""
        {"initialise": true, "ouvert": true, "expire_a": null, "restant": null, "permanent": true, "nb": 1}
        """)), maintenant: t0)
        XCTAssertTrue(s.permanent)
        XCTAssertNil(s.jusqua)
        _ = s.recevoir(.ferme(raison: "fermer"), maintenant: t0)
        XCTAssertFalse(s.permanent)
    }

    func testDemandeDeValeur() {
        let d = DemandeCoffre.lire(json("""
        {"id": "v", "type": "valeur", "nom": "site", "noms": ["site"], "commande": "curl ex.org",
         "source": "cli:lp-home", "entree": "jeton", "note": "release"}
        """), maintenant: t0)!
        XCTAssertEqual(d.titre, "Valeur de « site » demandée")
        XCTAssertTrue(d.detail.hasPrefix("Demande venue de lp-home. Motif : release. "))
        XCTAssertTrue(d.detail.contains("(Jeton)"))
        XCTAssertNil(demande().nom)
    }

    func testVider() {
        var s = SuiviCoffreFort()
        _ = s.recevoir(.demande(demande()), maintenant: t0)
        _ = s.recevoir(.ouvert(expire: t0 + 3600), maintenant: t0)
        s.vider()
        XCTAssertEqual(s, SuiviCoffreFort())
        XCTAssertNil(s.initialise)
        XCTAssertFalse(s.aMontrer)
    }

    func testTextesErreur() {
        XCTAssertEqual(CoffreFort.texteErreur(code: "maitre"), "Mot de passe maître incorrect.")
        XCTAssertEqual(CoffreFort.texteErreur(code: "court"), "Au moins 8 caractères.")
        XCTAssertEqual(CoffreFort.texteErreur(code: "differents"), "Les deux mots de passe ne sont pas identiques.")
        XCTAssertEqual(CoffreFort.texteErreur(code: "introuvable"), "Demande expirée ou déjà réglée.")
        XCTAssertEqual(CoffreFort.texteErreur(code: "hors_ligne", message: ""), "Connexion perdue : réessaie une fois reconnecté.")
        XCTAssertEqual(CoffreFort.texteErreur(code: "injoignable", message: "Machine injoignable."), "Machine injoignable.")
        XCTAssertEqual(CoffreFort.texteErreur(code: "disque"), "disque")
        XCTAssertEqual(CoffreFort.texteErreur(code: nil), "Action impossible.")
        XCTAssertEqual(CoffreFort.verifierMaitre("court", confirmation: "court"), "court")
        XCTAssertEqual(CoffreFort.verifierMaitre("assez long", confirmation: "assez lonG"), "differents")
        XCTAssertNil(CoffreFort.verifierMaitre("assez long", confirmation: "assez long"))
    }

    func testValidationDuNom() {
        XCTAssertTrue(CoffreFort.nomValide("root@lp-work"))
        XCTAssertTrue(CoffreFort.nomValide("a.b_c-D9"))
        XCTAssertTrue(CoffreFort.nomValide(String(repeating: "x", count: 64)))
        XCTAssertFalse(CoffreFort.nomValide(String(repeating: "x", count: 65)))
        XCTAssertFalse(CoffreFort.nomValide(""))
        XCTAssertFalse(CoffreFort.nomValide("avec espace"))
        XCTAssertFalse(CoffreFort.nomValide("clé"))
        XCTAssertFalse(CoffreFort.nomValide("a/b"))
    }

    func testCompteARebours() {
        XCTAssertEqual(CoffreFort.compteARebours(3600), "60:00")
        XCTAssertEqual(CoffreFort.compteARebours(65.2), "1:06")
        XCTAssertEqual(CoffreFort.compteARebours(9), "0:09")
        XCTAssertEqual(CoffreFort.compteARebours(0), "0:00")
        XCTAssertEqual(CoffreFort.compteARebours(-5), "0:00")
        XCTAssertEqual(CoffreFort.compteARebours(.nan), "0:00")
    }
}
