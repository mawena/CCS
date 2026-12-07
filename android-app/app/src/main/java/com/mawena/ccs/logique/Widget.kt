package com.mawena.ccs.logique

import com.mawena.ccs.reseau.ChatOuvert
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/** Une session telle que le widget l'affiche : nom du dossier, état dit en français, barres. */
@Serializable
data class LigneWidget(
    val titre: String,
    val etat: String,
    val tache: Int? = null,
    val global: Int? = null,
    val libelle: String = "",
) {
    /** Barres à montrer (rien sans `tache`, comme `progress.js` du web). */
    val aBarres: Boolean get() = tache != null
}

/**
 * Ce que l'écran d'accueil montre, gardé entre deux mises à jour : les sessions retenues, le
 * nombre total de sessions en cours et l'heure de la lecture (ms depuis l'époque).
 */
@Serializable
data class DonneesWidget(
    val lignes: List<LigneWidget> = emptyList(),
    val total: Int = 0,
    val misAJour: Long = 0,
)

/** Mise en forme des données du widget d'avancement (phase 71), sans Android pour les tests. */
object Widget {
    /** Sessions montrées au plus (la place d'un widget 4×3). */
    const val MAX = 4

    const val TITRE = "CCS · en cours"
    const val AUCUNE = "Aucune session en cours."
    const val OUVRE_CCS = "Ouvre CCS pour te connecter."

    private val json = Json { ignoreUnknownKeys = true }
    private val heure = DateTimeFormatter.ofPattern("HH:mm")

    /**
     * Lignes du widget depuis `chat.list` : d'abord les sessions qui ont un avancement, puis
     * celles qui attendent une réponse, travaillent, sont prêtes, enfin arrêtées (ordre du pont
     * gardé à égalité) ; [max] au plus.
     */
    fun depuis(chats: List<ChatOuvert>, maintenant: Long, max: Int = MAX): DonneesWidget {
        val lignes = chats
            .map { ligne(it) to EtatChat.de(it.state).ton }
            .sortedWith(compareBy({ if (it.first.aBarres) 0 else 1 }, { rang(it.second) }))
            .take(max.coerceAtLeast(0))
            .map { it.first }
        return DonneesWidget(lignes, chats.size, maintenant)
    }

    fun ligne(c: ChatOuvert): LigneWidget {
        val p = c.progress
        val tache = p?.tache
        return LigneWidget(
            titre = Format.base(c.cwd).ifEmpty { "(sans dossier)" },
            etat = EtatChat.de(c.state).libelle,
            tache = tache,
            global = p?.global,
            libelle = if (tache == null) "" else p?.libelle.orEmpty(),
        )
    }

    private fun rang(t: EtatChat.Ton): Int = when (t) {
        EtatChat.Ton.Attente -> 0
        EtatChat.Ton.Occupe -> 1
        EtatChat.Ton.Pret -> 2
        EtatChat.Ton.Arret -> 3
    }

    /** « Tâche 40 % », « Global 75 % » : même texte que l'appli et le web. */
    fun texteBarre(nom: String, valeur: Int): String = "$nom ${valeur.coerceIn(0, 100)} %"

    /** Ligne sous le titre d'une session : état, puis le libellé s'il y en a un. */
    fun sousTitre(l: LigneWidget): String = if (l.libelle.isEmpty()) l.etat else "${l.etat} · ${l.libelle}"

    /** Texte affiché à la place de la liste : pas connecté, ou rien en cours. */
    fun messageVide(d: DonneesWidget?): String? = when {
        d == null -> OUVRE_CCS
        d.lignes.isEmpty() -> AUCUNE
        else -> null
    }

    /** Pied : « +2 autres · à 14:05 » ; vide s'il n'y a jamais eu de lecture. */
    fun pied(d: DonneesWidget?, zone: ZoneId = ZoneId.systemDefault()): String {
        if (d == null || d.misAJour <= 0) return ""
        val autres = d.total - d.lignes.size
        val quand = "à " + heure.format(Instant.ofEpochMilli(d.misAJour).atZone(zone))
        return when {
            autres == 1 -> "+1 autre · $quand"
            autres > 1 -> "+$autres autres · $quand"
            else -> quand
        }
    }

    fun encoder(d: DonneesWidget): String = json.encodeToString(DonneesWidget.serializer(), d)

    /** Données gardées, ou null si rien n'est gardé ou si le texte est illisible. */
    fun decoder(texte: String?): DonneesWidget? =
        texte?.let { runCatching { json.decodeFromString(DonneesWidget.serializer(), it) }.getOrNull() }
}
