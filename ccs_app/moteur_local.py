"""Moteur local : client de l'API compatible OpenAI d'Atelier (modèles open source en Docker).

Atelier (`~/Work/perso/Atelier`, binaire `atelier`) sert des modèles derrière `/v1/chat/completions`.
CCS s'en sert, sans nouvelle dépendance (urllib), pour de petites tâches qui n'ont pas besoin de
Claude : message de commit, résumé d'une fiche, secours quand tous les comptes sont à leur limite.
Jamais pour Claude Code lui-même.

- Tout est désactivé par défaut : réglage `moteur_local.actif`. Chaque usage retombe sur le
  comportement d'avant si le moteur est coupé, injoignable ou répond mal.
- Réglages : `moteur_local.url` (base de l'API, défaut `http://127.0.0.1:8080/v1`) et
  `moteur_local.modele` (défaut `default`, le modèle par défaut d'Atelier).
- Clé d'API (si Atelier en exige une, `atelier key create`) : fichier `~/.config/ccs/moteur-local-cle`
  en 600. Elle n'est jamais renvoyée au navigateur ni écrite dans les réglages.
- Disponibilité : `GET <url>/models` avec un délai court, résultat gardé quelques secondes.
"""

import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

from . import core, settings

DEFAULT_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "default"
PROBE_TIMEOUT_S = 2.0      # délai de la détection
CACHE_S = 30.0             # durée de validité d'une détection
COMPLETE_TIMEOUT_S = 90.0  # un petit modèle sur CPU peut être lent
DIFF_MAX = 12000           # caractères de diff envoyés au modèle
TEXT_MAX = 6000
INSTALL = ("Atelier n'est pas installé ou ne répond pas. Pour l'installer : "
           "`sudo atelier install`, puis `atelier model pull <modèle>` (voir le dépôt Atelier).")

_lock = threading.Lock()
_probe = {}      # url -> (instant, résultat)
_commits = {}    # empreinte du diff -> message ("" : en cours ou sans résultat)


class MoteurError(Exception):
    """Moteur injoignable ou réponse inutilisable."""


# --------------------------------------------------------------------------
# Réglages et clé
# --------------------------------------------------------------------------

def key_path():
    return core.ccs_dir("config") / "moteur-local-cle"


def config(cfg=None):
    cfg = (cfg if cfg is not None else settings.load_settings()).get("moteur_local") or {}
    url = str(cfg.get("url") or DEFAULT_URL).strip().rstrip("/")
    return {"actif": bool(cfg.get("actif")), "url": url,
            "modele": str(cfg.get("modele") or DEFAULT_MODEL).strip()}


def read_key():
    """Clé du fichier (vide si absent ou illisible)."""
    try:
        return key_path().read_text().strip()
    except OSError:
        return ""


def has_key():
    return bool(read_key())


def set_key(key):
    """Garde la clé (fichier 600) ; clé vide : efface le fichier."""
    path = key_path()
    key = (key or "").strip()
    if not key:
        path.unlink(missing_ok=True)
        return
    if any(c.isspace() for c in key) or len(key) > 512:
        raise ValueError("Clé invalide.")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key + "\n")
    os.chmod(path, 0o600)


def _request(url, data=None, timeout=PROBE_TIMEOUT_S):
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    key = read_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — URL réglée par l'administrateur
            return json.loads(r.read(2_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise MoteurError(f"Le moteur local a répondu {e.code}.") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise MoteurError(f"Moteur local injoignable ({getattr(e, 'reason', e)}).") from None


# --------------------------------------------------------------------------
# Disponibilité
# --------------------------------------------------------------------------

def sonder(cfg=None, force=False, now=None):
    """Détection : {"joignable", "latence_ms", "modeles", "erreur"} ; gardée CACHE_S secondes."""
    c = config(cfg)
    now = time.monotonic() if now is None else now
    with _lock:
        hit = _probe.get(c["url"])
    if hit and not force and now - hit[0] < CACHE_S:
        return hit[1]
    t0 = time.monotonic()
    try:
        data = _request(c["url"] + "/models")
        models = [str(m.get("id")) for m in (data.get("data") or []) if isinstance(m, dict) and m.get("id")]
        res = {"joignable": True, "latence_ms": round((time.monotonic() - t0) * 1000),
               "modeles": models[:30], "erreur": ""}
    except (MoteurError, AttributeError) as e:
        res = {"joignable": False, "latence_ms": None, "modeles": [], "erreur": str(e)}
    with _lock:
        _probe[c["url"]] = (now, res)
    return res


def oublier_cache():
    with _lock:
        _probe.clear()
        _commits.clear()


def utilisable(cfg=None):
    """Le moteur est-il actif ET joignable ? (réglage lu une fois, détection en cache)"""
    c = config(cfg)
    return c["actif"] and sonder(cfg)["joignable"]


def etat(cfg=None, force=True):
    """État pour la page Réglages et `ccs local etat` (jamais la clé, seulement sa présence)."""
    c = config(cfg)
    s = sonder(cfg, force=force)
    return {"actif": c["actif"], "url": c["url"], "modele": c["modele"], "cle": has_key(),
            "joignable": s["joignable"], "latence_ms": s["latence_ms"], "modeles": s["modeles"],
            "erreur": s["erreur"], "installation": INSTALL}


# --------------------------------------------------------------------------
# Complétion
# --------------------------------------------------------------------------

def completer(prompt, max_tokens=256, system=None, cfg=None, timeout=COMPLETE_TIMEOUT_S):
    """Réponse du modèle à `prompt` (texte). MoteurError si injoignable ou réponse vide.
    Ne regarde pas `actif` : c'est aux usages de le faire (l'essai manuel marche même coupé)."""
    c = config(cfg)
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": str(prompt)}]
    data = _request(c["url"] + "/chat/completions",
                    {"model": c["modele"], "messages": messages, "max_tokens": int(max_tokens),
                     "temperature": 0.2, "stream": False}, timeout=timeout)
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise MoteurError("Réponse inattendue du moteur local.") from None
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        raise MoteurError("Le moteur local a répondu dans le vide.")
    return text


def essai(texte, cfg=None):
    """Envoie `texte` (court) et mesure la latence : {"ok", "reponse", "latence_ms", "erreur"}."""
    texte = str(texte or "").strip()[:500] or "Réponds seulement : ok"
    t0 = time.monotonic()
    try:
        rep = completer(texte, max_tokens=64, cfg=cfg, timeout=60)
    except MoteurError as e:
        return {"ok": False, "reponse": "", "latence_ms": None, "erreur": str(e)}
    return {"ok": True, "reponse": rep, "latence_ms": round((time.monotonic() - t0) * 1000), "erreur": ""}


# --------------------------------------------------------------------------
# Usages (chacun : None si coupé, injoignable ou en échec : l'appelant garde son comportement)
# --------------------------------------------------------------------------

def message_commit(diff, cfg=None):
    """Message de commit (français, titre court + puces éventuelles) d'après un diff, ou None."""
    if not diff or not diff.strip() or not utilisable(cfg):
        return None
    try:
        out = completer(
            "Écris le message de commit de ce diff : une ligne de titre de 70 caractères au plus "
            "(préfixe feat:, fix:, docs:, test:, refactor: ou chore:), puis si utile une ligne vide "
            "et 2 à 4 puces. En français. Réponds seulement par le message.\n\n" + diff[:DIFF_MAX],
            max_tokens=200, cfg=cfg, system="Tu rédiges des messages de commit git concis.")
    except MoteurError:
        return None
    return out.strip("`").strip()[:2000] or None


def proposer_commit(repo, fallback, cfg=None):
    """Message proposé pour l'index de `repo` : celui du moteur local s'il est déjà prêt, sinon
    `fallback` tout de suite (le moteur le prépare en arrière-plan, la prochaine lecture l'aura).
    Ne bloque jamais l'appelant."""
    try:
        if not fallback or not config(cfg)["actif"]:
            return fallback
        from . import git_repo
        diff = git_repo.run(repo, "diff", "--cached", "--no-color", "-U1", timeout=15)
        diff = diff.decode("utf-8", "replace") if isinstance(diff, bytes) else str(diff)
    except Exception:  # noqa: BLE001 — jamais d'échec de l'état git à cause d'un confort
        return fallback
    if not diff.strip():
        return fallback
    h = hashlib.sha1(diff.encode("utf-8", "replace")).hexdigest()
    with _lock:
        if h in _commits:
            return _commits[h] or fallback
        if len(_commits) > 50:
            _commits.clear()
        _commits[h] = ""

    def work():
        msg = message_commit(diff, cfg)
        with _lock:
            _commits[h] = msg or ""
    threading.Thread(target=work, name="ccs-moteur-commit", daemon=True).start()
    return fallback


def resumer(texte, cfg=None):
    """Résumé en trois phrases au plus d'une conversation ou d'une fiche, ou None."""
    if not texte or not texte.strip() or not utilisable(cfg):
        return None
    try:
        return completer("Résume en trois phrases au plus, en français, où en est ce travail et "
                         "ce qu'il reste à faire :\n\n" + texte[:TEXT_MAX],
                         max_tokens=200, cfg=cfg,
                         system="Tu résumes des conversations de développement.") or None
    except MoteurError:
        return None


def secours(cfg=None):
    """Phrase à joindre à l'alerte « comptes épuisés » quand le moteur local peut prendre le relais
    des petites tâches (message de commit, résumés), ou None."""
    try:
        if not utilisable(cfg):
            return None
    except Exception:  # noqa: BLE001
        return None
    return ("Le moteur local (Atelier) est joignable : il prend en charge les petites tâches "
            "(messages de commit, résumés), pas Claude Code.")


# --------------------------------------------------------------------------
# Ligne de commande : ccs local [etat|essai "texte"]
# --------------------------------------------------------------------------

USAGE = ('usage : ccs local [etat | essai "texte"]\n'
         "  etat    moteur actif ou non, joignable, modèle, latence (défaut)\n"
         "  essai   envoie un texte court au moteur et affiche la réponse")


def command(args, out=None, err=None, cfg=None):
    out, err = out or sys.stdout, err or sys.stderr
    args = list(args or [])
    sub = args[0] if args else "etat"
    if sub in ("-h", "--help", "aide"):
        print(USAGE, file=out)
        return 0
    if sub in ("etat", "état"):
        e = etat(cfg)
        print(f"Moteur local : {'activé' if e['actif'] else 'désactivé (réglage moteur_local.actif)'}", file=out)
        print(f"URL : {e['url']}   modèle : {e['modele']}   clé : {'oui' if e['cle'] else 'non'}", file=out)
        if e["joignable"]:
            print(f"Joignable ({e['latence_ms']} ms). Modèles : {', '.join(e['modeles']) or 'aucun'}", file=out)
            return 0
        print(f"Injoignable : {e['erreur']}", file=out)
        print(e["installation"], file=out)
        return 1
    if sub == "essai":
        r = essai(" ".join(args[1:]), cfg)
        if not r["ok"]:
            print(f"Échec : {r['erreur']}", file=err)
            return 1
        print(f"{r['reponse']}\n({r['latence_ms']} ms)", file=out)
        return 0
    print(USAGE, file=err)
    return 2
