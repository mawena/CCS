package com.mawena.ccs.reseau

import org.junit.Assert.assertEquals
import org.junit.Test

class AccueilTest {
    private fun s(nom: String, etat: String, depuis: Double = 1.0) = SessionParc(name = nom, state = etat, started = depuis)

    @Test
    fun `celles qui attendent d'abord, le reste compte`() {
        val r = Accueil.ranger(listOf(s("a", "idle"), s("b", "working"), s("c", "waiting"), s("d", "idle", 5.0), s("e", "suspended")), max = 1)
        assertEquals(listOf("c", "b", "d"), r.montrees.map { it.name })
        assertEquals(2, r.reste)
    }

    @Test
    fun `phrase, expediteur et charge`() {
        val parc = EtatParc(sessions = listOf(s("a", "waiting"), s("b", "waiting"), s("c", "working")))
        assertEquals("2 sessions attendent ta réponse · 1 au travail · 1 message à lire", Accueil.phrase(parc, BriefAccueil(aLire = 1)))
        assertEquals("", Accueil.phrase(null, null))
        assertEquals(listOf("Ama K", "a@b", "ama", "Inconnu"), listOf("\"Ama K\" <a@x>", "<a@b>", "ama", "").map(Accueil::expediteur))
        assertEquals("processeur 50 % · mémoire 25 %", Accueil.charge(MachineParc(online = true, load = 3.0, cores = 6, memoire = 1.0, memoireTotale = 4.0)))
        assertEquals("hors ligne", Accueil.charge(MachineParc()))
    }

    @Test
    fun `brief lu tel que Jarvis l'envoie`() {
        val b = CodecRpc.json.decodeFromString(
            BriefAccueil.serializer(),
            """{"jour":"2026-12-27","rendez_vous":[{"titre":"Dentiste","debut":"2026-12-27 15:00","fin":"2026-12-27 16:00"},
               {"titre":"Congé","debut":"2026-12-27","fin":"2026-12-28","journee_entiere":true}],
               "rappels":[{"texte":"Appeler","quand":"2026-12-27 09:00","repeter":"jour"}],"non_lus":4,"a_lire":1,
               "messages_a_lire":[{"par":"WhatsApp","de":"Kossi","messages":[{"texte":"ok ?"}]}],"ecartes":{"messages_sans_suite":3}}""",
        )
        assertEquals(listOf("Congé", "Appeler", "Dentiste"), Accueil.journee(b).map { it.titre })
        assertEquals("ok ?", b.messages.single().messages.last().texte)
    }
}
