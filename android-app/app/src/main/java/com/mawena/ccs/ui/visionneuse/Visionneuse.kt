package com.mawena.ccs.ui.visionneuse

import android.graphics.Bitmap
import android.graphics.Color as CouleurAndroid
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.widget.MediaController
import android.widget.VideoView
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.rememberTransformableState
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.InsertDriveFile
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

/*
 * Visionneuse native plein écran (`web/viewer.js`) : image zoomable, galerie des images d'une
 * conversation, lecteur vidéo ou son, PDF page par page, fiche Télécharger / Partager.
 */

private const val ZOOM_MAX = 8f

/**
 * Image zoomable : pincer pour zoomer (1 à 8), glisser une fois zoomée, double toucher pour revenir.
 * Sans zoom, un glissement d'un doigt passe au parent (la galerie change alors d'image).
 */
@Composable
fun ImageZoom(b: Bitmap, modifier: Modifier = Modifier, description: String? = null) {
    var echelle by remember(b) { mutableFloatStateOf(1f) }
    var decalage by remember(b) { mutableStateOf(Offset.Zero) }
    var taille by remember { mutableStateOf(IntSize.Zero) }
    fun borner(o: Offset): Offset {
        val mx = taille.width * (echelle - 1f) / 2f
        val my = taille.height * (echelle - 1f) / 2f
        return Offset(o.x.coerceIn(-mx, mx), o.y.coerceIn(-my, my))
    }
    val etat = rememberTransformableState { zoom, pan, _ ->
        echelle = (echelle * zoom).coerceIn(1f, ZOOM_MAX)
        decalage = if (echelle == 1f) Offset.Zero else borner(decalage + pan * echelle)
    }
    val im = remember(b) { b.asImageBitmap() }
    Box(
        modifier.fillMaxSize()
            .onSizeChanged { taille = it }
            .pointerInput(b) {
                detectTapGestures(onDoubleTap = { p ->
                    if (echelle > 1f) { echelle = 1f; decalage = Offset.Zero } else {
                        echelle = 2.5f
                        decalage = borner(Offset(taille.width / 2f - p.x, taille.height / 2f - p.y) * 1.5f)
                    }
                })
            }
            .transformable(etat, canPan = { echelle > 1f }),
        contentAlignment = Alignment.Center,
    ) {
        Image(
            im, description,
            Modifier.fillMaxSize().graphicsLayer(scaleX = echelle, scaleY = echelle, translationX = decalage.x, translationY = decalage.y),
            contentScale = ContentScale.Fit,
        )
    }
}

/**
 * Galerie plein écran des images d'une conversation : glisser pour passer de l'une à l'autre,
 * pincer pour zoomer. `charger` rend l'image d'une source (null si elle ne s'affiche pas).
 */
@Composable
fun GalerieImages(sources: List<String>, depart: Int, fermer: () -> Unit, charger: suspend (String) -> Bitmap?) {
    Dialog(onDismissRequest = fermer, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        val pages = rememberPagerState(initialPage = depart.coerceIn(0, maxOf(0, sources.size - 1))) { sources.size }
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            HorizontalPager(pages, Modifier.fillMaxSize(), key = { sources[it] }) { i ->
                val src = sources[i]
                val etat by produceState<Result<Bitmap?>?>(null, src) {
                    value = try { Result.success(charger(src)) } catch (e: CancellationException) { throw e } catch (e: Exception) { Result.failure(e) }
                }
                val e = etat
                val bmp = e?.getOrNull()
                when {
                    e == null -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Color.White) }
                    bmp == null -> Box(Modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
                        Text("Image indisponible : ${src.substringAfterLast('/')}", color = Color.White)
                    }
                    else -> ImageZoom(bmp, description = src.substringAfterLast('/'))
                }
            }
            Row(
                Modifier.fillMaxWidth().background(Color.Black.copy(alpha = 0.45f)).padding(top = 28.dp, start = 8.dp, end = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    if (sources.size > 1) "${pages.currentPage + 1} / ${sources.size}" else "",
                    Modifier.weight(1f).padding(start = 8.dp), color = Color.White,
                )
                IconButton(onClick = fermer) { Icon(Icons.Filled.Close, "Fermer", tint = Color.White) }
            }
        }
    }
}

/** Lecteur natif d'une vidéo ou d'un son local (VideoView et ses commandes). */
@Composable
fun VueMedia(fichier: File, son: Boolean, modifier: Modifier = Modifier) {
    var vue by remember { mutableStateOf<VideoView?>(null) }
    var commandes by remember { mutableStateOf<MediaController?>(null) }
    DisposableEffect(fichier) {
        onDispose {
            commandes?.hide()
            vue?.stopPlayback()
        }
    }
    Box(modifier.fillMaxSize().background(Color.Black), contentAlignment = Alignment.Center) {
        AndroidView(
            factory = { ctx ->
                VideoView(ctx).also { v ->
                    val mc = MediaController(ctx)
                    mc.setAnchorView(v)
                    v.setMediaController(mc)
                    v.setOnPreparedListener { v.start(); mc.show(0) }
                    v.setVideoPath(fichier.absolutePath)
                    vue = v
                    commandes = mc
                }
            },
            modifier = if (son) Modifier.fillMaxWidth().aspectRatio(16f / 9f) else Modifier.fillMaxSize(),
        )
        if (son) Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Icons.Filled.MusicNote, null, Modifier.size(72.dp), tint = Color.White.copy(alpha = 0.8f))
            Text(fichier.name.substringAfter('-'), color = Color.White)
        }
    }
}

/** PDF page par page (PdfRenderer) : défiler, pincer pour zoomer, double toucher pour revenir. */
@Composable
fun VuePdf(fichier: File, modifier: Modifier = Modifier) {
    val ouvert = remember(fichier) {
        runCatching {
            val fd = ParcelFileDescriptor.open(fichier, ParcelFileDescriptor.MODE_READ_ONLY)
            try { fd to PdfRenderer(fd) } catch (e: Exception) { fd.close(); throw e }
        }
    }
    val verrou = remember(fichier) { Mutex() }
    DisposableEffect(ouvert) {
        onDispose {
            ouvert.getOrNull()?.let { (fd, r) ->
                // une page peut être en cours de rendu : fermer sous le verrou
                kotlinx.coroutines.runBlocking { verrou.withLock { runCatching { r.close() }; runCatching { fd.close() } } }
            }
        }
    }
    val rendu = ouvert.getOrNull()?.second
    if (rendu == null) {
        Box(modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
            Text("Ce PDF ne s'ouvre pas ici (protégé ou abîmé) : télécharge-le ou partage-le.", color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        return
    }
    var echelle by remember { mutableFloatStateOf(1f) }
    var decalageX by remember { mutableFloatStateOf(0f) }
    var largeur by remember { mutableStateOf(0) }
    val liste = rememberLazyListState()
    val etat = rememberTransformableState { zoom, pan, _ ->
        echelle = (echelle * zoom).coerceIn(1f, 5f)
        val mx = largeur * (echelle - 1f) / 2f
        decalageX = if (echelle == 1f) 0f else (decalageX + pan.x * echelle).coerceIn(-mx, mx)
        if (echelle > 1f) liste.dispatchRawDelta(-pan.y)
    }
    BoxWithConstraints(modifier.fillMaxSize().background(Color(0xFF525659))) {
        val px = with(LocalDensity.current) { maxWidth.roundToPx() }
        LazyColumn(
            Modifier.fillMaxSize()
                .onSizeChanged { largeur = it.width }
                .pointerInput(Unit) { detectTapGestures(onDoubleTap = { echelle = 1f; decalageX = 0f }) }
                .transformable(etat, canPan = { echelle > 1f })
                .graphicsLayer(scaleX = echelle, scaleY = echelle, translationX = decalageX),
            state = liste,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(rendu.pageCount) { i ->
                // rendu à 1,5 fois la largeur de l'écran (2 048 px au plus) : net une fois zoomé
                val cible = (px * 3 / 2).coerceIn(600, 2048)
                val page by produceState<Bitmap?>(null, i, cible) {
                    value = withContext(Dispatchers.IO) {
                        verrou.withLock {
                            runCatching {
                                rendu.openPage(i).use { p ->
                                    val h = (cible.toLong() * p.height / maxOf(1, p.width)).toInt().coerceIn(1, 4096)
                                    Bitmap.createBitmap(cible, h, Bitmap.Config.ARGB_8888).also { b ->
                                        b.eraseColor(CouleurAndroid.WHITE)
                                        p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                                    }
                                }
                            }.getOrNull()
                        }
                    }
                }
                val b = page
                if (b == null) {
                    Box(Modifier.fillMaxWidth().aspectRatio(0.707f).background(Color.White), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
                    }
                } else {
                    val im = remember(b) { b.asImageBitmap() }
                    Image(im, "Page ${i + 1}", Modifier.fillMaxWidth().aspectRatio(b.width.toFloat() / b.height), contentScale = ContentScale.FillWidth)
                }
            }
        }
        Text(
            "${rendu.pageCount} page${if (rendu.pageCount > 1) "s" else ""}",
            Modifier.align(Alignment.BottomEnd).padding(12.dp).background(Color.Black.copy(alpha = 0.55f)).padding(horizontal = 8.dp, vertical = 4.dp),
            color = Color.White, style = MaterialTheme.typography.labelSmall,
        )
    }
}

/** Fiche d'un fichier sans aperçu : son type, un message, Télécharger et Partager. */
@Composable
fun FicheFichier(nom: String, message: String, telecharger: () -> Unit, partager: () -> Unit, modifier: Modifier = Modifier) {
    Column(
        modifier.fillMaxWidth().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(Icons.Filled.InsertDriveFile, null, Modifier.size(56.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(nom, style = MaterialTheme.typography.titleMedium)
        Text(message, color = MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedButton(onClick = telecharger) { Text("Télécharger") }
        OutlinedButton(onClick = partager) { Text("Partager") }
    }
}
