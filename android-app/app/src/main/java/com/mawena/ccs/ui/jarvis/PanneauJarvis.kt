package com.mawena.ccs.ui.jarvis

import android.app.Activity
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.OpenInFull
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mawena.ccs.jarvis.AssistantJarvis

/**
 * Jarvis au-dessus de la saisie d'un chat, au courant de cette session ([idChat]) : il écoute, on
 * lit ce qu'il répond, les actions à confirmer le restent à l'écran. [agrandir] : la conversation
 * continue sur l'écran Jarvis. Quitter le chat l'arrête.
 */
@Composable
fun PanneauJarvis(jarvis: AssistantJarvis, idChat: String, agrandir: () -> Unit, parler: () -> Unit) {
    val contexte by jarvis.contexte.collectAsStateWithLifecycle()
    val ctx = LocalContext.current
    DisposableEffect(jarvis, idChat) {
        onDispose {
            if (!jarvis.enGrand && (ctx as? Activity)?.isChangingConfigurations != true) jarvis.quitterSession(idChat)
        }
    }
    val session = contexte?.takeIf { it.id == idChat } ?: return
    val etat by jarvis.etat.collectAsStateWithLifecycle()
    val journal by jarvis.journal.collectAsStateWithLifecycle()
    val confirmations by jarvis.confirmations.collectAsStateWithLifecycle()
    val radio by jarvis.radio.collectAsStateWithLifecycle()
    // appli en arrière-plan sans écoute permanente ; « en grand » arrête aussi ce chat, mais la conversation continue
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { if (!jarvis.enGrand) jarvis.quitterEcran() }

    Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.fillMaxWidth()) {
            HorizontalDivider()
            Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Jarvis · ${titre(etat)}", style = MaterialTheme.typography.titleSmall)
                    Text(
                        session.nom, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                IconButton(onClick = { jarvis.enGrand = true; agrandir() }) { Icon(Icons.Filled.OpenInFull, "Ouvrir Jarvis en grand") }
                IconButton(onClick = { jarvis.quitterSession(idChat) }) { Icon(Icons.Filled.Close, "Fermer Jarvis") }
            }
            if (journal.isNotEmpty()) Journal(journal, Modifier.heightIn(max = 180.dp))
            radio?.let { RadioEnCours(it.titre, jarvis::arreterRadio) }
            for (c in confirmations) Confirmation(c, jarvis)
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Bouton(jarvis, etat) { if (jarvis.enCours) jarvis.basculer() else parler() }
                Text(
                    if (jarvis.enCours) "Parle : « dis-lui de… », « qu'est-ce qu'il a fait ? »" 
                    else if (etat == AssistantJarvis.Etat.Veille) "Dis « Hey Jarvis », ou touche le micro."
                    else "Touche le micro pour parler de cette session.",
                    Modifier.weight(1f), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}
