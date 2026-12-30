package com.mawena.ccs.logique

import com.mawena.ccs.reseau.NoeudTravail
import com.mawena.ccs.reseau.TravauxChat
import java.util.Locale

/** Fonctions pures du volet « Travaux » (mêmes règles que `chat-works.js` de la version web). */
object Travaux {
    /** Relecture du volet tant qu'il est ouvert. */
    const val RELECTURE_MS = 2000L

    /** Durée lisible : « 42 s », « 3 min 05 », « 1 h 02 » ; vide si inconnue. */
    fun duree(secondes: Double?): String {
        if (secondes == null || secondes.isNaN() || secondes.isInfinite()) return ""
        if (secondes < 60) return "${Math.round(maxOf(0.0, secondes))} s"
        val m = (secondes / 60).toInt()
        if (m < 60) return "$m min ${"%02d".format(Math.round(secondes % 60))}"
        return "${m / 60} h ${"%02d".format(m % 60)}"
    }

    fun duree(secondes: Int?): String = duree(secondes?.toDouble())

    /** Nombre de sous-agents de l'arbre (tous niveaux) et combien sont en cours. */
    fun compter(noeuds: List<NoeudTravail>): Pair<Int, Int> {
        var tous = 0
        var enCours = 0
        fun parcourir(l: List<NoeudTravail>) {
            for (n in l) {
                tous += 1
                if (n.state == "running") enCours += 1
                parcourir(n.children)
            }
        }
        parcourir(noeuds)
        return tous to enCours
    }

    fun etatNoeud(etat: String): String = when (etat) {
        "running" -> "en cours"; "done" -> "terminé"; "failed" -> "échoué"; "stopped" -> "arrêté"; else -> etat
    }

    fun etatChat(etat: String): String = when (etat) {
        "busy" -> "travaille"; "idle" -> "au repos"; "starting" -> "démarre"; "stopped" -> "arrêtée"
        "suspended" -> "en veille"; "permission" -> "attend ton accord"; else -> etat
    }

    fun moteur(t: TravauxChat): String = when (t.engine) { "codex" -> "Codex"; "direct" -> "IA locale"; else -> "Claude" }

    /** « terminé · 42 s · 3 étapes · de fond » : les faits non vides d'un nœud. */
    fun faitsNoeud(n: NoeudTravail): String = listOf(
        etatNoeud(n.state), duree(n.duration),
        if (n.steps > 0) "${n.steps} étape${if (n.steps > 1) "s" else ""}" else "",
        if (n.background) "de fond" else "",
    ).filter { it.isNotEmpty() }.joinToString(" · ")

    /** Type affiché à côté du nom : rien pour `general-purpose`. */
    fun typeAffiche(n: NoeudTravail): String = n.type.takeIf { it.isNotEmpty() && it != "general-purpose" } ?: ""

    /** Faits de la ligne racine : état, modèle, coût s'il est non nul, nombre de sous-agents. */
    fun faitsRacine(t: TravauxChat): String {
        val (tous, enCours) = compter(t.agents)
        val f = mutableListOf(etatChat(t.state), t.model.ifEmpty { moteur(t) })
        if (t.costUsd != 0.0) f += String.format(Locale.FRANCE, "%.2f", t.costUsd) + " $ depuis l'ouverture"
        f += if (tous == 0) "aucun sous-agent"
        else "$tous sous-agent${if (tous > 1) "s" else ""}${if (enCours > 0) ", $enCours en cours" else ""}"
        return f.joinToString(" · ")
    }

    /** Arbre aplati en lignes (nœud, profondeur) dans l'ordre d'affichage. */
    fun aplatir(noeuds: List<NoeudTravail>, profondeur: Int = 1): List<Pair<NoeudTravail, Int>> =
        noeuds.flatMap { listOf(it to profondeur) + aplatir(it.children, profondeur + 1) }
}
