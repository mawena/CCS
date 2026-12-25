package com.mawena.ccs.ui.chat

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MicOff
import androidx.compose.material.icons.filled.VolumeUp
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mawena.ccs.logique.PhrasesEnFlux
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * Conversation vocale façon ChatGPT : on parle, le message part quand on se tait, la réponse est
 * lue à voix haute au fil de son écriture (voix d'Android, [Lecteur]) puis, une fois le tour fini
 * et tout lu, l'écoute reprend toute seule. L'écoute passe
 * par `SpeechRecognizer` (reconnaissance du téléphone, permission micro). Tout se passe sur le fil
 * principal. Une instance par ouverture de l'écran : [terminer] la rend inutilisable.
 */
class ConversationVocale(private val ctx: Context, private val modele: ModeleChat) {
    enum class Phase { ECOUTE, REFLEXION, PAROLE, PAUSE }

    private val _phase = MutableStateFlow(Phase.PAUSE)
    val phase: StateFlow<Phase> = _phase.asStateFlow()
    private val _entendu = MutableStateFlow("")
    /** Ce qui est reconnu pendant l'écoute en cours. */
    val entendu: StateFlow<String> = _entendu.asStateFlow()

    @Volatile var actif = false
        private set

    private val portee = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var reco: SpeechRecognizer? = null
    /** Numéro de l'étape en cours : les rappels d'une étape précédente sont ignorés. */
    private var tour = 0

    // Ce qui concerne le tour en cours.
    private var phrases = PhrasesEnFlux()
    private var flux = 0                  // numéro de la file de lecture
    private var fluxOuvert = false
    private var lu = false                // au moins une phrase est partie à la lecture
    private var fini = false              // le tour est fini, la file se vide
    private var coupe = false             // parole coupée : le reste n'est pas lu

    private val attendReponse: Boolean
        get() = actif && !coupe && !fini && (_phase.value == Phase.REFLEXION || _phase.value == Phase.PAROLE)

    /** Démarre l'écoute ; faux (avec un message) si le téléphone n'a pas de reconnaissance vocale. */
    fun ouvrir(): Boolean {
        if (!SpeechRecognizer.isRecognitionAvailable(ctx)) {
            modele.dire("Pas de reconnaissance vocale sur ce téléphone : installe l'appli Google (ou une autre appli de dictée).")
            return false
        }
        actif = true
        ecouter()
        return true
    }

    fun terminer() {
        if (!actif) return
        actif = false
        tour++
        detruireReco()
        _phase.value = Phase.PAUSE
        modele.lecteur.arreter()
        portee.cancel()
    }

    // ---- écoute et envoi ---------------------------------------------------------------------------

    private fun detruireReco() {
        reco?.let { runCatching { it.cancel() }; runCatching { it.destroy() } }
        reco = null
    }

    fun ecouter() {
        if (!actif) return
        detruireReco()
        phrases = PhrasesEnFlux()
        fluxOuvert = false
        lu = false
        fini = false
        coupe = false
        tour++
        val n = tour
        _entendu.value = ""
        _phase.value = Phase.ECOUTE
        val r = SpeechRecognizer.createSpeechRecognizer(ctx)
        reco = r
        r.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {}
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
            override fun onPartialResults(partialResults: Bundle?) {
                if (n != tour) return
                texte(partialResults)?.let { _entendu.value = it }
            }
            override fun onResults(results: Bundle?) {
                if (n != tour) return
                ecouteFinie(n, texte(results).orEmpty().ifBlank { _entendu.value })
            }
            override fun onError(error: Int) {
                if (n != tour) return
                when (error) {
                    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> {
                        if (_entendu.value.isNotBlank()) ecouteFinie(n, _entendu.value) else relancer(n)
                    }
                    SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> relancer(n)
                    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> echec(n, "Conversation vocale impossible : autorise le micro pour CCS.")
                    SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
                        echec(n, "La reconnaissance vocale n'est pas joignable (réseau ?).")
                    else -> echec(n, "La reconnaissance vocale s'est arrêtée (erreur $error).")
                }
            }
        })
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "fr-FR")
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1600L)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1600L)
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.packageName)
        r.startListening(intent)
    }

    private fun texte(b: Bundle?): String? =
        b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim()?.takeIf { it.isNotEmpty() }

    private fun relancer(n: Int) {
        portee.launch {
            delay(400)
            if (n == tour && actif && _phase.value == Phase.ECOUTE) ecouter()
        }
    }

    private fun echec(n: Int, message: String) {
        if (n != tour) return
        modele.dire(message)
        tour++
        detruireReco()
        _phase.value = Phase.PAUSE
    }

    private fun ecouteFinie(n: Int, texte: String) {
        if (n != tour || _phase.value != Phase.ECOUTE) return
        val dit = texte.trim()
        if (dit.isEmpty()) { relancer(n); return }
        detruireReco()
        _phase.value = Phase.REFLEXION
        modele.saisir(dit)
        modele.envoyer()
        // Message pas parti (cache expiré, chat fermé…) : on ne reste pas bloqué à « réfléchit ».
        portee.launch {
            delay(10_000)
            if (n == tour && _phase.value == Phase.REFLEXION && modele.vue.value.etat !in OCCUPE) {
                modele.dire("Message non envoyé : on reprend l'écoute.")
                ecouter()
            }
        }
    }

    // ---- réponse -----------------------------------------------------------------------------------

    /** Un morceau de la réponse qui s'écrit. */
    fun morceau(msgId: String, delta: String) {
        if (attendReponse) dire(phrases.morceau(msgId, delta))
    }

    /** Le texte entier d'un message de la réponse. */
    fun complet(msgId: String, texte: String) {
        if (attendReponse) dire(phrases.complet(msgId, texte))
    }

    private fun dire(liste: List<String>) {
        if (liste.isEmpty()) return
        lu = true
        if (!fluxOuvert) {
            val n = ++flux
            modele.lecteur.ouvrirFlux("vocal-$n") { signal(n, it) }
            fluxOuvert = true
        }
        modele.lecteur.ajouterFlux(liste)
    }

    private fun signal(n: Int, s: Lecteur.SignalFlux) {
        if (n != flux || !actif || _phase.value == Phase.PAUSE || _phase.value == Phase.ECOUTE) return
        when (s) {
            Lecteur.SignalFlux.PARLE -> _phase.value = Phase.PAROLE
            Lecteur.SignalFlux.ATTEND -> _phase.value = Phase.REFLEXION
            Lecteur.SignalFlux.FINI -> {
                fluxOuvert = false
                // Le micro ne se rouvre que si le tour est fini lui aussi.
                if (fini) ecouter() else { coupe = true; _phase.value = Phase.REFLEXION }
            }
        }
    }

    /** Fin d'un tour : finir de lire puis réécouter ; sans réponse (outils seuls, arrêt), réécouter. */
    fun tourFini(reponse: com.mawena.ccs.logique.ElementFil.MsgClaude?) {
        if (!actif || fini || (_phase.value != Phase.REFLEXION && _phase.value != Phase.PAROLE)) return
        if (coupe) { ecouter(); return }
        if (reponse == null) {
            fini = true
            if (fluxOuvert) modele.lecteur.arreter() else ecouter()
            return
        }
        // rien reçu au fil de l'eau (rattachement…) : la réponse entière
        dire(if (lu) phrases.reste() else phrases.complet(reponse.cle, reponse.texte))
        fini = true
        if (fluxOuvert) modele.lecteur.terminerFlux() else ecouter()
    }

    // ---- gestes ------------------------------------------------------------------------------------

    /**
     * Appui sur la bulle : couper la parole de CCS (l'écoute reprend une fois le tour fini), ou
     * reprendre après une pause.
     */
    fun toucher() {
        when (_phase.value) {
            Phase.PAROLE -> modele.lecteur.arreter()
            Phase.PAUSE -> ecouter()
            else -> Unit
        }
    }

    fun basculerPause() {
        if (_phase.value == Phase.PAUSE) { ecouter(); return }
        tour++
        detruireReco()
        _phase.value = Phase.PAUSE
        modele.lecteur.arreter()
    }

    private companion object {
        val OCCUPE = setOf("busy", "permission", "starting")
    }
}

/** Écran plein cadre de la conversation : une bulle, l'état en clair, deux boutons. */
@Composable
fun EcranVocal(c: ConversationVocale, vue: VueChat, onFermer: () -> Unit) {
    DisposableEffect(c) { onDispose { c.terminer() } }
    val phase by c.phase.collectAsStateWithLifecycle()
    val entendu by c.entendu.collectAsStateWithLifecycle()
    val permission = vue.etat == "permission"
    val libelle = when (phase) {
        ConversationVocale.Phase.ECOUTE -> "Je t'écoute…"
        ConversationVocale.Phase.REFLEXION ->
            if (permission) "${vue.moteur} attend ton accord : touche Terminer pour répondre" else "Je réfléchis…"
        ConversationVocale.Phase.PAROLE -> "Je réponds…"
        ConversationVocale.Phase.PAUSE -> "Micro coupé"
    }
    val couleur = when (phase) {
        ConversationVocale.Phase.ECOUTE -> Color(0xFF2F7D4F)
        ConversationVocale.Phase.REFLEXION -> if (permission) Color(0xFFB26B00) else MaterialTheme.colorScheme.outline
        ConversationVocale.Phase.PAROLE -> MaterialTheme.colorScheme.onSurface
        ConversationVocale.Phase.PAUSE -> MaterialTheme.colorScheme.outline
    }
    Dialog(onDismissRequest = onFermer, properties = DialogProperties(usePlatformDefaultWidth = false, dismissOnClickOutside = false)) {
        Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            Column(Modifier.fillMaxSize().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Column(Modifier.weight(1f).fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                    Surface(
                        onClick = { c.toucher() },
                        modifier = Modifier.size(180.dp),
                        shape = CircleShape,
                        color = MaterialTheme.colorScheme.surface,
                        border = BorderStroke(2.dp, couleur),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            when (phase) {
                                ConversationVocale.Phase.REFLEXION -> CircularProgressIndicator(Modifier.size(48.dp), color = couleur)
                                ConversationVocale.Phase.PAROLE -> Icon(Icons.Filled.VolumeUp, "Interrompre et parler", Modifier.size(56.dp), tint = couleur)
                                ConversationVocale.Phase.PAUSE -> Icon(Icons.Filled.MicOff, "Reprendre l'écoute", Modifier.size(56.dp), tint = couleur)
                                ConversationVocale.Phase.ECOUTE -> Icon(Icons.Filled.GraphicEq, "Écoute en cours", Modifier.size(56.dp), tint = couleur)
                            }
                        }
                    }
                    Text(libelle, Modifier.padding(top = 24.dp), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
                    Text(
                        entendu, Modifier.padding(top = 12.dp).heightIn(min = 80.dp),
                        style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center,
                    )
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedButton(onClick = { c.basculerPause() }, Modifier.weight(1f)) {
                        Icon(if (phase == ConversationVocale.Phase.PAUSE) Icons.Filled.Mic else Icons.Filled.MicOff, null, Modifier.size(18.dp))
                        Text(if (phase == ConversationVocale.Phase.PAUSE) "Réactiver" else "Couper le micro", Modifier.padding(start = 8.dp))
                    }
                    Button(onClick = onFermer, Modifier.weight(1f)) {
                        Icon(Icons.Filled.Close, null, Modifier.size(18.dp))
                        Text("Terminer", Modifier.padding(start = 8.dp))
                    }
                }
            }
        }
    }
}
