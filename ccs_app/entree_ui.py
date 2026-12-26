"""Logique pure (sans GTK) des sous-onglets Clavier et Souris de l'appli de bureau.

Même protocole et mêmes règles que la version web (`web/entree.js`, `web/clavier.js`,
`web/souris.js`) : liste des machines pilotables (`input.list`), événements envoyés par
`input.send {target, events}` :

  {"t": "text", "text": …}                 texte tapé
  {"t": "key", "key": …, "mods": [...]}    touche (nom KeyboardEvent.key), mods dans l'ordre MODS
  {"t": "move", "dx": …, "dy": …}          déplacement relatif du pointeur (entiers)
  {"t": "click", "button": …, "count": …}  clic (left, middle, right)
  {"t": "button", "button": …, "down": …}  bouton enfoncé ou relâché
  {"t": "scroll", "dx": …, "dy": …}        crans de molette

Les pages GTK (`gui/entree_page.py`) ne font que brancher ces fonctions sur les contrôleurs
d'événements ; tout ce qui se teste sans écran est ici.
"""

import math
import threading
import time
import unicodedata

VIDE = "Aucune machine pilotable : sur le PC, installez ccs-desktop et ajoutez ce serveur dans les paramètres de CCS"
INACTIVE_S = 120          # au-delà, la machine est marquée « (inactive) »
REFRESH_S = 15            # rafraîchissement de la liste des machines
ERREUR_S = 3              # au plus un message d'erreur d'envoi par intervalle
REGLAGES = "entree"       # clé des réglages : {"cible": …, "sensibilite": …}

# --- Machines ---------------------------------------------------------------------------------


def machines_pour(devices, kind=None):
    """Machines utilisables pour `kind` (« keyboard » ou « mouse ») : celles qui ont un nom
    d'appareil et ne refusent pas explicitement ce type, triées par libellé."""
    out = [d for d in (devices or [])
           if isinstance(d, dict) and d.get("device") and (not kind or d.get(kind) is not False)]
    return sorted(out, key=lambda d: str(d.get("label") or d["device"]).casefold())


def cible_valide(machines, retenue):
    """La cible retenue si elle est encore là, sinon la première machine (ou "")."""
    if any(m["device"] == retenue for m in machines):
        return retenue
    return machines[0]["device"] if machines else ""


def libelle_machine(m):
    """« Libellé », suivi de « (inactive) » si la machine ne s'est pas annoncée depuis 2 min."""
    try:
        vieille = float(m.get("age") or 0) > INACTIVE_S
    except (TypeError, ValueError):
        vieille = False
    return f"{m.get('label') or m['device']}{' (inactive)' if vieille else ''}"


class Limiteur:
    """Laisse passer au plus un message toutes les `intervalle` secondes."""

    def __init__(self, intervalle=ERREUR_S, horloge=time.monotonic):
        self.intervalle, self.horloge, self.dernier = intervalle, horloge, None

    def autorise(self):
        now = self.horloge()
        if self.dernier is not None and now - self.dernier < self.intervalle:
            return False
        self.dernier = now
        return True


class FileEnvoi:
    """Envois `input.send` dans l'ordre, par un seul fil : les frappes ne se doublent jamais.
    Les événements arrivés pendant un envoi partent ensemble au suivant (même cible).

    `envoyer(cible, events)` fait l'appel (bloquant) ; `erreur(exc)` est appelé en cas d'échec
    (depuis le fil : l'appli le renvoie dans la boucle GTK)."""

    def __init__(self, envoyer, erreur=None):
        self.envoyer, self.erreur = envoyer, erreur
        self._attente = []          # [(cible, [events])]
        self._cond = threading.Condition()
        self._fil = None

    def ajouter(self, cible, events):
        if not cible or not events:
            return False
        with self._cond:
            if self._attente and self._attente[-1][0] == cible:
                self._attente[-1][1].extend(events)
            else:
                self._attente.append((cible, list(events)))
            if self._fil is None:
                self._fil = threading.Thread(target=self._boucle, daemon=True)
                self._fil.start()
        return True

    def _boucle(self):
        while True:
            with self._cond:
                if not self._attente:
                    self._fil = None
                    self._cond.notify_all()
                    return
                cible, events = self._attente.pop(0)
            try:
                self.envoyer(cible, events)
            except Exception as e:  # noqa: BLE001 — l'erreur est montrée à l'utilisateur
                if self.erreur:
                    self.erreur(e)

    def attendre(self, delai=5):
        """Attend la fin des envois en cours (tests)."""
        with self._cond:
            return self._cond.wait_for(lambda: self._fil is None, delai)


# --- Clavier ----------------------------------------------------------------------------------

MODS = ("ctrl", "shift", "alt", "meta")               # ordre canonique du protocole
MOD_LABELS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Maj", "meta": "Super"}
SPECIALES = (
    ("Escape", "Échap", "Échap"), ("Tab", "Tab ⇥", "Tabulation"), ("Enter", "Entrée ⏎", "Entrée"),
    ("Backspace", "⌫", "Effacer à gauche"), ("Delete", "Suppr", "Supprimer"),
    ("Home", "Début", "Début"), ("End", "Fin", "Fin"), ("PageUp", "PgPréc", "Page précédente"),
    ("PageDown", "PgSuiv", "Page suivante"),
)
FLECHES = (("ArrowUp", "↑", "Haut"), ("ArrowLeft", "←", "Gauche"), ("ArrowDown", "↓", "Bas"),
           ("ArrowRight", "→", "Droite"))
FONCTIONS = tuple(f"F{i}" for i in range(1, 13))
RACCOURCIS = (
    {"label": "Ctrl+C", "title": "Copier", "key": "c", "mods": ["ctrl"]},
    {"label": "Ctrl+V", "title": "Coller", "key": "v", "mods": ["ctrl"]},
    {"label": "Ctrl+Z", "title": "Annuler", "key": "z", "mods": ["ctrl"]},
    {"label": "Alt+Tab", "title": "Changer de fenêtre", "key": "Tab", "mods": ["alt"]},
    {"label": "Volume −", "title": "Baisser le volume", "key": "AudioVolumeDown", "mods": []},
    {"label": "Volume +", "title": "Monter le volume", "key": "AudioVolumeUp", "mods": []},
    {"label": "Muet", "title": "Couper le son", "key": "AudioVolumeMute", "mods": []},
)

# Noms GDK (Gdk.keyval_name) → noms KeyboardEvent.key attendus par le service ccs-entree.
GDK_VERS_KEY = {
    "Return": "Enter", "KP_Enter": "Enter", "ISO_Enter": "Enter",
    "BackSpace": "Backspace", "Escape": "Escape", "Tab": "Tab", "ISO_Left_Tab": "Tab",
    "KP_Tab": "Tab", "Delete": "Delete", "KP_Delete": "Delete", "Insert": "Insert",
    "KP_Insert": "Insert", "Home": "Home", "KP_Home": "Home", "End": "End", "KP_End": "End",
    "Page_Up": "PageUp", "Prior": "PageUp", "KP_Page_Up": "PageUp", "KP_Prior": "PageUp",
    "Page_Down": "PageDown", "Next": "PageDown", "KP_Page_Down": "PageDown", "KP_Next": "PageDown",
    "Up": "ArrowUp", "KP_Up": "ArrowUp", "Down": "ArrowDown", "KP_Down": "ArrowDown",
    "Left": "ArrowLeft", "KP_Left": "ArrowLeft", "Right": "ArrowRight", "KP_Right": "ArrowRight",
    "Menu": "ContextMenu", "Print": "PrintScreen", "Pause": "Pause",
    "XF86AudioRaiseVolume": "AudioVolumeUp", "XF86AudioLowerVolume": "AudioVolumeDown",
    "XF86AudioMute": "AudioVolumeMute", "XF86AudioPlay": "MediaPlayPause",
    "XF86AudioPause": "MediaPlayPause", "XF86AudioNext": "MediaTrackNext",
    "XF86AudioPrev": "MediaTrackPrevious", "XF86AudioStop": "MediaStop",
    **{f"F{i}": f"F{i}" for i in range(1, 25)},
}
# Touches seules ignorées : modificateurs, verrouillages, touches mortes (accent en attente).
MOD_GDK = {"Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R",
           "Super_L", "Super_R", "Hyper_L", "Hyper_R", "ISO_Level3_Shift", "ISO_Level5_Shift",
           "Caps_Lock", "Num_Lock", "Scroll_Lock", "Shift_Lock", "Mode_switch", "ISO_Group_Shift"}


def normaliser_mods(mods):
    """Modificateurs connus, sans doublon, dans l'ordre du protocole."""
    vus = set(mods or ())
    return [m for m in MODS if m in vus]


def evenement_touche(key, mods=()):
    return {"t": "key", "key": key, "mods": normaliser_mods(mods)}


def avec_mods(ev, mods):
    """Ajoute les modificateurs à bascule : une touche les cumule, un texte d'un seul caractère
    devient une touche (Ctrl + c), un texte plus long part tel quel."""
    m = normaliser_mods(mods)
    if not ev or not m:
        return ev
    if ev["t"] == "key":
        return evenement_touche(ev["key"], [*ev.get("mods", ()), *m])
    if ev["t"] == "text" and len(ev["text"]) == 1:
        return evenement_touche(ev["text"], m)
    return ev


def _imprimable(ch):
    return bool(ch) and len(ch) == 1 and unicodedata.category(ch)[0] != "C"


def depuis_touche(nom, caractere="", ctrl=False, shift=False, alt=False, meta=False):
    """Frappe GTK → événement du protocole (ou None si la touche est à ignorer).

    `nom` : Gdk.keyval_name(keyval) ; `caractere` : chr(Gdk.keyval_to_unicode(keyval)) ou "".
    Un caractère imprimable tapé sans Ctrl, Alt ni Super part en texte ; le reste en touche
    nommée, avec ses modificateurs."""
    if not nom or nom in MOD_GDK or nom.startswith("dead_"):
        return None
    mods = [m for m, on in zip(MODS, (ctrl, shift, alt, meta)) if on]
    if nom in GDK_VERS_KEY:
        return evenement_touche(GDK_VERS_KEY[nom], mods)
    if nom.startswith("KP_") and _imprimable(caractere) and not (ctrl or alt or meta):
        return {"t": "text", "text": caractere}        # pavé numérique : 0-9, + - * / .
    if nom == "space":
        caractere = " "
    if not _imprimable(caractere):
        return None
    if not (ctrl or alt or meta):
        return {"t": "text", "text": caractere}
    # Raccourci : la lettre en minuscule, comme KeyboardEvent.key avec Ctrl sous Linux.
    return evenement_touche(caractere.lower() if not shift else caractere, mods)


# --- Souris -----------------------------------------------------------------------------------

SENSIBILITE = {"min": 0.5, "max": 3.0, "pas": 0.1, "defaut": 1.2}
PIXELS_PAR_CRAN = 24        # défilement fin (pavé tactile) : pixels cumulés par cran de molette
INTERVALLE_MS = 20          # regroupement des déplacements
BOUTONS = (("left", "G", "Clic gauche"), ("middle", "M", "Clic du milieu"), ("right", "D", "Clic droit"))
BOUTON_GTK = {1: "left", 2: "middle", 3: "right"}     # Gtk.GestureClick.get_current_button()


def borner(v, lo, hi):
    return min(hi, max(lo, v))


def accelerer(d, sensibilite=1.0):
    """Légère accélération : ×1 pour un mouvement lent, jusqu'à ×2,5 pour un geste rapide."""
    return d * sensibilite * (1 + min(abs(d), 24) / 16)


def lire_sensibilite(valeur):
    """Sensibilité bornée ; la valeur par défaut si `valeur` n'est pas un nombre."""
    try:
        v = float(valeur)
    except (TypeError, ValueError):
        return SENSIBILITE["defaut"]
    if not math.isfinite(v):
        return SENSIBILITE["defaut"]
    return round(borner(v, SENSIBILITE["min"], SENSIBILITE["max"]), 2)


def crans(pixels, pas=PIXELS_PAR_CRAN):
    """Pixels cumulés → (crans entiers, reste gardé pour la suite)."""
    n = math.trunc(pixels / pas)
    return n, pixels - n * pas


def crans_molette(dx, dy):
    """Molette (EventControllerScroll, en crans) : un cran par signe, comme le web."""
    signe = lambda v: (v > 0) - (v < 0)  # noqa: E731
    return signe(dx), signe(dy)


class Regroupeur:
    """Cumule dx et dy, envoie au plus un « move » par intervalle (borné à 16–30 ms), en pixels
    entiers ; le reste fractionnaire attend l'envoi suivant.

    `horloge()` rend des millisecondes ; `minuteur(ms, fn)` programme `fn` et rend un jeton que
    `annuler(jeton)` annule (GLib.timeout_add et GLib.source_remove dans l'appli)."""

    def __init__(self, envoyer, intervalle=INTERVALLE_MS, horloge=None, minuteur=None, annuler=None):
        self.envoyer = envoyer
        self.intervalle = borner(intervalle, 16, 30)
        self.horloge = horloge or (lambda: time.monotonic() * 1000)
        self.minuteur, self.annuler = minuteur, annuler
        self.dx = self.dy = 0.0
        self.dernier = -math.inf
        self.attente = None

    def _annuler(self):
        if self.attente is not None:
            if self.annuler:
                self.annuler(self.attente)
            self.attente = None

    def vider(self):
        self._annuler()
        ix, iy = math.trunc(self.dx), math.trunc(self.dy)
        if not ix and not iy:
            return None
        self.dx -= ix
        self.dy -= iy
        self.dernier = self.horloge()
        ev = {"t": "move", "dx": ix, "dy": iy}
        self.envoyer(ev)
        return ev

    def _echeance(self):
        self.attente = None
        self.vider()
        return False                    # GLib : ne pas répéter

    def ajouter(self, ddx, ddy):
        self.dx += ddx
        self.dy += ddy
        if self.attente is not None:
            return
        reste = self.intervalle - (self.horloge() - self.dernier)
        if reste <= 0 or not self.minuteur:
            self.vider()
        else:
            self.attente = self.minuteur(max(1, int(math.ceil(reste))), self._echeance)

    def arreter(self):
        self._annuler()
        self.dx = self.dy = 0.0


# --- Réglages ---------------------------------------------------------------------------------


def reglages_entree(s):
    """{"cible": str, "sensibilite": float} lus dans les réglages (clé « entree »), validés."""
    e = (s or {}).get(REGLAGES)
    e = e if isinstance(e, dict) else {}
    cible = e.get("cible")
    return {"cible": cible if isinstance(cible, str) else "",
            "sensibilite": lire_sensibilite(e.get("sensibilite"))}


def avec_reglage(s, **valeurs):
    """Copie des réglages `s` avec les valeurs de « entree » mises à jour."""
    out = dict(s or {})
    e = dict(out.get(REGLAGES) if isinstance(out.get(REGLAGES), dict) else {})
    e.update(valeurs)
    out[REGLAGES] = e
    return out
