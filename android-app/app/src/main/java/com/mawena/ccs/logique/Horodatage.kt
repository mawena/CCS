package com.mawena.ccs.logique

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/**
 * Heure sous une bulle du chat (`timeLabel` de `web/chat-message.js`) : « 14:05 » aujourd'hui,
 * « hier 14:05 », « 12 déc. 14:05 » avant, avec l'année si ce n'est pas l'année en cours. 24 h, français.
 */
object Horodatage {
    private val MOIS = listOf("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")

    /** `ts` : secondes depuis 1970 (peut être fractionnaire). `maintenantMs` et `zone` sont injectés pour les tests. */
    fun libelle(ts: Double, maintenantMs: Long, zone: ZoneId = ZoneId.systemDefault()): String {
        if (ts <= 0.0 || ts.isNaN() || ts.isInfinite()) return ""
        val t = Instant.ofEpochMilli((ts * 1000).toLong()).atZone(zone)
        val jour = t.toLocalDate()
        val aujourdhui: LocalDate = Instant.ofEpochMilli(maintenantMs).atZone(zone).toLocalDate()
        val heure = "%02d:%02d".format(t.hour, t.minute)
        return when {
            jour == aujourdhui -> heure
            jour == aujourdhui.minusDays(1) -> "hier $heure"
            jour.year == aujourdhui.year -> "${jour.dayOfMonth} ${MOIS[jour.monthValue - 1]} $heure"
            else -> "${jour.dayOfMonth} ${MOIS[jour.monthValue - 1]} ${jour.year} $heure"
        }
    }
}
