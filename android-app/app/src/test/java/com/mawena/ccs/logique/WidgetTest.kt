package com.mawena.ccs.logique

import com.mawena.ccs.reseau.Avancement
import com.mawena.ccs.reseau.ChatOuvert
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneId

/** Logique du widget d'avancement (phase 71). */
class WidgetTest {
    private fun chat(cwd: String, state: String, p: Avancement? = null) = ChatOuvert(chatId = cwd, cwd = cwd, state = state, progress = p)

    @Test
    fun avancementDAbordPuisAttenteTravailPretArret() {
        val d = Widget.depuis(
            listOf(
                chat("/a/arret", "stopped"),
                chat("/a/pret", "idle"),
                chat("/a/occupe", "busy"),
                chat("/a/attente", "permission"),
                chat("/a/barres", "idle", Avancement(task = 40, overall = 75, label = "  tests  ")),
            ),
            maintenant = 1L,
        )
        assertEquals(listOf("barres", "attente", "occupe", "pret"), d.lignes.map { it.titre })
        assertEquals(5, d.total)
        assertEquals(1L, d.misAJour)
    }

    @Test
    fun maxRespecteEtOrdreDuPontGardeAEgalite() {
        val chats = (1..6).map { chat("/p/s$it", "busy") }
        val d = Widget.depuis(chats, 0, max = 3)
        assertEquals(listOf("s1", "s2", "s3"), d.lignes.map { it.titre })
        assertEquals(0, Widget.depuis(chats, 0, max = -1).lignes.size)
    }

    @Test
    fun ligneBorneEtLibelle() {
        val l = Widget.ligne(chat("/x/projet/", "busy", Avancement(task = 140, overall = -3, label = " lot 2 ")))
        assertEquals("projet", l.titre)
        assertEquals("Claude travaille", l.etat)
        assertEquals(100, l.tache)
        assertEquals(0, l.global)
        assertEquals("lot 2", l.libelle)
        assertTrue(l.aBarres)
        assertEquals("Claude travaille · lot 2", Widget.sousTitre(l))
    }

    @Test
    fun sansTacheNiBarresNiLibelle() {
        val l = Widget.ligne(chat("", "idle", Avancement(task = null, overall = 50, label = "x")))
        assertEquals("(sans dossier)", l.titre)
        assertNull(l.tache)
        assertNull(l.global)
        assertEquals("", l.libelle)
        assertFalse(l.aBarres)
        assertEquals("prêt", Widget.sousTitre(l))
    }

    @Test
    fun texteBarre() {
        assertEquals("Tâche 40 %", Widget.texteBarre("Tâche", 40))
        assertEquals("Global 100 %", Widget.texteBarre("Global", 120))
    }

    @Test
    fun messageVide() {
        assertEquals(Widget.OUVRE_CCS, Widget.messageVide(null))
        assertEquals(Widget.AUCUNE, Widget.messageVide(DonneesWidget()))
        assertNull(Widget.messageVide(DonneesWidget(listOf(LigneWidget("a", "prêt")), 1, 1)))
    }

    @Test
    fun pied() {
        val utc = ZoneId.of("UTC")
        val h = 14L * 3_600_000 + 5 * 60_000 // 14:05 UTC le 1/1/1970
        val une = listOf(LigneWidget("a", "prêt"))
        assertEquals("", Widget.pied(null, utc))
        assertEquals("", Widget.pied(DonneesWidget(une, 1, 0), utc))
        assertEquals("à 14:05", Widget.pied(DonneesWidget(une, 1, h), utc))
        assertEquals("+1 autre · à 14:05", Widget.pied(DonneesWidget(une, 2, h), utc))
        assertEquals("+3 autres · à 14:05", Widget.pied(DonneesWidget(une, 4, h), utc))
    }

    @Test
    fun encoderDecoder() {
        val d = DonneesWidget(listOf(LigneWidget("a", "prêt", 10, 20, "lib"), LigneWidget("b", "arrêté")), 3, 42)
        assertEquals(d, Widget.decoder(Widget.encoder(d)))
        assertNull(Widget.decoder(null))
        assertNull(Widget.decoder("pas du json"))
        assertEquals(DonneesWidget(total = 2), Widget.decoder("""{"total":2,"inconnu":true}"""))
    }
}
