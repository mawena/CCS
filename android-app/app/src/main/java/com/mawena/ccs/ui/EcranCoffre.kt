package com.mawena.ccs.ui

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.ContextWrapper
import android.os.Build
import android.os.PersistableBundle
import android.view.View
import android.view.WindowManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mawena.ccs.logique.CoffreFort
import com.mawena.ccs.logique.EntreeCoffre
import com.mawena.ccs.logique.LigneJournalCoffre
import com.mawena.ccs.notif.EtatGardienCoffre
import com.mawena.ccs.notif.GardienCoffre
import com.mawena.ccs.reseau.EtatConnexion
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/*
 * Coffre-fort de secrets de la machine pilotée (phase 89), équivalent natif de
 * `ios-app/CCS/UI/EcranCoffre.swift`.
 *
 * Secrets (mot de passe maître, valeurs) : seulement dans `remember` (jamais `rememberSaveable`,
 * donc absents de tout Bundle), champs masqués, clavier « mot de passe » sans apprentissage,
 * hors autoremplissage, écran et fenêtres protégés des captures ; champs vidés dès l'envoi.
 */

/** Couleurs d'état de la charte Graphite (seule couleur de l'écran). */
private class CouleursEtat(val reussite: Color, val avertissement: Color, val erreur: Color)

@Composable
private fun couleursEtat(): CouleursEtat {
    val sombre = MaterialTheme.colorScheme.surface.luminance() < 0.5f
    return if (sombre) CouleursEtat(Color(0xFF4CAF7A), Color(0xFFD9A03F), Color(0xFFE5685C))
    else CouleursEtat(Color(0xFF2F7D4F), Color(0xFFB26B00), Color(0xFFC0392B))
}

/** Heure du téléphone, relue toutes les `pasMs` (comptes à rebours). */
@Composable
private fun horlogeCoffre(pasMs: Long): Long {
    var t by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(pasMs) {
        while (true) {
            t = System.currentTimeMillis()
            delay(pasMs)
        }
    }
    return t
}

/** Pas d'autoremplissage (ni proposé, ni enregistré) tant que ce composable est affiché. */
@Composable
private fun SansAutoremplissage() {
    val vue = LocalView.current
    DisposableEffect(vue) {
        val racine = vue.rootView
        val avant = racine.importantForAutofill
        racine.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        onDispose { racine.importantForAutofill = avant }
    }
}

private fun Context.activite(): Activity? {
    var c: Context? = this
    while (c is ContextWrapper) {
        if (c is Activity) return c
        c = c.baseContext
    }
    return null
}

/** Fenêtre de l'activité protégée des captures et de l'aperçu des tâches tant que l'écran est affiché. */
@Composable
private fun EcranProtege() {
    val ctx = LocalContext.current
    DisposableEffect(ctx) {
        val fenetre = ctx.activite()?.window
        val avant = fenetre?.attributes?.flags?.and(WindowManager.LayoutParams.FLAG_SECURE) != 0
        fenetre?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        onDispose { if (!avant) fenetre?.clearFlags(WindowManager.LayoutParams.FLAG_SECURE) }
    }
}

/** Champ de secret : masqué, clavier « mot de passe », sans correction ni majuscule. */
@Composable
private fun ChampSecret(
    valeur: String,
    changer: (String) -> Unit,
    libelle: String,
    modifier: Modifier = Modifier,
    actif: Boolean = true,
    erreur: Boolean = false,
    ime: ImeAction = ImeAction.Next,
    surValider: () -> Unit = {},
) {
    OutlinedTextField(
        valeur, changer, modifier.fillMaxWidth(),
        label = { Text(libelle) }, singleLine = true, enabled = actif, isError = erreur,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(
            capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false,
            keyboardType = KeyboardType.Password, imeAction = ime,
        ),
        keyboardActions = KeyboardActions(onDone = { surValider() }, onSend = { surValider() }),
    )
}

/** Champ ordinaire (nom, identifiant, note) : sans correction, rien de secret. */
@Composable
private fun ChampSimple(
    valeur: String,
    changer: (String) -> Unit,
    libelle: String,
    actif: Boolean = true,
    uneLigne: Boolean = true,
) {
    OutlinedTextField(
        valeur, changer, Modifier.fillMaxWidth(),
        label = { Text(libelle) }, singleLine = uneLigne, enabled = actif,
        keyboardOptions = KeyboardOptions(
            capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false, imeAction = ImeAction.Next,
        ),
    )
}

/** Copie un secret : marqué sensible (pas d'aperçu), effacé au bout de [CoffreFort.COPIE_MS]. */
private fun copierSecret(ctx: Context, valeur: String, modele: ModeleAppli) {
    val cm = ctx.getSystemService(ClipboardManager::class.java) ?: return
    val clip = ClipData.newPlainText(ETIQUETTE_COPIE, valeur)
    // ClipDescription.EXTRA_IS_SENSITIVE (API 33), lu aussi par les claviers des versions plus anciennes
    clip.description.extras = PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE", true) }
    cm.setPrimaryClip(clip)
    modele.depot.portee.launch {
        delay(CoffreFort.COPIE_MS)
        withContext(Dispatchers.Main) {
            // n'efface que notre copie (description illisible hors premier plan : on efface quand même)
            val d = runCatching { cm.primaryClipDescription }.getOrNull()
            if (d == null || d.label == ETIQUETTE_COPIE) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) runCatching { cm.clearPrimaryClip() }
                else runCatching { cm.setPrimaryClip(ClipData.newPlainText("", "")) }
            }
        }
    }
}

private const val ETIQUETTE_COPIE = "Coffre CCS"

/** Valeur révélée : seulement dans l'état de la vue, le temps de [CoffreFort.REVELATION_MS]. */
private class Revelation(val nom: String, val valeur: String)

private enum class Feuille { Ajouter, Changer }

/** Écran Plus → Coffre-fort : créer, ouvrir, entrées et journal du coffre de la machine pilotée. */
@Composable
fun EcranCoffre(modele: ModeleAppli, retour: () -> Unit) {
    val g = modele.depot.coffreFort
    val etat by g.etat.collectAsStateWithLifecycle()
    val connexion by modele.depot.client.etat.collectAsStateWithLifecycle()
    val machine by modele.depot.client.machine.collectAsStateWithLifecycle()
    val avis = LocalAvis.current
    val ctx = LocalContext.current
    val portee = rememberCoroutineScope()

    EcranProtege()
    DisposableEffect(g) {
        g.montrer(true)
        onDispose { g.montrer(false) }
    }

    var revele by remember { mutableStateOf<Revelation?>(null) }
    var aSupprimer by remember { mutableStateOf<EntreeCoffre?>(null) }
    var feuille by remember { mutableStateOf<Feuille?>(null) }
    var menu by remember { mutableStateOf(false) }
    var onglet by remember { mutableIntStateOf(0) }
    var fermeture by remember { mutableStateOf(false) }

    // la valeur révélée disparaît : au bout de 30 s, en arrière-plan, coffre fermé, entrée supprimée
    LaunchedEffect(revele) {
        if (revele != null) {
            delay(CoffreFort.REVELATION_MS)
            revele = null
        }
    }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { revele = null }
    LifecycleEventEffect(Lifecycle.Event.ON_START) { portee.launch { g.rafraichir() } }
    val ouvert = etat.suivi.ouvert
    LaunchedEffect(ouvert, etat.entrees) {
        val r = revele
        if (r != null && (!ouvert || etat.entrees.none { it.nom == r.nom })) revele = null
        if (!ouvert) { feuille = feuille.takeIf { it == null }; aSupprimer = null }
    }
    DisposableEffect(Unit) { onDispose { revele = null } }

    Column(Modifier.fillMaxSize()) {
        BarreHaut(
            titre = "Coffre-fort",
            sousTitre = machine.takeIf { it.isNotBlank() },
            retour = retour,
        ) {
            if (ouvert) {
                IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "Plus") }
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    DropdownMenuItem(text = { Text("Actualiser") }, onClick = {
                        menu = false
                        portee.launch { g.rafraichir() }
                    })
                    DropdownMenuItem(text = { Text("Changer le mot de passe maître") }, onClick = {
                        menu = false
                        feuille = Feuille.Changer
                    })
                }
            }
        }

        val hors = connexion !is EtatConnexion.Connecte
        when {
            etat.suivi.initialise == null && etat.erreurEtat != null ->
                EtatErreur(etat.erreurEtat!!) { portee.launch { g.rafraichir() } }
            etat.suivi.initialise == null && hors ->
                EtatVide("Hors ligne : le coffre se lit une fois connecté.")
            etat.suivi.initialise == null -> Chargement("Lecture du coffre…")
            etat.suivi.initialise == false -> FormulaireCreer(g, modele, hors)
            !ouvert -> FormulaireOuvrir(g, modele, hors)
            else -> {
                BandeauOuvert(etat, fermeture, basculerPermanent = {
                    val actif = !etat.suivi.permanent
                    portee.launch { g.permanent(actif)?.let { avis.dire(it) } }
                }) {
                    fermeture = true
                    revele = null
                    portee.launch {
                        g.fermer()?.let { avis.dire(it) }
                        fermeture = false
                    }
                }
                TabRow(selectedTabIndex = onglet, modifier = Modifier.fillMaxWidth()) {
                    Tab(onglet == 0, { onglet = 0 }, text = { Text("Entrées") })
                    Tab(onglet == 1, { onglet = 1 }, text = { Text("Journal") })
                }
                if (onglet == 0) {
                    ListeEntrees(
                        etat = etat,
                        revele = revele,
                        reessayer = { portee.launch { g.rafraichir() } },
                        ajouter = { feuille = Feuille.Ajouter },
                        basculer = { e ->
                            if (revele?.nom == e.nom) revele = null
                            else portee.launch { g.reveler(e.nom)?.let { revele = Revelation(e.nom, it) } }
                        },
                        copier = { e ->
                            val r = revele
                            if (r != null && r.nom == e.nom) {
                                copierSecret(ctx, r.valeur, modele)
                                avis.dire("Copié, effacé du presse-papiers dans 1 min.")
                            } else portee.launch {
                                g.reveler(e.nom)?.let {
                                    copierSecret(ctx, it, modele)
                                    avis.dire("Copié, effacé du presse-papiers dans 1 min.")
                                }
                            }
                        },
                        supprimer = { aSupprimer = it },
                    )
                } else {
                    ListeJournal(etat) { portee.launch { g.rafraichir() } }
                }
            }
        }
    }

    aSupprimer?.let { e ->
        Confirmation(
            titre = "Supprimer « ${e.nom} » ?",
            texte = "L'entrée est effacée du coffre. Les commandes qui l'utilisent ne la trouveront plus.",
            confirmer = "Supprimer",
            danger = true,
            surOui = {
                aSupprimer = null
                if (revele?.nom == e.nom) revele = null
                portee.launch { g.supprimer(e.nom)?.let { avis.dire(it) } }
            },
            surNon = { aSupprimer = null },
        )
    }

    when (feuille) {
        Feuille.Ajouter -> FeuilleAjouter(g, modele) { feuille = null }
        Feuille.Changer -> FeuilleChanger(g, modele) { feuille = null }
        null -> {}
    }
}

/** Bandeau « Ouvert · se referme dans m:ss » (ou « en permanence ») : Fermer, et le mode permanent. */
@Composable
private fun BandeauOuvert(etat: EtatGardienCoffre, enCours: Boolean, basculerPermanent: () -> Unit, fermer: () -> Unit) {
    val maintenant = horlogeCoffre(1_000)
    val c = couleursEtat()
    val restant = etat.suivi.restantOuvert(maintenant) ?: 0
    Surface(color = MaterialTheme.colorScheme.surfaceVariant, modifier = Modifier.fillMaxWidth()) {
      Column {
        Row(
            Modifier.padding(start = 16.dp, end = 8.dp, top = 6.dp, bottom = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Icon(Icons.Filled.LockOpen, null, Modifier.size(18.dp), tint = c.reussite)
            Column(Modifier.weight(1f)) {
                Text(
                    if (etat.suivi.permanent) "Ouvert en permanence" else "Ouvert",
                    style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold,
                )
                val nb = etat.suivi.nb ?: etat.entrees.size
                val entrees = "$nb entrée${if (nb > 1) "s" else ""}"
                Text(
                    if (etat.suivi.permanent) entrees
                    else "Se referme dans ${CoffreFort.compteARebours(restant)} · $entrees",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            OutlinedButton(onClick = fermer, enabled = !enCours) {
                Icon(Icons.Filled.Lock, null, Modifier.size(16.dp))
                Spacer(Modifier.size(6.dp))
                Text("Fermer")
            }
        }
        TextButton(onClick = basculerPermanent, Modifier.padding(horizontal = 4.dp)) {
            Text(if (etat.suivi.permanent) "Retirer le mode permanent" else "Garder ouvert en permanence")
        }
        Text(
            if (etat.suivi.permanent) "Sans ce mode, il faudra de nouveau le mot de passe maître."
            else "Le coffre s'ouvrira seul au démarrage de la machine et restera ouvert, sans mot de passe à donner.",
            Modifier.padding(start = 16.dp, end = 16.dp, bottom = 8.dp),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
      }
    }
}

/** Premier passage : choisir le mot de passe maître. */
@Composable
private fun FormulaireCreer(g: GardienCoffre, modele: ModeleAppli, horsLigne: Boolean) {
    SansAutoremplissage()
    var maitre by remember { mutableStateOf("") }
    var confirmation by remember { mutableStateOf("") }
    var erreur by remember { mutableStateOf<String?>(null) }
    var envoi by remember { mutableStateOf(false) }
    val envoyer = {
        if (!envoi && maitre.isNotEmpty()) {
            val m = maitre
            val c = confirmation
            maitre = ""
            confirmation = ""
            erreur = null
            envoi = true
            modele.depot.portee.launch {
                erreur = g.creer(m, c)
                envoi = false
            }
        }
    }
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Créer le coffre", style = MaterialTheme.typography.titleMedium)
        Text(
            "Le coffre garde mots de passe, root et jetons sur la machine pilotée, chiffrés par un mot de passe " +
                "maître. Il n'est enregistré nulle part : s'il est perdu, le coffre l'est aussi.",
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        ChampSecret(maitre, { maitre = it }, "Mot de passe maître (${CoffreFort.MIN_MAITRE} caractères au moins)", actif = !envoi)
        ChampSecret(
            confirmation, { confirmation = it }, "Confirmation", actif = !envoi,
            erreur = erreur != null, ime = ImeAction.Done, surValider = envoyer,
        )
        LigneErreur(erreur ?: if (horsLigne) "Hors ligne." else null)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(onClick = envoyer, enabled = !envoi && !horsLigne && maitre.isNotEmpty()) { Text("Créer le coffre") }
            if (envoi) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
        }
    }
}

/** Coffre fermé : saisir le mot de passe maître. */
@Composable
private fun FormulaireOuvrir(g: GardienCoffre, modele: ModeleAppli, horsLigne: Boolean) {
    SansAutoremplissage()
    var maitre by remember { mutableStateOf("") }
    var erreur by remember { mutableStateOf<String?>(null) }
    var envoi by remember { mutableStateOf(false) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    val envoyer = {
        if (!envoi && maitre.isNotEmpty()) {
            val m = maitre
            maitre = ""
            erreur = null
            envoi = true
            modele.depot.portee.launch {
                erreur = g.ouvrir(m)
                envoi = false
            }
        }
    }
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Icons.Filled.Lock, null, Modifier.size(20.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("Coffre fermé", style = MaterialTheme.typography.titleMedium)
        }
        Text(
            "Ouvert pour 1 h : les commandes de la machine pilotée peuvent alors s'en servir.",
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        ChampSecret(
            maitre, { maitre = it }, "Mot de passe maître", Modifier.focusRequester(focus), actif = !envoi,
            erreur = erreur != null, ime = ImeAction.Done, surValider = envoyer,
        )
        LigneErreur(erreur ?: if (horsLigne) "Hors ligne." else null)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(onClick = envoyer, enabled = !envoi && !horsLigne && maitre.isNotEmpty()) { Text("Ouvrir") }
            if (envoi) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
        }
    }
}

@Composable
private fun LigneErreur(texte: String?) {
    if (texte.isNullOrBlank()) return
    Text(texte, color = couleursEtat().erreur, style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun ListeEntrees(
    etat: EtatGardienCoffre,
    revele: Revelation?,
    reessayer: () -> Unit,
    ajouter: () -> Unit,
    basculer: (EntreeCoffre) -> Unit,
    copier: (EntreeCoffre) -> Unit,
    supprimer: (EntreeCoffre) -> Unit,
) {
    val maintenant = horlogeCoffre(30_000)
    when {
        etat.erreurListes != null && etat.entrees.isEmpty() -> EtatErreur(etat.erreurListes, reessayer)
        !etat.listesLues -> Chargement("Lecture des entrées…")
        else -> LazyColumn(Modifier.fillMaxSize()) {
            item {
                Row(
                    Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp, top = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        if (etat.entrees.isEmpty()) "Aucune entrée." else "${etat.entrees.size} entrée${if (etat.entrees.size > 1) "s" else ""}",
                        Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    TextButton(onClick = ajouter) {
                        Icon(Icons.Filled.Add, null, Modifier.size(18.dp))
                        Spacer(Modifier.size(4.dp))
                        Text("Ajouter")
                    }
                }
                etat.erreurListes?.let { LigneErreurPadding(it) }
            }
            items(etat.entrees, key = { it.nom }) { e ->
                LigneEntree(e, revele?.takeIf { it.nom == e.nom }?.valeur, maintenant, basculer, copier, supprimer)
                HorizontalDivider()
            }
        }
    }
}

@Composable
private fun LigneErreurPadding(t: String) {
    Text(t, Modifier.padding(horizontal = 16.dp), color = couleursEtat().erreur, style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun LigneEntree(
    e: EntreeCoffre,
    valeur: String?,
    maintenant: Long,
    basculer: (EntreeCoffre) -> Unit,
    copier: (EntreeCoffre) -> Unit,
    supprimer: (EntreeCoffre) -> Unit,
) {
    Column(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp, top = 8.dp, bottom = 8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(e.nom, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(
                    e.meta(maintenant), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
            }
            IconButton(onClick = { basculer(e) }) {
                Icon(if (valeur != null) Icons.Filled.VisibilityOff else Icons.Filled.Visibility, if (valeur != null) "Masquer" else "Révéler")
            }
            IconButton(onClick = { copier(e) }) { Icon(Icons.Filled.ContentCopy, "Copier") }
            IconButton(onClick = { supprimer(e) }) { Icon(Icons.Filled.Delete, "Supprimer") }
        }
        if (e.note.isNotBlank()) {
            Text(e.note, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 3)
        }
        if (valeur != null) {
            Surface(
                color = MaterialTheme.colorScheme.surfaceVariant, shape = MaterialTheme.shapes.small,
                modifier = Modifier.padding(top = 6.dp, end = 12.dp),
            ) {
                Text(
                    valeur, Modifier.fillMaxWidth().padding(8.dp),
                    fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall,
                )
            }
        }
    }
}

@Composable
private fun ListeJournal(etat: EtatGardienCoffre, reessayer: () -> Unit) {
    val maintenant = horlogeCoffre(30_000)
    val c = couleursEtat()
    when {
        etat.erreurListes != null && etat.journal.isEmpty() -> EtatErreur(etat.erreurListes, reessayer)
        !etat.listesLues -> Chargement("Lecture du journal…")
        etat.journal.isEmpty() -> EtatVide("Journal vide.")
        else -> LazyColumn(Modifier.fillMaxSize()) {
            items(etat.journal, key = { it.id }) { l: LigneJournalCoffre ->
                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(
                            l.libelle, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold,
                            color = if (l.enErreur) c.erreur else MaterialTheme.colorScheme.onSurface,
                        )
                        if (l.nom.isNotBlank()) {
                            Text(l.nom, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                    l.commande?.let {
                        Text(it, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    }
                    Text(l.detail(maintenant), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                HorizontalDivider()
            }
        }
    }
}

/** Feuille « Ajouter une entrée » (fenêtre protégée des captures). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FeuilleAjouter(g: GardienCoffre, modele: ModeleAppli, fermer: () -> Unit) {
    var nom by remember { mutableStateOf("") }
    var type by remember { mutableStateOf(CoffreFort.types.first().first) }
    var identifiant by remember { mutableStateOf("") }
    var valeur by remember { mutableStateOf("") }
    var note by remember { mutableStateOf("") }
    var erreur by remember { mutableStateOf<String?>(null) }
    var envoi by remember { mutableStateOf(false) }
    var choix by remember { mutableStateOf(false) }
    val envoyer = {
        if (!envoi) {
            val v = valeur
            valeur = ""
            erreur = null
            envoi = true
            modele.depot.portee.launch {
                val e = g.ajouter(nom, type, identifiant, v, note)
                envoi = false
                if (e == null) fermer() else erreur = e
            }
        }
    }
    AlertDialog(
        onDismissRequest = { if (!envoi) { valeur = ""; fermer() } },
        properties = DialogProperties(dismissOnClickOutside = false, securePolicy = SecureFlagPolicy.SecureOn),
        title = { Text("Ajouter une entrée") },
        text = {
            SansAutoremplissage()
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                ChampSimple(nom, { nom = it }, "Nom (lettres, chiffres, @ . _ -)", actif = !envoi)
                ExposedDropdownMenuBox(expanded = choix, onExpandedChange = { if (!envoi) choix = it }) {
                    OutlinedTextField(
                        CoffreFort.libelleType(type), {}, Modifier.fillMaxWidth().menuAnchor(MenuAnchorType.PrimaryNotEditable),
                        readOnly = true, label = { Text("Type") }, singleLine = true, enabled = !envoi,
                        trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = choix) },
                    )
                    ExposedDropdownMenu(expanded = choix, onDismissRequest = { choix = false }) {
                        CoffreFort.types.forEach { (code, libelle) ->
                            DropdownMenuItem(text = { Text(libelle) }, onClick = { type = code; choix = false })
                        }
                    }
                }
                ChampSimple(identifiant, { identifiant = it }, "Identifiant (facultatif)", actif = !envoi)
                ChampSecret(valeur, { valeur = it }, "Valeur", actif = !envoi)
                ChampSimple(note, { note = it }, "Note (facultative)", actif = !envoi, uneLigne = false)
                LigneErreur(erreur)
                if (envoi) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            }
        },
        confirmButton = {
            Button(onClick = envoyer, enabled = !envoi && nom.isNotBlank() && valeur.isNotEmpty()) { Text("Ajouter") }
        },
        dismissButton = { TextButton(onClick = { valeur = ""; fermer() }, enabled = !envoi) { Text("Annuler") } },
    )
}

/** Feuille « Changer le mot de passe maître » (fenêtre protégée des captures). */
@Composable
private fun FeuilleChanger(g: GardienCoffre, modele: ModeleAppli, fermer: () -> Unit) {
    var ancien by remember { mutableStateOf("") }
    var nouveau by remember { mutableStateOf("") }
    var confirmation by remember { mutableStateOf("") }
    var erreur by remember { mutableStateOf<String?>(null) }
    var envoi by remember { mutableStateOf(false) }
    val vider = { ancien = ""; nouveau = ""; confirmation = "" }
    val envoyer = {
        if (!envoi) {
            val a = ancien
            val n = nouveau
            val c = confirmation
            vider()
            erreur = null
            envoi = true
            modele.depot.portee.launch {
                val e = g.changer(a, n, c)
                envoi = false
                if (e == null) fermer() else erreur = e
            }
        }
    }
    AlertDialog(
        onDismissRequest = { if (!envoi) { vider(); fermer() } },
        properties = DialogProperties(dismissOnClickOutside = false, securePolicy = SecureFlagPolicy.SecureOn),
        title = { Text("Changer le mot de passe maître") },
        text = {
            SansAutoremplissage()
            Column(Modifier.widthIn(max = 480.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                ChampSecret(ancien, { ancien = it }, "Mot de passe actuel", actif = !envoi)
                ChampSecret(nouveau, { nouveau = it }, "Nouveau (${CoffreFort.MIN_MAITRE} caractères au moins)", actif = !envoi)
                ChampSecret(confirmation, { confirmation = it }, "Confirmation", actif = !envoi, ime = ImeAction.Done, surValider = envoyer)
                LigneErreur(erreur)
                if (envoi) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            }
        },
        confirmButton = {
            Button(onClick = envoyer, enabled = !envoi && ancien.isNotEmpty() && nouveau.isNotEmpty()) { Text("Changer") }
        },
        dismissButton = { TextButton(onClick = { vider(); fermer() }, enabled = !envoi) { Text("Annuler") } },
    )
}

/**
 * Fenêtre au premier plan quand une commande de la machine pilotée demande le coffre ou la valeur
 * d'une entrée absente (`coffre.ask`). Fermée par `coffre.resolved`, un refus, la réponse ou
 * l'échéance. Montre aussi les avis du coffre.
 */
@Composable
fun FenetreCoffre(modele: ModeleAppli) {
    val g = modele.depot.coffreFort
    val avis = LocalAvis.current
    LaunchedEffect(g, avis) { g.avis.collect { avis.dire(it) } }
    val etat by g.etat.collectAsStateWithLifecycle()
    val d = etat.suivi.demande ?: return
    // mot de passe maître ou valeur demandée ; remis à vide à chaque nouvelle demande
    var maitre by remember(d.id) { mutableStateOf("") }
    var identifiant by remember(d.id) { mutableStateOf("") }
    val maintenant = horlogeCoffre(1_000)
    val focus = remember { FocusRequester() }
    LaunchedEffect(d.id) { runCatching { focus.requestFocus() } }
    val envoyer = {
        if (maitre.isNotEmpty() && !etat.envoi) {
            val m = maitre
            maitre = ""
            val i = identifiant
            // portée de l'appli : la réponse aboutit même si la fenêtre se recompose ou se ferme
            modele.depot.portee.launch { if (d.nom == null) g.ouvrirDemande(m) else g.fournir(m, i) }
        }
    }
    val erreur = etat.erreurDemande
    AlertDialog(
        onDismissRequest = {},
        properties = DialogProperties(
            dismissOnBackPress = false, dismissOnClickOutside = false, securePolicy = SecureFlagPolicy.SecureOn,
        ),
        icon = { Icon(Icons.Filled.Lock, null) },
        title = { Text(d.titre) },
        text = {
            SansAutoremplissage()
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (d.nom == null) {
                    Text(
                        "Ouvrir le coffre pour 1 h ? La commande pourra lire ces entrées.",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                } else {
                    Text(d.commande, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace)
                    Text(d.detail, style = MaterialTheme.typography.bodyMedium)
                }
                ChampSecret(
                    maitre, { maitre = it }, if (d.nom == null) "Mot de passe maître" else "Valeur de « ${d.nom} »",
                    Modifier.focusRequester(focus),
                    actif = !etat.envoi, erreur = erreur != null, ime = ImeAction.Send, surValider = envoyer,
                )
                if (d.nom != null) ChampSimple(identifiant, { identifiant = it }, "Identifiant (facultatif)", actif = !etat.envoi)
                LigneErreur(erreur)
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (etat.envoi) CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 2.dp)
                    Text(
                        if (etat.envoi) "Vérification…" else "Expire dans ${CoffreFort.compteARebours(d.restant(maintenant))}.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Spacer(Modifier.height(0.dp))
            }
        },
        confirmButton = {
            Button(onClick = envoyer, enabled = maitre.isNotEmpty() && !etat.envoi) { Text(if (d.nom == null) "Ouvrir" else "Ranger") }
        },
        dismissButton = {
            TextButton(onClick = { maitre = ""; modele.depot.portee.launch { g.refuser(d.id) } }, enabled = !etat.envoi) { Text("Refuser") }
        },
    )
}
