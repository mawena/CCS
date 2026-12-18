package com.mawena.ccs.logique

import com.mawena.ccs.reseau.MessageHistorique
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneId
import java.time.ZonedDateTime

class HorodatageTest {
    private val zone = ZoneId.of("Europe/Paris")
    private fun s(a: Int, m: Int, j: Int, h: Int, mn: Int) = ZonedDateTime.of(a, m, j, h, mn, 0, 0, zone).toEpochSecond().toDouble()
    private val maintenant = s(2026, 12, 18, 16, 0).toLong() * 1000

    @Test
    fun aujourdhui() = assertEquals("14:05", Horodatage.libelle(s(2026, 12, 18, 14, 5), maintenant, zone))

    @Test
    fun heureFractionnaireEtZeroInitial() = assertEquals("09:03", Horodatage.libelle(s(2026, 12, 18, 9, 3) + 0.75, maintenant, zone))

    @Test
    fun hier() = assertEquals("hier 23:59", Horodatage.libelle(s(2026, 12, 17, 23, 59), maintenant, zone))

    @Test
    fun avantMemeAnnee() = assertEquals("12 déc. 14:05", Horodatage.libelle(s(2026, 12, 12, 14, 5), maintenant, zone))

    @Test
    fun autreAnnee() = assertEquals("3 janv. 2025 08:00", Horodatage.libelle(s(2025, 1, 3, 8, 0), maintenant, zone))

    @Test
    fun hierAuNouvelAn() {
        val nuit = s(2027, 1, 1, 0, 30).toLong() * 1000
        assertEquals("hier 22:10", Horodatage.libelle(s(2026, 12, 31, 22, 10), nuit, zone))
    }

    @Test
    fun valeurInvalide() {
        assertEquals("", Horodatage.libelle(0.0, maintenant, zone))
        assertEquals("", Horodatage.libelle(Double.NaN, maintenant, zone))
    }

    @Test
    fun lesBullesPortentLHeureDeLEvenementOuDeLHistorique() {
        val f = FilChat()
        f.recevoir(1, EvChat.lire(Json.parseToJsonElement("""{"type":"TextDelta","msg_id":"m1","index":0,"text":"Bon"}""").jsonObject), 1000.5)
        f.recevoir(2, EvChat.lire(Json.parseToJsonElement("""{"type":"TextDelta","msg_id":"m1","index":0,"text":"jour"}""").jsonObject), 1002.0)
        val c = f.fil.elements.single() as ElementFil.MsgClaude
        assertEquals("Bonjour", c.texte)
        assertEquals(1000.5, c.ts)

        val avant = System.currentTimeMillis() / 1000.0
        f.prefixerHistorique(listOf(
            MessageHistorique(role = "user", text = "a", ts = 500.0, uuid = "u1"),
            MessageHistorique(role = "assistant", text = "b", msgId = "x"),
        ))
        val (h1, h2) = f.fil.elements.take(2)
        assertEquals(500.0, (h1 as ElementFil.MsgToi).ts)
        assertTrue((h2 as ElementFil.MsgClaude).ts!! >= avant)
        assertSame(c, f.fil.elements.last())
    }
}
