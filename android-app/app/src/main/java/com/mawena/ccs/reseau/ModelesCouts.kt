package com.mawena.ccs.reseau

import java.util.Locale
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Réponse de `costs.by_project_day` (phase 77). `dates` va du plus ancien au plus récent (ISO),
 * `projects` du plus cher au moins cher (les deux parts réunies).
 */
@Serializable
data class CoutsParJour(
    val days: Int = 0,
    val dates: List<String> = emptyList(),
    val projects: List<String> = emptyList(),
    val subscription: PartCouts = PartCouts(),
    val api: PartCouts = PartCouts(),
) {
    fun part(c: CoteCouts): PartCouts = if (c == CoteCouts.Abonnement) subscription else api
}

/** Une part : total, par projet, par jour puis projet ; `unknown` : des tarifs inconnus (0 $). */
@Serializable
data class PartCouts(
    val total: Double = 0.0,
    @SerialName("by_project") val parProjet: Map<String, Double> = emptyMap(),
    @SerialName("by_day") val parJour: Map<String, Map<String, Double>> = emptyMap(),
    val responses: Int = 0,
    val unknown: Boolean = false,
)

/** Abonnement (équivalent API) ou API réelle, avec les libellés de `analysis-costs.js`. */
enum class CoteCouts(val libelle: String, val explication: String) {
    Abonnement("Abonnement (équiv. API)", "ce que l'abonnement aurait coûté au tarif de l'API"),
    Api("API", "dépenses réelles des fournisseurs passés par le proxy"),
}

/** Une série du graphique : projet (ou « Autres »), sa couleur (ARGB) et son total. */
data class SerieCouts(val nom: String, val couleur: Long, val total: Double)

/** Un jour du graphique : valeur de chaque série (dans l'ordre des séries) et total. */
data class JourCouts(val date: String, val valeurs: List<Double>, val total: Double)

/** Graphique prêt à dessiner. */
data class GraphiqueCouts(val series: List<SerieCouts>, val jours: List<JourCouts>) {
    val pic: Double get() = jours.maxOfOrNull { it.total } ?: 0.0
}

/** Agrégation et format du graphique des coûts, sans interface (testables). */
object Couts {
    /** Couleurs des projets (`COLORS`) et des « Autres » (`OTHER`) de la version web. */
    val COULEURS = listOf(0xFF3584E4, 0xFFE66100, 0xFF2EC27E, 0xFF9141AC, 0xFFE5A50A, 0xFFC01C28)
    const val AUTRES = 0xFF9A9996
    const val NOM_AUTRES = "Autres"

    /**
     * Séries d'une part (`series` de `analysis-costs.js`) : les projets qui ont coûté quelque chose,
     * dans l'ordre de `projects` ; au-delà de six, les cinq premiers puis « Autres ».
     */
    fun graphique(r: CoutsParJour, cote: CoteCouts): GraphiqueCouts {
        val part = r.part(cote)
        val noms = r.projects.filter { (part.parProjet[it] ?: 0.0) > 0 }
        val montres = if (noms.size > COULEURS.size) noms.take(COULEURS.size - 1) else noms
        val reste = noms.drop(montres.size)
        val cles = montres + if (reste.isNotEmpty()) listOf(NOM_AUTRES) else emptyList()
        val series = cles.mapIndexed { i, k ->
            val total = if (k == NOM_AUTRES && reste.isNotEmpty()) reste.sumOf { part.parProjet[it] ?: 0.0 } else part.parProjet[k] ?: 0.0
            SerieCouts(k, if (i < montres.size) COULEURS[i] else AUTRES, total)
        }
        val jours = r.dates.map { d ->
            val valeurs = DoubleArray(cles.size)
            for ((p, v) in part.parJour[d].orEmpty()) {
                val i = montres.indexOf(p).takeIf { it >= 0 } ?: if (reste.isNotEmpty()) cles.size - 1 else -1
                if (i >= 0) valeurs[i] += v
            }
            JourCouts(d, valeurs.toList(), valeurs.sum())
        }
        return GraphiqueCouts(series, jours)
    }

    /** « 12,34 $ », « 0,0042 $ » sous un centime, « 1 234,50 $ » (`dollars` de la version web). */
    fun dollars(v: Double): String {
        val chiffres = if (v > 0 && v < 0.01) 4 else 2
        val brut = String.format(Locale.ROOT, "%.${chiffres}f", v)
        val signe = if (brut.startsWith("-")) "-" else ""
        val (entier, decimales) = brut.removePrefix("-").split('.').let { it[0] to it.getOrElse(1) { "" } }
        val groupe = entier.reversed().chunked(3).joinToString(" ").reversed()
        return "$signe$groupe,$decimales $"
    }

    /** Note sous le graphique : explication, réponses, tarifs inconnus. */
    fun note(part: PartCouts, cote: CoteCouts): String = buildString {
        append(cote.explication)
        if (part.responses > 0) append(" · ${part.responses} réponse${if (part.responses > 1) "s" else ""}")
        if (part.unknown) append(" · certains tarifs inconnus (comptés 0 $)")
    }

    /** « 07/12 » pour l'axe des jours. */
    fun jourCourt(iso: String): String {
        val p = iso.split('-')
        return if (p.size == 3) "${p[2]}/${p[1]}" else iso
    }
}
