package com.mawena.ccs.reseau

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelesCoutsTest {
    private val exemple = """{"days":2,"dates":["2026-12-06","2026-12-07"],"projects":["a","b","c"],
        "subscription":{"total":6.0,"by_project":{"a":4.0,"b":2.0},"by_day":{"2026-12-06":{"a":1.0},"2026-12-07":{"a":3.0,"b":2.0}},"responses":12,"unknown":false},
        "api":{"total":0.5,"by_project":{"c":0.5},"by_day":{"2026-12-07":{"c":0.5}},"responses":1,"unknown":true}}"""

    private fun lire(t: String) = CodecRpc.json.decodeFromString(CoutsParJour.serializer(), t)

    @Test
    fun decodageEtSeries() {
        val r = lire(exemple)
        assertEquals(listOf("2026-12-06", "2026-12-07"), r.dates)
        assertTrue(r.api.unknown)
        val g = Couts.graphique(r, CoteCouts.Abonnement)
        assertEquals(listOf("a", "b"), g.series.map { it.nom })
        assertEquals(Couts.COULEURS[0], g.series[0].couleur)
        assertEquals(4.0, g.series[0].total, 0.0)
        assertEquals(listOf(1.0, 0.0), g.jours[0].valeurs)
        assertEquals(5.0, g.jours[1].total, 0.0)
        assertEquals(5.0, g.pic, 0.0)
        val api = Couts.graphique(r, CoteCouts.Api)
        assertEquals(listOf("c"), api.series.map { it.nom })
        assertEquals(0.0, api.jours[0].total, 0.0)
        val vide = lire("""{"days":7,"dates":[],"projects":[]}""")
        assertTrue(Couts.graphique(vide, CoteCouts.Api).series.isEmpty())
        assertFalse(vide.subscription.unknown)
    }

    @Test
    fun regroupementAutres() {
        val noms = (1..8).map { "p$it" }
        val parProjet = noms.mapIndexed { i, p -> p to (10.0 - i) }.toMap()
        val r = CoutsParJour(
            dates = listOf("2026-12-07"), projects = noms + "zero",
            subscription = PartCouts(parProjet = parProjet + ("zero" to 0.0), parJour = mapOf("2026-12-07" to parProjet)),
        )
        val g = Couts.graphique(r, CoteCouts.Abonnement)
        assertEquals(listOf("p1", "p2", "p3", "p4", "p5", "Autres"), g.series.map { it.nom })
        assertEquals(Couts.AUTRES, g.series.last().couleur)
        assertEquals(5.0 + 4.0 + 3.0, g.series.last().total, 1e-9)
        assertEquals(5.0 + 4.0 + 3.0, g.jours[0].valeurs.last(), 1e-9)
        assertEquals(parProjet.values.sum(), g.jours[0].total, 1e-9)
    }

    @Test
    fun formats() {
        assertEquals("12,35 $", Couts.dollars(12.346))
        assertEquals("0,0042 $", Couts.dollars(0.0042))
        assertEquals("0,00 $", Couts.dollars(0.0))
        assertEquals("1 234,50 $", Couts.dollars(1234.5))
        assertEquals("07/12", Couts.jourCourt("2026-12-07"))
        val r = lire(exemple)
        assertEquals("dépenses réelles des fournisseurs passés par le proxy · 1 réponse · certains tarifs inconnus (comptés 0 $)", Couts.note(r.api, CoteCouts.Api))
        assertEquals("ce que l'abonnement aurait coûté au tarif de l'API · 12 réponses", Couts.note(r.subscription, CoteCouts.Abonnement))
    }
}
