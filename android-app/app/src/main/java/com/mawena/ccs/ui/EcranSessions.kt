package com.mawena.ccs.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AddComment
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOff
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.AssistChip
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.mawena.ccs.logique.EtatChat
import com.mawena.ccs.logique.Format
import com.mawena.ccs.logique.Renommage
import com.mawena.ccs.reseau.Avancement
import com.mawena.ccs.reseau.ChatOuvert
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.EtatConnexion
import com.mawena.ccs.reseau.Gabarits
import com.mawena.ccs.reseau.ListeChats
import com.mawena.ccs.reseau.ListeProjets
import com.mawena.ccs.reseau.ParcSessions
import com.mawena.ccs.reseau.Projet
import com.mawena.ccs.reseau.ProjetRenomme
import com.mawena.ccs.reseau.RpcException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

internal const val PAS_PROJETS = 40
internal const val PAS_CONVERSATIONS = 60
private const val RELECTURE_AVANCEMENT_MS = 20_000L
private const val RELECTURE_MACHINES_MS = 60_000L

/** Couleur de la pastille d'un état de chat (« En cours »). */
@Composable
fun couleurEtat(t: EtatChat.Ton): Color = when (t) {
    EtatChat.Ton.Occupe -> MaterialTheme.colorScheme.primary
    EtatChat.Ton.Attente -> Avertissement
    EtatChat.Ton.Pret -> Reussite
    EtatChat.Ton.Arret -> MaterialTheme.colorScheme.outline
}

/**
 * Sessions (`sessions.js`, version téléphone : une colonne) : « En cours » (chats ouverts dans le
 * pont, état en direct), projets, conversations récentes, recherche, corbeille, nouvelle session.
 * Plusieurs machines : celle pilotée d'abord, puis une section repliable pour chaque autre.
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun EcranSessions(
    modele: ModeleAppli,
    ouvrirProjet: (String) -> Unit,
    ouvrirChat: (DestChat) -> Unit,
    ouvrirRecherche: () -> Unit = {},
) {
    val client = modele.depot.client
    val etat by modele.etat.collectAsStateWithLifecycle()
    val avis = LocalAvis.current
    val portee = rememberCoroutineScope()
    var recherche by rememberSaveable { mutableStateOf("") }
    val cible by client.cible.collectAsStateWithLifecycle()
    var liste by remember(cible) { mutableStateOf<ListeProjets?>(null) }
    var chats by remember(cible) { mutableStateOf<List<ChatOuvert>>(emptyList()) }
    val etats = remember(cible) { mutableStateMapOf<String, String>() }   // chat_id → état poussé en direct
    var erreur by remember(cible) { mutableStateOf<String?>(null) }
    var charge by remember { mutableStateOf(false) }
    // les autres machines, chacune par sa connexion, le temps de l'écran
    val connues by modele.machines.collectAsStateWithLifecycle()
    val suivies = remember(connues, cible) { ParcSessions.machines(connues, cible) }
    val suiviesVues by rememberUpdatedState(suivies)
    val autres by modele.parc.vues.collectAsStateWithLifecycle()
    val plusieurs = suivies.isNotEmpty()
    val premiersProjets = if (plusieurs) APERCU_MACHINE else PAS_PROJETS
    val premieresConvs = if (plusieurs) APERCU_MACHINE else PAS_CONVERSATIONS
    var montresProjets by remember(cible, plusieurs) { mutableIntStateOf(premiersProjets) }
    var montresConvs by remember(cible, plusieurs) { mutableIntStateOf(premieresConvs) }
    val montres = remember(cible) { mutableStateMapOf<String, Int>() }
    var repliees by rememberSaveable { mutableStateOf(emptyList<String>()) }
    val comptes by modele.comptes.collectAsStateWithLifecycle()
    var choixCompte by remember { mutableStateOf(false) }
    var nouvelle by remember { mutableStateOf(false) }
    var nouvelleDans by remember { mutableStateOf("") }
    var ajouter by remember { mutableStateOf(false) }
    var corbeille by remember { mutableStateOf(false) }
    var aRetirer by remember { mutableStateOf<Projet?>(null) }
    var importants by rememberSaveable { mutableStateOf(false) }     // filtre « Importants »
    var aFermer by remember { mutableStateOf<ChatOuvert?>(null) }
    val actions = remember { EtatActions() }
    val demandes = remember { Demandes() }
    val connecte = etat is EtatConnexion.Connecte

    val ctxWidget = androidx.compose.ui.platform.LocalContext.current.applicationContext
    suspend fun chargerChats() {
        runCatching { client.appeler("chat.list", ListeChats.serializer()) }.onSuccess {
            chats = it.chats.sortedWith(compareBy<ChatOuvert>({ c -> c.pinned <= 0 }, { c -> c.pinned }))   // épinglés d'abord
            etats.clear()
            // Widget d'écran d'accueil : mêmes sessions, aussitôt (phase 71).
            com.mawena.ccs.widget.WidgetAvancement.publier(ctxWidget, it.chats)
        }
    }

    suspend fun charger() {
        charge = true
        try {
            liste = client.appeler("projects.list", ListeProjets.serializer(), buildJsonObject { put("query", recherche) })
            erreur = null
        } catch (e: Exception) {
            erreur = e.texte()
        }
        charge = false
    }

    fun relire() { portee.launch { charger() } }

    fun renommer(p: Projet) {
        val cwd = p.cwd ?: return
        portee.launch {
            val nom = demandes.nom("Renommer le projet", p.name, "Renommer", Renommage::verifier) ?: return@launch
            if (Renommage.inchange(nom, p.name)) return@launch
            try {
                val r = client.appeler("projects.rename", ProjetRenomme.serializer(), Renommage.params(cwd, nom))
                avis.dire(Renommage.reussite(r.cwd.ifEmpty { nom }))
                charger()
                chargerChats()
            } catch (e: RpcException) {
                avis.dire(Renommage.message(e.code, e.message), long = true)
            } catch (e: Exception) {
                avis.dire(e.texte())
            }
        }
    }

    fun marquer(methode: String, cible: String, id: String, cle: String, valeur: Boolean) {
        portee.launch {
            try {
                client.appeler(methode, buildJsonObject { put(cible, id); put(cle, valeur) })
                chargerChats()
                charger()
            } catch (e: Exception) {
                avis.dire(e.texte())
            }
        }
    }

    LaunchedEffect(cible, connecte) {
        if (connecte) { chargerChats(); charger() }
    }
    // raccourci « Nouveau chat »
    val nouvelleDemandee by modele.nouvelleSession.collectAsStateWithLifecycle()
    LaunchedEffect(nouvelleDemandee) {
        if (nouvelleDemandee) { modele.nouvelleSession.value = false; nouvelleDans = ""; nouvelle = true }
    }
    LaunchedEffect(recherche) {
        if (liste == null) return@LaunchedEffect
        delay(300)
        montresProjets = premiersProjets
        montresConvs = premieresConvs
        montres.clear()
        charger()
    }
    LaunchedEffect(recherche) {
        if (recherche.isNotEmpty()) delay(300)
        modele.parc.chercher(recherche)
    }
    // Avancement des sessions : relu toutes les 20 s, écran visible (comme le web), s'il y a des chats.
    val cycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(cible) {
        cycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            try {
                snapshotFlow { suiviesVues }.collect { modele.parc.suivre(it) }
            } finally {
                modele.parc.fermer()
            }
        }
    }
    // machines allumées ou éteintes entre-temps
    LaunchedEffect(cible, connecte) {
        if (!connecte) return@LaunchedEffect
        cycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) { modele.rafraichirMachines(); delay(RELECTURE_MACHINES_MS) }
        }
    }
    LaunchedEffect(cible, connecte) {
        if (!connecte) return@LaunchedEffect
        cycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                delay(RELECTURE_AVANCEMENT_MS)
                if (chats.isNotEmpty()) chargerChats()
            }
        }
    }
    // État des chats en direct (StateChanged) ; un chat inconnu : la liste est relue.
    LaunchedEffect(cible) {
        client.evenements("chat.event").collect { d ->
            val id = (d["chat_id"] as? JsonPrimitive)?.content ?: return@collect
            val ev = d["event"] as? JsonObject ?: return@collect
            if ((ev["type"] as? JsonPrimitive)?.content != "StateChanged") return@collect
            val s = (ev["state"] as? JsonPrimitive)?.content ?: return@collect
            if (chats.any { it.chatId == id }) etats[id] = s else chargerChats()
        }
    }

    val ouvertes = chats.mapNotNull { it.sessionId }.toSet()
    val actionsMachines = ActionsMachines(
        repliee = { it in repliees },
        basculer = { repliees = if (it in repliees) repliees - it else repliees + it },
        montres = { montres[it] ?: APERCU_MACHINE },
        plus = { cle, pas -> montres[cle] = (montres[cle] ?: APERCU_MACHINE) + pas },
        ouvrirChat = { m, dest -> modele.ouvrirSurMachine(m.id, m.nom, dest, avis) },
        ouvrirProjet = { m, cwd -> modele.ouvrirProjetSurMachine(m.id, m.nom, cwd, avis) },
    )
    fun important(l: ListeProjets?) = l != null && (l.projets.any { it.important == true } || l.conversations.any { it.important == true })
    val filtrable = importants || important(liste) || autres.any { important(it.liste) }

    Box(Modifier.fillMaxSize()) {
        PullToRefreshBox(
            isRefreshing = charge && liste != null,
            onRefresh = { modele.parc.relire(); portee.launch { chargerChats(); charger() } },
            modifier = Modifier.fillMaxSize(),
        ) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 96.dp)) {
                item {
                    OutlinedTextField(
                        recherche, { recherche = it }, singleLine = true,
                        placeholder = { Text("Rechercher une conversation") },
                        leadingIcon = { Icon(Icons.Filled.Search, null) },
                        trailingIcon = {
                            if (recherche.isNotEmpty()) IconButton(onClick = { recherche = "" }) { Icon(Icons.Filled.Clear, "Effacer la recherche") }
                        },
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
                // Recherche dans le texte de toutes les conversations (phase 76)
                item {
                    androidx.compose.material3.TextButton(onClick = ouvrirRecherche, Modifier.padding(horizontal = 8.dp)) {
                        Icon(Icons.Filled.Search, null, Modifier.padding(end = 8.dp))
                        Text("Chercher dans le texte des conversations")
                    }
                }
                if (comptes.isNotEmpty() || filtrable) item(key = "filtres") {
                    FlowRow(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (comptes.isNotEmpty()) AssistChip(
                            onClick = { choixCompte = true },
                            label = { Text("Compte : " + cible.compte.ifEmpty { "le mien" }) },
                            leadingIcon = { Icon(Icons.Filled.Visibility, null, Modifier.size(18.dp)) },
                        )
                        if (filtrable) FilterChip(
                            selected = importants, onClick = { importants = !importants }, label = { Text("Importants") },
                            leadingIcon = { Icon(Icons.Filled.Star, null, Modifier.size(18.dp)) },
                        )
                    }
                }
                if (plusieurs) item(key = "machine-pilotee") { EnteteMachine(client.nomMachine, "machine pilotée") }
                if (chats.isNotEmpty()) {
                    item { TitreSection("En cours", Modifier.padding(horizontal = 16.dp)) }
                    items(chats, key = { "chat-" + it.chatId }) { ch ->
                        LigneChat(ch, etats[ch.chatId] ?: ch.state, surFermer = { aFermer = ch }, surMarquer = { cle, v ->
                            ch.sessionId?.let { marquer("conversations.mark", "session_id", it, cle, v) }
                        }) {
                            ouvrirChat(destChat(ch))
                        }
                    }
                    item { HorizontalDivider(Modifier.padding(vertical = 4.dp)) }
                }
                val l = liste
                when {
                    l == null && erreur != null -> item { EtatErreur(erreur!!) { relire() } }
                    l == null -> item { Chargement() }
                    l.projets.isEmpty() && l.conversations.isEmpty() -> item {
                        if (recherche.isNotBlank()) {
                            EtatVide("Rien trouvé pour « ${recherche.trim()} ».") {
                                OutlinedButton(onClick = { recherche = "" }) { Text("Effacer la recherche") }
                            }
                        } else {
                            EtatVide("Aucun projet ni conversation pour l'instant.")
                        }
                    }
                    else -> {
                        erreur?.let { m -> item { Text(m, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error) } }
                        item {
                            TitreSection("Projets", Modifier.padding(start = 16.dp, end = 8.dp)) {
                                TextButton(onClick = { ajouter = true }) {
                                    Icon(Icons.Filled.Add, null)
                                    Text("Ajouter")
                                }
                            }
                        }
                        val projets = l.projets.filter { !importants || it.important == true }
                        if (projets.isEmpty()) item { Text("Aucun projet ne correspond.", Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant) }
                        items(projets.take(montresProjets), key = { "projet-" + it.cwd }) { p ->
                            LigneProjet(
                                p,
                                surOuvrir = { ouvrirProjet(p.cwd!!) },
                                surNouveauChat = { nouvelleDans = p.cwd!!; nouvelle = true },
                                surRetirer = { aRetirer = p },
                                surRenommer = { renommer(p) },
                                surMarquer = { cle, v -> marquer("projects.mark", "cwd", p.cwd!!, cle, v) },
                            )
                        }
                        if (projets.size > montresProjets) item {
                            TextButton(onClick = { montresProjets += PAS_PROJETS }, Modifier.padding(horizontal = 8.dp)) {
                                Text("Voir plus de projets (${projets.size - montresProjets})")
                            }
                        }
                        item { TitreSection("Conversations récentes", Modifier.padding(horizontal = 16.dp)) }
                        val convs = l.conversations.filter { !importants || it.important == true }
                        if (convs.isEmpty()) item {
                            Text(
                                if (recherche.isNotBlank()) "Aucune conversation ne correspond." else "Aucune conversation.",
                                Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        items(convs.take(montresConvs), key = { "conv-" + it.path }) { c ->
                            LigneConversation(
                                modele, c, ouverte = c.sessionId in ouvertes, montrerProjet = true,
                                surOuvrir = { ouvrirChat(DestChat(c.cwd, c.sessionId, c.path, c.titre)) },
                                surMenu = { actions.menu = c },
                            )
                        }
                        if (convs.size > montresConvs) item {
                            TextButton(onClick = { montresConvs += PAS_CONVERSATIONS }, Modifier.padding(horizontal = 8.dp)) {
                                Text("Voir plus de conversations (${convs.size - montresConvs})")
                            }
                        }
                        item {
                            TextButton(onClick = { corbeille = true }, Modifier.padding(horizontal = 8.dp, vertical = 8.dp)) {
                                Icon(Icons.Filled.Delete, null)
                                Text("Corbeille", Modifier.padding(start = 8.dp))
                            }
                        }
                    }
                }
                autres.forEach { sectionMachine(it, importants, actionsMachines) }
            }
        }
        ExtendedFloatingActionButton(
            onClick = { nouvelleDans = ""; nouvelle = true },
            icon = { Icon(Icons.Filled.AddComment, null) },
            text = { Text("Nouvelle session") },
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
        )
    }

    ActionsConversation(
        modele, actions,
        ouvrir = { c -> ouvrirChat(DestChat(c.cwd, c.sessionId, c.path, c.titre)) },
        changee = { relire() },
    )
    if (nouvelle) {
        FeuilleNouvelleSession(
            modele,
            connus = liste?.projets.orEmpty().filter { it.exists }.mapNotNull { it.cwd },
            initial = nouvelleDans,
            fermer = { nouvelle = false },
            ouvert = { r, chemin ->
                nouvelle = false
                portee.launch { chargerChats() }
                ouvrirChat(DestChat(r.cwd.ifEmpty { chemin }, r.sessionId, r.path, Format.base(r.cwd.ifEmpty { chemin }), r.chatId))
            },
            depuisModele = { r ->
                nouvelle = false
                val dest = DestChat(r.cwd, titre = Format.base(r.cwd), chatId = r.chatId)
                val cible = Gabarits.cible(r)
                portee.launch {
                    if (cible == modele.machine.value) {
                        chargerChats()
                        ouvrirChat(dest)
                    } else {
                        // chat sur une autre machine que celle pilotée (ou sur ce serveur alors qu'on en
                        // pilote une autre) : on la pilote d'abord, comme pour ses sessions
                        val nom = if (cible.isEmpty()) CcsClient.CE_SERVEUR
                            else modele.machines.value.firstOrNull { it.id == cible }?.name ?: cible
                        avis.dire("Connexion à $nom…")
                        if (modele.piloterEtAttendre(cible, nom)) ouvrirChat(dest)
                        else avis.dire("$nom ne répond pas : le chat est lancé mais pas affiché.")
                    }
                }
            },
        )
    }
    if (choixCompte) FeuilleComptesVus(modele) { choixCompte = false }
    if (ajouter) DialogueAjouterProjet(modele, fermer = { ajouter = false }, ajoute = { ajouter = false; relire() })
    VueDemandes(demandes)
    if (corbeille) DialogueCorbeille(modele, fermer = { corbeille = false }, changee = { relire() })
    aRetirer?.let { p ->
        Confirmation(
            titre = "Retirer « ${p.name} » de la liste ?",
            texte = "Le dossier et ses conversations ne sont pas effacés ; le projet revient dans la liste si une nouvelle conversation y démarre.",
            confirmer = "Retirer", danger = true,
            surNon = { aRetirer = null },
            surOui = {
                aRetirer = null
                portee.launch {
                    try {
                        client.appeler("projects.remove", buildJsonObject { put("cwd", p.cwd) })
                        avis.dire("« ${p.name} » retiré de la liste.")
                        charger()
                    } catch (e: Exception) {
                        avis.dire(e.texte())
                    }
                }
            },
        )
    }
    aFermer?.let { ch ->
        Confirmation(
            titre = "Fermer le chat « ${Format.base(ch.cwd)} » ?",
            texte = "Claude s'arrête ; la conversation reste dans l'historique.",
            confirmer = "Fermer", danger = true,
            surNon = { aFermer = null },
            surOui = {
                aFermer = null
                portee.launch {
                    runCatching { client.appeler("chat.close", buildJsonObject { put("chat_id", ch.chatId) }) }
                    chargerChats()
                }
            },
        )
    }
}

internal fun destChat(ch: ChatOuvert) = DestChat(ch.cwd, ch.sessionId, ch.path, Format.base(ch.cwd), ch.chatId)

/** Un chat ouvert dans un pont (« En cours » ou une autre machine) ; sans `surFermer` : pas de bouton. */
@Composable
internal fun LigneChat(ch: ChatOuvert, etat: String, surFermer: (() -> Unit)?, surMarquer: ((String, Boolean) -> Unit)? = null, surOuvrir: () -> Unit) {
    val e = EtatChat.de(etat)
    ListItem(
        headlineContent = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Marques(ch.pinned > 0, ch.important == true)
                Text(Format.base(ch.cwd), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        },
        supportingContent = {
            Column {
                Text("${e.libelle} · ${Format.base(ch.cwd)}")
                BarresAvancement(ch.progress, Modifier.padding(top = 4.dp))
            }
        },
        leadingContent = { Pastille(couleurEtat(e.ton), 12.dp) },
        trailingContent = surFermer?.let { f ->
            {
                Row {
                    if (surMarquer != null && ch.sessionId != null && ch.important != null) Box {
                        var menu by remember { mutableStateOf(false) }
                        IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "Actions pour ${Format.base(ch.cwd)}") }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            EntreesMarques(ch.pinned > 0, ch.important, feminin = true) { cle, v -> menu = false; surMarquer(cle, v) }
                        }
                    }
                    IconButton(onClick = f) { Icon(Icons.Filled.Close, "Fermer ${Format.base(ch.cwd)}") }
                }
            }
        },
        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
        modifier = Modifier.clickable(onClick = surOuvrir),
    )
}

/** Barres « Tâche N % » et « Global N % » puis le libellé (`progress.js`) ; rien sans `task`. */
@Composable
fun BarresAvancement(p: Avancement?, modifier: Modifier = Modifier) {
    val tache = p?.tache ?: return
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            BarreAvancement("Tâche", tache, Modifier.weight(1f))
            p.global?.let { BarreAvancement("Global", it, Modifier.weight(1f)) }
        }
        if (p.libelle.isNotEmpty()) {
            Text(
                p.libelle, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1, overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun BarreAvancement(nom: String, valeur: Int, modifier: Modifier) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("$nom $valeur %", style = MaterialTheme.typography.labelSmall, maxLines = 1)
        LinearProgressIndicator(
            progress = { valeur / 100f },
            modifier = Modifier.weight(1f).height(4.dp),
            drawStopIndicator = {},
        )
    }
}

/** « Épingler en haut » et « Marquer important » (ou l'inverse) ; `faire(clé, valeur)`. */
@Composable
private fun EntreesMarques(epingle: Boolean, important: Boolean, feminin: Boolean, faire: (String, Boolean) -> Unit) {
    val e = if (feminin) "e" else ""
    DropdownMenuItem(
        text = { Text(if (epingle) "Désépingler" else "Épingler en haut") },
        leadingIcon = { Icon(Icons.Filled.PushPin, null) }, onClick = { faire("pinned", !epingle) },
    )
    DropdownMenuItem(
        text = { Text(if (important) "Ne plus marquer important$e" else "Marquer important$e") },
        leadingIcon = { Icon(Icons.Filled.Star, null) }, onClick = { faire("important", !important) },
    )
}

@Composable
private fun LigneProjet(p: Projet, surOuvrir: () -> Unit, surNouveauChat: () -> Unit, surRetirer: () -> Unit, surRenommer: () -> Unit, surMarquer: (String, Boolean) -> Unit) {
    var menu by remember { mutableStateOf(false) }
    ListItem(
        headlineContent = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Marques(p.pinned > 0, p.important == true)
                Text(p.name, Modifier.weight(1f, fill = false), maxLines = 1, overflow = TextOverflow.Ellipsis)
                p.profile?.let { Etiquette(it) }
            }
        },
        supportingContent = {
            Text(resumeProjet(p))
        },
        leadingContent = {
            Icon(if (p.exists) Icons.Filled.Folder else Icons.Filled.FolderOff, null, tint = MaterialTheme.colorScheme.primary)
        },
        trailingContent = {
            Row {
                if (p.exists) IconButton(onClick = surNouveauChat) { Icon(Icons.Filled.AddComment, "Nouveau chat dans ${p.name}") }
                Box {
                    IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "Actions pour ${p.name}") }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        if (p.important != null) EntreesMarques(p.pinned > 0, p.important, feminin = false) { cle, v -> menu = false; surMarquer(cle, v) }
                        if (p.exists && p.cwd != null) DropdownMenuItem(text = { Text("Renommer") }, onClick = { menu = false; surRenommer() })
                        DropdownMenuItem(text = { Text("Retirer de la liste") }, onClick = { menu = false; surRetirer() })
                    }
                }
            }
        },
        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
        modifier = Modifier.clickable(onClick = surOuvrir),
    )
}
