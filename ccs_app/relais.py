"""Alertes urgentes par SMS, par la passerelle Relais (phase 118).

Relais (`~/Work/perso/Relais`, https://relais.mawena.cloud) envoie des SMS par un téléphone
Android. Envoi : `POST <url>/api/v1/messages`, en-tête `Authorization: Bearer rl_app_…`,
corps JSON `{"numero", "texte"}`.

- **Clé de l'appli** : saisie par Charles (interface ou `ccs relais cle`), gardée seule dans
  `~/.config/ccs/relais-cle.json` (600). Elle n'est jamais dans `settings.json`, jamais écrite
  dans un journal ni renvoyée aux clients : ils voient seulement « enregistrée » oui ou non.
- **Réglages** (`settings["relais"]`) : `url` et `numero` du destinataire.
- **Alertes** : seules les alertes **urgentes** (`Alert.urgency == 2`) partent par SMS, au plus
  une fois par clé d'alerte (anti-répétition de 6 h) et 5 SMS par heure. Sans clé enregistrée
  ou sans numéro, rien ne part.
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.request

from . import core

log = logging.getLogger("ccs.relais")

KEY_PREFIX = "rl_app_"
URGENT = 2
REPEAT_S = 6 * 3600        # une même alerte n'est pas renvoyée avant 6 h
MAX_PER_HOUR = 5           # garde-fou : jamais plus de 5 SMS par heure
MAX_TEXT = 300             # 2 SMS d'accents au plus : une alerte reste brève
TIMEOUT_S = 10
USAGE = "usage : ccs relais [cle [aucune]|essai]"
_lock = threading.Lock()


# ---- fichiers ---------------------------------------------------------------------------

def key_path():
    return core.xdg_home("config") / "ccs" / "relais-cle.json"


def state_path():
    return core.ccs_dir("state") / "relais-envois.json"


def _key():
    k = core.load_json(key_path()).get("key")
    return k if isinstance(k, str) and k else None


def has_key():
    return _key() is not None


def valid_key(text):
    k = (text or "").strip()
    return k if k.startswith(KEY_PREFIX) and len(k) >= 16 and not any(c.isspace() for c in k) else None


def set_key(text):
    key = valid_key(text)
    if not key:
        raise ValueError(f"Clé invalide : une clé d'appli Relais commence par « {KEY_PREFIX} ».")
    core.atomic_write_json(key_path(), {"key": key, "set": time.time()})


def clear_key():
    try:
        key_path().unlink()
    except FileNotFoundError:
        pass


# ---- réglages ---------------------------------------------------------------------------

def config(settings=None):
    if settings is None:
        from .settings import load_settings
        settings = load_settings()
    cfg = settings.get("relais") or {}
    return {"url": str(cfg.get("url") or "").rstrip("/"), "numero": str(cfg.get("numero") or "").strip()}


def ready(settings=None):
    cfg = config(settings)
    return has_key() and bool(cfg["url"]) and bool(cfg["numero"])


def status(settings=None):
    """État montré aux clients : jamais la clé."""
    cfg = config(settings)
    return {"cle": has_key(), "url": cfg["url"], "numero": cfg["numero"], "pret": ready(settings)}


# ---- envoi ------------------------------------------------------------------------------

def _why(e):
    if isinstance(e, urllib.error.HTTPError):
        try:
            code = json.loads(e.read() or b"{}").get("code")
        except (ValueError, OSError, AttributeError):
            code = None
        known = {"cle_invalide": "clé refusée par Relais", "cle_absente": "clé absente",
                 "numero_invalide": "numéro invalide", "opposition": "le destinataire a répondu STOP",
                 "quota_appli": "quota de l'appli atteint", "quota_numero": "trop de SMS vers ce numéro"}
        return known.get(code) or f"Relais a répondu {e.code}"
    return "Relais injoignable"


def envoyer(texte, settings=None, urlopen=None):
    """Envoie un SMS ; (réussi, message pour l'interface). Ne lève jamais, ne montre pas la clé."""
    cfg = config(settings)
    key = _key()
    if not key:
        return False, "Aucune clé d'appli Relais enregistrée."
    if not cfg["numero"] or not cfg["url"]:
        return False, "Indique l'adresse de Relais et le numéro à prévenir."
    body = json.dumps({"numero": cfg["numero"], "texte": str(texte)[:MAX_TEXT]}).encode()
    req = urllib.request.Request(cfg["url"] + "/api/v1/messages", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    try:
        with (urlopen or urllib.request.urlopen)(req, timeout=TIMEOUT_S) as r:
            r.read()
    except (urllib.error.URLError, OSError, ValueError) as e:
        why = _why(e)
        log.warning("relais : envoi impossible (%s)", why)
        return False, f"Envoi impossible ({why})."
    return True, "SMS confié à Relais."


def send_test(settings=None, urlopen=None):
    ok, msg = envoyer("CCS : SMS d'essai. Les alertes urgentes arriveront ici.", settings, urlopen)
    return ok, ("SMS d'essai envoyé : regarde ton téléphone." if ok else msg)


# ---- alertes urgentes -------------------------------------------------------------------

def text_for(alert):
    text = " ".join(f"CCS : {alert.title}. {alert.body}".split())
    return text[:MAX_TEXT]


def _allow(key, now):
    """Anti-répétition : vrai (et noté) si cette alerte peut partir maintenant."""
    with _lock:
        st = core.load_json(state_path())
        sent = {k: t for k, t in (st.get("sent") or {}).items()
                if isinstance(t, (int, float)) and now - t < REPEAT_S}
        if key in sent or sum(1 for t in sent.values() if now - t < 3600) >= MAX_PER_HOUR:
            return False
        sent[key] = now
        core.atomic_write_json(state_path(), {"sent": sent})
        return True


def send(alert, settings=None, urlopen=None, run=None, now=None):
    """Envoie l'alerte par SMS si elle est urgente et que Relais est prêt. Dans un fil (le
    service n'attend pas) ; renvoie le fil, ou None. `run(fn)` : exécuteur injectable (tests).
    Ne lève jamais."""
    try:
        if getattr(alert, "urgency", 0) < URGENT or not ready(settings):
            return None
        if not _allow(str(alert.key), time.time() if now is None else now):
            return None
        text = text_for(alert)

        def work():
            envoyer(text, settings, urlopen)
        if run is not None:
            run(work)
            return None
        t = threading.Thread(target=work, name="ccs-relais", daemon=True)
        t.start()
        return t
    except Exception:  # noqa: BLE001 — jamais d'exception vers le service
        log.exception("relais : alerte non envoyée")
        return None


# ---- ligne de commande ------------------------------------------------------------------

def command(args, read_key=None, out=print):
    if not args:
        st = status()
        out("Relais : clé " + ("enregistrée" if st["cle"] else "absente")
            + f", numéro {st['numero'] or 'non réglé'}, " + ("actif" if st["pret"] else "inactif")
            + " (alertes urgentes seulement).")
        return 0
    if args[0] == "cle":
        if args[1:2] in (["aucune"], ["aucun"]):
            clear_key()
            out("Clé Relais effacée : plus de SMS.")
            return 0
        if read_key is None:
            import getpass
            import sys
            read_key = (lambda: getpass.getpass("Clé d'appli Relais : ")) \
                if sys.stdin.isatty() else (lambda: sys.stdin.readline())
        try:
            set_key(read_key())
        except ValueError as e:
            out(str(e))
            return 1
        out("Clé gardée (fichier 600, jamais renvoyée aux clients).")
        return 0
    if args[0] == "essai":
        ok, msg = send_test()
        out(msg)
        return 0 if ok else 1
    out(USAGE)
    return 2
