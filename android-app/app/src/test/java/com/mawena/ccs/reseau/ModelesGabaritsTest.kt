package com.mawena.ccs.reseau

import kotlinx.serialization.DeserializationStrategy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelesGabaritsTest {
    private fun <T> lire(l: DeserializationStrategy<T>, texte: String): T = CodecRpc.json.decodeFromString(l, texte)

    private val liste = """{"templates":[
        {"id":"a1b2c3d4","name":"Point du matin","message":"Fais le point","cwd":"~/Work/perso/CCS",
         "machine":"","account":"","options":{"model":"","effort":"","rights":"manual","provider":""}},
        {"id":"e5f6","name":"Revue","message":"","cwd":"~/Work/pro/X","machine":"lp-home","account":"pro",
         "options":{"model":"opus","effort":"high","rights":"acceptEdits","provider":"","extra":1}},
        {"id":"0000","name":"Minimal","cwd":"/tmp"}]}"""

    @Test
    fun decodageDeLaListe() {
        val l = lire(ListeGabarits.serializer(), liste)
        assertEquals(3, l.templates.size)
        val a = l.templates[0]
        assertEquals("a1b2c3d4", a.id)
        assertEquals("Point du matin", a.name)
        assertEquals("Fais le point", a.message)
        assertEquals("manual", a.options.rights)
        val b = l.templates[1]
        assertEquals("lp-home", b.machine)
        assertEquals("pro", b.account)
        assertEquals("opus", b.options.model)
        assertEquals("high", b.options.effort)
        val c = l.templates[2]
        assertEquals("", c.message)
        assertEquals(OptionsGabarit(), c.options)
        assertTrue(lire(ListeGabarits.serializer(), "{}").templates.isEmpty())
    }

    @Test
    fun decodageDuLancement() {
        val ici = lire(GabaritLance.serializer(),
            """{"chat_id":"c1","cwd":"/home/u/CCS","project":"CCS","machine":"","local":true,"sent":true}""")
        assertEquals("c1", ici.chatId)
        assertEquals("/home/u/CCS", ici.cwd)
        assertEquals("CCS", ici.project)
        assertTrue(ici.sent)
        assertFalse(Gabarits.distant(ici))
        assertEquals("", Gabarits.cible(ici))
        val loin = lire(GabaritLance.serializer(),
            """{"chat_id":"c2","cwd":"/x","project":null,"machine":"lp-home","local":false,"sent":false}""")
        assertNull(loin.project)
        assertTrue(Gabarits.distant(loin))
        assertEquals(loin.machine, Gabarits.cible(loin))
        assertEquals("« Revue » lancé.", Gabarits.avis("Revue", loin))
        assertEquals("« Revue » lancé, message envoyé.", Gabarits.avis("Revue", ici))
    }

    @Test
    fun resumeSurUneLigne() {
        val l = lire(ListeGabarits.serializer(), liste).templates
        assertEquals("~/Work/perso/CCS", Gabarits.resume(l[0]))
        assertEquals("~/Work/pro/X · lp-home · pro · opus", Gabarits.resume(l[1]))
    }
}
