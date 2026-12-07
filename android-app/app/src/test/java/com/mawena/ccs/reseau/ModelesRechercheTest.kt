package com.mawena.ccs.reseau

import java.time.ZoneId
import java.time.ZonedDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelesRechercheTest {
    private val exemple = """{"results":[
        {"session_id":"s1","cwd":"/home/c/Work/ccs","title":"Pont","path":"/p/s1.jsonl","updated_at":1765100000.5,
         "hits":[{"role":"user","excerpt":"… le pont tombe","marks":[[5,9]],"msg_id":"m1","at":1765100000.0},
                 {"role":"assistant","excerpt":"pont","marks":[[0,4]],"msg_id":"m2","at":null}]},
        {"session_id":"s2","cwd":"/x","title":"","path":"/p/s2.jsonl","updated_at":1000.0,"hits":[],"autre":1}],
        "count":2,"partial":true,"scanned":40}"""

    @Test
    fun decodage() {
        val r = CodecRpc.json.decodeFromString(ResultatsRecherche.serializer(), exemple)
        assertEquals(2, r.results.size)
        assertTrue(r.partial)
        val a = r.results[0]
        assertEquals("s1", a.sessionId)
        assertEquals("/p/s1.jsonl", a.path)
        assertEquals(1765100000.5, a.misAJour, 0.0)
        assertEquals(listOf(listOf(5, 9)), a.hits[0].marks)
        assertNull(a.hits[1].at)
        assertEquals("Vous", Recherche.role(a.hits[0].role))
        assertEquals("Claude", Recherche.role(a.hits[1].role))
        assertEquals("2 messages trouvés dans 2 conversations · recherche arrêtée avant la fin (précisez les mots)", Recherche.note(r))
        assertEquals("0 message trouvé dans 0 conversation", Recherche.note(ResultatsRecherche()))
    }

    @Test
    fun filtreParDate() {
        val zone = ZoneId.of("Europe/Paris")
        val maintenant = ZonedDateTime.of(2026, 12, 7, 15, 0, 0, 0, zone).toEpochSecond().toDouble()
        val minuit = ZonedDateTime.of(2026, 12, 7, 0, 0, 0, 0, zone).toEpochSecond().toDouble()
        fun r(ts: Double) = ResultatRecherche(sessionId = ts.toString(), misAJour = ts)
        val liste = listOf(r(maintenant - 60), r(minuit - 1), r(maintenant - 6 * 86400), r(maintenant - 20 * 86400), r(maintenant - 40 * 86400))
        assertEquals(minuit, Recherche.depuis(PeriodeRecherche.Aujourdhui, maintenant, zone)!!, 0.0)
        assertEquals(1, Recherche.filtrer(liste, PeriodeRecherche.Aujourdhui, maintenant, zone).size)
        assertEquals(3, Recherche.filtrer(liste, PeriodeRecherche.Semaine, maintenant, zone).size)
        assertEquals(4, Recherche.filtrer(liste, PeriodeRecherche.Mois, maintenant, zone).size)
        assertEquals(5, Recherche.filtrer(liste, PeriodeRecherche.Tout, maintenant, zone).size)
        assertNull(Recherche.depuis(PeriodeRecherche.Tout, maintenant, zone))
    }

    @Test
    fun surlignage() {
        assertEquals(
            listOf("… le " to false, "pont" to true, " tombe" to false),
            Recherche.morceaux("… le pont tombe", listOf(listOf(5, 9))),
        )
        // indices en points de code : l'émoji compte pour un (deux unités UTF-16)
        assertEquals(
            listOf("😀 " to false, "ok" to true),
            Recherche.morceaux("😀 ok", listOf(listOf(2, 4))),
        )
        // marques invalides ignorées : qui recule, vide, qui dépasse, mal formée
        assertEquals(
            listOf("ab" to true, "cdef" to false),
            Recherche.morceaux("abcdef", listOf(listOf(0, 2), listOf(1, 3), listOf(3, 3), listOf(4, 9), listOf(5))),
        )
        assertEquals(listOf("abc" to false), Recherche.morceaux("abc", emptyList()))
        assertTrue(Recherche.morceaux("", emptyList()).isEmpty())
    }

    @Test
    fun messagesVides() {
        assertEquals("Tapez au moins deux lettres.", Recherche.vide("a ", null))
        assertEquals("Rien trouvé.", Recherche.vide("pont", ResultatsRecherche()))
        assertEquals("Rien trouvé dans les conversations les plus récentes.", Recherche.vide("pont", ResultatsRecherche(partial = true)))
    }
}
