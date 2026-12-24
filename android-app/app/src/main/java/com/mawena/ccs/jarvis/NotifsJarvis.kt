package com.mawena.ccs.jarvis

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.mawena.ccs.MainActivity
import com.mawena.ccs.R
import com.mawena.ccs.logique.AnnonceJarvis
import com.mawena.ccs.logique.ConfirmationJarvis
import com.mawena.ccs.notif.Notifs

/** Notifications de Jarvis : écoute en cours, rappels et travaux finis, actions à confirmer. */
object NotifsJarvis {
    const val ID_ECOUTE = 20
    private const val CANAL_ECOUTE = "jarvis-ecoute"
    private const val CANAL_ANNONCE = "jarvis-annonce"
    private const val ETIQUETTE = "jarvis"

    fun canaux(ctx: Context) {
        ctx.getSystemService(NotificationManager::class.java)?.createNotificationChannels(
            listOf(
                NotificationChannel(CANAL_ECOUTE, "Jarvis à l'écoute", NotificationManager.IMPORTANCE_LOW).apply {
                    description = "Affichée tant que le téléphone attend « Hey Jarvis »."
                    setShowBadge(false)
                },
                NotificationChannel(CANAL_ANNONCE, "Rappels et annonces de Jarvis", NotificationManager.IMPORTANCE_HIGH).apply {
                    description = "Rappels, travaux terminés et actions à confirmer."
                },
            ),
        )
    }

    private fun ouvrir(ctx: Context) = PendingIntent.getActivity(
        ctx, 20, Intent(ctx, MainActivity::class.java).setAction(MainActivity.OUVRIR_JARVIS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    fun ecoute(ctx: Context, etat: AssistantJarvis.Etat): Notification {
        val arreter = PendingIntent.getService(
            ctx, 21, Intent(ctx, ServiceJarvis::class.java).setAction(ServiceJarvis.ACTION_ARRETER), PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(ctx, CANAL_ECOUTE)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(
                when (etat) {
                    AssistantJarvis.Etat.Arret, AssistantJarvis.Etat.Veille -> "Dis « Hey Jarvis »"
                    AssistantJarvis.Etat.Connexion, AssistantJarvis.Etat.Ecoute -> "Jarvis t'écoute"
                    AssistantJarvis.Etat.Parle -> "Jarvis parle"
                    AssistantJarvis.Etat.Action -> "Jarvis agit…"
                },
            )
            .setContentText("Rien n'est envoyé avant « Hey Jarvis ».")
            .setContentIntent(ouvrir(ctx))
            .addAction(0, "Ne plus écouter", arreter)
            .setOngoing(true).setOnlyAlertOnce(true).setSilent(true).setShowWhen(false)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()
    }

    @SuppressLint("MissingPermission")
    fun annoncer(ctx: Context, a: AnnonceJarvis) {
        if (!Notifs.permises(ctx)) return
        canaux(ctx)
        val n = NotificationCompat.Builder(ctx, CANAL_ANNONCE)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(a.titre).setContentText(a.texte)
            .setStyle(NotificationCompat.BigTextStyle().bigText(a.texte.take(600)))
            .setContentIntent(ouvrir(ctx)).setAutoCancel(true)
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .build()
        NotificationManagerCompat.from(ctx).notify(ETIQUETTE, a.id.hashCode(), n)
    }

    @SuppressLint("MissingPermission")
    fun confirmer(ctx: Context, c: ConfirmationJarvis) {
        if (!Notifs.permises(ctx)) return
        canaux(ctx)
        fun action(texte: String, action: String) = NotificationCompat.Action.Builder(
            0, texte,
            PendingIntent.getBroadcast(
                ctx, c.id.hashCode(), Intent(ctx, RecepteurJarvis::class.java).setAction(action).putExtra(RecepteurJarvis.EXTRA_ID, c.id),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            ),
        ).setAuthenticationRequired(true).build()     // téléphone verrouillé : déverrouiller d'abord
        val n = NotificationCompat.Builder(ctx, CANAL_ANNONCE)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle("Jarvis demande").setContentText(c.question)
            .setStyle(NotificationCompat.BigTextStyle().bigText(c.question))
            .setContentIntent(ouvrir(ctx)).setAutoCancel(true).setTimeoutAfter(90_000)
            .addAction(action("Confirmer", RecepteurJarvis.ACTION_OUI))
            .addAction(action("Annuler", RecepteurJarvis.ACTION_NON))
            .build()
        NotificationManagerCompat.from(ctx).notify(ETIQUETTE, c.id.hashCode(), n)
    }

    fun retirer(ctx: Context, id: String) = NotificationManagerCompat.from(ctx).cancel(ETIQUETTE, id.hashCode())
}
