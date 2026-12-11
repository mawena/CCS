package com.mawena.ccs.reseau

import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * État de la chaîne de secours (`fallback.state`, `fallback.set`, `fallback.clear`, `fallback.key`,
 * `fallback.reset`) : les fournisseurs essayés dans l'ordre quand tous les comptes Claude sont pleins.
 * `recommended` : l'ordre recommandé de la chaîne (noms), rétabli par `fallback.reset`.
 */
@Serializable
data class EtatSecours(
    val enabled: Boolean = false,
    val chain: List<MaillonSecours> = emptyList(),
    val choices: List<ChoixSecours> = emptyList(),
    val recommended: List<String> = emptyList(),
)

/**
 * Un maillon de la chaîne. `link` est l'entrée de la chaîne (renvoyée à `fallback.set`), `name` le
 * fournisseur résolu (utilisé par `fallback.clear` et `fallback.key`). `state` : `pret`, `epuise`
 * (jusqu'à `until`, horodatage Unix) ou `sans_cle`. `key_url` : page où créer la clé du fournisseur.
 */
@Serializable
data class MaillonSecours(
    val link: String = "",
    val name: String = "",
    val label: String = "",
    val free: Boolean = false,
    val state: String = "",
    val until: Double? = null,
    @SerialName("key_url") val keyUrl: String? = null,
)

/** Fournisseur qu'on peut ajouter à la chaîne ; `key_url` : page où créer sa clé. */
@Serializable
data class ChoixSecours(
    val name: String = "",
    val label: String = "",
    val free: Boolean = false,
    @SerialName("key_url") val keyUrl: String? = null,
)

/** Libellés et réordonnancement de la chaîne de secours, sans interface (testables). */
object Secours {
    private val heure = DateTimeFormatter.ofPattern("HH:mm")

    /** « prêt », « épuisé jusqu'à HH:MM » (heure locale) ou « sans clé ». */
    fun etat(m: MaillonSecours, zone: ZoneId = ZoneId.systemDefault()): String = when (m.state) {
        "pret" -> "prêt"
        "sans_cle" -> "sans clé"
        "epuise" -> m.until?.let {
            "épuisé jusqu'à " + heure.format(Instant.ofEpochMilli((it * 1000).toLong()).atZone(zone))
        } ?: "épuisé"
        else -> m.state
    }

    /** « gratuit » ou « facturé ». */
    fun cout(gratuit: Boolean): String = if (gratuit) "gratuit" else "facturé"

    /** Badge du chat qui tourne sur un secours (`fallback` de l'état du chat), vide sinon. */
    fun badge(nom: String?, gratuit: Boolean): String =
        if (nom.isNullOrBlank()) "" else "Secours : $nom (${cout(gratuit)})"

    /** Entrées de la chaîne, dans l'ordre (ce qu'attend `fallback.set`). */
    fun liens(e: EtatSecours): List<String> = e.chain.map { it.link }

    /** La chaîne avec l'entrée `i` déplacée de `pas` (-1 : monter, +1 : descendre) ; inchangée au bord. */
    fun deplacer(liens: List<String>, i: Int, pas: Int): List<String> {
        val j = i + pas
        if (i !in liens.indices || j !in liens.indices) return liens
        return liens.toMutableList().apply { this[i] = this[j].also { this[j] = this[i] } }
    }

    /** La chaîne sans l'entrée `i`. */
    fun retirer(liens: List<String>, i: Int): List<String> =
        if (i in liens.indices) liens.filterIndexed { k, _ -> k != i } else liens

    /** Vrai si la chaîne n'est pas dans l'ordre recommandé (connu et non vide). */
    fun horsOrdreRecommande(e: EtatSecours): Boolean =
        e.recommended.isNotEmpty() && liens(e) != e.recommended

    /** Choix pas encore présents dans la chaîne. */
    fun ajoutables(e: EtatSecours): List<ChoixSecours> {
        val pris = e.chain.flatMap { listOf(it.link, it.name) }.toSet()
        return e.choices.filter { it.name !in pris }
    }
}
