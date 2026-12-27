package com.mawena.ccs.jarvis

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer

/**
 * « Hey Jarvis » reconnu sur le téléphone (modèles openWakeWord, comme la page web de Jarvis) : rien
 * ne part tant qu'il n'est pas dit. Un bloc de 80 ms à la fois, sur un seul fil.
 *
 * Deux modèles : celui d'origine (anglais) décide seul quand il est sûr ; sinon le modèle français doit
 * l'être, et l'autre avoir au moins un doute. Mêmes seuils dans `web/eveil.js` de Jarvis.
 */
class MotEveil(lire: (String) -> ByteArray) : AutoCloseable {
    private val env = OrtEnvironment.getEnvironment()
    private val spectre: OrtSession
    private val empreinte: OrtSession
    private val mot: OrtSession
    private val motFr: OrtSession

    private val brut = FloatArray(BLOC + 480)               // le bloc et 3 trames de recouvrement
    private val trames = FloatArray(76 * 32)
    private val empreintes = FloatArray(16 * 96)
    private var remplies = 0

    init {
        val o = OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(1)
            setInterOpNumThreads(1)
        }
        spectre = env.createSession(lire("melspectrogram.onnx"), o)
        empreinte = env.createSession(lire("embedding_model.onnx"), o)
        mot = env.createSession(lire("hey_jarvis_v0.1.onnx"), o)
        motFr = env.createSession(lire("hey_jarvis_fr.onnx"), o)
        vider()
    }

    fun vider() {
        brut.fill(0f)
        trames.fill(1f)
        remplies = 0
    }

    /** Vrai quand le mot vient d'être dit. */
    fun ajouter(bloc: ShortArray): Boolean {
        require(bloc.size == BLOC)
        decaler(brut, BLOC)
        for (i in bloc.indices) brut[brut.size - BLOC + i] = bloc[i].toFloat()   // échelle int16, comme à l'entraînement
        val s = calculer(spectre, brut, longArrayOf(1, brut.size.toLong()))
        val n = minOf(s.size, trames.size)
        decaler(trames, n)
        for (i in 0 until n) trames[trames.size - n + i] = s[s.size - n + i] / 10 + 2
        val e = calculer(empreinte, trames, longArrayOf(1, 76, 32, 1))
        decaler(empreintes, 96)
        e.copyInto(empreintes, empreintes.size - 96, 0, 96)
        if (++remplies < 16) return false
        val forme = longArrayOf(1, 16, 96)
        val origine = calculer(mot, empreintes, forme)[0]
        if (origine < DOUTE) return false
        if (origine < SUR && calculer(motFr, empreintes, forme)[0] < SUR_FR) return false
        vider()
        return true
    }

    private fun decaler(t: FloatArray, n: Int) = System.arraycopy(t, n, t, 0, t.size - n)

    private fun calculer(session: OrtSession, entree: FloatArray, forme: LongArray): FloatArray =
        OnnxTensor.createTensor(env, FloatBuffer.wrap(entree), forme).use { t ->
            session.run(mapOf(session.inputNames.first() to t)).use { r ->
                val b = (r[0] as OnnxTensor).floatBuffer
                FloatArray(b.remaining()).also { b.get(it) }
            }
        }

    override fun close() {
        spectre.close()
        empreinte.close()
        mot.close()
        motFr.close()
    }

    companion object {
        const val BLOC = com.mawena.ccs.logique.Jarvis.BLOC
        const val SUR = 0.95f
        const val DOUTE = 0.002f
        const val SUR_FR = 0.99f
    }
}
