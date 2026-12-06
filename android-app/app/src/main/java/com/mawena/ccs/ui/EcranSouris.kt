package com.mawena.ccs.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Entree
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.hypot
import kotlin.math.max

/**
 * Souris à distance : pavé tactile (glisser = déplacer, toucher = clic gauche, toucher à deux
 * doigts = clic droit, glisser à deux doigts = défiler) et boutons gauche, milieu, droit.
 * Les mouvements sont regroupés (~30 envois par seconde) et légèrement accélérés.
 */
@Composable
fun EcranSouris(modele: ModeleAppli) {
    val etat = rememberEtatEntree(modele, Entree.Genre.Souris)
    val prefs = modele.depot.prefs
    val portee = rememberCoroutineScope()
    var sensibilite by remember {
        mutableDoubleStateOf(Entree.bornerSensibilite(prefs.lire(Entree.CLE_SENSIBILITE)?.toDoubleOrNull()))
    }
    val sens by rememberUpdatedState(sensibilite)
    val regroupeur = remember { Entree.Regroupeur() }
    var attente by remember { mutableStateOf<Job?>(null) }

    fun bouger(dx: Double, dy: Double) {
        val m = regroupeur.ajouter(Entree.accelerer(dx, sens), Entree.accelerer(dy, sens))
        if (m != null) etat.envoyer(m)
        else if (attente?.isActive != true) attente = portee.launch {
            delay(regroupeur.delaiRestant())
            regroupeur.vider()?.let { etat.envoyer(it) }
        }
    }

    Column(Modifier.fillMaxSize()) {
        BarreHaut("Souris", sousTitre = "Pavé tactile d'une autre machine")
        Column(
            Modifier.fillMaxSize().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            ChoixCibleEntree(etat, Modifier.fillMaxWidth())
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Sensibilité", style = MaterialTheme.typography.bodyMedium)
                Slider(
                    value = sensibilite.toFloat(),
                    onValueChange = { sensibilite = Entree.bornerSensibilite(it.toDouble()) },
                    onValueChangeFinished = { prefs.ecrire(Entree.CLE_SENSIBILITE, sensibilite.toString()) },
                    valueRange = Entree.SENSIBILITE_MIN.toFloat()..Entree.SENSIBILITE_MAX.toFloat(),
                    modifier = Modifier.weight(1f).padding(start = 12.dp),
                )
            }
            Box(
                Modifier.fillMaxWidth().weight(1f)
                    .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(16.dp))
                    .pointerInput(etat) {
                        awaitEachGesture {
                            val premier = awaitFirstDown(requireUnconsumed = false)
                            val debut = premier.uptimeMillis
                            var fin = debut
                            var doigts = 1
                            var parcouru = 0.0
                            var defilX = 0.0
                            var defilY = 0.0
                            while (true) {
                                val ev = awaitPointerEvent()
                                val appuyes = ev.changes.count { it.pressed }
                                fin = ev.changes.maxOfOrNull { it.uptimeMillis } ?: fin
                                if (appuyes == 0) break
                                doigts = max(doigts, appuyes)
                                // déplacement moyen des doigts posés, en dp (≈ pixels CSS du web)
                                var ddx = 0.0
                                var ddy = 0.0
                                var n = 0
                                for (c in ev.changes) {
                                    if (!c.pressed || !c.previousPressed) continue
                                    ddx += (c.position.x - c.previousPosition.x) / density
                                    ddy += (c.position.y - c.previousPosition.y) / density
                                    n++
                                }
                                ev.changes.forEach { it.consume() }
                                if (n == 0) continue
                                ddx /= n
                                ddy /= n
                                parcouru += hypot(ddx, ddy)
                                if (appuyes >= 2) {
                                    // défilement « naturel » : le contenu suit les doigts
                                    defilX -= ddx
                                    defilY -= ddy
                                    val (cx, resteX) = Entree.crans(defilX)
                                    val (cy, resteY) = Entree.crans(defilY)
                                    defilX = resteX
                                    defilY = resteY
                                    if (cx != 0 || cy != 0) etat.envoyer(Entree.Defilement(cx, cy))
                                } else if (doigts == 1) {
                                    bouger(ddx, ddy)
                                }
                            }
                            regroupeur.vider()?.let { etat.envoyer(it) }
                            val duree = fin - debut
                            if (parcouru < Entree.SEUIL_PX) {
                                if (doigts >= 2 && duree < Entree.TOUCHER_DEUX_DOIGTS_MS) etat.envoyer(Entree.Clic("right"))
                                else if (doigts == 1 && duree < Entree.TOUCHER_MS) etat.envoyer(Entree.Clic("left"))
                            }
                        }
                    },
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    "Glisser : déplacer · Toucher : clic\nDeux doigts : défiler · toucher à deux : clic droit",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                )
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("left" to "Gauche", "middle" to "Milieu", "right" to "Droit").forEach { (bouton, libelle) ->
                    OutlinedButton(
                        onClick = { etat.envoyer(Entree.Clic(bouton)) },
                        enabled = etat.cible != null,
                        modifier = Modifier.weight(1f),
                    ) { Text(libelle) }
                }
            }
        }
    }
}
