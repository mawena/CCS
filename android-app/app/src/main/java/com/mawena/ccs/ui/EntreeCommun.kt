package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mawena.ccs.donnees.Preferences
import com.mawena.ccs.logique.Entree
import com.mawena.ccs.reseau.CcsClient
import com.mawena.ccs.reseau.ListeEntree
import com.mawena.ccs.reseau.MachineEntree
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Machine cible et envois du Clavier et de la Souris à distance : liste relue toutes les 15 s,
 * choix gardé dans les préférences (commun aux deux écrans), envois dans l'ordre, un à la fois.
 */
class EtatEntree(
    private val client: CcsClient,
    private val prefs: Preferences,
    private val genre: Entree.Genre,
) {
    var machines by mutableStateOf<List<MachineEntree>>(emptyList())
        private set
    var cible by mutableStateOf<String?>(null)
        private set
    var chargee by mutableStateOf(false)
        private set
    var erreur by mutableStateOf<String?>(null)
        private set

    private val file = Channel<List<Entree.Evenement>>(Channel.UNLIMITED)
    private var derniereErreur = 0L

    suspend fun relire() {
        try {
            val liste = client.appeler("input.list", ListeEntree.serializer())
            machines = Entree.machinesPour(liste.devices, genre)
            cible = Entree.cibleValide(machines, cible ?: prefs.lire(Entree.CLE_CIBLE))
            erreur = null
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            erreur = e.texte()
        } finally {
            chargee = true
        }
    }

    fun choisir(device: String) {
        cible = device
        prefs.ecrire(Entree.CLE_CIBLE, device)
    }

    /** Met des événements dans la file d'envoi (ignorés sans machine cible). */
    fun envoyer(evenements: List<Entree.Evenement>) {
        if (evenements.isNotEmpty() && cible != null) file.trySend(evenements)
    }

    fun envoyer(vararg evenements: Entree.Evenement) = envoyer(evenements.toList())

    /** Vide la file d'envoi tant que l'écran est ouvert ; une erreur au plus toutes les 3 s. */
    suspend fun boucle(signaler: (String) -> Unit) {
        for (evenements in file) {
            val c = cible ?: continue
            try {
                for (params in Entree.envois(c, evenements)) client.appeler("input.send", params)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                val maintenant = System.currentTimeMillis()
                if (maintenant - derniereErreur >= Entree.ECART_ERREURS_MS) {
                    derniereErreur = maintenant
                    signaler(e.texte())
                }
            }
        }
    }
}

/** État d'entrée de l'écran, avec sa relecture périodique et sa file d'envoi. */
@Composable
fun rememberEtatEntree(modele: ModeleAppli, genre: Entree.Genre): EtatEntree {
    val avis = LocalAvis.current
    val etat = remember(genre) { EtatEntree(modele.depot.client, modele.depot.prefs, genre) }
    LaunchedEffect(etat) {
        launch { etat.boucle { avis.dire(it) } }
        while (true) {
            etat.relire()
            delay(Entree.RELECTURE_MS)
        }
    }
    return etat
}

/** Choix de la machine cible (liste déroulante), ou message s'il n'y en a aucune. */
@Composable
fun ChoixCibleEntree(etat: EtatEntree, modifier: Modifier = Modifier) {
    when {
        !etat.chargee -> CircularProgressIndicator(modifier.size(24.dp), strokeWidth = 2.dp)
        etat.machines.isEmpty() -> Text(
            etat.erreur ?: Entree.AUCUNE_MACHINE, modifier,
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        else -> {
            var ouvert by remember { mutableStateOf(false) }
            val choisie = etat.machines.firstOrNull { it.device == etat.cible }
            Box(modifier) {
                OutlinedButton(onClick = { ouvert = true }, modifier = Modifier.fillMaxWidth()) {
                    Text(
                        choisie?.let(Entree::libelle) ?: "Choisir une machine",
                        Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    )
                    Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
                }
                DropdownMenu(expanded = ouvert, onDismissRequest = { ouvert = false }) {
                    etat.machines.forEach { m ->
                        DropdownMenuItem(
                            text = { Text(Entree.libelle(m)) },
                            onClick = { etat.choisir(m.device); ouvert = false },
                        )
                    }
                }
            }
        }
    }
}
