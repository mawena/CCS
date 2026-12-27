package com.mawena.ccs.jarvis

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import androidx.core.app.NotificationCompat
import com.mawena.ccs.donnees.Preferences
import com.mawena.ccs.logique.FilRecu
import com.mawena.ccs.logique.MessageRecu
import com.mawena.ccs.logique.MessagesTelephone
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.EtatConnexion
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * « Lire mes messages » : WhatsApp, Telegram et Gmail, pris dans leurs notifications et envoyés au
 * serveur de Jarvis, qui les garde en mémoire vive. Éteint tant que l'utilisateur ne l'a pas
 * demandé ; l'éteindre efface aussi ce que le serveur a reçu. Rien n'est écrit sur le téléphone.
 */
class CollecteMessages(private val client: CcsClient, private val prefs: Preferences, portee: CoroutineScope) {
    private val _actif = MutableStateFlow(prefs.lire(CLE) == "1")
    val actif: StateFlow<Boolean> = _actif.asStateFlow()

    private val fils = LinkedHashMap<String, FilRecu>()      // à envoyer
    private val lus = LinkedHashSet<String>()
    @Volatile private var oublier = false
    @Volatile private var service: NotificationListenerService? = null
    private val signal = Channel<Unit>(Channel.CONFLATED)

    init {
        portee.launch {
            // connexion ouverte ou revenue : le serveur a pu redémarrer, il reçoit de nouveau ce qui est affiché
            client.etat.collect { if (it == EtatConnexion.Connecte) toutReprendre() }
        }
        portee.launch {
            while (true) {
                if (withTimeoutOrNull(REPRISE_MS) { signal.receive() } == null) { toutReprendre(); continue }
                delay(1_500)                                 // plusieurs messages de suite : un seul envoi
                client.etat.first { it == EtatConnexion.Connecte }
                if (!envoyer()) { delay(60_000); signal.trySend(Unit) }
            }
        }
    }

    fun activer(oui: Boolean) {
        prefs.ecrire(CLE, if (oui) "1" else null)
        _actif.value = oui
        if (oui) { oublier = false; toutReprendre() } else {
            synchronized(fils) { fils.clear(); lus.clear() }
            oublier = true
            signal.trySend(Unit)
        }
    }

    private suspend fun envoyer(): Boolean {
        if (oublier) return appeler(MessagesTelephone.OUBLIER).also { if (it) oublier = false }
        val (f, l) = synchronized(fils) { (fils.values.toList() to lus.toList()).also { fils.clear(); lus.clear() } }
        if (f.isEmpty() && l.isEmpty() || !_actif.value) return true
        for (lot in f.chunked(LOT).ifEmpty { listOf(emptyList()) }) if (!appeler(MessagesTelephone.corps(lot, l))) {
            // gardés pour le prochain essai, sauf ceux qui ont changé entre-temps
            synchronized(fils) {
                if (_actif.value) {
                    for (x in f) if (x.id !in lus) fils.putIfAbsent(x.id, x)
                    lus += l.filter { it !in fils }
                }
            }
            return false
        }
        return true
    }

    private suspend fun appeler(corps: JsonObject): Boolean = try {
        client.appeler("jarvis.live", buildJsonObject { put("chemin", "messages"); put("corps", corps) })
        true
    } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
    } catch (e: Exception) {
        Log.w(TAG, "messages : ${e.message}")                // jamais leur contenu
        false
    }

    // ── notifications (fil principal du service) ──

    fun relier(s: NotificationListenerService?) {
        service = s
        if (s != null) toutReprendre()
    }

    private fun toutReprendre() {
        if (!_actif.value) return
        val affichees = runCatching { service?.activeNotifications }.getOrNull() ?: return
        affichees.forEach { recevoir(it) }
        // même sans message : le serveur sait que le téléphone est relié
        if (affichees.none { it.packageName in MessagesTelephone.APPLIS }) synchronized(fils) { lus += "-" }
        signal.trySend(Unit)
    }

    fun recevoir(sbn: StatusBarNotification) {
        if (!_actif.value) return
        val fil = lire(sbn) ?: return
        synchronized(fils) { fils[fil.id] = fil; lus -= fil.id }
        signal.trySend(Unit)
    }

    /** Ouverte, ou retirée par l'appli (lue ailleurs) : lue. Balayée du doigt : toujours à lire. */
    fun retirer(sbn: StatusBarNotification, raison: Int) {
        if (!_actif.value || sbn.packageName !in MessagesTelephone.APPLIS || resume(sbn.notification)) return
        if (raison != NotificationListenerService.REASON_CLICK && raison != NotificationListenerService.REASON_APP_CANCEL &&
            raison != NotificationListenerService.REASON_APP_CANCEL_ALL) return
        synchronized(fils) { fils -= sbn.key; lus += sbn.key }
        signal.trySend(Unit)
    }

    private fun resume(n: Notification) = n.flags and Notification.FLAG_GROUP_SUMMARY != 0

    private fun lire(sbn: StatusBarNotification): FilRecu? {
        val appli = MessagesTelephone.APPLIS[sbn.packageName] ?: return null
        val n = sbn.notification
        if (resume(n) || sbn.isOngoing || n.category in IGNOREES) return null
        val titre = n.extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val style = runCatching { NotificationCompat.MessagingStyle.extractMessagingStyleFromNotification(n) }.getOrNull()
        if (style != null) {
            val nom = style.conversationTitle?.toString()?.ifBlank { null } ?: titre
            val messages = style.messages.mapNotNull { m ->
                // sans auteur : une réponse de l'utilisateur lui-même
                val de = m.person?.name?.toString() ?: return@mapNotNull null
                m.text?.toString()?.takeIf { it.isNotBlank() }?.let { MessageRecu(de, it, m.timestamp) }
            }
            return if (messages.isEmpty()) null else FilRecu(sbn.key, appli, nom, style.isGroupConversation, messages)
        }
        val court = n.extras.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty()
        val long = n.extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString().orEmpty()
        val texte = (if (long.startsWith(court)) long else "$court\n$long").trim().take(500)
        if (titre.isBlank() || texte.isBlank()) return null
        return FilRecu(sbn.key, appli, titre, false, listOf(MessageRecu(titre, texte, n.`when`.takeIf { it > 0 } ?: sbn.postTime)))
    }

    private companion object {
        const val TAG = "JarvisMessages"
        const val CLE = "jarvis-messages"
        const val LOT = 20
        const val REPRISE_MS = 30 * 60_000L
        val IGNOREES = setOf(Notification.CATEGORY_CALL, Notification.CATEGORY_SERVICE, Notification.CATEGORY_PROGRESS,
            Notification.CATEGORY_TRANSPORT, Notification.CATEGORY_STATUS, Notification.CATEGORY_ERROR)
    }
}
