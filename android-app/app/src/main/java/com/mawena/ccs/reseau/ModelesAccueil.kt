package com.mawena.ccs.reseau

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlin.math.roundToInt

/** Une session du réseau, chat ou terminal (`jarvis.state`). */
@Serializable
data class SessionParc(
    val name: String = "",
    val kind: String = "",
    @SerialName("chat_id") val chatId: String? = null,
    @SerialName("session_id") val sessionId: String = "",
    val title: String = "",
    val project: String = "",
    val cwd: String = "",
    val state: String = "",
    @SerialName("state_label") val etat: String = "",
    val started: Double? = null,
    val machine: String? = null,
    @SerialName("machine_name") val nomMachine: String? = null,
    @SerialName("local_machine") val ici: Boolean = false,
    @SerialName("subagents_running") val sousAgents: Int = 0,
)

@Serializable
data class MachineParc(
    val id: String = "",
    val name: String? = null,
    val online: Boolean = false,
    val reachable: Boolean? = null,
    val cores: Int? = null,
    val load: Double? = null,
    @SerialName("mem_used") val memoire: Double? = null,
    @SerialName("mem_total") val memoireTotale: Double? = null,
)

@Serializable
data class ErreurParc(val machine: String = "", val message: String = "")

/** Réponse de `jarvis.state`. */
@Serializable
data class EtatParc(
    val machines: List<MachineParc> = emptyList(),
    val sessions: List<SessionParc> = emptyList(),
    val errors: List<ErreurParc> = emptyList(),
)

@Serializable
data class RendezVous(
    val titre: String = "", val debut: String = "", val lieu: String? = null,
    @SerialName("journee_entiere") val journee: Boolean = false,
)

@Serializable
data class RappelJour(val texte: String = "", val quand: String = "")

@Serializable
data class TexteMessage(val texte: String = "")

/** Courriel (`sujet`, `boite`) ou conversation du téléphone (`messages`), déjà triés par Jarvis. */
@Serializable
data class MessageALire(
    val par: String = "", val de: String = "", val sujet: String? = null, val boite: String? = null,
    val messages: List<TexteMessage> = emptyList(),
)

@Serializable
data class TravailNuit(val projet: String = "", val etat: String = "")

/** Brief de Jarvis (`jarvis.live {chemin: "accueil"}`) : à l'écran seulement, sans modèle. */
@Serializable
data class BriefAccueil(
    @SerialName("rendez_vous") val rendezVous: List<RendezVous> = emptyList(),
    val rappels: List<RappelJour> = emptyList(),
    @SerialName("non_lus") val nonLus: Int = 0,
    @SerialName("a_lire") val aLire: Int = 0,
    @SerialName("messages_a_lire") val messages: List<MessageALire> = emptyList(),
    val ecartes: Map<String, Int> = emptyMap(),
    @SerialName("sessions_terminees") val terminees: List<String> = emptyList(),
    val travaux: List<TravailNuit> = emptyList(),
    val erreurs: List<String> = emptyList(),
    @SerialName("pas_relie") val pasRelie: List<String> = emptyList(),
)

/** Logique de l'accueil, sans interface (mêmes règles que `accueil.js`). */
object Accueil {
    const val MAX_REPOS = 5
    private val RANG = mapOf("waiting" to 0, "working" to 1, "idle" to 2, "suspended" to 3, "stopped" to 4)

    data class Rangees(val montrees: List<SessionParc>, val reste: Int)
    data class Moment(val heure: String, val titre: String, val detail: String?)

    fun salut(heure: Int): String = if (heure >= 18 || heure < 4) "Bonsoir" else "Bonjour"

    /** Celles qui attendent, puis au travail, puis quelques-unes au repos (les plus récentes). */
    fun ranger(sessions: List<SessionParc>, max: Int = MAX_REPOS): Rangees {
        val tri = sessions.sortedWith(compareBy<SessionParc> { RANG[it.state] ?: 9 }.thenByDescending { it.started ?: 0.0 })
        val montrees = tri.filter { it.state == "waiting" || it.state == "working" } + tri.filter { it.state == "idle" }.take(max)
        return Rangees(montrees, tri.size - montrees.size)
    }

    fun phrase(parc: EtatParc?, brief: BriefAccueil?): String = buildList {
        parc?.let { p ->
            val n = p.sessions.count { it.state == "waiting" }
            val t = p.sessions.count { it.state == "working" }
            add(if (n > 0) "${pluriel(n, "session")} ${if (n > 1) "attendent" else "attend"} ta réponse" else "Aucune session ne t'attend")
            if (t > 0) add("$t au travail")
        }
        brief?.let { b -> if (b.aLire > 0) add("${pluriel(b.aLire, "message")} à lire") }
    }.joinToString(" · ")

    fun pluriel(n: Int, mot: String): String = "$n $mot${if (n > 1) "s" else ""}"

    private val ADRESSE = Regex("""^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$""")

    /** « Nom <adresse> » → le nom. */
    fun expediteur(de: String): String =
        ADRESSE.find(de)?.let { m -> m.groupValues[1].ifEmpty { m.groupValues[2] } } ?: de.ifEmpty { "Inconnu" }

    fun charge(m: MachineParc): String {
        if (!m.online) return "hors ligne"
        if (m.reachable == false) return "en ligne, sessions illisibles"
        val out = buildList {
            if (m.load != null && (m.cores ?: 0) > 0) add("processeur ${(m.load / m.cores!! * 100).roundToInt()} %")
            if (m.memoire != null && (m.memoireTotale ?: 0.0) > 0) add("mémoire ${(m.memoire / m.memoireTotale!! * 100).roundToInt()} %")
        }
        return out.joinToString(" · ").ifEmpty { "en ligne" }
    }

    /** Rendez-vous et rappels du jour, dans l'ordre ; les journées entières en tête. */
    fun journee(b: BriefAccueil): List<Moment> =
        (b.rendezVous.map { Moment(if (it.journee) "" else heure(it.debut), it.titre, it.lieu) } +
            b.rappels.map { Moment(heure(it.quand), it.texte, "Rappel") }).sortedBy { it.heure }

    private fun heure(date: String): String = date.drop(11).take(5)
}
