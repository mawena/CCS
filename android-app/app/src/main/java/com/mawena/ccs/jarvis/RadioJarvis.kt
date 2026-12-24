package com.mawena.ccs.jarvis

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.PowerManager
import android.util.Log

/**
 * Une radio demandée à Jarvis, jouée par l'appli, écran éteint compris. Elle baisse pendant une
 * conversation. Tout se passe sur le fil principal.
 */
class RadioJarvis(ctx: Context, url: String, val titre: String, private val surPanne: () -> Unit) {
    private var volume = 1f
    private var baissee = false
    private var prete = false
    private var voulue = true
    private var lecteur: MediaPlayer? = MediaPlayer().apply {
        setAudioAttributes(
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build(),
        )
        setWakeMode(ctx, PowerManager.PARTIAL_WAKE_LOCK)
        setOnPreparedListener { prete = true; regler(); if (voulue) it.start() }
        setOnErrorListener { _, quoi, detail -> Log.w("Jarvis", "radio : $quoi/$detail"); panne(); true }
        setOnCompletionListener { panne() }           // un direct ne finit pas : flux coupé
    }

    init {
        try {
            lecteur?.run { setDataSource(url); prepareAsync() }
        } catch (e: Exception) {
            Log.w("Jarvis", "radio", e)
            fermer()
            throw e
        }
    }

    private fun panne() {
        if (lecteur == null) return
        fermer()
        surPanne()
    }

    private fun regler() {
        val v = if (baissee) volume * 0.15f else volume
        lecteur?.setVolume(v, v)
    }

    fun jouer(oui: Boolean) {
        voulue = oui
        if (prete) lecteur?.run { if (oui) start() else pause() }
    }

    fun volume(pourcent: Int) {
        volume = pourcent.coerceIn(0, 100) / 100f
        regler()
    }

    fun baisser(oui: Boolean) {
        baissee = oui
        regler()
    }

    fun fermer() {
        val l = lecteur
        lecteur = null
        l?.release()
    }
}
