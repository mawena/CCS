package com.mawena.ccs.logique

import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Jarvis ne doit pas s'entendre parler. L'annulation d'écho du téléphone laisse passer des restes,
 * voire tout. Pendant qu'il parle, et juste après, le micro n'est transmis que si le son dépasse
 * nettement l'écho attendu : on peut lui couper la parole. L'écho attendu (part de sa voix qui
 * revient dans le micro) s'apprend sur l'appareil. Même règle que `web/garde.js` de Jarvis.
 * Appelée par le fil du micro et celui de la voix. Heures en secondes, sur une même horloge.
 */
class GardeEcho {
    private class Dehors(val niveau: Double, val debut: Double, var fin: Double)

    private var dehors = ArrayList<Dehors>()
    private var part = 0.0
    private var appris = 0
    private var suite = 0
    private var ouverte = false
    private val retenus = ArrayDeque<ShortArray>()

    /** Voix de Jarvis entendue de [debut] à [fin]. */
    @Synchronized
    fun sortie(niveau: Double, debut: Double, fin: Double) {
        dehors += Dehors(niveau, debut, fin)
    }

    /** Voix coupée : ce qui n'a pas été joué ne reviendra pas. */
    @Synchronized
    fun couper(t: Double) {
        dehors.removeAll { it.debut > t }
        for (d in dehors) d.fin = min(d.fin, t)
    }

    /** Blocs à transmettre pour ce bloc du micro : lui-même, du silence, ou lui et le début retenu. */
    @Synchronized
    fun filtrer(bloc: ShortArray, t: Double): List<ShortArray> {
        dehors.removeAll { it.fin + TRAINE <= t }
        val entendus = dehors.filter { it.debut <= t }
        if (entendus.isEmpty()) {
            suite = 0
            ouverte = false
            retenus.clear()
            return listOf(bloc)
        }
        val fort = entendus.maxOf { it.niveau }
        val niveau = niveau(bloc)
        val sur = appris >= APPRENTISSAGE
        suite = if (sur && niveau > max(PLANCHER, part * fort * MARGE)) suite + 1 else 0
        if (fort > 200) {
            val r = niveau / fort
            // après l'apprentissage, la part monte lentement : une phrase dite pendant la sienne ne la fausse pas
            part = if (sur) max(part * 0.99, min(r, part * 1.02 + 1e-4)) else max(part, r)
            appris++
        }
        if (ouverte) return listOf(bloc)
        if (suite >= BLOCS) {
            ouverte = true
            return (retenus + bloc).also { retenus.clear() }
        }
        retenus.addLast(bloc)
        if (retenus.size > BLOCS + 1) retenus.removeFirst()
        return listOf(ShortArray(bloc.size))
    }

    companion object {
        /** Retard du haut-parleur (Bluetooth compris) et résonance de la pièce. */
        const val TRAINE = 0.7
        /** 12 dB au-dessus de l'écho attendu. */
        private const val MARGE = 4.0
        /** Au casque l'écho est nul : un souffle ne suffit pas. */
        private const val PLANCHER = 700.0
        /** 240 ms de suite. */
        private const val BLOCS = 3
        /** Blocs entendus avant de croire ce qu'on a appris. */
        private const val APPRENTISSAGE = 12

        fun niveau(pcm: ShortArray): Double {
            var s = 0.0
            for (v in pcm) s += v.toDouble() * v
            return sqrt(s / max(1, pcm.size))
        }

        /** Son en PCM 16 bits petit-boutiste, de [i] sur [n] octets. */
        fun niveau(pcm: ByteArray, i: Int, n: Int): Double {
            var s = 0.0
            for (k in i until i + n - 1 step 2) {
                val v = ((pcm[k + 1].toInt() shl 8) or (pcm[k].toInt() and 0xFF)).toDouble()
                s += v * v
            }
            return sqrt(s / max(1, n / 2))
        }
    }
}
