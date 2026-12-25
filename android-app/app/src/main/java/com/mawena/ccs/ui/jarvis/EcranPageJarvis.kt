package com.mawena.ccs.ui.jarvis

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.webkit.CookieManager
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.mawena.ccs.logique.Jarvis
import com.mawena.ccs.ui.BarreHaut
import com.mawena.ccs.ui.ModeleAppli
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * La page de Jarvis dans l'appli : sessions suivies et pilotées, médias, comptes. Portier demande de
 * se connecter la première fois. Les liens des cartes s'ouvrent dans le navigateur, et le micro
 * n'est accordé qu'à cette page.
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun EcranPageJarvis(modele: ModeleAppli, retour: () -> Unit) {
    var adresse by remember { mutableStateOf<String?>(null) }
    var erreur by remember { mutableStateOf<String?>(null) }
    var essai by remember { mutableIntStateOf(0) }
    var progression by remember { mutableIntStateOf(0) }
    var vue by remember { mutableStateOf<WebView?>(null) }
    var microDemande by remember { mutableStateOf<PermissionRequest?>(null) }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { oui ->
        microDemande?.let { if (oui) it.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) else it.deny() }
        microDemande = null
    }

    LaunchedEffect(essai) {
        erreur = null
        try {
            val u = modele.depot.client.appeler("jarvis.page").jsonObject["url"]?.jsonPrimitive?.contentOrNull
            if (u != null && Jarvis.dansLaPage(u, u)) adresse = u else erreur = "Adresse de Jarvis invalide (réglage jarvis.url)."
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            erreur = e.message ?: "Jarvis ne répond pas."
        }
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        BarreHaut("Jarvis", sousTitre = "Sessions, médias et comptes", retour = retour) {
            IconButton(onClick = { if (erreur == null) vue?.reload() else essai++ }) { Icon(Icons.Filled.Refresh, "Recharger") }
        }
        if (erreur == null && progression in 0..99) LinearProgressIndicator({ progression / 100f }, Modifier.fillMaxWidth())
        val page = adresse
        val panne = erreur
        if (panne != null) {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Jarvis ne répond pas", style = MaterialTheme.typography.titleMedium)
                Text(panne, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Button(onClick = { essai++ }) { Text("Réessayer") }
            }
        } else if (page != null) {
            AndroidView(
                modifier = Modifier.fillMaxSize(),
                factory = { ctx ->
                    WebView(ctx).apply {
                        settings.javaScriptEnabled = true
                        settings.domStorageEnabled = true
                        settings.mediaPlaybackRequiresUserGesture = false
                        settings.allowFileAccess = false
                        settings.allowContentAccess = false
                        CookieManager.getInstance().setAcceptCookie(true)
                        webViewClient = object : WebViewClient() {
                            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                                val url = request.url
                                if (!request.isForMainFrame || Jarvis.dansLaPage(url.toString(), page)) return false
                                if (url.scheme == "https") runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, url)) }
                                return true
                            }

                            override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) { progression = 0 }

                            // le titre est déjà dans la barre de l'appli
                            override fun onPageFinished(view: WebView, url: String?) {
                                progression = 100
                                view.evaluateJavascript("document.documentElement.classList.add('integre')", null)
                            }

                            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                                if (request.isForMainFrame) erreur = error.description?.toString() ?: "Page injoignable."
                            }
                        }
                        webChromeClient = object : WebChromeClient() {
                            override fun onProgressChanged(view: WebView, newProgress: Int) { progression = newProgress }

                            override fun onPermissionRequest(request: PermissionRequest) {
                                val voulu = PermissionRequest.RESOURCE_AUDIO_CAPTURE
                                when {
                                    request.origin.host != Uri.parse(page).host || voulu !in request.resources -> request.deny()
                                    modele.depot.jarvis.microPermis() -> request.grant(arrayOf(voulu))
                                    else -> { microDemande = request; permission.launch(Manifest.permission.RECORD_AUDIO) }
                                }
                            }
                        }
                        loadUrl(page)
                        vue = this
                    }
                },
                onRelease = { vue = null; it.destroy() },
            )
        }
    }
}
