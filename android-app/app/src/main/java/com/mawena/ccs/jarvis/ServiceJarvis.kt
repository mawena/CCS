package com.mawena.ccs.jarvis

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.mawena.ccs.CcsAppli
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

/**
 * Écoute permanente de « Hey Jarvis », écran éteint compris : service au premier plan (type
 * « microphone ») et processeur gardé éveillé. Android n'accorde le micro qu'à un service lancé
 * depuis l'appli ouverte : après un redémarrage du téléphone, il faut l'ouvrir une fois.
 */
class ServiceJarvis : Service() {
    private val portee = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var eveille: PowerManager.WakeLock? = null

    private val jarvis get() = (application as CcsAppli).depot.jarvis

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        NotifsJarvis.canaux(this)
        if (!premierPlan()) { stopSelf(); return START_NOT_STICKY }
        if (intent?.action == ACTION_ARRETER) {
            jarvis.ecoutePermanente = false
            stopSelf()
            return START_NOT_STICKY
        }
        if (eveille != null) return START_NOT_STICKY
        val depot = (application as CcsAppli).depot
        if (!depot.demarrerSiBesoin() || !jarvis.microPermis() || !jarvis.commencerVeille()) {
            stopSelf()
            return START_NOT_STICKY
        }
        @android.annotation.SuppressLint("WakelockTimeout")   // voulu : rendu par onDestroy
        eveille = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ccs:jarvis").apply { acquire() }
        portee.launch {
            jarvis.etat.collect { e ->
                runCatching { NotificationManagerCompat.from(this@ServiceJarvis).notify(NotifsJarvis.ID_ECOUTE, NotifsJarvis.ecoute(this@ServiceJarvis, e)) }
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        portee.cancel()
        if (jarvis.enCours) jarvis.terminer()
        jarvis.finirVeille()
        eveille?.release()
        eveille = null
        super.onDestroy()
    }

    private fun premierPlan(): Boolean = try {
        val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
        ServiceCompat.startForeground(this, NotifsJarvis.ID_ECOUTE, NotifsJarvis.ecoute(this, jarvis.etat.value), type)
        true
    } catch (_: Exception) {
        false                                         // micro refusé, ou lancé en arrière-plan
    }

    companion object {
        const val ACTION_ARRETER = "com.mawena.ccs.action.JARVIS_ARRETER"

        /** Lance ou arrête l'écoute selon le choix gardé. À appeler depuis l'appli ouverte. */
        fun appliquer(ctx: Context) {
            val depot = (ctx.applicationContext as CcsAppli).depot
            if (depot.jarvis.ecoutePermanente && depot.jarvis.microPermis() && depot.coffre.lire() != null) {
                runCatching { ContextCompat.startForegroundService(ctx, Intent(ctx, ServiceJarvis::class.java)) }
            } else {
                arreter(ctx)
            }
        }

        fun arreter(ctx: Context) {
            ctx.stopService(Intent(ctx, ServiceJarvis::class.java))
        }
    }
}

/** Boutons « Confirmer » et « Annuler » d'une notification de Jarvis. */
class RecepteurJarvis : android.content.BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getStringExtra(EXTRA_ID) ?: return
        val depot = (context.applicationContext as CcsAppli).depot
        if (depot.demarrerSiBesoin()) depot.jarvis.repondre(id, intent.action == ACTION_OUI)
    }

    companion object {
        const val ACTION_OUI = "com.mawena.ccs.action.JARVIS_OUI"
        const val ACTION_NON = "com.mawena.ccs.action.JARVIS_NON"
        const val EXTRA_ID = "id"
    }
}
