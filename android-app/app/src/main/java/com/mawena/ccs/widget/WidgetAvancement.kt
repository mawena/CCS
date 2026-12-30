package com.mawena.ccs.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.view.View
import android.widget.RemoteViews
import com.mawena.ccs.CcsAppli
import com.mawena.ccs.MainActivity
import com.mawena.ccs.R
import com.mawena.ccs.logique.DonneesWidget
import com.mawena.ccs.logique.LigneWidget
import com.mawena.ccs.logique.Widget
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.ChatOuvert
import com.mawena.ccs.reseau.EtatConnexion
import com.mawena.ccs.reseau.ListeChats
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Widget d'écran d'accueil (phase 71) : les sessions en cours avec leurs barres « Tâche » et
 * « Global » et leur libellé, [Widget.MAX] au plus ; un toucher ouvre l'appli sur Sessions.
 *
 * Données : gardées dans des préférences à part (`ccs-widget`), écrites par [publier] chaque fois
 * que l'appli lit `chat.list` (écran Sessions, veille de fond), et relues par le système toutes
 * les 30 min (`updatePeriodMillis`), où le widget fait lui-même un `chat.list` court.
 */
class WidgetAvancement : AppWidgetProvider() {

    override fun onUpdate(context: Context, gestionnaire: AppWidgetManager, ids: IntArray) {
        val ctx = context.applicationContext
        dessiner(ctx, gestionnaire, ids, lire(ctx))
        val depot = (ctx as? CcsAppli)?.depot ?: return
        val fin = goAsync()
        depot.portee.launch {
            try {
                val chats = lireChats(ctx)
                if (chats != null) ecrire(ctx, chats)
                else if (depot.coffre.lire() == null) vider(ctx)
            } catch (_: Exception) {
                // pas de réseau, serveur muet : les données d'avant restent affichées
            } finally {
                fin.finish()
            }
        }
    }

    companion object {
        private const val PREFS = "ccs-widget"
        private const val CLE = "donnees"
        /** goAsync laisse une dizaine de secondes au récepteur. */
        private const val DELAI_MS = 9_000L

        /**
         * `chat.list` sans déranger l'appli : par son client s'il est déjà connecté, sinon par
         * une connexion d'un instant, fermée aussitôt (pas de WebSocket laissé ouvert en fond).
         * Null : pas d'identifiants, ou pas de réponse à temps.
         */
        private suspend fun lireChats(ctx: CcsAppli): List<ChatOuvert>? {
            val depot = ctx.depot
            val i = depot.coffre.lire()?.takeIf { it.serveur == depot.adresse.lire() } ?: return null
            if (depot.client.etat.value is EtatConnexion.Connecte && depot.client.compte.value.isEmpty()) {
                return withTimeoutOrNull(DELAI_MS) { depot.client.appeler("chat.list", ListeChats.serializer()).chats }
            }
            val c = CcsClient(depot.http, depot.portee, delaiAppelMs = DELAI_MS, prefs = depot.prefs)
            c.demarrer(i)
            return try {
                withTimeoutOrNull(DELAI_MS) { c.appeler("chat.list", ListeChats.serializer()).chats }
            } finally {
                c.arreter()
            }
        }

        /** Sessions lues par l'appli ; rien si ce sont celles d'un autre compte qu'on regarde. */
        fun publier(ctx: Context, chats: List<ChatOuvert>) {
            if ((ctx.applicationContext as? CcsAppli)?.depot?.client?.compte?.value.orEmpty().isEmpty()) ecrire(ctx, chats)
        }

        /** Garde les sessions et redessine les widgets posés. */
        private fun ecrire(ctx: Context, chats: List<ChatOuvert>) {
            val d = Widget.depuis(chats, System.currentTimeMillis())
            val app = ctx.applicationContext
            app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(CLE, Widget.encoder(d)).apply()
            toutRedessiner(app, d)
        }

        /** Déconnexion : plus rien de gardé, le widget dit « Ouvre CCS ». */
        fun vider(ctx: Context) {
            val app = ctx.applicationContext
            app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove(CLE).apply()
            toutRedessiner(app, null)
        }

        private fun lire(ctx: Context): DonneesWidget? =
            Widget.decoder(ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(CLE, null))

        private fun toutRedessiner(ctx: Context, d: DonneesWidget?) {
            val g = AppWidgetManager.getInstance(ctx) ?: return
            val ids = runCatching { g.getAppWidgetIds(ComponentName(ctx, WidgetAvancement::class.java)) }.getOrNull()
            if (ids == null || ids.isEmpty()) return
            dessiner(ctx, g, ids, d)
        }

        private fun dessiner(ctx: Context, g: AppWidgetManager, ids: IntArray, d: DonneesWidget?) {
            if (ids.isEmpty()) return
            val vues = vue(ctx, d)
            for (id in ids) g.updateAppWidget(id, vues)
        }

        private fun vue(ctx: Context, d: DonneesWidget?): RemoteViews {
            val v = RemoteViews(ctx.packageName, R.layout.widget_avancement)
            v.setTextViewText(R.id.widget_titre, Widget.TITRE)
            v.removeAllViews(R.id.widget_lignes)
            val vide = Widget.messageVide(d)
            if (vide != null) {
                v.setTextViewText(R.id.widget_vide, vide)
                v.setViewVisibility(R.id.widget_vide, View.VISIBLE)
            } else {
                v.setViewVisibility(R.id.widget_vide, View.GONE)
                d?.lignes?.forEach { v.addView(R.id.widget_lignes, ligne(ctx, it)) }
            }
            val pied = Widget.pied(d)
            v.setTextViewText(R.id.widget_pied, pied)
            v.setViewVisibility(R.id.widget_pied, if (pied.isEmpty()) View.GONE else View.VISIBLE)
            v.setOnClickPendingIntent(R.id.widget_racine, ouvrir(ctx))
            return v
        }

        private fun ligne(ctx: Context, l: LigneWidget): RemoteViews {
            val v = RemoteViews(ctx.packageName, R.layout.widget_ligne)
            v.setTextViewText(R.id.ligne_titre, l.titre)
            v.setTextViewText(R.id.ligne_etat, Widget.sousTitre(l))
            val tache = l.tache
            if (tache == null) {
                v.setViewVisibility(R.id.ligne_barres, View.GONE)
                return v
            }
            v.setViewVisibility(R.id.ligne_barres, View.VISIBLE)
            v.setTextViewText(R.id.ligne_tache_texte, Widget.texteBarre("Tâche", tache))
            v.setProgressBar(R.id.ligne_tache, 100, tache, false)
            val global = l.global
            val montre = if (global != null) View.VISIBLE else View.GONE
            v.setViewVisibility(R.id.ligne_global_texte, montre)
            v.setViewVisibility(R.id.ligne_global, montre)
            if (global != null) {
                v.setTextViewText(R.id.ligne_global_texte, Widget.texteBarre("Global", global))
                v.setProgressBar(R.id.ligne_global, 100, global, false)
            }
            return v
        }

        /** Ouvre l'appli sur l'onglet Sessions (même action que le raccourci « Sessions »). */
        private fun ouvrir(ctx: Context): PendingIntent {
            val i = Intent(ctx, MainActivity::class.java)
                .setAction(MainActivity.RACCOURCI_SESSIONS)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            return PendingIntent.getActivity(ctx, 0, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }
    }
}
