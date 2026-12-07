package com.mawena.ccs.ui.chat

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.ElementFil
import com.mawena.ccs.logique.ImagesJointes
import com.mawena.ccs.ui.visionneuse.GalerieImages
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private val COTE_VIGNETTE = 72.dp
private const val COTE_GRAND = 1600

/** Vignettes décodées, par « uuid#rang » (quelques Mo). */
private val vignettes = object : LruCache<String, Bitmap>(6 * 1024 * 1024) {
    override fun sizeOf(key: String, value: Bitmap): Int = value.byteCount
}

/** Décode des octets d'image sous-échantillonnés (hors du fil principal). Null si illisible. */
private fun decoder(o: ByteArray, cote: Int, couvrir: Boolean): Bitmap? {
    val bornes = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(o, 0, o.size, bornes)
    if (bornes.outWidth <= 0 || bornes.outHeight <= 0) return null
    val n = ImagesJointes.echantillon(bornes.outWidth, bornes.outHeight, cote, couvrir)
    return BitmapFactory.decodeByteArray(o, 0, o.size, BitmapFactory.Options().apply { inSampleSize = n })
}

private suspend fun vignettesDe(uuid: String, octets: List<ByteArray>, cotePx: Int): List<Pair<Int, Bitmap>> =
    withContext(Dispatchers.Default) {
        octets.mapIndexedNotNull { i, o ->
            val cle = "$uuid#$i"
            (vignettes.get(cle) ?: decoder(o, cotePx, couvrir = true)?.also { vignettes.put(cle, it) })?.let { i to it }
        }
    }

/**
 * Vignettes des images jointes à un message de l'utilisateur, relues à la demande quand la bulle
 * paraît (le fil est paresseux) ; un toucher ouvre la galerie plein écran. Tant qu'elles ne sont pas
 * là, ou si elles ne se lisent pas, `repli` (le simple compte) s'affiche.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VignettesMessage(e: ElementFil.MsgToi, charger: (suspend (String, Boolean) -> List<ByteArray>?)?, repli: @Composable () -> Unit) {
    if (charger == null || e.msgId.isEmpty()) {
        repli()
        return
    }
    val frais = e.cle.startsWith("u")              // bulle du direct (« u… »), pas de l'historique (« h… »)
    val cotePx = with(LocalDensity.current) { COTE_VIGNETTE.roundToPx() }
    var octets by remember(e.msgId) { mutableStateOf<List<ByteArray>>(emptyList()) }
    var vues by remember(e.msgId) { mutableStateOf<List<Pair<Int, Bitmap>>>(emptyList()) }
    LaunchedEffect(e.msgId) {
        val o = try {
            charger(e.msgId, frais)
        } catch (x: CancellationException) {
            throw x
        } catch (x: Exception) {
            null
        } ?: return@LaunchedEffect
        vues = vignettesDe(e.msgId, o, cotePx)
        octets = o
    }
    if (vues.isEmpty()) {
        repli()
        return
    }
    var grand by remember(e.msgId) { mutableIntStateOf(-1) }
    FlowRow(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        vues.forEach { (i, bmp) ->
            val ib = remember(bmp) { bmp.asImageBitmap() }
            Image(
                ib, "Image jointe ${i + 1}",
                Modifier.size(COTE_VIGNETTE).clip(RoundedCornerShape(8.dp)).clickable { grand = i },
                contentScale = ContentScale.Crop,
            )
        }
    }
    if (grand >= 0) {
        val sources = remember(octets) { List(octets.size) { "Image ${it + 1}" } }
        GalerieImages(sources, grand, fermer = { grand = -1 }) { s ->
            val i = sources.indexOf(s)
            octets.getOrNull(i)?.let { o -> withContext(Dispatchers.Default) { decoder(o, COTE_GRAND, couvrir = false) } }
        }
    }
}
