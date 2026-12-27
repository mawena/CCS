package com.mawena.ccs.reseau

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Réponse de `conversations.search_all` (phase 76) : conversations où les mots apparaissent, les
 * plus récentes d'abord. `partial` : la recherche s'est arrêtée avant la fin (trop de journaux).
 */
@Serializable
data class ResultatsRecherche(
    val results: List<ResultatRecherche> = emptyList(),
    val count: Int = 0,
    val partial: Boolean = false,
    val scanned: Int = 0,
)

/** Une conversation trouvée : de quoi l'ouvrir (`path`, `session_id`, `cwd`) et ses extraits. */
@Serializable
data class ResultatRecherche(
    @SerialName("session_id") val sessionId: String = "",
    val cwd: String = "",
    val title: String = "",
    val path: String = "",
    @SerialName("updated_at") val misAJour: Double = 0.0,
    val hits: List<Extrait> = emptyList(),
)

/**
 * Un message qui contient les mots. `marks` : passages à surligner, `[début, fin]` en points de
 * code (indices Python) dans `excerpt`. `at` : horodatage Unix du message, s'il est connu.
 */
@Serializable
data class Extrait(
    val role: String = "",
    val excerpt: String = "",
    val marks: List<List<Int>> = emptyList(),
    @SerialName("msg_id") val msgId: String = "",
    val at: Double? = null,
)

/** Un fichier trouvé par `machines.search` : par son nom (`line` absent) ou à une ligne. */
@Serializable
data class FichierTrouve(
    val root: String = "",
    val path: String = "",
    val name: String = "",
    val line: Int? = null,
    val excerpt: String = "",
    val marks: List<List<Int>> = emptyList(),
) {
    val chemin: String get() = "$root/$path"
}

/** Une tâche (`task`) ou un travail distant (`job`) dont le texte contient les mots. */
@Serializable
data class TacheTrouvee(
    val kind: String = "",
    val id: String = "",
    val title: String = "",
    val state: String? = null,
    val at: Double? = null,
    val cwd: String? = null,
    @SerialName("session_id") val sessionId: String? = null,
    val excerpt: String = "",
    val marks: List<List<Int>> = emptyList(),
)

/** Réponse de `machines.search` : ce qu'une machine a trouvé. */
@Serializable
data class ResultatsMachine(
    val conversations: List<ResultatRecherche> = emptyList(),
    val files: List<FichierTrouve> = emptyList(),
    val tasks: List<TacheTrouvee> = emptyList(),
    val partial: Map<String, Boolean> = emptyMap(),
) {
    /** Résultats du projet et de la période choisis (un fichier n'a pas de date : toujours gardé). */
    fun filtrer(projet: String?, periode: PeriodeRecherche, maintenant: Double = System.currentTimeMillis() / 1000.0): ResultatsMachine {
        val seuil = Recherche.depuis(periode, maintenant)
        return copy(
            conversations = Recherche.filtrer(conversations, periode, maintenant).filter { projet == null || it.cwd == projet },
            files = files.filter { projet == null || it.root == projet },
            tasks = tasks.filter { (projet == null || it.cwd == projet) && (seuil == null || (it.at ?: 0.0) >= seuil) },
        )
    }

    fun nombre(t: TypeResultat): Int = when (t) {
        TypeResultat.Tout -> TypeResultat.entries.drop(1).sumOf { nombre(it) }
        TypeResultat.Conversations -> conversations.size
        TypeResultat.Fichiers -> files.distinctBy { it.chemin }.size
        TypeResultat.Taches -> tasks.size
    }
}

/** Réponse de `machines.search_task` : le journal d'une tâche trouvée. */
@Serializable
data class DetailTache(
    val title: String = "",
    val cwd: String? = null,
    @SerialName("session_id") val sessionId: String? = null,
    val lines: List<String> = emptyList(),
)

enum class TypeResultat(val libelle: String) {
    Tout("Tout"), Conversations("Conversations"), Fichiers("Fichiers"), Taches("Tâches"),
}

/** Période du filtre par date, appliqué par l'appli sur `updated_at`. */
enum class PeriodeRecherche(val libelle: String) {
    Aujourdhui("Aujourd'hui"), Semaine("7 jours"), Mois("30 jours"), Tout("Tout"),
}

/** Logique de la recherche dans toutes les conversations, sans interface (testable). */
object Recherche {
    /** Longueur minimale (`MIN_QUERY` du serveur) et maximale (`search_all` refuse au-delà). */
    const val MIN = 2
    const val MAX = 200

    /** Horodatage Unix à partir duquel une conversation passe le filtre, `null` pour « Tout ». */
    fun depuis(p: PeriodeRecherche, maintenant: Double, zone: ZoneId = ZoneId.systemDefault()): Double? = when (p) {
        PeriodeRecherche.Aujourdhui ->
            LocalDate.ofInstant(Instant.ofEpochMilli((maintenant * 1000).toLong()), zone).atStartOfDay(zone).toEpochSecond().toDouble()
        PeriodeRecherche.Semaine -> maintenant - 7 * 86400
        PeriodeRecherche.Mois -> maintenant - 30 * 86400
        PeriodeRecherche.Tout -> null
    }

    /** Résultats mis à jour pendant la période choisie. */
    fun filtrer(
        r: List<ResultatRecherche>, p: PeriodeRecherche,
        maintenant: Double = System.currentTimeMillis() / 1000.0, zone: ZoneId = ZoneId.systemDefault(),
    ): List<ResultatRecherche> {
        val seuil = depuis(p, maintenant, zone) ?: return r
        return r.filter { it.misAJour >= seuil }
    }

    /**
     * Découpe `texte` en morceaux `(texte, surligné)` d'après les marques (comme `highlight` de
     * `search-all.js`). Les indices, en points de code, sont convertis en indices de `String` ; une
     * marque invalide (qui recule, vide ou qui dépasse) est ignorée.
     */
    fun morceaux(texte: String, marks: List<List<Int>>): List<Pair<String, Boolean>> {
        val points = texte.codePointCount(0, texte.length)
        val out = mutableListOf<Pair<String, Boolean>>()
        var at = 0
        for (m in marks) {
            if (m.size != 2) continue
            val (s, e) = m
            if (s < at || e <= s || e > points) continue
            if (s > at) out += texte.substring(indice(texte, at), indice(texte, s)) to false
            out += texte.substring(indice(texte, s), indice(texte, e)) to true
            at = e
        }
        if (at < points) out += texte.substring(indice(texte, at)) to false
        return out
    }

    private fun indice(texte: String, point: Int): Int = texte.offsetByCodePoints(0, point)

    /** « Vous » ou « Claude ». */
    fun role(r: String): String = if (r == "user") "Vous" else "Claude"

    /** État d'une tâche dit en clair (`STATES` de `search-all.js`). */
    fun etatTache(e: String?): String = when (e) {
        "queued", "waiting" -> "En attente"
        "running", "sending" -> "En cours"
        "scheduled" -> "Programmée"
        "done" -> "Finie"
        "failed" -> "Échouée"
        "cancelled" -> "Annulée"
        "stopped" -> "Arrêtée"
        else -> e.orEmpty()
    }

    /** « 3 messages trouvés dans 2 conversations », plus la mention d'une recherche partielle. */
    fun note(r: ResultatsRecherche, montres: List<ResultatRecherche> = r.results): String {
        val n = montres.sumOf { it.hits.size }
        val c = montres.size
        val base = "$n message${if (n > 1) "s" else ""} trouvé${if (n > 1) "s" else ""} dans $c conversation${if (c > 1) "s" else ""}"
        return if (r.partial) "$base · recherche arrêtée avant la fin (précisez les mots)" else base
    }

    /** Message quand rien n'est montré : requête trop courte ou aucun résultat. */
    fun vide(requete: String, r: ResultatsRecherche?): String = when {
        requete.trim().length < MIN -> "Tapez au moins deux lettres."
        r?.partial == true -> "Rien trouvé dans les conversations les plus récentes."
        else -> "Rien trouvé."
    }
}
