package com.mawena.ccs.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOff
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Format
import com.mawena.ccs.reseau.ChatOuvert
import com.mawena.ccs.reseau.Conversation
import com.mawena.ccs.reseau.Projet
import com.mawena.ccs.reseau.VueMachine

/** Lignes montrées d'abord dans chaque liste quand plusieurs machines sont à l'écran. */
const val APERCU_MACHINE = 6

/** Ce que l'écran Sessions garde et fait pour les sections des autres machines. */
class ActionsMachines(
    val repliee: (String) -> Boolean,
    val basculer: (String) -> Unit,
    val montres: (String) -> Int,
    val plus: (String, Int) -> Unit,
    val ouvrirChat: (VueMachine, DestChat) -> Unit,
    val ouvrirProjet: (VueMachine, String) -> Unit,
)

/** Résumé d'une machine : raison de l'absence, connexion en cours, ou ce qu'elle contient. */
fun resumeMachine(v: VueMachine): String {
    v.machine.absente?.let { return it }
    val l = v.liste
    if (l == null) return v.erreur ?: "connexion…"
    val compte = listOfNotNull(
        v.chats.size.takeIf { it > 0 }?.let { "$it en cours" },
        "${l.projets.size} projet" + if (l.projets.size > 1) "s" else "",
    ).joinToString(" · ")
    return if (v.connectee) compte else "$compte · " + (v.erreur ?: "connexion…")
}

/** Une autre machine : en-tête repliable, sessions en cours, projets et conversations récentes. */
fun LazyListScope.sectionMachine(v: VueMachine, importants: Boolean, a: ActionsMachines) {
    val id = v.id
    val vide = v.liste == null && v.chats.isEmpty()
    val ouverte = !vide && !a.repliee(id)
    item(key = "m-$id") {
        HorizontalDivider(Modifier.padding(top = 8.dp))
        EnteteMachine(v.nom, resumeMachine(v), ouverte, if (vide) null else ({ a.basculer(id) }))
    }
    if (!ouverte) return
    val chats = v.chats.filter { !importants || it.important == true }
    if (chats.isNotEmpty()) {
        item(key = "m-$id-titre-chats") { TitreSection("En cours", Modifier.padding(horizontal = 16.dp)) }
        items(chats, key = { "m-$id-chat-" + it.chatId }) { ch -> LigneChat(ch, ch.state, surFermer = null) { a.ouvrirChat(v, destChat(ch)) } }
    }
    val l = v.liste ?: return
    val projets = l.projets.filter { !importants || it.important == true }
    if (projets.isNotEmpty()) {
        val n = a.montres("p-$id")
        item(key = "m-$id-titre-projets") { TitreSection("Projets", Modifier.padding(horizontal = 16.dp)) }
        items(projets.take(n), key = { "m-$id-projet-" + it.cwd }) { p -> LigneProjetSimple(p) { a.ouvrirProjet(v, p.cwd!!) } }
        if (projets.size > n) item(key = "m-$id-plus-projets") {
            VoirPlus("Voir plus de projets (${projets.size - n})") { a.plus("p-$id", PAS_PROJETS) }
        }
    }
    val convs = l.conversations.filter { !importants || it.important == true }
    if (convs.isNotEmpty()) {
        val n = a.montres("c-$id")
        val ouvertes = v.chats.mapNotNull { it.sessionId }.toSet()
        item(key = "m-$id-titre-convs") { TitreSection("Conversations récentes", Modifier.padding(horizontal = 16.dp)) }
        items(convs.take(n), key = { "m-$id-conv-" + it.path }) { c ->
            LigneConversationSimple(c, c.sessionId in ouvertes) { a.ouvrirChat(v, DestChat(c.cwd, c.sessionId, c.path, c.titre)) }
        }
        if (convs.size > n) item(key = "m-$id-plus-convs") {
            VoirPlus("Voir plus de conversations (${convs.size - n})") { a.plus("c-$id", PAS_CONVERSATIONS) }
        }
    }
    if (chats.isEmpty() && projets.isEmpty() && convs.isEmpty()) item(key = "m-$id-vide") {
        Text(
            if (importants) "Rien d'important sur cette machine." else "Rien ne correspond sur cette machine.",
            Modifier.padding(horizontal = 16.dp, vertical = 8.dp), color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
fun VoirPlus(texte: String, faire: () -> Unit) {
    TextButton(onClick = faire, Modifier.padding(horizontal = 8.dp)) { Text(texte) }
}

/** Nom et résumé d'une machine ; `basculer` nul : rien à replier. */
@Composable
fun EnteteMachine(nom: String, resume: String, ouverte: Boolean = true, basculer: (() -> Unit)? = null) {
    val base = Modifier.fillMaxWidth().semantics(mergeDescendants = true) {
        heading()
        if (basculer != null) stateDescription = if (ouverte) "dépliée" else "repliée"
    }
    Row(
        (if (basculer != null) base.clickable(onClick = basculer) else base).heightIn(min = 56.dp).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(Icons.Filled.Computer, null, Modifier.size(22.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        Column(Modifier.weight(1f)) {
            Text(nom, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (resume.isNotEmpty()) Text(
                resume, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2, overflow = TextOverflow.Ellipsis,
            )
        }
        if (basculer != null) Icon(if (ouverte) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore, null)
    }
}

/** Projet d'une autre machine : on l'ouvre là-bas pour agir dessus. */
@Composable
private fun LigneProjetSimple(p: Projet, surOuvrir: () -> Unit) = ListItem(
    headlineContent = {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Marques(p.pinned > 0, p.important == true)
            Text(p.name, Modifier.weight(1f, fill = false), maxLines = 1, overflow = TextOverflow.Ellipsis)
            p.profile?.let { Etiquette(it) }
        }
    },
    supportingContent = { Text(resumeProjet(p)) },
    leadingContent = { Icon(if (p.exists) Icons.Filled.Folder else Icons.Filled.FolderOff, null, tint = MaterialTheme.colorScheme.primary) },
    colors = ListItemDefaults.colors(containerColor = Color.Transparent),
    modifier = Modifier.clickable(onClick = surOuvrir),
)

@Composable
private fun LigneConversationSimple(c: Conversation, ouverte: Boolean, surOuvrir: () -> Unit) = ListItem(
    headlineContent = {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Marques(c.pinned > 0, c.important == true)
            Text(c.titre, Modifier.weight(1f, fill = false), maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (ouverte) Etiquette("ouverte")
        }
    },
    supportingContent = {
        Text(listOf(Format.base(c.cwd), Format.ilYA(c.misAJour)).filter { it.isNotEmpty() }.joinToString(" · "), maxLines = 1, overflow = TextOverflow.Ellipsis)
    },
    colors = ListItemDefaults.colors(
        containerColor = Color.Transparent,
        headlineColor = if (c.dossierExiste) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant,
    ),
    modifier = Modifier.clickable(onClick = surOuvrir),
)

fun resumeProjet(p: Projet) =
    "${p.total} conversation(s)" + (if (p.open > 0) " · ${p.open} ouverte(s)" else "") + (if (!p.exists) " · dossier absent" else "")
