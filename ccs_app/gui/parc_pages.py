"""Recherche globale et journal des actions sur toutes les machines (sous-parties de l'onglet
Analyse), équivalents des pages web `#/recherche` et `#/journal`. Interrogation : `parc.Parc`."""

import time
from datetime import datetime
from urllib.parse import quote

from gi.repository import Adw, GLib, Gtk

from .. import action_log
from ..parc import ATTENTE, ERREUR, OK, SERVEUR, Parc, compte, fichiers, ranger
from .common import short_path

ATTENTE_MS = 500
MIN = 2
LIMITE = 300
ETATS = {"queued": "En attente", "waiting": "En attente", "running": "En cours", "sending": "En cours",
         "scheduled": "Programmée", "done": "Finie", "failed": "Échouée", "cancelled": "Annulée",
         "stopped": "Arrêtée"}
TYPES = (("", "Tout"), ("conversations", "Conversations"), ("files", "Fichiers"), ("tasks", "Tâches"))
PERIODES = (("Tout", None), ("Aujourd'hui", 0), ("7 jours", 7), ("30 jours", 30))
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")


def deliver(fn):
    GLib.idle_add(lambda: (fn(), False)[1])


def surligner(texte, marks):
    """Extrait en balisage Pango : passages trouvés en gras, le reste échappé."""
    out, at = [], 0
    for m in marks or []:
        if len(m) != 2 or m[0] < at or m[1] <= m[0] or m[1] > len(texte):
            continue
        out += [GLib.markup_escape_text(texte[at:m[0]]), "<b>", GLib.markup_escape_text(texte[m[0]:m[1]]), "</b>"]
        at = m[1]
    return "".join(out) + GLib.markup_escape_text(texte[at:])


def jour(at):
    d = datetime.fromtimestamp(at)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def depuis(jours, now=None):
    now = time.time() if now is None else now
    if jours is None:
        return None
    if jours == 0:
        return datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return now - jours * 86400


def ton(resultat):
    """Couleur réservée aux états : échec ou refus, attente ; le reste neutre."""
    if resultat.startswith(("échec", "refusé")):
        return "error"
    return "warning" if resultat.startswith(("en attente", "arrêté", "annulée")) else "dim-label"


class PageParc(Gtk.ScrolledWindow):
    """Filtres en haut, état de chaque machine, puis les résultats, sur toute la largeur."""
    METHODE = ""

    def __init__(self, parc=None, deliver_=deliver):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.parc, self.deliver = parc or Parc(), deliver_
        self.reponses = {}
        self.seq = 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=18,
                      margin_start=18, margin_end=18)
        self.filtres = Gtk.Box(spacing=8)
        self.etat = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        self.corps = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        for w in (self.filtres, self.etat, self.corps):
            box.append(w)
        self.set_child(box)

    def liste(self, noms, on_change):
        d = Gtk.DropDown.new_from_strings(list(noms))
        d.connect("notify::selected", lambda *_: on_change())
        return d

    def lancer(self, params):
        self.seq += 1
        mien = self.seq
        self.reponses = {}

        def update(cible, etat, valeur):
            if mien == self.seq:                # réponse d'une demande plus ancienne : ignorée
                self.reponses[cible] = (etat, valeur)
                self.dessiner()
        self.parc.interroger(self.METHODE, params, update, self.deliver)

    def lues(self):
        return [(c, v) for c, (e, v) in ranger(self.reponses) if e == OK]

    def en_cours(self):
        return any(e == ATTENTE for e, _v in self.reponses.values())

    def dire_etat(self, texte):
        self.etat.set_label("  ·  ".join(
            f"{c.nom} : " + (texte(v) if e == OK else v if e == ERREUR else "en cours…")
            for c, (e, v) in ranger(self.reponses)))

    def vider(self):
        while (w := self.corps.get_first_child()) is not None:
            self.corps.remove(w)

    def message(self, titre, icone="system-search-symbolic"):
        self.corps.append(Adw.StatusPage(title=titre, icon_name=icone, css_classes=["compact"]))

    def dessiner(self):
        raise NotImplementedError


class RecherchePage(PageParc):
    METHODE = "search"

    def __init__(self, window, parc=None, deliver_=deliver):
        super().__init__(parc, deliver_)
        self.window = window
        self.entry = Gtk.SearchEntry(placeholder_text="Conversations, fichiers et tâches, sur toutes les machines",
                                     hexpand=True, search_delay=ATTENTE_MS)
        self.entry.connect("search-changed", lambda *_: self.chercher())
        self.type = self.liste([t[1] for t in TYPES], self.dessiner)
        self.filtres.append(self.entry)
        self.filtres.append(self.type)
        self.dessiner()

    def chercher(self):
        self.requete = self.entry.get_text().strip()[:200]
        if len(self.requete) < MIN:
            self.seq += 1
            self.reponses = {}
            self.dessiner()
            return
        self.lancer({"query": self.requete})

    def dessiner(self):
        self.vider()
        self.dire_etat(lambda r: f"{compte(r)} résultat{'s' if compte(r) > 1 else ''}")
        choix = TYPES[self.type.get_selected()][0]
        trouve = False
        for cible, r in self.lues():
            lignes = []
            if choix in ("", "conversations"):
                lignes += [self.conversation(cible, c) for c in r.get("conversations") or []]
            if choix in ("", "files"):
                lignes += [self.fichier(cible, chemin, hits) for chemin, hits in fichiers(r.get("files") or [])]
            if choix in ("", "tasks"):
                lignes += [self.tache(cible, t) for t in r.get("tasks") or []]
            if lignes:
                trouve = True
                partiel = any((r.get("partial") or {}).values())
                group = Adw.PreferencesGroup(title=GLib.markup_escape_text(cible.nom), description=(
                    "Recherche arrêtée avant la fin : précise les mots." if partiel else None))
                for ligne in lignes:
                    group.add(ligne)
                self.corps.append(group)
        if not trouve:
            if not self.reponses:
                self.message("Tape au moins deux lettres")
            else:
                self.message("Recherche en cours…" if self.en_cours() else "Rien trouvé")

    def ligne(self, titre, detail, extraits, icone, ouvrir):
        row = Adw.ActionRow(title=GLib.markup_escape_text(titre), activatable=True, title_lines=2,
                            subtitle="\n".join([GLib.markup_escape_text(detail), *extraits]), subtitle_lines=6)
        row.add_prefix(Gtk.Image(icon_name=icone))
        row.add_suffix(Gtk.Image(icon_name="go-next-symbolic", css_classes=["dim-label"]))
        row.connect("activated", lambda *_: ouvrir())
        return row

    def conversation(self, cible, c):
        extraits = [("Vous : " if h.get("role") == "user" else "Claude : ") + surligner(h.get("excerpt") or "", h.get("marks"))
                    for h in c.get("hits") or []]
        return self.ligne(c.get("title") or "Sans titre", short_path(c.get("cwd") or ""), extraits,
                          "user-available-symbolic", lambda: self.ouvrir_chat(cible, c))

    def fichier(self, cible, chemin, hits):
        lignes = [h for h in hits if h.get("line")]
        extraits = [f"l. {h['line']} : " + surligner(h.get("excerpt") or "", h.get("marks")) for h in lignes]
        return self.ligne(hits[0]["name"], short_path(chemin), extraits, "text-x-generic-symbolic",
                          lambda: self.ouvrir_fichier(cible, chemin, lignes[0]["line"] if lignes else None))

    def tache(self, cible, t):
        detail = " · ".join(x for x in ("Travail" if t.get("kind") == "job" else "Tâche", ETATS.get(t.get("state"), t.get("state")),
                                        short_path(t.get("cwd") or "")) if x)
        return self.ligne(t.get("title") or "Tâche", detail, [surligner(t["excerpt"], t.get("marks"))] if t.get("excerpt") else [],
                          "emblem-documents-symbolic", lambda: self.ouvrir_tache(cible, t))

    # ---- ouvrir : ici, sur le serveur, ou dans la version web pour les autres machines ---------

    def ouvrir_chat(self, cible, c):
        if cible.ici:
            self.window.stack.set_visible_child_name("sessions")
            self.window.open_claude(c["cwd"], resume=c.get("session_id"), title=c.get("title"))
            return
        from ..remote import servers
        connus = servers.load()
        if cible.id == SERVEUR and connus:
            self.window.stack.set_visible_child_name("sessions")
            self.window.terminals.open_remote_chat(connus[0], c["cwd"], resume=c.get("session_id"),
                                                   title=c.get("title"), history=c.get("path"))
            return
        self.ouvrir_web()

    def ouvrir_fichier(self, cible, chemin, ligne):
        if not cible.ici:
            self.ouvrir_web()
            return
        self.window.stack.set_visible_child_name("files")
        self.window.files.open_file(chemin, ligne)

    def ouvrir_web(self):
        from ..remote import servers
        connus = servers.load()
        if not connus:
            self.window.toast("Ajoute d'abord un serveur CCS (Réglages) pour ouvrir les autres machines")
            return
        url = f"{connus[0].url.rstrip('/')}/#/recherche/{quote(self.requete, safe='')}"
        self.window.toast("Sur une autre machine : ouvert dans la version web")
        Gtk.UriLauncher.new(url).launch(self.window, None, None)

    def ouvrir_tache(self, cible, t):
        texte = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=12,
                             bottom_margin=12, left_margin=12, right_margin=12)
        texte.get_buffer().set_text("Lecture du journal…")
        vue = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=texte, vexpand=True))
        vue.add_top_bar(Adw.HeaderBar())
        d = Adw.Dialog(title=t.get("title") or "Tâche", content_width=760, content_height=560, child=vue)
        d.present(self)

        def work():
            try:
                r = self.parc.demander(cible, "search_task", {"kind": t.get("kind"), "id": t.get("id")})
                out = "\n".join(r.get("lines") or []) or "Pas de journal pour cette tâche."
            except Exception as e:  # noqa: BLE001 — dit dans le dialogue
                out = str(e)
            self.deliver(lambda: texte.get_buffer().set_text(out))
        self.parc.thread(work)
        return texte


class JournalPage(PageParc):
    METHODE = "journal"

    def __init__(self, parc=None, deliver_=deliver):
        super().__init__(parc, deliver_)
        self.types = [None, *action_log.TYPES]
        self.noms = []
        self.charge = False
        self.type = self.liste(["Tous les types", *action_log.TYPES.values()], self.charger)
        self.periode = self.liste([p[0] for p in PERIODES], self.charger)
        self.machine = self.liste(["Toutes les machines"], self.dessiner)
        relire = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Actualiser", css_classes=["flat"])
        relire.connect("clicked", lambda *_: self.charger())
        for w in (self.type, self.machine, self.periode, relire):
            self.filtres.append(w)

    def ensure_loaded(self):
        if not self.charge:
            self.charger()

    def charger(self):
        self.charge = True
        params = {"limit": LIMITE}
        if (t := self.types[self.type.get_selected()]):
            params["type"] = t
        if (d := depuis(PERIODES[self.periode.get_selected()][1])) is not None:
            params["since"] = d
        self.lancer(params)

    def actions(self):
        toutes = [e for _c, r in self.lues() for e in r.get("entries") or [] if e.get("at")]
        return sorted(toutes, key=lambda e: -e["at"])

    def maj_machines(self, actions):
        noms = sorted({e["machine"] for e in actions if e.get("machine")} | set(self.noms))
        if noms != self.noms:
            i = self.machine.get_selected()
            garde = self.noms[i - 1] if 0 < i <= len(self.noms) else None
            self.noms = noms
            with_ = Gtk.StringList.new(["Toutes les machines", *noms])
            self.machine.set_model(with_)
            self.machine.set_selected(noms.index(garde) + 1 if garde in noms else 0)

    def dessiner(self):
        actions = self.actions()
        self.maj_machines(actions)
        self.vider()
        self.dire_etat(lambda r: f"{len(r.get('entries') or [])} action{'s' if len(r.get('entries') or []) > 1 else ''}")
        i = self.machine.get_selected()
        voulue = self.noms[i - 1] if 0 < i <= len(self.noms) else None
        courant, group = None, None
        for e in [e for e in actions if voulue is None or e.get("machine") == voulue][:LIMITE]:
            if jour(e["at"]) != courant:
                courant = jour(e["at"])
                group = Adw.PreferencesGroup(title=courant.capitalize())
                self.corps.append(group)
            group.add(self.ligne(e))
        if group is None:
            self.message("Lecture du journal…" if self.en_cours() or not self.reponses else "Aucune action",
                         "document-open-recent-symbolic")

    def ligne(self, e):
        titre = " · ".join(x for x in (e.get("action"), e.get("name")) if x)
        detail = [x for x in (e.get("command"), e.get("detail")) if x]
        detail.append(f"{action_log.TYPES.get(e.get('type'), e.get('type'))} · {e.get('machine')}")
        row = Adw.ActionRow(use_markup=False, title=titre, subtitle="\n".join(detail), subtitle_lines=5)
        row.set_subtitle_selectable(True)
        row.add_prefix(Gtk.Label(label=f"{datetime.fromtimestamp(e['at']):%H:%M}", css_classes=["dim-label", "numeric"]))
        if e.get("result"):
            row.add_suffix(Gtk.Label(label=e["result"], css_classes=[ton(e["result"])], wrap=len(e["result"]) > 28,
                                     max_width_chars=28))
        return row
