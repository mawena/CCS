package com.mawena.ccs.jarvis

import android.annotation.SuppressLint
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.os.Build
import android.util.Log
import com.mawena.ccs.logique.GardeEcho
import com.mawena.ccs.logique.Jarvis
import java.util.concurrent.LinkedBlockingQueue

private const val TAG = "Jarvis"

/** Micro à 16 kHz, par blocs de 80 ms donnés à [surBloc] sur son propre fil. */
class MicroJarvis(private val surBloc: (ShortArray) -> Unit, private val surPanne: () -> Unit) : Thread("jarvis-micro") {
    @Volatile private var actif = true

    fun arreter() {
        actif = false
    }

    @SuppressLint("MissingPermission")              // vérifiée avant chaque démarrage
    private fun ouvrir(): AudioRecord {
        val min = AudioRecord.getMinBufferSize(16_000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val b = AudioRecord.Builder()
            .setAudioFormat(
                AudioFormat.Builder().setSampleRate(16_000).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setChannelMask(AudioFormat.CHANNEL_IN_MONO).build(),
            )
            .setBufferSizeInBytes(maxOf(min, 32_000))      // une seconde : le calcul peut prendre du retard
        if (Build.VERSION.SDK_INT >= 30) {
            // Écho retiré par le téléphone (on peut couper la parole à Jarvis), sans priver les autres
            // applis du micro : l'écoute permanente doit rester la moins prioritaire.
            b.setAudioSource(MediaRecorder.AudioSource.VOICE_COMMUNICATION).setPrivacySensitive(false)
        } else {
            b.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
        }
        return b.build()
    }

    override fun run() {
        var r: AudioRecord? = null
        var echo: AcousticEchoCanceler? = null
        try {
            r = ouvrir()
            echo = runCatching { AcousticEchoCanceler.create(r.audioSessionId)?.apply { enabled = true } }.getOrNull()
            r.startRecording()
            while (actif) {
                val bloc = ShortArray(Jarvis.BLOC)
                var lus = 0
                while (lus < bloc.size && actif) {
                    val n = r.read(bloc, lus, bloc.size - lus)
                    check(n > 0) { "lecture du micro : $n" }
                    lus += n
                }
                if (actif) surBloc(bloc)
            }
        } catch (e: Exception) {
            Log.w(TAG, "micro", e)
            if (actif) surPanne()
        } finally {
            echo?.release()
            runCatching { r?.stop() }
            r?.release()
        }
    }
}

/** Voix de Jarvis, jouée au fil de son arrivée et coupée net quand on lui parle. [garde] apprend ce qui sort. */
class HautParleurJarvis(private val garde: GardeEcho) : AutoCloseable {
    private class Morceau(val pcm: ByteArray, val tour: Int)

    private val file = LinkedBlockingQueue<Morceau>()
    @Volatile private var tour = 0
    @Volatile private var ecrites = 0L               // trames remises à la piste depuis la dernière coupure
    @Volatile private var ferme = false
    private val piste = AudioTrack.Builder()
        .setAudioAttributes(
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
        )
        .setAudioFormat(
            AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(Jarvis.FREQUENCE_VOIX)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build(),
        )
        .setTransferMode(AudioTrack.MODE_STREAM)
        .setBufferSizeInBytes(
            AudioTrack.getMinBufferSize(Jarvis.FREQUENCE_VOIX, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT),
        )
        .build()

    /** Secondes de son en attente dans la piste : ce qu'on y écrit s'entend jusque-là. */
    private val tampon = piste.bufferSizeInFrames.toDouble() / Jarvis.FREQUENCE_VOIX

    private val fil = Thread({
        try {
            while (!ferme) ecrire(file.take())
        } catch (_: InterruptedException) {
        } finally {
            piste.release()
        }
    }, "jarvis-voix")

    init {
        piste.play()
        fil.start()
    }

    private fun ecrire(m: Morceau) {
        var i = 0
        while (i < m.pcm.size && m.tour == tour && !ferme) {
            val n = piste.write(m.pcm, i, minOf(PAS, m.pcm.size - i))
            if (n <= 0) return
            val t = heure()
            garde.sortie(GardeEcho.niveau(m.pcm, i, n), t, t + n / 2.0 / Jarvis.FREQUENCE_VOIX + tampon)
            i += n
            synchronized(this) { if (m.tour == tour) ecrites += n / 2 }
        }
    }

    fun jouer(pcm: ByteArray) {
        if (pcm.size >= 2) file.put(Morceau(pcm, tour))
    }

    val parle: Boolean
        get() = file.isNotEmpty() || synchronized(this) { (piste.playbackHeadPosition.toLong() and 0xFFFF_FFFFL) < ecrites }

    fun couper() = synchronized(this) {
        tour++
        file.clear()
        ecrites = 0
        piste.pause()
        piste.flush()
        piste.play()
        garde.couper(heure() + SORTIE)
    }

    override fun close() {
        ferme = true
        garde.couper(heure() + SORTIE)
        runCatching { piste.pause() }
        fil.interrupt()
    }

    companion object {
        private const val PAS = 1920                  // 40 ms
        private const val SORTIE = 0.1                // déjà dans la carte son quand on coupe

        /** Horloge commune à la voix et au micro, en secondes. */
        fun heure() = android.os.SystemClock.elapsedRealtime() / 1000.0
    }
}
