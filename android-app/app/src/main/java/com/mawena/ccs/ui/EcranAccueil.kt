package com.mawena.ccs.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.mawena.ccs.reseau.Accueil
import com.mawena.ccs.reseau.BriefAccueil
import com.mawena.ccs.reseau.Cartes
import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.EtatConnexion
import com.mawena.ccs.reseau.EtatParc
import com.mawena.ccs.reseau.SessionParc
import com.mawena.ccs.reseau.texte
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

private val Bon = Color(0xFF2E9E5B)
private const val BRIEF_MS = 300_000L

/**
 * Accueil (`accueil.js`) : sessions de toutes les machines (celles qui attendent d'abord), journée,
 * messages à lire triés par Jarvis, machines. Deux lectures indépendantes, `jarvis.state` et le brief
 * de Jarvis : l'une en panne n'empêche pas l'autre. Comptes et entretien : `EcranComptes`.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EcranAccueil(
    modele: ModeleAppli,
    ouvrirJarvis: () -> Unit,
    ouvrirComptes: () -> Unit,
    ouvrirSessions: () -> Unit,
    ouvrirReseau: () -> Unit,
) {
    val etat by modele.etat.collectAsStateWithLifecycle()
    val client = modele.depot.client
    val avis = LocalAvis.current
    val portee = rememberCoroutineScope()
    val cycle = LocalLifecycleOwner.current.lifecycle
    var parc by remember { mutableStateOf<EtatParc?>(null) }
    var brief by remember { mutableStateOf<BriefAccueil?>(null) }
    var compte by remember { mutableStateOf<String?>(null) }
    var erreurParc by remember { mutableStateOf<String?>(null) }
    var erreurBrief by remember { mutableStateOf<String?>(null) }
    var lecture by remember { mutableStateOf(false) }
    var briefLu by remember { mutableStateOf(0L) }
    val connecte = etat is EtatConnexion.Connecte

    suspend fun lire(frais: Boolean) = coroutineScope {
        lecture = true
        launch {
            try {
                parc = client.appeler("jarvis.state", EtatParc.serializer())
                erreurParc = null
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                erreurParc = e.texte()
            }
            lecture = false
        }
        launch {
            runCatching { client.appeler("accounts.cards", Cartes.serializer()) }.getOrNull()?.let { c -> compte = c.cards.find { it.active }?.name ?: "aucun" }
        }
        val maintenant = System.currentTimeMillis()
        if (frais || brief == null || maintenant - briefLu >= BRIEF_MS) launch {
            try {
                val corps = buildJsonObject { put("chemin", "accueil"); put("corps", buildJsonObject { put("frais", frais) }) }
                brief = CodecRpc.json.decodeFromJsonElement(BriefAccueil.serializer(), client.appeler("jarvis.live", corps, 45_000))
                briefLu = maintenant
                erreurBrief = null
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                erreurBrief = e.texte()
            }
        }
    }

    LaunchedEffect(connecte) {
        if (!connecte) return@LaunchedEffect
        cycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                lire(false)
                delay(60_000)
            }
        }
    }

    fun ouvrir(s: SessionParc) {
        // Une session de terminal tourne déjà ailleurs : la reprendre ici en ouvrirait une seconde.
        if (s.kind != "chat") { ouvrirSessions(); return }
        val dest = DestChat(s.cwd, sessionId = s.sessionId.ifEmpty { null }, titre = s.title.ifEmpty { s.name }, chatId = s.chatId)
        modele.ouvrirSurMachine(if (s.ici) "" else s.machine.orEmpty(), s.nomMachine ?: s.machine ?: "Ce serveur", dest, avis)
    }

    PullToRefreshBox(isRefreshing = lecture && parc != null, onRefresh = { portee.launch { lire(true) } }, modifier = Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item {
                val maintenant = LocalDateTime.now()
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(maintenant.format(DateTimeFormatter.ofPattern("EEEE d MMMM", Locale.FRENCH)).replaceFirstChar { it.uppercase() },
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(Accueil.salut(maintenant.hour), style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold)
                    Accueil.phrase(parc, brief).takeIf { it.isNotEmpty() }?.let {
                        Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Button(onClick = ouvrirJarvis, Modifier.fillMaxWidth().padding(top = 10.dp).heightIn(min = 48.dp)) {
                        Icon(Icons.Filled.GraphicEq, null, Modifier.size(20.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Parler à Jarvis")
                    }
                }
            }
            item(key = "sessions") {
                Bloc("Sessions", "Toutes", ouvrirSessions) {
                    val p = parc
                    if (p == null) {
                        erreurParc?.let { e -> EtatErreur("Sessions indisponibles : $e") { portee.launch { lire(false) } } } ?: Chargement()
                    } else {
                        val r = Accueil.ranger(p.sessions)
                        if (r.montrees.isEmpty()) Discret("Aucune session active.")
                        r.montrees.forEachIndexed { i, s ->
                            if (i > 0) HorizontalDivider()
                            Ligne(
                                s.name,
                                listOfNotNull(s.project.takeIf { it.isNotEmpty() && it != s.name }, s.nomMachine,
                                    s.sousAgents.takeIf { it > 0 }?.let { Accueil.pluriel(it, "sous-agent") }).joinToString(" · "),
                                s.etat, point = when (s.state) { "waiting" -> Avertissement; "working" -> Bon; else -> MaterialTheme.colorScheme.outlineVariant },
                            ) { ouvrir(s) }
                        }
                        if (r.reste > 0) Discret("${Accueil.pluriel(r.reste, "autre")} en veille ou au repos.")
                        p.errors.forEach { Text("${it.machine} : ${it.message}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error) }
                    }
                }
            }
            item(key = "journee") { Bloc("Ta journée") { Journee(brief, erreurBrief) { portee.launch { lire(true) } } } }
            item(key = "messages") { Bloc("Messages à lire") { Messages(brief, erreurBrief) } }
            item(key = "machines") {
                Bloc("Machines", "Réseau", ouvrirReseau) {
                    parc?.machines?.forEachIndexed { i, m ->
                        if (i > 0) HorizontalDivider()
                        Ligne(m.name ?: m.id, Accueil.charge(m), point = if (m.online) Bon else MaterialTheme.colorScheme.outlineVariant)
                    } ?: Discret(if (erreurParc != null) "Machines indisponibles." else "Lecture…")
                }
            }
            item(key = "comptes") {
                Bloc("Comptes") { Ligne("Compte Claude : ${compte ?: "…"}", "Quotas, bascule, moteurs et entretien", onClick = ouvrirComptes) }
            }
        }
    }
}

@Composable
private fun Journee(b: BriefAccueil?, erreur: String?, reessayer: () -> Unit) {
    if (b == null) {
        if (erreur != null) EtatErreur(erreur, reessayer) else Chargement()
        return
    }
    val moments = Accueil.journee(b)
    if (moments.isEmpty()) Discret(if ("agenda" in b.pasRelie) "Agenda : à relier dans Jarvis, Comptes." else "Rien de prévu aujourd'hui.")
    moments.forEachIndexed { i, m ->
        if (i > 0) HorizontalDivider()
        Ligne(m.titre, m.detail.orEmpty(), heure = m.heure.ifEmpty { "Journée" })
    }
    if (b.terminees.isNotEmpty() || b.travaux.isNotEmpty()) {
        Text("Depuis hier soir", Modifier.padding(top = 8.dp), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        b.terminees.forEach { Ligne(it, etat = "finie", point = Bon) }
        b.travaux.forEach { Ligne(it.projet.ifEmpty { "Travail planifié" }, etat = it.etat, point = if (it.etat == "fini") Bon else MaterialTheme.colorScheme.error) }
    }
    b.erreurs.forEach { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error) }
}

@Composable
private fun Messages(b: BriefAccueil?, erreur: String?) {
    if (b == null) {
        if (erreur != null) Discret("Messages indisponibles.") else Chargement()
        return
    }
    if (b.messages.isEmpty()) Discret(if ("boîte mail" in b.pasRelie && b.nonLus == 0) "Boîte mail : à relier dans Jarvis, Comptes." else "Rien qui demande ton attention.")
    b.messages.forEachIndexed { i, m ->
        if (i > 0) HorizontalDivider()
        if (m.par == "courriel") Ligne(m.sujet?.ifEmpty { null } ?: "Sans objet", listOfNotNull(Accueil.expediteur(m.de), m.boite?.ifEmpty { null }).joinToString(" · "), "Courriel")
        else Ligne(m.de, m.messages.lastOrNull()?.texte.orEmpty(), m.par)
    }
    val n = b.ecartes.values.sum()
    if (n > 0) Discret("${Accueil.pluriel(n, "message")} sans urgence ${if (n > 1) "écartés" else "écarté"}.")
}

@Composable
private fun Bloc(titre: String, lien: String? = null, suivre: () -> Unit = {}, contenu: @Composable () -> Unit) {
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(titre, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                lien?.let { TextButton(onClick = suivre) { Text(it) } }
            }
            contenu()
        }
    }
}

@Composable
private fun Discret(texte: String) {
    Text(texte, Modifier.padding(vertical = 6.dp), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun Ligne(titre: String, detail: String = "", etat: String = "", heure: String? = null, point: Color? = null, onClick: (() -> Unit)? = null) {
    val discret = MaterialTheme.colorScheme.onSurfaceVariant
    Row(
        Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).heightIn(min = 48.dp).padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (heure != null) Text(heure, style = MaterialTheme.typography.labelLarge) else if (point != null) Pastille(point, 8.dp)
        Column(Modifier.weight(1f)) {
            Text(titre, style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (detail.isNotEmpty()) Text(detail, style = MaterialTheme.typography.bodySmall, color = discret, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (etat.isNotEmpty()) Text(etat, style = MaterialTheme.typography.labelMedium, color = discret)
        if (onClick != null) Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = discret)
    }
}
