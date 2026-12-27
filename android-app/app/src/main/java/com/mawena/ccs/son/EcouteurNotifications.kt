package com.mawena.ccs.son

import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import com.mawena.ccs.CcsAppli

/**
 * L'accès aux notifications accordé à ce composant sert à deux choses : ouvrir
 * `MediaSessionManager.getActiveSessions`, la liste des lecteurs du téléphone ([LecteursTelephone],
 * phase 42), et, seulement si l'utilisateur a activé « Lire mes messages » (écran Jarvis), donner à
 * Jarvis les messages de WhatsApp, Telegram et Gmail ([com.mawena.ccs.jarvis.CollecteMessages]).
 */
class EcouteurNotifications : NotificationListenerService() {
    private val messages get() = (application as CcsAppli).depot.messages

    override fun onListenerConnected() {
        super.onListenerConnected()
        quandConnecte?.invoke()
        messages.relier(this)
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        messages.relier(null)
        quandConnecte?.invoke()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) = messages.recevoir(sbn)

    override fun onNotificationRemoved(sbn: StatusBarNotification, rankingMap: RankingMap?, reason: Int) = messages.retirer(sbn, reason)

    companion object {
        /** Appelé quand le système (dé)lie l'écouteur : l'accès vient d'être accordé ou retiré. */
        @Volatile var quandConnecte: (() -> Unit)? = null
    }
}
