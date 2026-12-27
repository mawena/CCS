package com.mawena.ccs.ui.jarvis

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mawena.ccs.jarvis.AssistantJarvis
import com.mawena.ccs.jarvis.AssistantJarvis.Etat
import com.mawena.ccs.jarvis.AssistantJarvis.Genre
import com.mawena.ccs.jarvis.ServiceJarvis
import com.mawena.ccs.logique.ConfirmationJarvis
import com.mawena.ccs.ui.BarreHaut
import com.mawena.ccs.ui.LocalAvis
import com.mawena.ccs.ui.ModeleAppli

internal fun titre(e: Etat) = when (e) {
    Etat.Arret -> "Touche pour parler"
    Etat.Veille -> "Dis « Hey Jarvis »"
    Etat.Connexion -> "Connexion… tu peux déjà parler"
    Etat.Ecoute -> "Je t'écoute"
    Etat.Parle -> "Jarvis parle"
    Etat.Action -> "J'agis…"
}

/** Plus → Parler à Jarvis : conversation de vive voix, et écoute permanente de « Hey Jarvis ». */
@Composable
fun EcranJarvis(modele: ModeleAppli, retour: () -> Unit, ouvrirPage: () -> Unit) {
    val jarvis = modele.depot.jarvis
    val ctx = LocalContext.current
    val avis = LocalAvis.current
    val etat by jarvis.etat.collectAsStateWithLifecycle()
    val veille by jarvis.veille.collectAsStateWithLifecycle()
    val journal by jarvis.journal.collectAsStateWithLifecycle()
    val confirmations by jarvis.confirmations.collectAsStateWithLifecycle()
    val radio by jarvis.radio.collectAsStateWithLifecycle()
    val demande by jarvis.demandeEcoute.collectAsStateWithLifecycle()
    val contexte by jarvis.contexte.collectAsStateWithLifecycle()
    var texte by remember { mutableStateOf("") }
    var suite by remember { mutableStateOf<(() -> Unit)?>(null) }
    val permissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (jarvis.microPermis()) suite?.invoke()
        else avis.dire("Micro refusé : autorise-le pour CCS dans les réglages d'Android.", long = true)
        suite = null
    }
    fun avecMicro(notifications: Boolean = false, action: () -> Unit) {
        val voulues = buildList {
            if (!jarvis.microPermis()) add(Manifest.permission.RECORD_AUDIO)
            if (notifications && Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (jarvis.microPermis() && !notifications) action()
        else { suite = action; permissions.launch(voulues.toTypedArray()) }
    }
    fun permanent(oui: Boolean) {
        jarvis.ecoutePermanente = oui
        if (oui) avecMicro(notifications = true) { ServiceJarvis.appliquer(ctx); nePasEndormir(ctx) } else ServiceJarvis.arreter(ctx)
    }
    LaunchedEffect(demande) {
        if (demande) {
            jarvis.demandeEcoute.value = false
            jarvis.quitterSession()                // demande venue d'ailleurs qu'un chat
            if (!jarvis.enCours) avecMicro { jarvis.demarrer() }
        }
    }
    DisposableEffect(jarvis) {
        onDispose {
            jarvis.quitterEcran()
            if ((ctx as? Activity)?.isChangingConfigurations != true) jarvis.quitterSession()
        }
    }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { jarvis.quitterEcran() }

    Column(Modifier.fillMaxSize().imePadding()) {
        BarreHaut("Jarvis", sousTitre = contexte?.let { "${titre(etat)} · ${it.nom}" } ?: titre(etat), retour = retour)
        Row(
            Modifier.fillMaxWidth().toggleable(veille, role = Role.Switch, onValueChange = ::permanent).padding(horizontal = 16.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Column(Modifier.weight(1f)) {
                Text("Écouter « Hey Jarvis »", style = MaterialTheme.typography.bodyLarge)
                Text(
                    "Même écran éteint. Reconnu sur le téléphone : rien n'est envoyé avant.",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Switch(veille, onCheckedChange = null)
        }
        LireMessages(modele)
        Row(
            Modifier.fillMaxWidth().clickable(role = Role.Button, onClick = ouvrirPage).padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Column(Modifier.weight(1f)) {
                Text("Sessions, médias et comptes", style = MaterialTheme.typography.bodyLarge)
                Text(
                    "Suivre et piloter Claude, relier l'agenda et les mails, choisir la voix.",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Journal(journal, Modifier.weight(1f))
        radio?.let { RadioEnCours(it.titre, jarvis::arreterRadio) }
        for (c in confirmations) Confirmation(c, jarvis)
        Row(
            Modifier.fillMaxWidth().padding(16.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Bouton(jarvis, etat) { if (jarvis.enCours) jarvis.basculer() else avecMicro { jarvis.basculer() } }
            fun envoyer() {
                val t = texte.trim()
                if (t.isEmpty()) return
                texte = ""
                avecMicro { jarvis.ecrire(t) }
            }
            OutlinedTextField(
                texte, { texte = it }, Modifier.weight(1f), placeholder = { Text("Ou écris à Jarvis") }, singleLine = true,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send), keyboardActions = KeyboardActions(onSend = { envoyer() }),
                trailingIcon = { IconButton(onClick = ::envoyer, enabled = texte.isNotBlank()) { Icon(Icons.AutoMirrored.Filled.Send, "Envoyer") } },
            )
        }
    }
}

/** WhatsApp, Telegram et Gmail pour Jarvis : éteint au départ, puis l'accès aux notifications est à accorder dans Android. */
@Composable
private fun LireMessages(modele: ModeleAppli) {
    val ctx = LocalContext.current
    val messages = modele.depot.messages
    val lecteurs = modele.depot.son.lecteurs
    val actif by messages.actif.collectAsStateWithLifecycle()
    val acces by lecteurs.acces.collectAsStateWithLifecycle()
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { lecteurs.actualiser() }
    fun changer(oui: Boolean) {
        messages.activer(oui)
        if (oui && !acces) lecteurs.demanderAcces(ctx)
    }
    Row(
        Modifier.fillMaxWidth().toggleable(actif, role = Role.Switch, onValueChange = ::changer).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text("Lire mes messages", style = MaterialTheme.typography.bodyLarge)
            Text(
                "WhatsApp, Telegram et Gmail, d'après leurs notifications. Jarvis trie et lit, sans répondre. Ce qu'il lit passe par Google.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (actif && !acces) TextButton(onClick = { lecteurs.demanderAcces(ctx) }, contentPadding = PaddingValues(0.dp)) {
                Text("Accès aux notifications à accorder", color = MaterialTheme.colorScheme.error)
            }
        }
        Switch(actif, onCheckedChange = null)
    }
}

@Composable
internal fun RadioEnCours(titre: String, arreter: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("Radio : $titre", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, maxLines = 1)
        TextButton(onClick = arreter) { Text("Arrêter") }
    }
}

/** Action à approuver : rien ne part sans un appui sur « Confirmer ». */
@Composable
internal fun Confirmation(c: ConfirmationJarvis, jarvis: AssistantJarvis) {
    Surface(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
        shape = RoundedCornerShape(12.dp), color = MaterialTheme.colorScheme.errorContainer,
    ) {
        Column(Modifier.padding(16.dp)) {
            Text(c.question, color = MaterialTheme.colorScheme.onErrorContainer, fontWeight = FontWeight.Medium)
            Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { jarvis.repondre(c.id, true) }) { Text("Confirmer") }
                TextButton(onClick = { jarvis.repondre(c.id, false) }) { Text("Annuler") }
            }
        }
    }
}

@Composable
internal fun Bouton(jarvis: AssistantJarvis, etat: Etat, toucher: () -> Unit) {
    val niveau by jarvis.niveau.collectAsStateWithLifecycle()
    val actif = etat != Etat.Arret && etat != Etat.Veille
    val halo by animateFloatAsState(if (actif) 1f + niveau * 0.35f else 1f, label = "halo")
    val fond = if (actif) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary
    Box(Modifier.size(84.dp), contentAlignment = Alignment.Center) {
        Box(Modifier.size(62.dp).scale(halo).clip(CircleShape).background(fond.copy(alpha = 0.25f)))
        Box(
            Modifier.size(60.dp).clip(CircleShape).background(fond).clickable(role = Role.Button, onClick = toucher)
                .semantics { contentDescription = if (actif) "Terminer la conversation" else "Parler à Jarvis" },
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                if (actif) Icons.Filled.Stop else Icons.Filled.Mic, null, Modifier.size(28.dp),
                tint = if (actif) MaterialTheme.colorScheme.onError else MaterialTheme.colorScheme.onPrimary,
            )
        }
    }
}

@Composable
internal fun Journal(lignes: List<AssistantJarvis.Ligne>, modifier: Modifier) {
    val liste = rememberLazyListState()
    LaunchedEffect(lignes.size, lignes.lastOrNull()?.texte?.length) {
        if (lignes.isNotEmpty()) liste.animateScrollToItem(lignes.lastIndex)
    }
    if (lignes.isEmpty()) {
        Column(modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Par exemple", style = MaterialTheme.typography.titleSmall)
            for (e in listOf(
                "« Qu'est-ce qui tourne en ce moment ? »",
                "« Demande à Claude de vérifier les tests de CCS »",
                "« Rappelle-moi de sortir les pâtes dans dix minutes »",
                "« Quel temps fait-il à Lomé ? »",
            )) Text(e, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        return
    }
    val ctx = LocalContext.current
    LazyColumn(
        modifier.fillMaxWidth(), state = liste, contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        items(lignes, key = { it.id }) { l ->
            val moi = l.genre == Genre.Moi
            Box(Modifier.fillMaxWidth(), contentAlignment = if (moi) Alignment.CenterEnd else Alignment.CenterStart) {
                if (l.genre == Genre.Note) {
                    Text(l.texte, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                } else Surface(
                    Modifier.fillMaxWidth(if (l.genre == Genre.Carte) 1f else 0.88f), shape = RoundedCornerShape(12.dp),
                    color = if (moi) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant,
                ) {
                    Column(Modifier.padding(12.dp)) {
                        if (l.titre.isNotEmpty()) Text(l.titre, fontWeight = FontWeight.SemiBold)
                        if (l.texte.isNotEmpty()) SelectionContainer { Text(l.texte) }
                        if (l.lien.startsWith("https://")) TextButton(onClick = {
                            runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(l.lien))) }
                        }) { Text("Ouvrir") }
                    }
                }
            }
        }
    }
}

/** Demande une fois à Android de ne pas endormir CCS : sinon l'écoute s'arrête au bout d'un moment. */
@SuppressLint("BatteryLife")
private fun nePasEndormir(ctx: android.content.Context) {
    val p = ctx.getSystemService(PowerManager::class.java) ?: return
    if (p.isIgnoringBatteryOptimizations(ctx.packageName)) return
    runCatching {
        ctx.startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${ctx.packageName}")))
    }
}
