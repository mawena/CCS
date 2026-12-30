package com.mawena.ccs.reseau

import com.mawena.ccs.donnees.Identifiants
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/** Une machine à montrer à côté de celle pilotée ; `absente` : raison de ne pas la joindre. */
data class MachineSuivie(val cible: Cible, val nom: String, val absente: String? = null)

/** Ce qu'on sait d'une machine : sessions ouvertes, projets et conversations (nuls : pas encore lus). */
data class VueMachine(
    val machine: MachineSuivie,
    val connectee: Boolean = false,
    val chats: List<ChatOuvert> = emptyList(),
    val liste: ListeProjets? = null,
    val erreur: String? = null,
) {
    val id: String get() = machine.cible.machine
    val nom: String get() = machine.nom
}

/**
 * Projets et sessions de toutes les autres machines à la fois, chacune par sa propre connexion
 * (`machines-pages.js` du web) : lente ou éteinte, une machine ne retient pas les autres. Les
 * connexions ne vivent que le temps de l'écran Sessions ([suivre] puis [fermer]) ; les dernières
 * données restent, pour un retour immédiat. [fabrique] crée un client fixé sur une cible.
 */
class ParcSessions(
    private val portee: CoroutineScope,
    private val fabrique: (Cible) -> CcsClient,
    private val identifiants: () -> Identifiants?,
    private val pasMs: Long = 20_000,
) {
    private class Lien(val client: CcsClient, val job: Job)

    private val liens = HashMap<Cible, Lien>()      // sous le verrou de l'objet
    private val _vues = MutableStateFlow<List<VueMachine>>(emptyList())
    val vues: StateFlow<List<VueMachine>> = _vues.asStateFlow()

    @Volatile private var recherche = ""

    /** Machines à montrer, dans cet ordre : ouvre les connexions qui manquent, ferme les autres. */
    @Synchronized
    fun suivre(machines: List<MachineSuivie>) {
        val ids = identifiants() ?: return
        val connues = _vues.value.associateBy { it.machine.cible }
        _vues.value = machines.map { m -> connues[m.cible]?.copy(machine = m) ?: VueMachine(m) }
        val voulues = machines.filter { it.absente == null }.map { it.cible }.toSet()
        (liens.keys - voulues).forEach { fermer(it) }
        for (c in voulues - liens.keys) {
            val client = fabrique(c)
            liens[c] = Lien(client, portee.launch { tenir(c, client) })
            client.demarrer(ids)
        }
    }

    private fun fermer(c: Cible) {
        val l = liens.remove(c) ?: return
        l.job.cancel()
        l.client.arreter()
        changer(c) { it.copy(connectee = false) }
    }

    /** Écran quitté : connexions fermées, dernières données gardées. */
    @Synchronized
    fun fermer() = liens.keys.toList().forEach { fermer(it) }

    /** Autre compte, déconnexion : tout est oublié. */
    @Synchronized
    fun vider() {
        fermer()
        recherche = ""
        _vues.value = emptyList()
    }

    fun chercher(texte: String) {
        if (texte == recherche) return
        recherche = texte
        relire()
    }

    /** Relit tout sur les machines connectées ; les autres réessaient tout de suite. */
    @Synchronized
    fun relire() {
        for ((c, l) in liens) {
            if (l.client.etat.value is EtatConnexion.Connecte) portee.launch { lireChats(c, l.client); lireProjets(c, l.client) }
            else l.client.reessayer()
        }
    }

    private fun changer(c: Cible, f: (VueMachine) -> VueMachine) =
        _vues.update { l -> l.map { if (it.machine.cible == c) f(it) else it } }

    private suspend fun tenir(c: Cible, client: CcsClient) = kotlinx.coroutines.coroutineScope {
        launch {
            client.evenements("chat.event").collect { d ->
                val id = d.texte("chat_id") ?: return@collect
                val ev = d["event"] as? JsonObject ?: return@collect
                if (ev.texte("type") != "StateChanged") return@collect
                val etat = ev.texte("state") ?: return@collect
                var connu = false
                changer(c) { v ->
                    connu = v.chats.any { it.chatId == id }
                    v.copy(chats = v.chats.map { if (it.chatId == id) it.copy(state = etat) else it })
                }
                if (!connu) launch { lireChats(c, client) }
            }
        }
        client.etat.collectLatest { e ->
            when (e) {
                EtatConnexion.Connecte -> {
                    changer(c) { it.copy(connectee = true, erreur = null) }
                    var tour = 0
                    while (true) {
                        lireChats(c, client)
                        if (tour++ % TOURS_PROJETS == 0) lireProjets(c, client)
                        delay(pasMs)
                    }
                }
                is EtatConnexion.HorsLigne -> changer(c) { it.copy(connectee = false, erreur = e.raison) }
                is EtatConnexion.Refuse -> changer(c) { it.copy(connectee = false, erreur = e.raison) }
                else -> changer(c) { it.copy(connectee = false) }
            }
        }
    }

    private suspend fun lireChats(c: Cible, client: CcsClient) {
        val r = essayer { client.appeler("chat.list", ListeChats.serializer()) } ?: return
        changer(c) { v -> v.copy(chats = r.chats.sortedWith(compareBy({ it.pinned <= 0 }, { it.pinned }))) }
    }

    private suspend fun lireProjets(c: Cible, client: CcsClient) {
        val q = recherche
        try {
            val r = client.appeler("projects.list", ListeProjets.serializer(), buildJsonObject { put("query", q) })
            if (q == recherche) changer(c) { it.copy(liste = r, erreur = null) }
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            if (q == recherche) changer(c) { it.copy(erreur = e.message ?: "Pas de réponse.") }
        }
    }

    private suspend fun <T> essayer(f: suspend () -> T): T? = try {
        f()
    } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
    } catch (_: Exception) {
        null       // la prochaine lecture réessaie
    }

    private fun JsonObject.texte(cle: String) = (this[cle] as? JsonPrimitive)?.contentOrNull

    companion object {
        /** Projets relus un tour sur trois (une minute), les sessions à chaque tour. */
        private const val TOURS_PROJETS = 3

        /** Toutes les machines sauf celle pilotée, le serveur d'abord s'il ne l'est pas. */
        fun machines(connues: List<Machine>, pilotee: Cible): List<MachineSuivie> = buildList {
            if (pilotee.machine.isNotEmpty()) add(MachineSuivie(Cible(pilotee.compte), CcsClient.CE_SERVEUR))
            connues.filter { !it.local && it.id.isNotEmpty() && it.id != pilotee.machine }.distinctBy { it.id }.forEach {
                add(MachineSuivie(Cible(pilotee.compte, it.id, it.partageePar != null), it.nom, Parc.absente(it)))
            }
        }
    }
}
