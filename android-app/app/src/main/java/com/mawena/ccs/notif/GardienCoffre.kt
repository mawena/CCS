package com.mawena.ccs.notif

import com.mawena.ccs.logique.CoffreFort
import com.mawena.ccs.logique.EntreeCoffre
import com.mawena.ccs.logique.EtatCoffreFort
import com.mawena.ccs.logique.EvCoffre
import com.mawena.ccs.logique.LigneJournalCoffre
import com.mawena.ccs.logique.SuiviCoffreFort
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.EtatConnexion
import com.mawena.ccs.reseau.RpcException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import java.util.concurrent.atomic.AtomicInteger

/** Ce que l'écran du coffre et la feuille de demande affichent. Aucun secret. */
data class EtatGardienCoffre(
    val suivi: SuiviCoffreFort = SuiviCoffreFort(),
    val entrees: List<EntreeCoffre> = emptyList(),
    val journal: List<LigneJournalCoffre> = emptyList(),
    /** Listes lues au moins une fois depuis la dernière ouverture. */
    val listesLues: Boolean = false,
    val erreurEtat: String? = null,
    val erreurListes: String? = null,
    val chargement: Boolean = false,
    /** Ouverture depuis la feuille de demande en cours. */
    val envoi: Boolean = false,
    /** Erreur de la feuille de demande, et l'id de la demande qu'elle concerne. */
    val erreurEnvoi: String? = null,
    val idErreur: String? = null,
) {
    /** Erreur à montrer dans la feuille de la demande en cours. */
    val erreurDemande: String? get() = if (idErreur != null && idErreur == suivi.demande?.id) erreurEnvoi else null
}

/**
 * Coffre-fort de la machine pilotée (phase 89) : suit `coffre.*` pendant toute la vie de l'appli,
 * relit `coffre.status` à chaque connexion, lit entrées et journal quand l'écran est visible.
 *
 * Les secrets (mot de passe maître, valeurs) ne font que passer par les paramètres des appels :
 * jamais gardés dans l'état, jamais écrits dans un journal, jamais envoyés hors connexion.
 */
class GardienCoffre(private val client: CcsClient, private val portee: CoroutineScope) {
    private val _etat = MutableStateFlow(EtatGardienCoffre())
    val etat: StateFlow<EtatGardienCoffre> = _etat.asStateFlow()

    private val _avis = MutableSharedFlow<String>(extraBufferCapacity = 4)
    /** Avis discrets (coffre ouvert, fermé, entrée ajoutée…), montrés par la fenêtre du coffre. */
    val avis: SharedFlow<String> = _avis.asSharedFlow()

    /** L'écran du coffre est visible : entrées et journal tenus à jour. */
    @Volatile private var visible = false
    /** Écarte les réponses arrivées après un changement de machine. */
    private val generation = AtomicInteger(0)
    private var minuteur: Job? = null

    init {
        for (nom in EvCoffre.noms) {
            portee.launch {
                client.evenements(nom).collect { j ->
                    EvCoffre.lire(nom, j, maintenant())?.let { recu(it) }
                }
            }
        }
        portee.launch { client.etat.collect { if (it is EtatConnexion.Connecte) rafraichir() } }
        // autre machine pilotée : rien de l'ancienne ne vaut plus
        portee.launch { client.machine.drop(1).collect { vider() } }
    }

    private fun maintenant() = System.currentTimeMillis()

    private fun dire(t: String) { _avis.tryEmit(t) }

    private fun recu(ev: EvCoffre) {
        var avis: String? = null
        _etat.update { e ->
            val (s, a) = e.suivi.recevoir(ev, maintenant())
            avis = a
            val n = e.copy(suivi = s)
            if (ev is EvCoffre.Ferme) n.sansListes() else n
        }
        avis?.let(::dire)
        if ((ev is EvCoffre.Ouvert || ev is EvCoffre.OuvertPermanent || ev is EvCoffre.Change || ev is EvCoffre.Utilise) && visible) {
            portee.launch { lireListes() }
        }
        armer()
    }

    /** Appelé par l'écran du coffre à l'entrée et à la sortie. */
    fun montrer(oui: Boolean) {
        visible = oui
        if (oui) portee.launch { rafraichir() }
    }

    /** `coffre.status`, puis entrées et journal si l'écran est visible et le coffre ouvert. */
    suspend fun rafraichir() {
        lireEtat()
        val s = _etat.value.suivi
        if (visible && s.ouvert) lireListes()
    }

    private suspend fun lireEtat() {
        if (client.etat.value !is EtatConnexion.Connecte) return
        val g = generation.get()
        try {
            val r = client.appeler("coffre.status", JsonObject(emptyMap()), DELAI_MS) as? JsonObject ?: return
            if (g != generation.get()) return
            val e = EtatCoffreFort.lire(r)
            _etat.update {
                val n = it.copy(erreurEtat = null, suivi = it.suivi.etat(e, maintenant(), it.envoi))
                if (n.suivi.ouvert) n else n.sansListes()
            }
        } catch (e: RpcException) {
            if (g == generation.get()) _etat.update { it.copy(erreurEtat = CoffreFort.texteErreur(e.code, e.message)) }
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            if (g == generation.get()) _etat.update { it.copy(erreurEtat = e.message ?: "Action impossible.") }
        }
        armer()
    }

    private suspend fun lireListes() {
        if (client.etat.value !is EtatConnexion.Connecte) return
        val g = generation.get()
        _etat.update { it.copy(chargement = true) }
        try {
            val l = EntreeCoffre.lireListe(client.appeler("coffre.lister", JsonObject(emptyMap()), DELAI_MS))
            if (g != generation.get()) return
            if (l == null) {
                _etat.update { it.copy(suivi = it.suivi.fermer()).sansListes() }
                return
            }
            val j = LigneJournalCoffre.lireJournal(
                client.appeler("coffre.journal", buildJsonObject { put("limite", LIMITE_JOURNAL) }, DELAI_MS),
            )
            if (g != generation.get()) return
            _etat.update { it.copy(entrees = l, journal = j, listesLues = true, erreurListes = null, chargement = false) }
        } catch (e: RpcException) {
            if (g != generation.get()) return
            if (e.code == "ferme") _etat.update { it.copy(suivi = it.suivi.fermer()).sansListes() }
            else _etat.update { it.copy(erreurListes = CoffreFort.texteErreur(e.code, e.message), chargement = false) }
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            if (g == generation.get()) _etat.update { it.copy(erreurListes = e.message ?: "Action impossible.", chargement = false) }
        }
    }

    // ---- actions (chacune rend le message d'erreur à montrer, ou null si réussie) ----

    /** Crée le coffre (`coffre.creer`), qui reste ouvert. */
    suspend fun creer(maitre: String, confirmation: String): String? {
        CoffreFort.verifierMaitre(maitre, confirmation)?.let { return CoffreFort.texteErreur(it) }
        return action("Coffre créé et ouvert.") {
            appelSecret("coffre.creer", buildJsonObject { put("maitre", maitre) }, DELAI_LONG_MS)
        }
    }

    /** Ouvre le coffre depuis l'écran (`coffre.ouvrir` sans demande). */
    suspend fun ouvrir(maitre: String): String? {
        if (maitre.isEmpty()) return "Saisis le mot de passe maître."
        return action("Coffre ouvert.") {
            appelSecret("coffre.ouvrir", buildJsonObject { put("maitre", maitre) }, DELAI_LONG_MS)
        }
    }

    /** Ouvre le coffre pour la demande en cours ; l'erreur s'affiche dans la feuille. */
    suspend fun ouvrirDemande(maitre: String) {
        val d = _etat.value.suivi.demande ?: return
        if (d.nom != null) return
        if (maitre.isEmpty()) {
            _etat.update { it.copy(erreurEnvoi = "Saisis le mot de passe maître.", idErreur = d.id) }
            return
        }
        repondre(d.id, "coffre.ouvrir", buildJsonObject { put("maitre", maitre); put("id", d.id) }, "Coffre ouvert.")
    }

    /** Donne la valeur d'une entrée absente ; le champ a déjà été vidé. */
    suspend fun fournir(valeur: String, identifiant: String) {
        val d = _etat.value.suivi.demande ?: return
        if (d.nom == null || valeur.isEmpty()) return
        val params = buildJsonObject {
            put("id", d.id)
            put("valeur", valeur)
            identifiant.trim().takeIf { it.isNotEmpty() }?.let { put("identifiant", it) }
        }
        repondre(d.id, "coffre.fournir", params, "Rangé dans le coffre.")
    }

    private suspend fun repondre(id: String, methode: String, params: JsonObject, reussite: String) {
        _etat.update { it.copy(envoi = true, erreurEnvoi = null, idErreur = null) }
        try {
            val r = appelSecret(methode, params, DELAI_LONG_MS)
            val err = erreurDe(r)
            if (err == null) {
                _etat.update { it.copy(envoi = false, suivi = it.suivi.retirer(id)) }
                dire(reussite)
                rafraichir()
            } else noterErreur(id, CoffreFort.texteErreur(err))
        } catch (e: RpcException) {
            if (e.code == "introuvable") {
                _etat.update { it.copy(envoi = false, suivi = it.suivi.retirer(id)) }
                dire(CoffreFort.texteErreur(e.code))
            } else noterErreur(id, CoffreFort.texteErreur(e.code, e.message))
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) { _etat.update { it.copy(envoi = false) }; throw e }
            noterErreur(id, e.message ?: "Action impossible.")
        }
        armer()
    }

    private fun noterErreur(id: String, msg: String) {
        _etat.update { it.copy(envoi = false, erreurEnvoi = msg, idErreur = id) }
    }

    /** Refuse la demande : la feuille se ferme tout de suite, le pont est prévenu ensuite. */
    suspend fun refuser(id: String) {
        _etat.update { it.copy(suivi = it.suivi.retirer(id), erreurEnvoi = null, idErreur = null) }
        armer()
        runCatching { client.appeler("coffre.refuser", buildJsonObject { put("id", id) }, DELAI_MS) }
    }

    /** Active ou retire le mode permanent (coffre ouvert). */
    suspend fun permanent(actif: Boolean): String? =
        action(if (actif) "Coffre gardé ouvert en permanence." else "Mode permanent retiré.") {
            client.appeler("coffre.permanent", buildJsonObject { put("actif", actif) }, DELAI_LONG_MS)
        }

    suspend fun fermer(): String? = action("Coffre fermé.") {
        client.appeler("coffre.fermer", JsonObject(emptyMap()), DELAI_MS).also {
            _etat.update { e -> e.copy(suivi = e.suivi.fermer()).sansListes() }
        }
    }

    /** Ajoute une entrée ; identifiant et note facultatifs. */
    suspend fun ajouter(nom: String, type: String, identifiant: String, valeur: String, note: String): String? {
        val n = nom.trim()
        if (!CoffreFort.nomValide(n)) return CoffreFort.texteErreur("nom")
        if (valeur.isEmpty()) return "Saisis la valeur."
        return action("Entrée ajoutée.") {
            appelSecret("coffre.ajouter", buildJsonObject {
                put("nom", n)
                put("type", type)
                put("valeur", valeur)
                identifiant.trim().takeIf { it.isNotEmpty() }?.let { put("identifiant", it) }
                note.trim().takeIf { it.isNotEmpty() }?.let { put("note", it) }
            }, DELAI_AJOUT_MS)
        }
    }

    suspend fun supprimer(nom: String): String? = action("Entrée supprimée.") {
        client.appeler("coffre.supprimer", buildJsonObject { put("nom", nom) }, DELAI_MS)
    }

    /** Valeur d'une entrée (à garder seulement dans l'état de la vue), ou null avec un avis. */
    suspend fun reveler(nom: String): String? {
        return try {
            val r = appelSecret("coffre.reveler", buildJsonObject { put("nom", nom) }, DELAI_MS)
            erreurDe(r)?.let { dire(CoffreFort.texteErreur(it)); return null }
            ((r as? JsonObject)?.get("valeur") as? JsonPrimitive)?.contentOrNull
        } catch (e: RpcException) {
            dire(CoffreFort.texteErreur(e.code, e.message))
            if (e.code == "ferme") _etat.update { it.copy(suivi = it.suivi.fermer()).sansListes() }
            null
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            dire(e.message ?: "Action impossible.")
            null
        }
    }

    suspend fun changer(ancien: String, nouveau: String, confirmation: String): String? {
        if (ancien.isEmpty()) return "Saisis le mot de passe maître actuel."
        CoffreFort.verifierMaitre(nouveau, confirmation)?.let { return CoffreFort.texteErreur(it) }
        return action("Mot de passe maître changé.") {
            appelSecret("coffre.changer", buildJsonObject { put("ancien", ancien); put("nouveau", nouveau) }, DELAI_CHANGER_MS)
        }
    }

    /** Lance un appel ; succès → avis et relecture ; rend le texte d'erreur sinon. */
    private suspend fun action(reussite: String, appel: suspend () -> JsonElement): String? {
        return try {
            val r = appel()
            erreurDe(r)?.let { return CoffreFort.texteErreur(it) }
            dire(reussite)
            rafraichir()
            null
        } catch (e: RpcException) {
            if (e.code == "ferme") _etat.update { it.copy(suivi = it.suivi.fermer()).sansListes() }
            CoffreFort.texteErreur(e.code, e.message)
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            e.message ?: "Action impossible."
        }
    }

    /** `{ok: false, error}` → code d'erreur ; null sinon. */
    private fun erreurDe(r: JsonElement): String? {
        val o = r as? JsonObject ?: return null
        val ok = (o["ok"] as? JsonPrimitive)?.booleanOrNull
        val err = (o["error"] as? JsonPrimitive)?.contentOrNull
        return if (ok == false || (ok == null && err != null)) err ?: "" else null
    }

    /** Un secret ne part que sur une connexion établie (jamais mis en attente). */
    private suspend fun appelSecret(methode: String, params: JsonObject, delaiMs: Long): JsonElement {
        if (client.etat.value !is EtatConnexion.Connecte) throw RpcException("hors_ligne", "")
        return client.appeler(methode, params, delaiMs)
    }

    private fun EtatGardienCoffre.sansListes() =
        copy(entrees = emptyList(), journal = emptyList(), listesLues = false, erreurListes = null, chargement = false)

    /** Autre machine : tout est oublié. */
    private fun vider() {
        generation.incrementAndGet()
        _etat.value = EtatGardienCoffre()
        armer()
    }

    /** Minuteur jusqu'à la prochaine échéance (demande ou ouverture). */
    @Synchronized
    private fun armer() {
        minuteur?.cancel()
        val fin = _etat.value.suivi.prochaineEcheance ?: run { minuteur = null; return }
        minuteur = portee.launch {
            delay((fin - maintenant()).coerceIn(200L, 4_000_000L))
            _etat.update {
                val s = it.suivi.expirer(maintenant())
                val n = it.copy(suivi = s)
                if (s.ouvert) n else n.sansListes()
            }
            armer()
        }
    }

    private companion object {
        const val DELAI_MS = 15_000L
        const val DELAI_LONG_MS = 60_000L
        const val DELAI_AJOUT_MS = 20_000L
        const val DELAI_CHANGER_MS = 90_000L
        const val LIMITE_JOURNAL = 100
    }
}
