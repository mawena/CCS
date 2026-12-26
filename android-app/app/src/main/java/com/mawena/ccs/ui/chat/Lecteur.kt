package com.mawena.ccs.ui.chat

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.mawena.ccs.logique.Vocal
import com.mawena.ccs.logique.VoixDistante
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.EtatConnexion
import com.mawena.ccs.reseau.RpcException
import com.mawena.ccs.ui.fichiers.Transferts
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.io.File
import java.util.Locale

/**
 * Lecture à voix haute des réponses de Claude (phase 35) par la synthèse vocale d'Android, en
 * français. Créée au premier usage (la synthèse met un moment à démarrer : le texte attend), une
 * seule lecture à la fois. [lu] : clé du message en cours de lecture (null : rien). À [fermer]
 * quand le chat disparaît.
 *
 * Voix ElevenLabs (réglage [elevenLabs]) : seulement pour une lecture demandée (bouton « Lire »), le
 * MP3 est synthétisé par le serveur (`voice.speak`, la clé reste sur le serveur), écrit dans le cache
 * de l'appli puis joué par `MediaPlayer`. Hors ligne ou en cas d'erreur (pas de clé, quota du mois
 * bas, API injoignable) : voix d'Android, avec un seul message par chat. Les derniers sons restent en
 * cache ([VoixDistante.Cache]) : relire le même texte ne dépense pas de crédits.
 */
class Lecteur(
    private val ctx: Context,
    private val client: CcsClient? = null,
    private val elevenLabs: () -> Boolean = { false },
    private val dire: (String) -> Unit,
) {
    private var tts: TextToSpeech? = null
    private var pret = false
    private var attente: Pair<String, String>? = null      // (clé, texte) demandé avant la fin du démarrage
    @Volatile private var dernier: String? = null          // identifiant du dernier morceau de la lecture en cours

    // voix ElevenLabs (fil principal seulement)
    private val portee = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var telechargement: Job? = null
    private var joueur: MediaPlayer? = null
    private var repliSignale = false                         // un seul message de repli par chat
    private val dossierVoix by lazy { File(ctx.cacheDir, "voix/${System.nanoTime()}") }
    private val sons = VoixDistante.Cache<File> { it.delete() }

    private val _lu = MutableStateFlow<String?>(null)
    val lu: StateFlow<String?> = _lu.asStateFlow()

    /** Bouton « Lire » : lit le message (Markdown) ; s'il est déjà en cours de lecture, l'arrête. */
    fun basculer(cle: String, markdown: String) {
        if (_lu.value == cle) arreter() else lire(cle, markdown, demande = true)
    }

    /**
     * Lit le message (Markdown), en coupant la lecture en cours. `demande` : lecture voulue par
     * l'utilisateur (bouton « Lire »), seule à pouvoir prendre la voix ElevenLabs ; la lecture
     * automatique des fins de tour passe `false` et garde la voix d'Android.
     */
    fun lire(cle: String, markdown: String, demande: Boolean) {
        val texte = Vocal.pourLecture(markdown)
        if (texte.isEmpty()) return
        couperDistant()
        _lu.value = cle
        val connecte = client?.etat?.value == EtatConnexion.Connecte
        when (VoixDistante.choisir(elevenLabs(), demande, connecte)) {
            VoixDistante.Choix.ELEVENLABS -> lireDistant(cle, texte)
            VoixDistante.Choix.REPLI -> { signalerRepli(VoixDistante.Raison.RESEAU); lireAndroid(cle, texte) }
            VoixDistante.Choix.ANDROID -> lireAndroid(cle, texte)
        }
    }

    /** Lecture par la synthèse d'Android. */
    private fun lireAndroid(cle: String, texte: String) {
        _lu.value = cle
        val t = tts
        if (t == null || !pret) {
            attente = cle to texte
            if (t == null) demarrer()
            return
        }
        parler(t, cle, texte)
    }

    fun arreter() {
        couperDistant()
        attente = null
        dernier = null
        _lu.value = null
        if (pret) tts?.stop()
    }

    /** Libère la synthèse vocale et les sons ElevenLabs (écran du chat fermé pour de bon). */
    fun fermer() {
        couperDistant()
        portee.coroutineContext.cancelChildren()
        sons.vider()
        dossierVoix.deleteRecursively()
        attente = null
        dernier = null
        _lu.value = null
        tts?.stop()
        tts?.shutdown()
        tts = null
        pret = false
    }

    /** Crée la synthèse ; son démarrage est signalé plus tard (rarement tout de suite, en cas d'échec). */
    private fun demarrer() {
        var synchrone = true
        var statutImmediat: Int? = null
        val t = TextToSpeech(ctx.applicationContext) { statut ->
            if (synchrone) {
                statutImmediat = statut
            } else {
                initialiser(statut)
            }
        }
        tts = t
        synchrone = false
        statutImmediat?.let { initialiser(it) }
    }

    private fun initialiser(statut: Int) {
        val t = tts ?: return                                  // fermé entre-temps
        if (statut != TextToSpeech.SUCCESS) {
            echec("Synthèse vocale indisponible sur ce téléphone.")
            return
        }
        val langue = t.setLanguage(Locale.FRENCH)
        if (langue == TextToSpeech.LANG_MISSING_DATA || langue == TextToSpeech.LANG_NOT_SUPPORTED) {
            echec("Voix française absente : installe-la dans les réglages d'Android (Synthèse vocale).")
            return
        }
        t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) {}
            override fun onDone(utteranceId: String?) = fin(utteranceId)
            @Deprecated("Remplacée par onError(String, Int) dans Android, mais toujours abstraite")
            override fun onError(utteranceId: String?) = fin(utteranceId)
            override fun onError(utteranceId: String?, errorCode: Int) = fin(utteranceId)
        })
        pret = true
        attente?.let { (cle, texte) -> attente = null; parler(t, cle, texte) }
    }

    private fun echec(message: String) {
        tts?.shutdown()
        tts = null
        pret = false
        attente = null
        _lu.value = null
        dire(message)
    }

    /** Fin d'un morceau (appelé par la synthèse, sur un autre fil) : la lecture est finie après le dernier. */
    private fun fin(id: String?) {
        if (id != null && id == dernier) {
            dernier = null
            _lu.value = null
        }
    }

    // ---- voix ElevenLabs du serveur ---------------------------------------------------------------

    /** Son du cache, ou synthèse par le serveur ; repli sur la voix d'Android en cas d'erreur. */
    private fun lireDistant(cle: String, texte: String) {
        if (pret) tts?.stop()
        attente = null
        dernier = null
        val envoye = VoixDistante.tronquer(texte)
        sons.lire(envoye)?.let { f ->
            if (f.length() > 0) { jouer(cle, texte, envoye, f); return }
            sons.oublier(envoye)
        }
        val c = client ?: return lireAndroid(cle, texte)
        telechargement = portee.launch {
            val f = File(dossierVoix.apply { mkdirs() }, "voix-${System.nanoTime()}.mp3")
            try {
                Transferts.recevoir(c, VoixDistante.METHODE, f, VoixDistante.DELAI_MS) { recu -> VoixDistante.params(envoye, recu) }
                if (f.length() == 0L) throw RpcException("echec", "Son vide.")
                sons.mettre(envoye, f)
                if (_lu.value == cle) jouer(cle, texte, envoye, f)
            } catch (e: CancellationException) {
                f.delete()
                throw e
            } catch (e: Exception) {
                f.delete()
                if (_lu.value == cle) {
                    signalerRepli(VoixDistante.raison((e as? RpcException)?.code))
                    lireAndroid(cle, texte)
                }
            }
        }
    }

    /** Joue le MP3 `f` ; à la fin, [lu] repasse à null. Son illisible : retiré du cache, voix d'Android. */
    private fun jouer(cle: String, texte: String, envoye: String, f: File) {
        libererJoueur()
        val mp = MediaPlayer()
        joueur = mp
        try {
            mp.setAudioAttributes(
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
            )
            mp.setOnPreparedListener { if (joueur === it) it.start() }
            mp.setOnCompletionListener {
                if (joueur === it) {
                    libererJoueur()
                    if (_lu.value == cle) _lu.value = null
                }
            }
            mp.setOnErrorListener { p, _, _ ->
                if (joueur === p) illisible(cle, texte, envoye)
                true
            }
            mp.setDataSource(f.path)
            mp.prepareAsync()
        } catch (e: Exception) {
            illisible(cle, texte, envoye)
        }
    }

    private fun illisible(cle: String, texte: String, envoye: String) {
        libererJoueur()
        sons.oublier(envoye)
        if (_lu.value == cle) {
            signalerRepli(VoixDistante.Raison.LECTURE)
            lireAndroid(cle, texte)
        }
    }

    /** Coupe le téléchargement et la lecture ElevenLabs en cours (le cache reste). */
    private fun couperDistant() {
        telechargement?.cancel()
        telechargement = null
        libererJoueur()
    }

    private fun libererJoueur() {
        val mp = joueur ?: return
        joueur = null
        runCatching { mp.stop() }
        mp.release()
    }

    private fun signalerRepli(raison: VoixDistante.Raison) {
        if (repliSignale) return
        repliSignale = true
        dire(raison.message)
    }

    private fun parler(t: TextToSpeech, cle: String, texte: String) {
        val max = (TextToSpeech.getMaxSpeechInputLength() - 1).coerceAtLeast(100)
        val morceaux = Vocal.decouper(texte, max)
        val jeton = "$cle#${System.nanoTime()}"
        dernier = "$jeton/${morceaux.size - 1}"
        morceaux.forEachIndexed { i, m ->
            val mode = if (i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
            if (t.speak(m, mode, Bundle(), "$jeton/$i") == TextToSpeech.ERROR) {
                arreter()
                dire("La lecture n'a pas pu démarrer.")
                return
            }
        }
    }
}
