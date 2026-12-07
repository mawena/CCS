package com.mawena.ccs.reseau

import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.serialization.Serializable

/** Réponse de `share.create` (phase 78) : jeton, adresse publique et expiration (Unix). */
@Serializable
data class LienCree(val token: String = "", val url: String = "", val expires: Double = 0.0)

/** Un lien actif de `share.list`. */
@Serializable
data class LienPartage(
    val token: String = "",
    val conversation: String = "",
    val title: String = "",
    val created: Double = 0.0,
    val expires: Double = 0.0,
    val url: String = "",
)

/** Réponse de `share.list`. */
@Serializable
data class ListeLiens(val shares: List<LienPartage> = emptyList())

/** Réponse de `share.revoke`. */
@Serializable
data class LienRevoque(val revoked: Boolean = false)

/** Durées et libellés des liens de partage, sans interface (testables). */
object LiensPartage {
    /** Durées proposées, en heures (24 h par défaut). */
    val DUREES = listOf(1 to "1 h", 24 to "24 h", 168 to "7 jours")
    const val DUREE_DEFAUT = 24

    private val jour = DateTimeFormatter.ofPattern("d MMMM yyyy 'à' HH:mm", Locale.FRANCE)

    /** « Expire le 7 décembre 2026 à 14:05 » (heure locale). */
    fun expiration(ts: Double, zone: ZoneId = ZoneId.systemDefault()): String =
        "Expire le " + jour.format(Instant.ofEpochMilli((ts * 1000).toLong()).atZone(zone))

    /** Titre affiché d'un lien. */
    fun titre(l: LienPartage): String = l.title.ifBlank { "Sans titre" }

    /** Liens encore valides, celui qui expire le plus tôt en premier. */
    fun actifs(l: List<LienPartage>, maintenant: Double = System.currentTimeMillis() / 1000.0): List<LienPartage> =
        l.filter { it.expires <= 0 || it.expires > maintenant }.sortedBy { it.expires }
}
