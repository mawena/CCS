import XCTest
@testable import CCS

final class ModelesSessionsTests: XCTestCase {
    func testListeDesProjets() {
        let j = JSON.lire(#"{"entries": [{"cwd": null, "name": "Tous", "total": 9}, {"cwd": "/home/c/ccs", "name": "ccs", "total": 3, "open": 1, "exists": false, "moved_to": "/home/c/Work/ccs", "profile": "pro"}], "conversations": [{"session_id": "s1", "path": "/p/s1.jsonl", "cwd": "/home/c/ccs", "title": "", "first_prompt": "Bonjour", "updated_at": 1795091812.5, "folder_exists": true}, {"session_id": "s2", "title": "  ", "first_prompt": ""}], "total": 2}"#) ?? .vide
        let l = ListeProjets(json: j)
        XCTAssertEqual(l.entries.count, 2)
        XCTAssertEqual(l.projets.map { $0.name }, ["ccs"])          // sans l'entrée « Tous »
        XCTAssertFalse(l.projets[0].exists)
        XCTAssertEqual(l.projets[0].deplaceVers, "/home/c/Work/ccs")
        XCTAssertEqual(l.conversations[0].titre, "Bonjour")          // titre vide : la première demande
        XCTAssertEqual(l.conversations[1].titre, "(sans titre)")
        XCTAssertTrue(l.conversations[1].dossierExiste)               // absent : vrai par défaut
        XCTAssertEqual(l.conversations[0].misAJour, 1795091812.5)
    }

    func testChatOuvertEtOptions() {
        let j = JSON.lire(#"{"chat_id": "c1", "cwd": "/p", "state": "idle", "seq": 12, "options": {"model": "opus", "effort": null, "rights": "acceptEdits"}, "session_id": null, "history_before": 1795000000}"#) ?? .vide
        let c = ChatOuvert(json: j)
        XCTAssertEqual(c.chatId, "c1")
        XCTAssertEqual(c.seq, 12)
        XCTAssertEqual(c.options?.model, "opus")
        XCTAssertNil(c.options?.effort)
        XCTAssertEqual(c.options?.rights, "acceptEdits")
        XCTAssertNil(c.sessionId)
        XCTAssertEqual(c.historiqueAvant, 1795000000)
        XCTAssertEqual(OptionsChat(json: .vide).rights, "manual")
        let o = OptionsChat(json: j["options"] ?? .vide).enJSON
        XCTAssertEqual(o["effort"], .nul)
        XCTAssertEqual(o["ultracode"], .booleen(false))
    }

    func testAvancementDesChats() {
        let j = JSON.lire(#"{"chats": [{"chat_id": "c1", "progress": {"task": 40, "overall": 75, "label": " Étape 2 / 5 "}}, {"chat_id": "c2", "progress": {"task": 130, "overall": null, "label": ""}}, {"chat_id": "c3", "progress": null}, {"chat_id": "c4"}, {"chat_id": "c5", "progress": {"overall": 50, "label": "sans tâche"}}, {"chat_id": "c6", "progress": "50"}]}"#) ?? .vide
        let c = ListeChats(json: j).chats
        XCTAssertEqual(c.count, 6)
        XCTAssertEqual(c[0].progress, Avancement(json: JSON.lire(#"{"task": 40, "overall": 75, "label": "Étape 2 / 5"}"#)))
        XCTAssertEqual(c[0].progress?.tache, 40)
        XCTAssertEqual(c[0].progress?.global, 75)
        XCTAssertEqual(c[0].progress?.libelle, "Étape 2 / 5")      // espaces retirés
        XCTAssertEqual(c[1].progress?.tache, 100)                   // ramené dans 0-100
        XCTAssertNil(c[1].progress?.global)
        XCTAssertEqual(c[1].progress?.libelle, "")
        XCTAssertNil(c[2].progress)                                 // null
        XCTAssertNil(c[3].progress)                                 // ancien pont : absent
        XCTAssertNil(c[4].progress)                                 // sans « task » : rien
        XCTAssertNil(c[5].progress)                                 // pas un objet
        XCTAssertEqual(Avancement(json: JSON.lire(#"{"task": -5, "overall": 250}"#))?.tache, 0)
        XCTAssertEqual(Avancement(json: JSON.lire(#"{"task": -5, "overall": 250}"#))?.global, 100)
        XCTAssertEqual(ReponseAvancement(json: JSON.lire(#"{"progress": {"task": 10, "overall": null, "label": "x"}}"#) ?? .vide).progress?.tache, 10)
        XCTAssertNil(ReponseAvancement(json: JSON.lire(#"{"progress": null}"#) ?? .vide).progress)
        XCTAssertNil(ReponseAvancement(json: .vide).progress)
    }

    func testCompteDuProjetEtHistorique() {
        let cp = CompteProjet(json: JSON.lire(#"{"profiles": [{"name": "perso", "email": "a@b", "active": true}, {"name": "pro"}], "active": "perso", "preferred": "pro", "hint": "Compte conseillé : pro"}"#) ?? .vide)
        XCTAssertEqual(cp.profiles.count, 2)
        XCTAssertEqual(cp.preferred, "pro")
        let m = Messages(json: JSON.lire(#"{"messages": [{"role": "outil", "text": "", "tool": {"name": "Bash", "target": "ls", "result": "a", "tool_id": "t1", "is_error": true}}, {"role": "assistant", "text": "ok", "msg_id": "m1"}]}"#) ?? .vide)
        XCTAssertEqual(m.messages[0].tool?.erreur, true)
        XCTAssertEqual(m.messages[1].msgId, "m1")
        XCTAssertNil(m.messages[1].tool)
    }

    func testChatsDesAutresMachines() {
        let j = JSON.lire(#"{"machines": [{"id": "lp-home", "name": "PC maison", "chats": [{"chat_id": "c9", "cwd": "/home/c/ccs", "state": "busy", "seq": 3, "session_id": "s9", "path": "/p/s9.jsonl"}]}, {"id": "lp-work", "name": "", "error": "lp-work injoignable : délai dépassé"}, {"name": "sans id"}]}"#) ?? .vide
        let l = ChatsMachines(json: j)
        XCTAssertEqual(l.machines.map { $0.id }, ["lp-home", "lp-work"])     // sans identifiant : écartée
        XCTAssertEqual(l.machines[0].nom, "PC maison")
        XCTAssertNil(l.machines[0].erreur)
        XCTAssertEqual(l.machines[0].chats.first?.chatId, "c9")
        XCTAssertEqual(l.machines[0].chats.first?.sessionId, "s9")
        XCTAssertEqual(l.machines[1].nom, "lp-work")                          // nom vide : l'identifiant
        XCTAssertTrue(l.machines[1].chats.isEmpty)
        XCTAssertEqual(l.machines[1].erreur, "lp-work injoignable : délai dépassé")
        XCTAssertTrue(ChatsMachines(json: .vide).machines.isEmpty)            // ancien serveur : rien
    }
}
