"""Première configuration guidée : les étapes qui rendent CCS utilisable, sans GTK ni réseau.

Rien n'est coché à la main : chaque étape est relue sur la machine (outils présents, compte connecté,
liaison au réseau maillé, première conversation). L'assistant reprend donc seul là où il en était, et
une machine déjà réglée ne le voit jamais. Seuls sont gardés (`~/.config/ccs/premiers-pas.json`) le
fait de l'avoir commencé ou terminé, et les étapes facultatives passées.
"""

from dataclasses import asdict, dataclass, field

from . import core, doctor, mesh_join

FAIT, A_FAIRE, ATTENTE, PASSEE = "fait", "a_faire", "attente", "passee"
OUTILS, COMPTE, RESEAU, SESSION = ETAPES = ("outils", "compte", "reseau", "session")
FACULTATIVES = (RESEAU, SESSION)
TITRES = {OUTILS: "Outils nécessaires", COMPTE: "Compte Claude ou Codex",
          RESEAU: "Réseau entre tes appareils", SESSION: "Première session"}


@dataclass
class Etape:
    id: str
    titre: str
    etat: str
    detail: str
    commandes: list = field(default_factory=list)   # [{nom, detail, commande}] : ce qui corrige
    code: str = ""                                  # réseau : code à comparer sur l'autre appareil
    facultative: bool = False


def chemin():
    return core.ccs_dir("config") / "premiers-pas.json"


def lire():
    d = core.load_json(chemin())
    passees = d.get("passees")
    return {"commence": d.get("commence") is True, "termine": d.get("termine") is True,
            "passees": [e for e in passees if e in FACULTATIVES] if isinstance(passees, list) else []}


def _garder(**change):
    d = {**lire(), **change}
    chemin().parent.mkdir(parents=True, exist_ok=True)
    core.atomic_write_json(chemin(), d)
    return d


def commencer():
    if not lire()["commence"]:
        _garder(commence=True)


def terminer():
    """Ne s'ouvre plus de lui-même ; reste accessible depuis les Réglages."""
    _garder(commence=True, termine=True)


def passer(etape, oui=True):
    if etape not in FACULTATIVES:
        raise ValueError("Cette étape est nécessaire.")
    reste = [e for e in lire()["passees"] if e != etape]
    _garder(commence=True, passees=reste + [etape] if oui else reste)


# ---- ce que dit la machine -------------------------------------------------------------------

def _outils(p):
    manque = [c for c in (doctor.check_claude(p), doctor.check_tools(p), doctor.check_service(p))
              if c.statut == doctor.ERREUR]
    if not p.which("git"):
        manque.append(doctor.Check("Git", doctor.ERREUR, "git introuvable : pas de suivi des modifications",
                                   "sudo apt install git"))
    if not manque:
        return FAIT, "Claude Code, git et le service de CCS sont en place.", []
    n = len(manque)
    return A_FAIRE, f"{n} point{'s' if n > 1 else ''} à régler sur cette machine.", [
        {"nom": c.nom, "detail": c.detail, "commande": c.commande or ""} for c in manque]


def codex_connecte():
    from . import codex_engine
    d = core.load_json(core.paths().home / codex_engine.AUTH_FILE.removeprefix("~/"))
    return bool(d.get("tokens") or d.get("OPENAI_API_KEY"))


def _compte(p):
    noms = [x.name for x in p.profiles() if p.token_info(x).present]
    if noms:
        return FAIT, "Connecté : " + ", ".join(noms) + "."
    if codex_connecte():
        return FAIT, "Codex est connecté."
    if isinstance(core.load_json(core.paths().creds).get("claudeAiOauth"), dict):
        return FAIT, "Claude Code est connecté."
    return A_FAIRE, "Un compte suffit ; tu pourras en ajouter d'autres ensuite."


def _reseau(st):
    etat = st.get("state")
    if etat == mesh_join.ON:
        return FAIT, f"Relié : {st.get('name') or 'cette machine'} ({st.get('ip') or 'adresse inconnue'}).", "", ""
    if etat == mesh_join.PENDING:
        return ATTENTE, "Il ne manque que ton accord, depuis un appareil déjà connecté à CCS.", "", \
            mesh_join.short_code(st.get("key"))
    if etat == mesh_join.OFF:
        return A_FAIRE, "Relie cette machine pour la retrouver depuis ton téléphone et tes autres PC.", \
            "ccs network join", ""
    texte, _, commande = mesh_join.LABELS.get(etat, "État du réseau inconnu.").partition(" : ")
    return A_FAIRE, texte + ("" if texte.endswith(".") else "."), commande if commande.startswith("sudo ") else "", ""


def a_des_sessions():
    from . import codex_history
    racine = core.paths().config_dir / "projects"
    return next(racine.glob("*/*.jsonl"), None) is not None or next(iter(codex_history.rollouts()), None) is not None


def etat(probes=None, reseau=None, sessions=None):
    """{etapes, courante, reste, termine, montrer}. `montrer` : à ouvrir de soi-même au lancement."""
    p = probes or doctor.Probes()
    garde = lire()
    outils, detail, commandes = _outils(p)
    etapes = [Etape(OUTILS, TITRES[OUTILS], outils, detail, commandes),
              Etape(COMPTE, TITRES[COMPTE], *_compte(p))]
    r_etat, r_detail, r_cmd, code = _reseau((reseau or mesh_join.read)())
    etapes.append(Etape(RESEAU, TITRES[RESEAU], r_etat, r_detail, code=code, facultative=True,
                        commandes=[{"nom": "", "detail": "", "commande": r_cmd}] if r_cmd else []))
    faite = (sessions or a_des_sessions)()
    etapes.append(Etape(SESSION, TITRES[SESSION], FAIT if faite else A_FAIRE,
                        "Tu as déjà des conversations." if faite
                        else "Choisis un dossier, puis écris ce que tu veux faire.", facultative=True))
    for e in etapes:
        if e.facultative and e.etat != FAIT and e.id in garde["passees"]:
            e.etat = PASSEE
    restent = [e for e in etapes if e.etat in (A_FAIRE, ATTENTE)]
    bloque = any(not e.facultative for e in restent)
    return {"etapes": [asdict(e) for e in etapes], "courante": restent[0].id if restent else "",
            "reste": len(restent), "termine": garde["termine"],
            "montrer": not garde["termine"] and bool(restent) and (garde["commence"] or bloque)}


def texte(d):
    marque = {FAIT: "✔", A_FAIRE: "○", ATTENTE: "…", PASSEE: "–"}
    lignes = []
    for n, e in enumerate(d["etapes"], 1):
        lignes.append(f"{marque[e['etat']]} {n}. {e['titre']} : {e['detail']}")
        for c in e["commandes"] if e["etat"] != PASSEE else ():
            if c["nom"]:
                lignes.append(f"     {c['nom']} : {c['detail']}")
            if c["commande"]:
                lignes.append(f"     → {c['commande']}")
        if e["code"]:
            lignes.append(f"     code à comparer : {e['code']}")
    if d["courante"] == COMPTE:
        lignes.append("     → ccs add <nom>   (ou : codex login)")
    if d["courante"] == SESSION:
        lignes.append("     → claude   (dans le dossier du projet)")
    lignes += ["", "Tout est prêt." if not d["reste"] else f"Il reste {d['reste']} étape(s). Relance « ccs setup » ensuite."]
    return "\n".join(lignes)
