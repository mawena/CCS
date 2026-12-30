import XCTest
@testable import CCS

final class MachinesTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    func testAdresseWebSocketAvecMachine() {
        XCTAssertEqual(Adresse.ws("https://ccs.mawena.cloud", "api/ws")?.absoluteString, "wss://ccs.mawena.cloud/api/ws?protocol=1")
        XCTAssertEqual(Adresse.ws("https://ccs.mawena.cloud", "api/ws", machine: "lp-work")?.absoluteString,
                       "wss://ccs.mawena.cloud/api/ws?protocol=1&machine=lp-work")
    }

    func testListeEtDescription() {
        let l = ListeMachines(json: json("""
        {"configured": true, "machines": [
          {"id": "vps", "name": "VPS", "online": true, "local": true},
          {"id": "lp-work", "name": "", "online": true, "tunnel": true, "cores": 8, "load": 1.25,
           "tools": ["flutter", "node"], "limit": 3, "running": 1, "waiting": 2},
          {"id": "portable", "online": true, "tunnel": false}
        ]}
        """))
        XCTAssertEqual(l.autres.map { $0.id }, ["lp-work", "portable"])
        let pc = l.autres[0]
        XCTAssertEqual(pc.nom, "lp-work")
        XCTAssertTrue(pc.choisissable)
        XCTAssertEqual(pc.description, "en ligne · charge 1.2 sur 8 cœurs")
        XCTAssertEqual(pc.places, "Places : 1/3 · 2 en attente")
        XCTAssertEqual(pc.tools, ["flutter", "node"])
        XCTAssertFalse(l.autres[1].choisissable)
        XCTAssertEqual(l.autres[1].description, "en ligne · tunnel SSH non activé")
        XCTAssertEqual(Machine(id: "x").description, "hors ligne")
    }

    func testChampsDuReseauEtMemoire() {
        let l = ListeMachines(json: json("""
        {"machines": [
          {"id": "lp-work", "online": true, "mem_used": 1073741824, "mem_total": 17179869184,
           "host": "Bureau", "mesh": "lp-work", "mesh_ip": "100.64.0.3"},
          {"id": "ancien", "online": true}
        ]}
        """))
        let pc = l.machines[0]
        XCTAssertEqual(pc.memUsed, 1_073_741_824)
        XCTAssertEqual(pc.memTotal, 17_179_869_184)
        XCTAssertEqual(pc.host, "Bureau")
        XCTAssertEqual(pc.mesh, "lp-work")
        XCTAssertEqual(pc.meshIp, "100.64.0.3")
        // sans tunnel mais dans le réseau maillé : pilotable quand même
        XCTAssertTrue(pc.choisissable)
        XCTAssertEqual(pc.description, "en ligne")
        XCTAssertFalse(l.machines[1].choisissable)
        // anciens serveurs : champs absents
        XCTAssertNil(l.machines[1].meshIp)
        XCTAssertNil(l.machines[1].memTotal)
    }

    func testReglagesEtAjoutParRicochet() {
        let r = ReglagesRelais(json: json(#"{"relay": "https://r.ex", "token_set": true, "operator_set": true, "path": "/h/x.toml"}"#))
        XCTAssertTrue(r.operateurDefini)
        XCTAssertFalse(ReglagesRelais(json: json(#"{"relay": "https://r.ex", "token_set": true}"#)).operateurDefini)
        let a = AjoutMachine(json: json(#"{"id": "pc-salon", "command": "curl … | sudo sh", "mesh": true, "expires_s": 600}"#))
        XCTAssertEqual(a.id, "pc-salon")
        XCTAssertTrue(a.mesh)
        XCTAssertEqual(a.expiresS, 600)
    }

    func testMachineGardeeEnCache() throws {
        var m = Machine(id: "pc", name: "PC", online: true, cores: 4, load: 0.5, tunnel: true)
        m.meshIp = "100.64.0.3"
        let d = try JSONEncoder().encode([m])
        XCTAssertEqual(try JSONDecoder().decode([Machine].self, from: d), [m])
        // cache écrit par une version sans les champs du réseau : toujours lisible
        let ancien = #"[{"id":"pc","name":"PC","online":true,"local":false,"cores":4,"load":0.5,"tunnel":true,"tools":[],"limit":2,"running":0,"waiting":0}]"#
        XCTAssertEqual(try JSONDecoder().decode([Machine].self, from: Data(ancien.utf8)).first?.id, "pc")
    }

    func testDureeEtLigne() {
        XCTAssertEqual(Travaux.duree(42), "42 s")
        XCTAssertEqual(Travaux.duree(187), "3 min 07 s")
        XCTAssertEqual(Travaux.duree(7500), "2 h 05")
        let j = TravailDistant(json: json("""
        {"id": "a1", "text": "make test", "cwd": "/home/moi/Work/ccs", "machine": "lp-work",
         "state": "done", "code": 1, "created": 900, "started": 1000, "ended": 1187}
        """))
        XCTAssertEqual(Travaux.ligne(j, home: "/home/moi", maintenant: 2000), "lp-work · 3 min 07 s · code 1 · ~/Work/ccs")
        XCTAssertEqual(Travaux.teinte(j), .echec)
        XCTAssertFalse(Travaux.actif(j))
        let k = TravailDistant(json: json("""
        {"id": "b2", "text": "flutter build apk", "cwd": "", "machine": null, "state": "waiting", "code": null, "created": 1940}
        """))
        XCTAssertEqual(Travaux.ligne(k, maintenant: 2000), "machine à choisir · créé il y a 1 min")
        XCTAssertTrue(Travaux.actif(k))
        XCTAssertEqual(Travaux.teinte(k), .attente)
        XCTAssertEqual(Travaux.libelle(k), "attente")
        XCTAssertEqual(Travaux.libelle(j), "fini")
        XCTAssertEqual(Travaux.libelle(TravailDistant(json: json(#"{"state": "scheduled"}"#))), "programmé")
    }

    func testDemandeDeLancement() {
        XCTAssertEqual(Travaux.demande(commande: " ", dossier: "", home: "/h", machine: "", quand: "", heure: "").erreur,
                       "Écris la commande à lancer.")
        XCTAssertEqual(Travaux.demande(commande: "ls", dossier: "", home: "/h", machine: "", quand: "heure", heure: "25:00").erreur,
                       "Choisis l'heure.")
        let d = Travaux.demande(commande: "make deb", dossier: "~/Work/ccs", home: "/h", machine: "pc", quand: "nuit", heure: "")
        XCTAssertEqual(d.params?["cwd"]?.chaine, "/h/Work/ccs")
        XCTAssertEqual(d.params?["when"]?.chaine, "nuit")
        XCTAssertEqual(d.params?["machine"]?.chaine, "pc")
        let e = Travaux.demande(commande: "ls", dossier: "", home: "/h", machine: "", quand: "heure", heure: "22:30")
        XCTAssertEqual(e.params?["cwd"]?.chaine, "/h")
        XCTAssertEqual(e.params?["when"]?.chaine, "22:30")
        XCTAssertNil(e.params?["machine"])
    }
}

final class LiensFichiersTests: XCTestCase {
    private let l = LiensFichiers(cwd: "/home/moi/ccs", fichiers: ["ccs_app/core.py", "README.md", "web/app.js"])

    func testReferenceSeule() {
        XCTAssertEqual(l.ref("ccs_app/core.py")?.chemin, "ccs_app/core.py")
        XCTAssertEqual(l.ref("ccs_app/core.py:42")?.ligne, 42)
        XCTAssertEqual(l.ref("./README.md")?.chemin, "README.md")
        XCTAssertEqual(l.ref("/home/moi/ccs/web/app.js:3:7")?.chemin, "web/app.js")
        XCTAssertNil(l.ref("/ailleurs/web/app.js"))
        XCTAssertNil(l.ref("inconnu.py"))
        XCTAssertNil(l.ref("../ccs/README.md"))
    }

    func testDansLeTexte() {
        let t = "Vu dans ccs_app/core.py:12 et README.md, pas dans autre.txt."
        let r = l.trouver(t)
        XCTAssertEqual(r.map { $0.texte }, ["ccs_app/core.py:12", "README.md"])
        XCTAssertEqual(r.first?.ligne, 12)
        XCTAssertEqual((t as NSString).substring(with: NSRange(location: r[1].debut, length: 9)), "README.md")
        XCTAssertTrue(LiensFichiers(cwd: "/x", fichiers: []).trouver(t).isEmpty)
    }

    func testLienAllerRetour() {
        let r = l.ref("web/app.js:8")!
        let u = l.lien(r)!
        XCTAssertEqual(u.scheme, LiensFichiers.schema)
        let f = LiensFichiers.lire(u)
        XCTAssertEqual(f?.chemin, "/home/moi/ccs/web/app.js")
        XCTAssertEqual(f?.ligne, 8)
        XCTAssertNil(LiensFichiers.lire(URL(string: "https://ex.fr")!))
    }

    // MARK: autres comptes et machines prêtées

    private func json(_ t: String) -> JSON { return JSON.lire(t) ?? .vide }

    func testAdresseAutreCompteOuMachinePretee() {
        let b = "https://ccs.mawena.cloud"
        XCTAssertEqual(Adresse.ws(b, "api/ws", compte: "cofina")?.absoluteString, "wss://ccs.mawena.cloud/api/ws?protocol=1&as=cofina")
        XCTAssertEqual(Adresse.ws(b, "api/ws", machine: "pc", partagee: true)?.absoluteString,
                       "wss://ccs.mawena.cloud/api/ws?protocol=1&machine=pc&shared=1")
        // un autre compte : ses propres machines, jamais celles prêtées à l'administrateur
        XCTAssertEqual(Adresse.ws(b, "api/ws", machine: "pc", compte: "cofina", partagee: true)?.absoluteString,
                       "wss://ccs.mawena.cloud/api/ws?protocol=1&machine=pc&as=cofina")
        XCTAssertEqual(Adresse.ws(b, "api/ws", partagee: true)?.absoluteString, "wss://ccs.mawena.cloud/api/ws?protocol=1")
    }

    func testComptesReservesAuxAdministrateurs() {
        let admin = InfoSession(json: json(#"{"user": "mawena", "admin": true, "users": ["mawena", "cofina", ""]}"#))
        XCTAssertEqual(admin.autresComptes, ["cofina"])
        XCTAssertTrue(InfoSession(json: json(#"{"user": "cofina", "users": ["mawena", "cofina"]}"#)).autresComptes.isEmpty)
        XCTAssertTrue(InfoSession(json: json(#"{"user": "mawena"}"#)).autresComptes.isEmpty)      // ancien serveur
    }

    func testMachinesSuivies() {
        var pretee = Machine(id: "pretee", name: "Prêtée", online: true, tunnel: true)
        pretee.sharedBy = "cofina"
        let connues = [Machine(id: "vps", online: true, local: true), Machine(id: "pc", name: "PC", online: true, tunnel: true),
                       pretee, Machine(id: "eteint")]
        let duServeur = ParcSessions.machines(connues: connues, pilotee: Cible())
        XCTAssertEqual(duServeur.map { $0.cible.machine }, ["pc", "pretee", "eteint"])
        XCTAssertEqual(duServeur.map { $0.cible.partagee }, [false, true, false])
        XCTAssertEqual(duServeur.map { $0.absente }, [nil, nil, "hors ligne"])
        // une machine pilotée : le serveur d'abord, sans elle ; le compte regardé suit partout
        let duPc = ParcSessions.machines(connues: connues, pilotee: Cible(compte: "cofina", machine: "pc"))
        XCTAssertEqual(duPc.map { $0.cible.machine }, ["", "pretee", "eteint"])
        XCTAssertEqual(duPc[0].nom, CcsClient.ceServeur)
        XCTAssertTrue(duPc.allSatisfy { $0.cible.compte == "cofina" })
    }

    func testResumeMachine() {
        var v = MachineVue(machine: MachineSuivie(cible: Cible(machine: "pc"), nom: "PC"))
        XCTAssertEqual(resumeMachine(v), "connexion…")
        v.connectee = true
        v.liste = ListeProjets(json: json(#"{"entries": [{"cwd": null, "name": "Tous"}, {"cwd": "/a", "name": "a"}, {"cwd": "/b", "name": "b"}]}"#))
        v.chats = ListeChats(json: json(#"{"chats": [{"chat_id": "c1"}]}"#)).chats
        XCTAssertEqual(resumeMachine(v), "1 en cours · 2 projets")
        v.connectee = false
        v.erreur = "Connexion perdue."
        XCTAssertEqual(resumeMachine(v), "1 en cours · 2 projets · Connexion perdue.")
        v.machine.absente = "hors ligne"
        XCTAssertEqual(resumeMachine(v), "hors ligne")
    }

    @MainActor
    func testAutreCompteNeTouchePasLesPreferences() async {
        let cles = ["machine", "machine-nom", "machine-partagee"]
        let avant = cles.map { Prefs.lire($0) }
        defer { for (c, v) in zip(cles, avant) { Prefs.ecrire(c, v) } }
        let c = CcsClient()
        var cibles: [Cible] = []
        c.surCible = { cibles.append($0) }
        c.changerMachine("pc", nom: "PC", partagee: true)
        XCTAssertEqual(c.cible, Cible(machine: "pc", partagee: true))
        XCTAssertEqual(c.nomMachine, "PC")
        XCTAssertEqual(CcsClient().cible, c.cible)                 // gardée pour la prochaine ouverture

        c.changerCompte("cofina")
        XCTAssertEqual(c.cible, Cible(compte: "cofina"))           // d'abord son serveur
        c.changerMachine("sien", nom: "Sien")
        XCTAssertEqual(c.cible, Cible(compte: "cofina", machine: "sien"))
        XCTAssertEqual(Prefs.lire("machine"), "pc")
        XCTAssertEqual(CcsClient().compte, "")

        c.changerCompte("")
        XCTAssertEqual(c.cible, Cible(machine: "pc", partagee: true))
        XCTAssertEqual(c.nomMachine, "PC")
        XCTAssertEqual(cibles.count, 4)
        c.changerMachine("")
        XCTAssertNil(Prefs.lire("machine"))
        XCTAssertNil(Prefs.lire("machine-partagee"))
    }

    func testMethodesReservees() {
        for m in ["jarvis.parler", "audio.announce", "root.answer", "coffre.status"] { XCTAssertTrue(CcsClient.reserve(m)) }
        for m in ["chat.list", "projects.list", "machines.list"] { XCTAssertFalse(CcsClient.reserve(m)) }
    }
}
