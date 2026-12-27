package com.mawena.ccs.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Format
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.CibleParc
import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.DetailTache
import com.mawena.ccs.reseau.FichierTrouve
import com.mawena.ccs.reseau.ListeProjets
import com.mawena.ccs.reseau.Parc
import com.mawena.ccs.reseau.PeriodeRecherche
import com.mawena.ccs.reseau.Recherche
import com.mawena.ccs.reseau.ReponseParc
import com.mawena.ccs.reseau.ResultatRecherche
import com.mawena.ccs.reseau.ResultatsMachine
import com.mawena.ccs.reseau.TacheTrouvee
import com.mawena.ccs.reseau.TypeResultat
import kotlinx.coroutines.delay
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Une seule recherche dans les conversations, les fichiers des projets et les tâches, sur toutes les
 * machines (`machines.search`, comme `search-all.js`). Projet et période filtrent ici ; un appui
 * ouvre la conversation, le fichier à sa ligne ou le journal de la tâche.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EcranRecherche(
    modele: ModeleAppli,
    retour: () -> Unit,
    ouvrirChat: (machine: String, nom: String, dest: DestChat) -> Unit,
    ouvrirFichier: (chemin: String, ligne: Int?, appareil: String) -> Unit,
) {
    val client = modele.depot.client
    var requete by rememberSaveable { mutableStateOf("") }
    var projet by rememberSaveable { mutableStateOf<String?>(null) }
    var periode by rememberSaveable { mutableStateOf(PeriodeRecherche.Tout) }
    var type by rememberSaveable { mutableStateOf(TypeResultat.Tout) }
    var projets by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var menuProjets by remember { mutableStateOf(false) }
    val reponses = remember { mutableStateMapOf<String, ReponseParc<ResultatsMachine>>() }
    var enCours by remember { mutableStateOf(false) }
    var essai by remember { mutableIntStateOf(0) }
    var tache by remember { mutableStateOf<Pair<CibleParc, TacheTrouvee>?>(null) }

    // Liste des projets pour le filtre (cwd, nom)
    LaunchedEffect(Unit) {
        runCatching { client.appeler("projects.list", ListeProjets.serializer()) }.onSuccess { r ->
            projets = r.projets.map { it.cwd!! to it.name.ifBlank { Format.base(it.cwd) } }
        }
    }

    // Recherche après 500 ms sans frappe : chaque machine lit ses journaux et ses fichiers.
    val q = requete.trim()
    LaunchedEffect(q, essai) {
        reponses.clear()
        enCours = q.length >= Recherche.MIN
        if (!enCours) return@LaunchedEffect
        delay(500)
        Parc.interroger(client, "machines.search", ResultatsMachine.serializer(), { put("query", q) }) { reponses[it.cible.id] = it }
        enCours = false
    }

    // le serveur d'abord, puis les autres machines par nom
    val ordre = reponses.values.sortedWith(compareBy({ it.cible.id.isNotEmpty() }, { it.cible.nom }))
    val trouves = ordre.mapNotNull { r -> r.valeur?.let { r.cible to it.filtrer(projet, periode) } }
    val montres = trouves.filter { it.second.nombre(type) > 0 }

    Column(Modifier.fillMaxSize()) {
        BarreHaut("Recherche", sousTitre = "Sur toutes les machines", retour = retour)
        LazyColumn(
            Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
                OutlinedTextField(
                    value = requete,
                    onValueChange = { requete = it.take(Recherche.MAX) },
                    placeholder = { Text("Conversations, fichiers, tâches") },
                    leadingIcon = { Icon(Icons.Filled.Search, null) },
                    trailingIcon = {
                        if (requete.isNotEmpty()) IconButton(onClick = { requete = "" }) { Icon(Icons.Filled.Clear, "Effacer") }
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            item {
                Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TypeResultat.entries.forEach { t ->
                        val n = trouves.sumOf { it.second.nombre(t) }
                        FilterChip(selected = t == type, onClick = { type = t }, label = { Text(if (trouves.isEmpty()) t.libelle else "${t.libelle} ($n)") })
                    }
                }
            }
            item {
                Box {
                    OutlinedButton(onClick = { menuProjets = true }, Modifier.fillMaxWidth()) {
                        Icon(Icons.Filled.Folder, null, Modifier.padding(end = 8.dp))
                        val nom = projets.firstOrNull { it.first == projet }?.second ?: projet?.let { Format.base(it) }
                        Text(nom ?: "Tous les projets", maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    DropdownMenu(expanded = menuProjets, onDismissRequest = { menuProjets = false }) {
                        DropdownMenuItem(text = { Text("Tous les projets") }, onClick = { projet = null; menuProjets = false })
                        projets.forEach { (cwd, nom) ->
                            DropdownMenuItem(text = { Text(nom) }, onClick = { projet = cwd; menuProjets = false })
                        }
                    }
                }
            }
            item { ChoixPeriode(periode) { periode = it } }
            if (reponses.isNotEmpty()) item {
                BandeauParc(ordre) { r -> r.nombre(TypeResultat.Tout).let { n -> "$n résultat${if (n > 1) "s" else ""}" } }
            }
            montres.forEach { (cible, r) ->
                item(key = "machine-${cible.id}") { TitreSection(cible.nom) }
                if (type == TypeResultat.Tout || type == TypeResultat.Conversations) {
                    items(r.conversations, key = { "c-${cible.id}-${it.path.ifEmpty { it.sessionId }}" }) { c ->
                        CarteConversation(c) { ouvrirChat(cible.id, cible.nom, DestChat(c.cwd, c.sessionId, c.path, c.title.ifBlank { null })) }
                    }
                }
                if (type == TypeResultat.Tout || type == TypeResultat.Fichiers) {
                    items(r.files.groupBy { it.chemin }.toList(), key = { "f-${cible.id}-${it.first}" }) { (chemin, lignes) ->
                        CarteFichier(lignes) { ligne -> ouvrirFichier(chemin, ligne, cible.id) }
                    }
                }
                if (type == TypeResultat.Tout || type == TypeResultat.Taches) {
                    items(r.tasks, key = { "t-${cible.id}-${it.kind}-${it.id}" }) { t -> CarteTache(t) { tache = cible to t } }
                }
            }
            when {
                q.length < Recherche.MIN -> item { EtatVide("Tapez au moins deux lettres.") }
                enCours && montres.isEmpty() -> item { Chargement("Recherche en cours…") }
                montres.isNotEmpty() -> if (trouves.any { p -> p.second.partial.values.any { it } }) item {
                    Text(
                        "Recherche arrêtée avant la fin : précisez les mots.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                trouves.isEmpty() && reponses[""]?.message != null -> item { EtatErreur(reponses[""]?.message.orEmpty()) { essai++ } }
                else -> item {
                    EtatVide("Rien trouvé.") {
                        if (projet != null || periode != PeriodeRecherche.Tout || type != TypeResultat.Tout) {
                            OutlinedButton(onClick = { projet = null; periode = PeriodeRecherche.Tout; type = TypeResultat.Tout }) { Text("Effacer les filtres") }
                        }
                    }
                }
            }
        }
    }
    tache?.let { (cible, t) ->
        DialogueTache(client, cible, t, fermer = { tache = null }) { d ->
            tache = null
            ouvrirChat(cible.id, cible.nom, DestChat(d.cwd.orEmpty(), d.sessionId, titre = d.title.ifBlank { null }))
        }
    }
}

/** Période en boutons (recherche et journal). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChoixPeriode(periode: PeriodeRecherche, choisir: (PeriodeRecherche) -> Unit) {
    val choix = PeriodeRecherche.entries
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        choix.forEachIndexed { i, p ->
            SegmentedButton(
                selected = p == periode, onClick = { choisir(p) },
                shape = SegmentedButtonDefaults.itemShape(i, choix.size),
                icon = {},
            ) { Text(p.libelle, maxLines = 1, style = MaterialTheme.typography.labelMedium) }
        }
    }
}

/** Ce que chaque machine a répondu : « Ce serveur : 12 résultats · lp : hors ligne ». */
@Composable
fun <T> BandeauParc(reponses: List<ReponseParc<T>>, dire: (T) -> String) {
    Text(
        reponses.joinToString("  ·  ") { r -> "${r.cible.nom} : " + (r.valeur?.let(dire) ?: r.message ?: "en cours…") },
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
}

@Composable
private fun CarteTrouvee(titre: String, detail: String, ouvrir: () -> Unit, contenu: @Composable () -> Unit = {}) {
    Card(
        Modifier.fillMaxWidth().clickable(onClick = ouvrir),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(titre, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(detail, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            contenu()
        }
    }
}

@Composable
private fun CarteConversation(r: ResultatRecherche, ouvrir: () -> Unit) {
    CarteTrouvee(r.title.ifBlank { "Sans titre" }, "${Format.base(r.cwd)} · ${Format.ilYA(r.misAJour)}", ouvrir) {
        r.hits.forEach { ExtraitSurligne(Recherche.role(it.role), it.excerpt, it.marks) }
    }
}

/** Un fichier : son nom, puis les lignes trouvées (chacune ouvre le fichier à sa place). */
@Composable
private fun CarteFichier(lignes: List<FichierTrouve>, ouvrir: (Int?) -> Unit) {
    val f = lignes.first()
    CarteTrouvee(f.name, "${Format.base(f.root)}/${f.path}", { ouvrir(lignes.firstNotNullOfOrNull { it.line }) }) {
        lignes.filter { it.line != null }.forEach { l ->
            Box(Modifier.fillMaxWidth().clickable { ouvrir(l.line) }.padding(vertical = 4.dp)) { ExtraitSurligne("l. ${l.line}", l.excerpt, l.marks) }
        }
    }
}

@Composable
private fun CarteTache(t: TacheTrouvee, ouvrir: () -> Unit) {
    val detail = listOf(
        if (t.kind == "job") "Travail" else "Tâche", Recherche.etatTache(t.state),
        t.at?.let { Format.ilYA(it) }.orEmpty(), Format.base(t.cwd),
    ).filter { it.isNotBlank() }.joinToString(" · ")
    CarteTrouvee(t.title.ifBlank { "Tâche" }, detail, ouvrir) {
        if (t.excerpt.isNotBlank()) ExtraitSurligne(null, t.excerpt, t.marks)
    }
}

/** Journal d'une tâche trouvée (`machines.search_task`), avec sa conversation s'il y en a une. */
@Composable
private fun DialogueTache(client: CcsClient, cible: CibleParc, t: TacheTrouvee, fermer: () -> Unit, ouvrir: (DetailTache) -> Unit) {
    var detail by remember(t) { mutableStateOf<DetailTache?>(null) }
    var erreur by remember(t) { mutableStateOf<String?>(null) }
    LaunchedEffect(t) {
        try {
            detail = CodecRpc.json.decodeFromJsonElement(
                DetailTache.serializer(),
                client.appeler("machines.search_task", buildJsonObject { put("machine", cible.id); put("kind", t.kind); put("id", t.id) }, Parc.DELAI_MS),
            )
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            erreur = e.texte()
        }
    }
    AlertDialog(
        onDismissRequest = fermer,
        title = { Text(t.title.ifBlank { "Tâche" }, maxLines = 3, overflow = TextOverflow.Ellipsis) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("${cible.nom} · ${Recherche.etatTache(t.state)}", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                val d = detail
                when {
                    erreur != null -> Text(erreur!!, color = MaterialTheme.colorScheme.error)
                    d == null -> Chargement()
                    d.lines.isEmpty() -> Text("Pas de journal pour cette tâche.")
                    else -> Text(
                        d.lines.joinToString("\n"), Modifier.heightIn(max = 360.dp).verticalScroll(rememberScrollState(Int.MAX_VALUE)),
                        style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace,
                    )
                }
            }
        },
        confirmButton = {
            val d = detail
            if (d?.sessionId != null) TextButton(onClick = { ouvrir(d) }) { Text("Ouvrir la conversation") }
        },
        dismissButton = { TextButton(onClick = fermer) { Text("Fermer") } },
    )
}

@Composable
private fun ExtraitSurligne(tete: String?, extrait: String, marks: List<List<Int>>) {
    val fond = MaterialTheme.colorScheme.tertiaryContainer
    val encre = MaterialTheme.colorScheme.onTertiaryContainer
    val texte: AnnotatedString = buildAnnotatedString {
        if (tete != null) withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) { append("$tete : ") }
        Recherche.morceaux(extrait, marks).forEach { (morceau, surligne) ->
            if (surligne) withStyle(SpanStyle(background = fond, color = encre, fontWeight = FontWeight.SemiBold)) { append(morceau) }
            else append(morceau)
        }
    }
    Text(texte, style = MaterialTheme.typography.bodySmall, maxLines = 4, overflow = TextOverflow.Ellipsis)
}
