package com.mawena.ccs.reseau

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Modèles de chat (phase 75, `bridge_templates.py`) : un chat enregistré (message de départ, dossier,
 * machine, compte, options) qu'on relance d'un geste. Appelés « gabarits » ici pour ne pas les
 * confondre avec les modèles Claude ni avec `ModeleChat` de l'écran de chat.
 */
@Serializable
data class GabaritChat(
    val id: String = "",
    val name: String = "",
    val message: String = "",
    val cwd: String = "",
    val machine: String = "",
    val account: String = "",
    val options: OptionsGabarit = OptionsGabarit(),
)

/** Options du chat (les mêmes que `chat.open`) ; "" : valeur par défaut. */
@Serializable
data class OptionsGabarit(
    val model: String = "",
    val effort: String = "",
    val rights: String = "",
    val provider: String = "",
)

/** Réponse de `templates.list` (triée par nom par le serveur). */
@Serializable
data class ListeGabarits(val templates: List<GabaritChat> = emptyList())

/**
 * Réponse de `templates.start` : le chat ouvert. `machine` vaut "" (et `local` vrai) quand le chat
 * tourne sur le serveur ; sinon l'id de la machine du réseau à piloter pour l'afficher.
 */
@Serializable
data class GabaritLance(
    @SerialName("chat_id") val chatId: String = "",
    val cwd: String = "",
    val project: String? = null,
    val machine: String = "",
    val local: Boolean = true,
    val sent: Boolean = false,
)

/** Libellés des modèles de chat, sans interface (testables). */
object Gabarits {
    /** Résumé sur une ligne (comme `summary` de `chat-templates.js`) : dossier · machine · compte · modèle. */
    fun resume(t: GabaritChat): String =
        listOf(t.cwd, t.machine, t.account, t.options.model).filter { it.isNotBlank() }.joinToString(" · ")

    /** Le chat est-il sur une autre machine (à piloter avant de l'ouvrir) ? */
    fun distant(r: GabaritLance): Boolean = !r.local && r.machine.isNotBlank()

    /** Machine où ouvrir le chat : "" (ce serveur) quand il tourne en local. */
    fun cible(r: GabaritLance): String = if (distant(r)) r.machine else ""

    /** Avis après le lancement. */
    fun avis(nom: String, r: GabaritLance): String =
        if (r.sent) "« $nom » lancé, message envoyé." else "« $nom » lancé."
}
