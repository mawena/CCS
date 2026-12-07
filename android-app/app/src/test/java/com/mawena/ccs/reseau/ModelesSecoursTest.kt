package com.mawena.ccs.reseau

import java.time.ZoneId
import kotlinx.serialization.DeserializationStrategy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelesSecoursTest {
    private fun <T> lire(l: DeserializationStrategy<T>, texte: String): T = CodecRpc.json.decodeFromString(l, texte)

    private val exemple = """{"enabled":true,"chain":[
        {"link":"openrouter-free","name":"openrouter-free","label":"OpenRouter (gratuit)","free":true,"state":"pret","until":null},
        {"link":"groq","name":"groq","label":"Groq","free":true,"state":"epuise","until":3600.0},
        {"link":"api","name":"api-2","label":"API Anthropic","free":false,"state":"sans_cle","until":null,"extra":1}],
        "choices":[{"name":"openrouter-free","label":"OpenRouter (gratuit)","free":true},
        {"name":"gemini","label":"Gemini","free":true},{"name":"api","label":"API Anthropic","free":false}]}"""

    @Test
    fun etatDuSecours() {
        val e = lire(EtatSecours.serializer(), exemple)
        assertTrue(e.enabled)
        assertEquals(listOf("openrouter-free", "groq", "api"), Secours.liens(e))
        assertEquals("api-2", e.chain[2].name)
        assertFalse(e.chain[2].free)
        assertNull(e.chain[0].until)
        assertEquals(3600.0, e.chain[1].until!!, 0.0)
        assertEquals(3, e.choices.size)
        val vide = lire(EtatSecours.serializer(), """{"enabled":false,"chain":[]}""")
        assertFalse(vide.enabled)
        assertTrue(vide.chain.isEmpty())
        assertTrue(vide.choices.isEmpty())
    }

    @Test
    fun libellesDesEtats() {
        val e = lire(EtatSecours.serializer(), exemple)
        val utc = ZoneId.of("UTC")
        assertEquals("prêt", Secours.etat(e.chain[0], utc))
        assertEquals("épuisé jusqu'à 01:00", Secours.etat(e.chain[1], utc))
        assertEquals("épuisé jusqu'à 02:00", Secours.etat(e.chain[1], ZoneId.of("Europe/Paris")))
        assertEquals("sans clé", Secours.etat(e.chain[2], utc))
        assertEquals("épuisé", Secours.etat(MaillonSecours(state = "epuise"), utc))
        assertEquals("gratuit", Secours.cout(true))
        assertEquals("facturé", Secours.cout(false))
        assertEquals("Secours : groq (gratuit)", Secours.badge("groq", true))
        assertEquals("Secours : api (facturé)", Secours.badge("api", false))
        assertEquals("", Secours.badge(null, false))
    }

    @Test
    fun reordonnerLaChaine() {
        val l = listOf("a", "b", "c")
        assertEquals(listOf("b", "a", "c"), Secours.deplacer(l, 1, -1))
        assertEquals(listOf("a", "c", "b"), Secours.deplacer(l, 1, 1))
        assertEquals(l, Secours.deplacer(l, 0, -1))
        assertEquals(l, Secours.deplacer(l, 2, 1))
        assertEquals(listOf("a", "c"), Secours.retirer(l, 1))
        assertEquals(l, Secours.retirer(l, 5))
        val e = lire(EtatSecours.serializer(), exemple)
        assertEquals(listOf("gemini"), Secours.ajoutables(e).map { it.name })
    }
}
