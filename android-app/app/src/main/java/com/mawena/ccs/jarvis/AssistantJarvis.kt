package com.mawena.ccs.jarvis

import android.Manifest
import android.app.SearchManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.ToneGenerator
import android.provider.MediaStore
import android.util.Log
import androidx.core.content.ContextCompat
import com.mawena.ccs.donnees.Preferences
import com.mawena.ccs.logique.AnnonceJarvis
import com.mawena.ccs.logique.ConfirmationJarvis
import com.mawena.ccs.logique.GardeEcho
import com.mawena.ccs.logique.Jarvis
import com.mawena.ccs.logique.MessageLive
import com.mawena.ccs.logique.OrdreRadio
import com.mawena.ccs.logique.SessionJarvis
import com.mawena.ccs.reseau.CcsClient
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

/**
 * Jarvis sur le téléphone. En veille, le mot d'éveil est cherché ici même, écran éteint compris
 * ([ServiceJarvis] garde le micro). En conversation, le son va directement au modèle vocal avec un
 * jeton éphémère ; les actions passent par le pont CCS (`jarvis.live`). L'état vit sur le fil
 * principal ; seul [surBloc] tourne sur le fil du micro.
 */
class AssistantJarvis(
    private val ctx: Context,
    private val http: OkHttpClient,
    private val client: CcsClient,
    private val prefs: Preferences,
) {
    enum class Etat { Arret, Veille, Connexion, Ecoute, Parle, Action }
    enum class Genre { Moi, Jarvis, Carte, Note }
    data class Ligne(val id: Long, val genre: Genre, val texte: String, val titre: String = "", val lien: String = "")

    private class Lien(val ws: WebSocket)
    private class Avance(val a: Long, val session: Deferred<JsonObject>)

    private val portee = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    private val _etat = MutableStateFlow(Etat.Arret)
    val etat: StateFlow<Etat> = _etat.asStateFlow()
    private val _journal = MutableStateFlow<List<Ligne>>(emptyList())
    val journal: StateFlow<List<Ligne>> = _journal.asStateFlow()
    private val _confirmations = MutableStateFlow<List<ConfirmationJarvis>>(emptyList())
    val confirmations: StateFlow<List<ConfirmationJarvis>> = _confirmations.asStateFlow()
    private val _radio = MutableStateFlow<RadioJarvis?>(null)
    /** Radio jouée par l'appli à la demande de Jarvis. */
    val radio: StateFlow<RadioJarvis?> = _radio.asStateFlow()
    private val _niveau = MutableStateFlow(0f)
    val niveau: StateFlow<Float> = _niveau.asStateFlow()
    private val _veille = MutableStateFlow(false)
    /** L'écoute permanente tourne ([ServiceJarvis] actif). */
    val veille: StateFlow<Boolean> = _veille.asStateFlow()

    private val _contexte = MutableStateFlow<SessionJarvis?>(null)
    /** Session du chat d'où l'on parle (panneau d'un chat), ou null. */
    val contexte: StateFlow<SessionJarvis?> = _contexte.asStateFlow()

    /** La conversation d'un chat continue en plein écran : quitter le chat ne la termine pas. */
    var enGrand = false

    /** Raccourci « Parler à Jarvis », `ccs://jarvis` : l'écran Jarvis se met à écouter. */
    val demandeEcoute = MutableStateFlow(false)

    /** Choix de l'utilisateur : écouter « Hey Jarvis » en permanence. */
    var ecoutePermanente: Boolean
        get() = prefs.lire(CLE_ECOUTE) == "1"
        set(v) = prefs.ecrire(CLE_ECOUTE, if (v) "1" else null)

    private var veilleEcran = false                  // conversation finie, écran encore là : « Hey Jarvis » la rouvre
    private var micro: MicroJarvis? = null
    private var eveil: MotEveil? = null
    private var voix: HautParleurJarvis? = null
    private val garde = GardeEcho()
    private var nomVoix: String? = null              // celle de la dernière conversation
    private var battement: Job? = null
    private var ouverture: Job? = null
    private var generation = 0
    private var annonce: AnnonceJarvis? = null       // Jarvis parle de lui-même : ni micro ni outil
    private var annonceDite = false
    private var dit = ""                             // phrase en cours de l'utilisateur
    private var conge = false                        // « merci » : micro coupé, Jarvis finit sa phrase
    private var congeA = 0L                          // heure du congé, 0 quand sa phrase est finie
    private val aDire = ArrayDeque<AnnonceJarvis>()
    private var reclame = false
    private var actions = 0
    private var activite = 0L
    private var silenceMs = 25_000L
    private var poignee: String? = null
    private var poigneeA = 0L
    private val tourMoi = StringBuilder()
    private val tourLui = StringBuilder()
    private var avance: Avance? = null
    private var nouvelleBulle = true
    private var compteur = 0L

    // partagé avec le fil du micro
    private val verrou = Any()
    private var lien: Lien? = null
    private var captage = false                      // une conversation veut le son
    private val attente = ArrayDeque<String>()       // voix captée pendant la connexion : rien n'est perdu
    @Volatile private var chercherMot = false
    @Volatile private var viderEveil = false

    private val audio = ctx.getSystemService(AudioManager::class.java)
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
        .setAudioAttributes(
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
        ).build()

    init {
        portee.launch {
            client.evenements("jarvis.annonce").collect { o -> Jarvis.lireAnnonce(o)?.let { recevoirAnnonce(it) } }
        }
        portee.launch { _etat.collect { _radio.value?.baisser(enCours) } }
    }

    val enCours: Boolean get() = _etat.value != Etat.Arret && _etat.value != Etat.Veille

    fun microPermis() =
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    // ── veille ──

    /** Appelée par [ServiceJarvis], une fois au premier plan. Faux si le mot d'éveil est inutilisable ici. */
    fun commencerVeille(): Boolean {
        if (!chargerEveil()) {
            noter("« Hey Jarvis » ne marche pas sur ce téléphone : utilise le bouton.")
            return false
        }
        _veille.value = true
        if (!enCours) reposer()
        return true
    }

    fun finirVeille() {
        _veille.value = false
        veilleEcran = false
        if (!enCours) reposer()
    }

    private fun chargerEveil(): Boolean = try {
        if (eveil == null) eveil = MotEveil({ ctx.assets.open("jarvis/$it").use { f -> f.readBytes() } })
        true
    } catch (e: Throwable) {                          // UnsatisfiedLinkError : processeur sans la bibliothèque
        Log.w(TAG, "mot d'éveil", e)
        false
    }

    /** Fin voulue ou silence : « Hey Jarvis » reste écouté tant que l'écran est là, même sans écoute permanente. */
    private fun mettreEnVeille() {
        if (microPermis() && chargerEveil()) veilleEcran = true
        terminer()
    }

    private fun reposer() {
        val v = _veille.value || veilleEcran
        viderEveil = true
        chercherMot = v
        _niveau.value = 0f
        if (v) ouvrirMicro() else fermerMicro()
        _etat.value = if (v) Etat.Veille else Etat.Arret
        if (v || aDire.isNotEmpty()) battre()
    }

    private fun ouvrirMicro() {
        if (micro != null) return
        micro = MicroJarvis(::surBloc) { portee.launch { microPerdu() } }.also { it.start() }
    }

    private fun fermerMicro() {
        micro?.arreter()
        micro = null
    }

    private fun microPerdu() {
        micro = null
        veilleEcran = false
        noter("Micro indisponible (autorise-le pour CCS, ou une autre appli s'en sert).")
        if (enCours) terminer()
        if (_veille.value) ServiceJarvis.arreter(ctx) else if (!enCours) reposer()
    }

    /** Fil du micro. */
    private fun surBloc(pcm: ShortArray) {
        val pourLeModele = synchronized(verrou) {
            if (captage) {
                val l = lien
                for (bloc in garde.filtrer(pcm, HautParleurJarvis.heure())) {      // jamais la voix de Jarvis lui-même
                    val m = Jarvis.son(bloc)
                    if (l != null) l.ws.send(m) else if (attente.size < 100) attente.addLast(m)
                }
            }
            captage
        }
        if (pourLeModele) {
            _niveau.value = Jarvis.niveau(pcm)
            return
        }
        val e = eveil ?: return
        if (!chercherMot) return
        if (viderEveil) { viderEveil = false; e.vider() }
        if (e.ajouter(pcm)) portee.launch {
            if (annonce != null) terminer()
            if (!enCours) { biper(); demarrer() }
        }
    }

    // ── conversation ──

    /** Bouton d'un chat : Jarvis, au courant de cette session, écoute tout de suite. */
    fun parlerDe(session: SessionJarvis) {
        if (session.id != _contexte.value?.id) {
            poignee = null                                   // autre sujet : rien à reprendre
            if (enCours && annonce == null) terminer()
        }
        _contexte.value = session
        enGrand = false
        if (annonce != null) terminer()
        if (!enCours) demarrer()
    }

    /** Panneau fermé ou chat quitté : la conversation sur cette session s'arrête, le contexte avec elle. */
    fun quitterSession(id: String? = _contexte.value?.id) {
        if (id == null || _contexte.value?.id != id) return
        veilleEcran = false
        if (annonce == null) { if (enCours) terminer() else reposer() }
        _contexte.value = null
        enGrand = false
        poignee = null
    }

    fun basculer() {
        if (annonce != null) { terminer(); demarrer() }      // répondre à ce qu'il vient de dire
        else if (enCours) mettreEnVeille()
        else demarrer()
    }

    fun ecrire(texte: String) {
        if (annonce != null) terminer()
        ajouter(Genre.Moi, texte)
        tourMoi.append(texte)
        nouvelleBulle = true
        if (!enCours) demarrer()
        synchronized(verrou) {
            val m = Jarvis.texte(texte)
            lien?.ws?.send(m) ?: attente.addLast(m)
        }
        activite = maintenant()
    }

    fun demarrer(aAnnoncer: AnnonceJarvis? = null) {
        if (enCours) return
        val g = ++generation
        annonce = aAnnoncer
        annonceDite = false
        oublierConge()
        actions = 0
        nouvelleBulle = true
        activite = maintenant()
        _etat.value = Etat.Connexion
        synchronized(verrou) { attente.clear(); captage = aAnnoncer == null }
        if (aAnnoncer == null) { chercherMot = false; ouvrirMicro() }
        if (voix == null) voix = HautParleurJarvis(garde)
        audio.requestAudioFocus(focus)
        battre()
        ouverture = portee.launch {
            try {
                ouvrir(g)
                if (g != generation) return@launch
                activite = maintenant()
                _etat.value = if (aAnnoncer == null) Etat.Ecoute else Etat.Parle
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                if (g != generation) return@launch
                terminer()
                noter(e.message ?: "Jarvis est injoignable.")
            }
        }
    }

    private suspend fun ouvrir(g: Int) {
        val reprise = poignee?.takeIf { maintenant() - poigneeA < 3_600_000 }
        var erreur: Exception? = null
        // toujours relu : un autre appareil a pu parler depuis ; un serveur plus ancien ne le connaît pas
        val fil = runCatching { (appeler("contexte")["texte"] as? JsonPrimitive)?.contentOrNull }.getOrNull().orEmpty()
        for (p in if (reprise != null) listOf(reprise, null) else listOf(null)) {
            val s = session()
            val v = s.chaine("voix")
            if (p != null && nomVoix != null && v != nomVoix) continue      // voix changée : une reprise garderait l'ancienne
            nomVoix = v
            silenceMs = ((s["silence_s"] as? JsonPrimitive)?.intOrNull ?: 25) * 1000L
            val modeles = (s["modeles"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
            for ((i, modele) in modeles.withIndex()) {
                // un jeton ne sert qu'à une connexion : le modèle de secours en demande un autre
                val jeton = (if (i == 0) s else demanderSession()).chaine("jeton")
                try {
                    connecter(g, jeton, Jarvis.ouverture(s["setup"]!!.jsonObject, modele, heure(), p, _contexte.value, fil))
                    return
                } catch (e: ErreurLive) {
                    erreur = e
                }
            }
            poignee = null
        }
        throw erreur ?: ErreurLive("Aucun modèle vocal disponible.")
    }

    private class ErreurLive(message: String) : Exception(message)

    private suspend fun connecter(g: Int, jeton: String, setup: String) {
        val pret = CompletableDeferred<Unit>()
        val requete = Request.Builder().url("${Jarvis.URL_LIVE}?access_token=${android.net.Uri.encode(jeton)}").build()
        val ws = http.newWebSocket(requete, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.send(setup)
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val messages = Jarvis.lire(text)
                portee.launch {
                    if (g != generation) return@launch
                    for (m in messages) if (m == MessageLive.Pret) pret.complete(Unit) else recevoir(m)
                }
            }

            override fun onMessage(webSocket: WebSocket, bytes: ByteString) = onMessage(webSocket, bytes.utf8())

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
                fin("Conversation coupée ($code). Elle reprendra où elle en était.".takeIf { code != 1000 && code != 1001 }, code, reason)
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) =
                fin("Réseau coupé : la conversation reprendra où elle en était.", response?.code ?: 1006, "")

            private fun fin(texte: String?, code: Int, raison: String) {
                if (pret.completeExceptionally(ErreurLive("Le modèle vocal a refusé la connexion ($code${raison.take(120).let { if (it.isEmpty()) "" else " : $it" }})."))) return
                portee.launch {
                    if (g != generation) return@launch
                    terminer()
                    if (texte != null) noter(texte)
                }
            }
        })
        try {
            withTimeout(10_000) { pret.await() }
        } catch (e: kotlinx.coroutines.TimeoutCancellationException) {
            ws.cancel()
            throw ErreurLive("Le modèle vocal ne répond pas (10 s).")
        } catch (e: Exception) {
            ws.cancel()
            throw e
        }
        if (g != generation) { ws.cancel(); return }
        synchronized(verrou) {
            lien = Lien(ws)
            attente.forEach { ws.send(it) }
            attente.clear()
        }
        annonce?.let { ws.send(Jarvis.annonce(it)) }
    }

    fun terminer() {
        garderTour()
        generation++
        ouverture?.cancel()
        ouverture = null
        synchronized(verrou) {
            lien?.ws?.close(1000, null)
            lien = null
            captage = false
            attente.clear()
        }
        annonce = null
        oublierConge()
        actions = 0
        voix?.close()
        voix = null
        audio.abandonAudioFocusRequest(focus)
        reposer()
    }

    /** Écran quitté sans écoute permanente : Android couperait le micro de toute façon. */
    fun quitterEcran() {
        veilleEcran = false
        if (_veille.value) return
        if (enCours) terminer() else reposer()
    }

    /** Déconnexion de l'appli. */
    fun fermer() {
        veilleEcran = false
        if (enCours) terminer() else reposer()
        arreterRadio()
        aDire.clear()
        _contexte.value = null
        enGrand = false
        poignee = null
        avance = null
        _journal.value = emptyList()
        _confirmations.value = emptyList()
        ServiceJarvis.arreter(ctx)
    }

    /** « Merci », « arrête de m'écouter » : plus rien n'est pris en compte avant « Hey Jarvis » (ou le bouton). */
    private fun prendreConge() {
        if (conge || annonce != null) return
        conge = true
        congeA = maintenant()
        synchronized(verrou) { captage = false }
    }

    private fun oublierConge() {
        conge = false
        congeA = 0
        dit = ""
    }

    /** Le tour de parole rejoint la mémoire commune à tous les appareils. */
    private fun garderTour() {
        val moi = tourMoi.toString().trim()
        val lui = tourLui.toString().trim()
        tourMoi.clear()
        tourLui.clear()
        if (moi.isEmpty() && lui.isEmpty()) return
        portee.launch { runCatching { appeler("echange", buildJsonObject { put("moi", moi); put("jarvis", lui) }) } }
    }

    private fun finDePhrase() {
        if (Jarvis.conge(dit)) prendreConge()
        dit = ""
    }

    private fun recevoir(m: MessageLive) {
        if (m is MessageLive.Lui || m is MessageLive.Son || m == MessageLive.TourFini) finDePhrase()
        when (m) {
            is MessageLive.Moi -> { dit += m.texte; tourMoi.append(m.texte); bulle(Genre.Moi, m.texte); activite = maintenant() }
            is MessageLive.Lui -> { tourLui.append(m.texte); bulle(Genre.Jarvis, m.texte) }
            is MessageLive.Son -> { voix?.jouer(m.pcm); activite = maintenant() }
            MessageLive.Interrompu -> { voix?.couper(); nouvelleBulle = true; garderTour() }
            MessageLive.TourFini -> { garderTour(); nouvelleBulle = true; congeA = 0; if (annonce != null) annonceDite = true }
            is MessageLive.Outil -> agir(m)
            is MessageLive.Reprise -> { poignee = m.poignee; poigneeA = maintenant() }
            MessageLive.BientotFini -> if (annonce == null) { terminer(); demarrer() }
            MessageLive.Pret -> Unit
        }
    }

    // ── serveur de Jarvis, par le pont ──

    private suspend fun appeler(chemin: String, corps: JsonObject = JsonObject(emptyMap())): JsonObject =
        client.appeler("jarvis.live", buildJsonObject { put("chemin", chemin); put("corps", corps) }, 45_000).jsonObject

    private suspend fun demanderSession() = appeler("session")

    private suspend fun session(): JsonObject {
        val a = avance?.takeIf { maintenant() - it.a < AGE_JETON }
        avance = null
        if (a != null) try {
            return a.session.await()
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (_: Exception) {
        }
        return demanderSession()
    }

    /** Jeton préparé pendant la veille : la connexion part dès le mot d'éveil. */
    private fun prevoir() {
        if (!_veille.value || enCours) return
        val a = avance
        if (a != null && maintenant() - a.a < (if (a.session.isCompleted && a.session.getCompletionExceptionOrNull() != null) 60_000 else AGE_JETON)) return
        avance = Avance(maintenant(), CoroutineScope(SupervisorJob() + Dispatchers.Default).async { demanderSession() })
    }

    private fun agir(recu: MessageLive.Outil) {
        if (recu.nom == "mettre_en_veille" && annonce == null) {
            prendreConge()
            val fait = buildJsonObject { put("fait", true) }
            synchronized(verrou) { lien?.ws?.send(Jarvis.reponseOutil(recu.id, recu.nom, fait)) }
            return
        }
        val o = Jarvis.ici(recu, _contexte.value)
        val g = generation
        actions++
        portee.launch {
            var reponse = Jarvis.erreurOutil("Aucune action pendant une annonce.")
            val ordre = _radio.value?.let { Jarvis.ordreRadio(o) }
            if (ordre != null) reponse = obeir(ordre)
            else if (annonce == null) try {
                val r = appeler("outil", buildJsonObject { put("nom", o.nom); put("args", o.args) })
                (r["carte"] as? JsonObject)?.let { ajouter(Genre.Carte, it.chaine("texte"), it.chaine("titre"), it.chaine("lien")) }
                (r["media"] as? JsonObject)?.let { jouer(it) }
                (r["confirmation"] as? JsonObject)?.let { demander(ConfirmationJarvis(it.chaine("id"), it.chaine("question"))) }
                (r["reponse"] as? JsonObject)?.let { reponse = it }
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                reponse = Jarvis.erreurOutil(e.message ?: "Action impossible.")
            }
            if (o.nom == "memoriser" || o.nom == "oublier" || o.nom == "changer_voix") avance = null
            if (g != generation) return@launch
            actions--
            activite = maintenant()
            synchronized(verrou) { lien?.ws?.send(Jarvis.reponseOutil(o.id, o.nom, reponse)) }
        }
    }

    // ── musique ──

    /** `radio` : jouée ici ; `recherche` : confiée à l'appli de musique du téléphone. */
    private fun jouer(m: JsonObject) {
        if (m.chaine("genre") == "radio") {
            arreterRadio()
            _radio.value = try {
                RadioJarvis(ctx, m.chaine("url"), m.chaine("titre")) { _radio.value = null; noter("La radio s'est arrêtée.") }
                    .also { it.baisser(enCours) }
            } catch (_: Exception) {
                noter("Cette radio ne se lit pas ici.")
                null
            }
        } else runCatching {
            // écran éteint, Android peut l'ignorer : le lien de la carte reste là
            ctx.startActivity(
                Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).putExtra(SearchManager.QUERY, m.chaine("texte"))
                    .putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }.onFailure { Log.w(TAG, "musique : ${it.message}") }
    }

    private fun obeir(o: OrdreRadio): JsonObject {
        val r = _radio.value ?: return Jarvis.erreurOutil("Aucune radio en cours.")
        when (o) {
            OrdreRadio.Lecture -> r.jouer(true)
            OrdreRadio.Pause -> r.jouer(false)
            OrdreRadio.Arret -> arreterRadio()
            is OrdreRadio.Volume -> r.volume(o.pourcent)
        }
        return buildJsonObject { put("fait", true); put("lecteur", r.titre) }
    }

    fun arreterRadio() {
        _radio.value?.fermer()
        _radio.value = null
    }

    private fun demander(c: ConfirmationJarvis) {
        _confirmations.update { it + c }
        NotifsJarvis.confirmer(ctx, c)
        portee.launch {
            delay(90_000)                             // le serveur l'oublie aussi
            retirer(c.id)
        }
    }

    private fun retirer(id: String) {
        _confirmations.update { l -> l.filter { it.id != id } }
        NotifsJarvis.retirer(ctx, id)
    }

    fun repondre(id: String, accepte: Boolean) {
        retirer(id)
        portee.launch {
            noter(
                try {
                    appeler("confirmer", buildJsonObject { put("id", id); put("accepte", accepte) }).chaine("message")
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (e: Exception) {
                    e.message ?: "Réponse impossible."
                },
            )
        }
    }

    // ── annonces ──

    private fun recevoirAnnonce(a: AnnonceJarvis) {
        ajouter(Genre.Carte, a.texte.take(600), a.titre)
        NotifsJarvis.annoncer(ctx, a)
        if (_veille.value || enCours) { aDire.addLast(a); direSuite() }
    }

    /** Un seul appareil prend la parole : le premier que le serveur désigne. */
    private fun direSuite() {
        if (enCours || reclame) return
        val a = aDire.removeFirstOrNull() ?: return
        reclame = true
        portee.launch {
            val parle = try {
                (appeler("prendre", buildJsonObject { put("id", a.id) })["parle"] as? JsonPrimitive)?.booleanOrNull == true
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (_: Exception) {
                false
            } finally {
                reclame = false
            }
            if (parle && !enCours && !enAppel()) { biper(); demarrer(a) } else direSuite()
        }
    }

    private fun enAppel() = audio.mode == AudioManager.MODE_IN_CALL || audio.mode == AudioManager.MODE_IN_COMMUNICATION

    // ── battement : état affiché, silence, jeton d'avance ──

    private fun battre() {
        if (battement?.isActive == true) return
        battement = portee.launch {
            while (isActive) {
                if (!enCours) {
                    direSuite()
                    if (!_veille.value && !veilleEcran && aDire.isEmpty() && !reclame) return@launch
                    prevoir()
                    delay(1_000)
                    continue
                }
                val v = voix
                if (synchronized(verrou) { lien } != null && v != null) {
                    val parle = v.parle
                    if (parle || actions > 0) activite = maintenant()
                    if (annonce != null) {
                        if (annonceDite && !parle) terminer()
                    } else if (conge && !parle && maintenant() - congeA > 5_000) {
                        mettreEnVeille()
                    } else {
                        _etat.value = if (actions > 0) Etat.Action else if (parle) Etat.Parle else Etat.Ecoute
                    }
                    if (enCours && maintenant() - activite > silenceMs) mettreEnVeille()
                }
                delay(200)
            }
        }
    }

    private fun biper() {
        runCatching {
            val t = ToneGenerator(AudioManager.STREAM_MUSIC, 60)
            t.startTone(ToneGenerator.TONE_PROP_ACK, 150)
            portee.launch { delay(400); t.release() }
        }
    }

    // ── journal ──

    private fun bulle(genre: Genre, texte: String) {
        val derniere = _journal.value.lastOrNull()
        if (!nouvelleBulle && derniere?.genre == genre) {
            _journal.update { it.dropLast(1) + derniere.copy(texte = derniere.texte + texte) }
        } else {
            ajouter(genre, texte)
            nouvelleBulle = false
        }
    }

    private fun ajouter(genre: Genre, texte: String, titre: String = "", lien: String = "") {
        _journal.update { (it + Ligne(compteur++, genre, texte, titre, lien)).takeLast(HISTORIQUE) }
    }

    private fun noter(texte: String) = ajouter(Genre.Note, texte)

    private fun maintenant() = android.os.SystemClock.elapsedRealtime()

    private fun heure(): String {
        val z = ZonedDateTime.now(ZoneId.systemDefault())
        val texte = z.format(DateTimeFormatter.ofLocalizedDateTime(FormatStyle.FULL, FormatStyle.SHORT).withLocale(Locale.FRANCE))
        return "$texte (${z.zone.id}, UTC${z.offset.id.replace("Z", "+00:00")})"
    }

    private fun JsonObject.chaine(cle: String) = (this[cle] as? JsonPrimitive)?.contentOrNull.orEmpty()

    private companion object {
        const val TAG = "Jarvis"
        const val CLE_ECOUTE = "jarvis-ecoute"
        const val HISTORIQUE = 60
        /** Le serveur accorde 10 minutes pour ouvrir la conversation. */
        const val AGE_JETON = 9 * 60_000L
    }
}
