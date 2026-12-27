package com.mawena.ccs.logique

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.hypot
import kotlin.random.Random

/** Mêmes cas que tests/test_garde.py de Jarvis : un écho simulé, et l'utilisateur qui coupe la parole. */
class GardeEchoTest {
    private class Bilan(val echo: Int, val passes: Int, val apres: Int)

    private fun bloc(n: Double) = ShortArray(Jarvis.BLOC) { n.toInt().toShort() }

    private fun jouer(part: Double, retard: Double, duree: Double, g: GardeEcho = GardeEcho(), t0: Double = 0.0, moi: (Double) -> Double = { 0.0 }): Bilan {
        val alea = Random(7)
        val voix = List((duree / .08).toInt()) { i ->
            val n = if (alea.nextDouble() < .2) 50.0 else 1500 + 5000 * alea.nextDouble()
            g.sortie(n, t0 + i * .08, t0 + (i + 1) * .08)
            n
        }
        var echo = 0; var passes = 0; var apres = 0
        for (i in 0 until ((duree + 2) / .08).toInt()) {
            val t = i * .08
            val e = (voix.getOrNull(Math.floor((t - retard) / .08).toInt()) ?: 0.0) * part
            val u = moi(t)
            val envoyes = g.filtrer(bloc(hypot(hypot(e, u), 30.0)), t0 + t).count { it[0] != 0.toShort() }
            if (u > 0) passes += envoyes else if (e > 40) echo += envoyes else if (t > duree + 1) apres += envoyes
        }
        return Bilan(echo, passes, apres)
    }

    @Test
    fun jamaisSaPropreVoix() {
        for ((part, retard) in listOf(.6 to .2, .3 to .5, 0.0 to .1)) {
            val b = jouer(part, retard, 20.0)
            assertEquals(0, b.echo)
            assertTrue(b.apres > 10)          // puis on écoute de nouveau
        }
    }

    @Test
    fun onPeutLuiCouperLaParole() {
        for ((part, fort) in listOf(.02 to 3000.0, .3 to 12000.0)) {
            val g = GardeEcho()
            jouer(part, .1, 5.0, g)
            assertTrue(jouer(part, .1, 10.0, g, 100.0) { if (it > 4 && it < 5) fort else 0.0 }.passes >= 12)
        }
    }

    @Test
    fun voixCoupeeEtNiveaux() {
        val g = GardeEcho()
        g.sortie(5000.0, 0.0, 10.0)
        g.couper(1.0)
        assertEquals(0.toShort(), g.filtrer(bloc(500.0), 1.2).single()[0])      // résonance
        assertEquals(500.toShort(), g.filtrer(bloc(500.0), 1.8).single()[0])
        assertEquals(1000.0, GardeEcho.niveau(byteArrayOf(0xE8.toByte(), 3, 0x18, 0xFC.toByte()), 0, 4), .01)
    }
}
