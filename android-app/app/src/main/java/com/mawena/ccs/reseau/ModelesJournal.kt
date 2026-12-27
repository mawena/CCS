package com.mawena.ccs.reseau

import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.serialization.Serializable

/** Une action du journal commun (`action_log.py`) : secrets masqués par le serveur à l'écriture. */
@Serializable
data class ActionJournal(
    val at: Double = 0.0,
    val type: String = "",
    val action: String = "",
    val result: String = "",
    val machine: String = "",
    val name: String? = null,
    val command: String? = null,
    val detail: String? = null,
)

/** Réponse de `machines.journal`. */
@Serializable
data class ReponseJournal(val entries: List<ActionJournal> = emptyList())

/** Logique de l'écran Journal, sans interface (mêmes règles que `journal.js`). */
object Journal {
    const val LIMITE = 300
    val TYPES = linkedMapOf(
        "compte" to "Bascule de compte", "synchro" to "Synchronisation", "root" to "Commande root",
        "coffre" to "Coffre", "tache" to "Tâche déléguée",
    )

    enum class Ton { Neutre, Attente, Echec }

    /** Couleur réservée aux états : échec ou refus, attente ; le reste neutre. */
    fun ton(resultat: String): Ton = when {
        resultat.startsWith("échec") || resultat.startsWith("refusé") -> Ton.Echec
        resultat.startsWith("en attente") || resultat.startsWith("arrêté") || resultat.startsWith("annulée") -> Ton.Attente
        else -> Ton.Neutre
    }

    fun titre(e: ActionJournal): String = listOfNotNull(e.action, e.name).filter { it.isNotBlank() }.joinToString(" · ")

    private val JOUR = DateTimeFormatter.ofPattern("EEEE d MMMM yyyy", Locale.FRENCH)
    private val HEURE = DateTimeFormatter.ofPattern("HH:mm", Locale.FRENCH)
    private fun date(at: Double, zone: ZoneId) = Instant.ofEpochMilli((at * 1000).toLong()).atZone(zone)
    fun heure(at: Double, zone: ZoneId = ZoneId.systemDefault()): String = date(at, zone).format(HEURE)

    /** Actions de toutes les machines, les plus récentes d'abord, rangées par jour. */
    fun parJour(
        reponses: Collection<List<ActionJournal>>, machine: String? = null, zone: ZoneId = ZoneId.systemDefault(),
    ): List<Pair<String, List<ActionJournal>>> = reponses.flatten()
        .filter { it.at > 0 && (machine == null || it.machine == machine) }
        .sortedByDescending { it.at }.take(LIMITE)
        .groupBy { date(it.at, zone).format(JOUR) }.toList()

    /** Machines présentes dans les réponses, pour le filtre. */
    fun machines(reponses: Collection<List<ActionJournal>>): List<String> =
        reponses.flatten().map { it.machine }.filter { it.isNotBlank() }.distinct().sorted()
}
