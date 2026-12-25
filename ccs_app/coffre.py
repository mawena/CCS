"""Coffre-fort de secrets (phase 87) : mots de passe, identifiants, jetons de Charles, rangés
chiffrés pour que CCS et les sessions Claude s'en servent sans que le secret passe par le chat.

Stockage : `~/.local/state/ccs/coffre.vault` (0600, écriture atomique), JSON
`{"v": 1, "sel": b64, "n": n de Scrypt, "nonce": b64, "data": b64}`. Clé = Scrypt(mot de passe
maître, sel de 16 octets, n, r=8, p=1, 32 octets) ; chiffrement AES-256-GCM, données associées
`b"ccs-coffre-1"` + uid. En clair (en mémoire seulement) : `{"entrees": {nom: {type, identifiant,
valeur, note, cree, modifie, utilise, usages}}}`, la valeur en base64.

Les valeurs et la clé sont gardées dans des `bytearray` effacés à la fermeture. Limite assumée :
le déchiffrement passe par `json.loads`, qui fabrique des chaînes Python (immuables) le temps du
décodage ; elles ne sont gardées nulle part.

Journal des accès (aucun secret) : `~/.local/state/ccs/coffre.journal`, JSON lignes, 0600, les
500 dernières : `{at, nom, action, commande, source}`.

Le coffre ouvert vit dans le pont (`server/bridge_coffre.py`), qui répond sur le socket
`$XDG_RUNTIME_DIR/ccs/coffre.sock`. Ce module en est aussi le client (`ccs coffre …`).
"""

import base64
from pathlib import Path
import getpass
import hmac
import json
import logging
import os
import re
import shlex
import socket
import subprocess
import sys
import threading
import time

from . import action_log, root_keeper, root_vault

log = logging.getLogger("ccs.coffre")

SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1
SEL_LEN = 16
NONCE_LEN = 12
MIN_MAITRE = 8
MAX_VALEUR = 64 * 1024
MAX_TEXTE = 1000
JOURNAL_MAX = 500
ASK_TIMEOUT_S = 300
VERSION = 1
TYPES = ("motdepasse", "root", "identifiants", "jeton", "note")
ACTIONS = ("ouvert", "ferme", "ajoute", "supprime", "utilise", "revele", "refuse", "echec")
NOM_RE = re.compile(r"[A-Za-z0-9@._-]{1,64}")
ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class CoffreError(Exception):
    """Refus du coffre : `code` court (maitre, court, nom, type, valeur, inconnu, existe, absent,
    illisible). Jamais de secret dedans."""

    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or code)


# --------------------------------------------------------------------------
# Fichiers
# --------------------------------------------------------------------------

def _state_dir():
    return root_vault._xdg("XDG_STATE_HOME", ".local/state") / "ccs"


def vault_path():
    return _state_dir() / "coffre.vault"


def journal_path():
    return _state_dir() / "coffre.journal"


def cle_appareil_path():
    """Clé d'appareil (32 octets) qui déverrouille le coffre sans mot de passe (mode permanent).
    Dans `~/.config/ccs`, à part du coffre (`~/.local/state/ccs`) : l'un sans l'autre ne révèle rien."""
    return root_vault._xdg("XDG_CONFIG_HOME", ".config") / "ccs" / "coffre.key"


def _aad_auto():
    try:
        mid = Path("/etc/machine-id").read_bytes().strip()
    except OSError:
        mid = b""
    return b"ccs-coffre-auto-1|" + mid + b"|" + str(os.getuid()).encode()


def initialise(path=None):
    return (path or vault_path()).exists()


def _aad():
    return b"ccs-coffre-1" + str(os.getuid()).encode()


def wipe(buf):
    """Remet à zéro un `bytearray` (ou rien)."""
    if isinstance(buf, bytearray):
        for i in range(len(buf)):
            buf[i] = 0


def _to_bytes(value, what="valeur", maxlen=MAX_VALEUR):
    """`bytearray` d'une chaîne ou d'octets ; CoffreError(what) si vide ou trop long."""
    if isinstance(value, str):
        buf = bytearray(value, "utf-8")
    elif isinstance(value, (bytes, bytearray, memoryview)):
        buf = bytearray(value)
    else:
        raise CoffreError(what)
    if not buf or len(buf) > maxlen:
        wipe(buf)
        raise CoffreError(what)
    return buf


def derive(maitre, sel, n=SCRYPT_N):
    """Clé de 32 octets (`bytearray`) tirée du mot de passe maître."""
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    pw = _to_bytes(maitre, "maitre", 4096)
    try:
        return bytearray(Scrypt(salt=bytes(sel), length=32, n=n, r=SCRYPT_R, p=SCRYPT_P).derive(bytes(pw)))
    finally:
        wipe(pw)


def _check_maitre(maitre):
    if not isinstance(maitre, (str, bytes, bytearray)) or len(maitre) < MIN_MAITRE:
        raise CoffreError("court", f"Mot de passe maître trop court ({MIN_MAITRE} caractères au moins).")


def _clean_text(value, maxlen=MAX_TEXTE):
    if value is None:
        return ""
    return str(value)[:maxlen]


# --------------------------------------------------------------------------
# Coffre ouvert (en mémoire)
# --------------------------------------------------------------------------

class Coffre:
    """Coffre déchiffré : clé et valeurs en `bytearray`, effacées par `fermer()`. Ne s'affiche
    jamais."""

    def __init__(self, key, sel, n, entrees, path=None, clock=time.time, auto=None):
        self._key = key
        self._cle_path = None             # clé d'appareil utilisée (None : emplacement par défaut)
        self.auto = auto                  # {"nonce","data"} : clé du coffre chiffrée par la clé d'appareil
        self.sel = bytes(sel)
        self.n = n
        self._entrees = entrees           # nom -> dict (valeur : bytearray)
        self.path = path or vault_path()
        self.clock = clock

    def __repr__(self):
        return f"<Coffre ouvert, {len(self._entrees)} entrées>"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("un Coffre ne se sérialise pas")

    # ---- création, ouverture --------------------------------------------------------

    @classmethod
    def creer(cls, maitre, n=SCRYPT_N, path=None, clock=time.time):
        path = path or vault_path()
        if path.exists():
            raise CoffreError("existe", "Le coffre existe déjà.")
        _check_maitre(maitre)
        sel = os.urandom(SEL_LEN)
        c = cls(derive(maitre, sel, n), sel, n, {}, path, clock)
        c.save()
        return c

    @staticmethod
    def _lire_doc(path):
        raw = root_vault._read_private(path)
        if raw is None:
            raise CoffreError("absent", "Pas de coffre.")
        try:
            doc = json.loads(raw)
            sel = base64.b64decode(doc["sel"])
            n = int(doc["n"])
            nonce = base64.b64decode(doc["nonce"])
            data = base64.b64decode(doc["data"])
            auto = doc.get("auto")
            if auto is not None:
                auto = {"nonce": str(auto["nonce"]), "data": str(auto["data"])}
            if doc.get("v") != VERSION:
                raise ValueError("version")
        except (ValueError, KeyError, TypeError):
            raise CoffreError("illisible", "Coffre illisible.") from None
        return sel, n, nonce, data, auto

    @classmethod
    def _dechiffrer(cls, key, sel, n, nonce, data, auto, path, clock):
        from cryptography.exceptions import InvalidTag
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            plain = bytearray(AESGCM(bytes(key)).decrypt(nonce, data, _aad()))
        except InvalidTag:
            wipe(key)
            raise CoffreError("maitre", "Mot de passe maître refusé.") from None
        try:
            entrees = _parse(plain)
        except (ValueError, KeyError, TypeError, AttributeError):
            wipe(key)
            raise CoffreError("illisible", "Coffre illisible.") from None
        finally:
            wipe(plain)
        return cls(key, sel, n, entrees, path, clock, auto)

    @classmethod
    def ouvrir(cls, maitre, path=None, clock=time.time):
        """Coffre déchiffré ; CoffreError("absent"), ("maitre") ou ("illisible")."""
        path = path or vault_path()
        sel, n, nonce, data, auto = cls._lire_doc(path)
        return cls._dechiffrer(derive(maitre, sel, n), sel, n, nonce, data, auto, path, clock)

    @classmethod
    def ouvrir_auto(cls, path=None, clock=time.time, cle_path=None):
        """Ouvre avec la clé d'appareil, sans mot de passe. CoffreError("auto") si le mode
        permanent n'est pas activé ou si la clé manque ou ne convient pas (autre machine)."""
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        path = path or vault_path()
        sel, n, nonce, data, auto = cls._lire_doc(path)
        dev = root_vault._read_private(cle_path or cle_appareil_path())
        if auto is None or dev is None or len(dev) != 32:
            raise CoffreError("auto", "Mode permanent non activé.")
        try:
            key = bytearray(AESGCM(dev).decrypt(base64.b64decode(auto["nonce"]),
                                                base64.b64decode(auto["data"]), _aad_auto()))
        except (InvalidTag, ValueError):
            raise CoffreError("auto", "Clé d'appareil refusée.") from None
        c = cls._dechiffrer(key, sel, n, nonce, data, auto, path, clock)
        c._cle_path = cle_path
        return c

    @property
    def permanent(self):
        return self.auto is not None

    def activer_permanent(self, cle_path=None):
        """Range la clé du coffre, chiffrée par une clé d'appareil, pour qu'il s'ouvre seul."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        cle_path = cle_path or self._cle_path or cle_appareil_path()
        self._cle_path = cle_path
        dev = root_vault._read_private(cle_path)
        if dev is None or len(dev) != 32:
            dev = os.urandom(32)
            root_vault._write_private(cle_path, dev)
        nonce = os.urandom(NONCE_LEN)
        data = AESGCM(dev).encrypt(nonce, bytes(self._key), _aad_auto())
        self.auto = {"nonce": base64.b64encode(nonce).decode(), "data": base64.b64encode(data).decode()}
        self.save()

    def desactiver_permanent(self, cle_path=None):
        """Retire la clé d'appareil : le coffre ne s'ouvre plus qu'avec le mot de passe maître."""
        self.auto = None
        self.save()
        root_vault._effacer(cle_path or self._cle_path or cle_appareil_path())

    def verifie(self, maitre):
        """Vrai si `maitre` est le mot de passe maître de ce coffre."""
        try:
            key = derive(maitre, self.sel, self.n)
        except CoffreError:
            return False
        try:
            return hmac.compare_digest(bytes(key), bytes(self._key))
        finally:
            wipe(key)

    # ---- écriture -------------------------------------------------------------------

    def save(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        plain = _dump(self._entrees)
        try:
            nonce = os.urandom(NONCE_LEN)
            data = AESGCM(bytes(self._key)).encrypt(nonce, bytes(plain), _aad())
        finally:
            wipe(plain)
        doc = {"v": VERSION, "sel": base64.b64encode(self.sel).decode(), "n": self.n,
               "nonce": base64.b64encode(nonce).decode(), "data": base64.b64encode(data).decode()}
        if self.auto is not None:
            doc["auto"] = self.auto
        root_vault._write_private(self.path, json.dumps(doc).encode())

    def changer(self, nouveau, n=None):
        """Rechiffre avec un nouveau mot de passe maître et un nouveau sel."""
        _check_maitre(nouveau)
        sel = os.urandom(SEL_LEN)
        n = n or self.n
        key = derive(nouveau, sel, n)
        wipe(self._key)
        self._key, self.sel, self.n = key, sel, n
        if self.auto is not None:
            self.activer_permanent()      # nouvelle clé du coffre : à ranger de nouveau
        else:
            self.save()

    # ---- entrées --------------------------------------------------------------------

    def noms(self):
        return sorted(self._entrees)

    def __contains__(self, nom):
        return nom in self._entrees

    def __len__(self):
        return len(self._entrees)

    def lister(self):
        """Entrées sans leur valeur."""
        return [{"nom": nom, **{k: v for k, v in e.items() if k != "valeur"}}
                for nom, e in sorted(self._entrees.items())]

    def ajouter(self, nom, type_, valeur, identifiant=None, note=None):
        if not isinstance(nom, str) or not NOM_RE.fullmatch(nom):
            raise CoffreError("nom", "Nom invalide (lettres, chiffres, @ . _ -, 64 au plus).")
        if type_ not in TYPES:
            raise CoffreError("type", "Type inconnu.")
        buf = _to_bytes(valeur)
        now = self.clock()
        old = self._entrees.get(nom)
        if old is not None:
            wipe(old["valeur"])
        self._entrees[nom] = {"type": type_, "identifiant": _clean_text(identifiant),
                              "valeur": buf, "note": _clean_text(note),
                              "cree": old["cree"] if old else now, "modifie": now,
                              "utilise": old["utilise"] if old else None,
                              "usages": old["usages"] if old else 0}
        self.save()
        return old is None

    def supprimer(self, nom):
        e = self._entrees.pop(nom, None)
        if e is None:
            return False
        wipe(e["valeur"])
        self.save()
        return True

    def valeur(self, nom):
        """Copie de la valeur (`bytearray`, à effacer par l'appelant) ; CoffreError("inconnu")."""
        e = self._entrees.get(nom)
        if e is None:
            raise CoffreError("inconnu", "Entrée inconnue.")
        return bytearray(e["valeur"])

    def marquer(self, nom, save=True):
        """Note un usage de `nom`."""
        e = self._entrees.get(nom)
        if e is None:
            return
        e["utilise"] = self.clock()
        e["usages"] = int(e.get("usages") or 0) + 1
        if save:
            try:
                self.save()
            except OSError as err:
                log.warning("coffre : usage non enregistré (%s)", type(err).__name__)

    def fermer(self):
        wipe(self._key)
        self._key = bytearray()
        for e in self._entrees.values():
            wipe(e["valeur"])
        self._entrees.clear()


def _parse(plain):
    doc = json.loads(bytes(plain))
    out = {}
    for nom, e in doc["entrees"].items():
        if not NOM_RE.fullmatch(nom):
            continue
        out[nom] = {"type": e.get("type") if e.get("type") in TYPES else "motdepasse",
                    "identifiant": _clean_text(e.get("identifiant")),
                    "valeur": bytearray(base64.b64decode(e["valeur"])),
                    "note": _clean_text(e.get("note")),
                    "cree": e.get("cree"), "modifie": e.get("modifie"),
                    "utilise": e.get("utilise"), "usages": int(e.get("usages") or 0)}
    return out


def _dump(entrees):
    """Clair du coffre (`bytearray`, à effacer)."""
    doc = {"entrees": {nom: {**{k: v for k, v in e.items() if k != "valeur"},
                             "valeur": base64.b64encode(e["valeur"]).decode()}
                       for nom, e in entrees.items()}}
    return bytearray(json.dumps(doc, ensure_ascii=False).encode("utf-8"))


# --------------------------------------------------------------------------
# Journal
# --------------------------------------------------------------------------

def journaliser(nom, action, commande=None, source=None, at=None, path=None):
    """Ajoute une ligne au journal (aucun secret). Ne lève jamais."""
    path = path or journal_path()
    entry = {"at": at if at is not None else time.time(), "nom": nom, "action": action,
             "commande": root_keeper.clean_command(commande) if commande else None,
             "source": source}
    try:
        lines = (root_vault._read_private(path) or b"").splitlines()
        lines.append(json.dumps(entry, ensure_ascii=False).encode("utf-8"))
        root_vault._write_private(path, b"\n".join(lines[-JOURNAL_MAX:]) + b"\n")
    except OSError as e:
        log.warning("coffre : journal impossible à écrire (%s)", type(e).__name__)
    # journal commun : le nom de l'entrée, jamais sa valeur
    action_log.record("coffre", action, "échec" if action == "echec" else
                      "refusé" if action == "refuse" else "fait", name=nom, command=commande,
                      detail=source, at=entry["at"],
                      path_=path.parent / "actions.jsonl")
    return entry


def lire_journal(limite=100, path=None):
    """Entrées du journal, plus récente d'abord."""
    raw = root_vault._read_private(path or journal_path()) or b""
    out = []
    for line in reversed(raw.splitlines()):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
        if limite and len(out) >= limite:
            break
    return out


# --------------------------------------------------------------------------
# Client du socket
# --------------------------------------------------------------------------

def socket_path():
    return os.path.join(root_keeper.runtime_dirs()[0], "ccs", "coffre.sock")


def socket_paths():
    return [os.path.join(d, "ccs", "coffre.sock") for d in root_keeper.runtime_dirs()]


def _connect(timeout, path=None):
    last = FileNotFoundError("coffre injoignable")
    for p in ([path] if path else socket_paths()):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(p)
            if root_keeper.peer_uid(s) != os.getuid():
                raise ConnectionRefusedError("socket d'un autre utilisateur")
            return s
        except OSError as e:
            s.close()
            last = e
    raise last


def _read_line(s, limit=root_keeper.MAX_REQUEST):
    data = bytearray()
    while not data.endswith(b"\n"):
        chunk = s.recv(1)
        if not chunk:
            break
        data += chunk
        if len(data) > limit:
            raise ValueError("réponse trop longue")
    return bytes(data)


def request(op, timeout=5, path=None, **fields):
    """Requête JSON au coffre du pont ; réponse (dict). OSError, ValueError."""
    with _connect(timeout, path) as s:
        s.sendall(json.dumps({"op": op, **fields}).encode("utf-8") + b"\n")
        fields.clear()
        res = json.loads(_read_line(s))
    if not isinstance(res, dict):
        raise ValueError("réponse inattendue du coffre")
    return res


def _lire_valeurs(head, recv_into):
    """Valeurs annoncées par l'en-tête `get`, lues par `recv_into(view) → nb` (socket ou flux)."""
    if not isinstance(head, dict) or not head.get("ok"):
        return None, (head.get("error") if isinstance(head, dict) else None) or "refuse"
    tailles = head.get("tailles") or []
    out = {}
    try:
        for nom, n in zip(head.get("noms") or [], tailles):
            if not isinstance(n, int) or not 0 <= n <= MAX_VALEUR:
                raise ValueError("taille inattendue")
            buf = bytearray(n)
            view = memoryview(buf)
            got = 0
            while got < n:
                k = recv_into(view[got:])
                if not k:
                    raise ConnectionError("réponse coupée")
                got += k
            view.release()
            out[nom] = buf
    except BaseException:
        for b in out.values():
            wipe(b)
        raise
    return out, None


def _message_get(noms, commande, source, demander, type_):
    msg = {"op": "get", "noms": list(noms), "commande": commande, "source": source}
    if demander:                                       # entrée absente : la demander aux appareils
        msg.update(demander=True, type=type_)
    return json.dumps(msg).encode("utf-8") + b"\n"


def fetch(noms, commande, source="cli", timeout=ASK_TIMEOUT_S + 30, path=None, demander=False,
          type_=None):
    """Valeurs de `noms` : ({nom: bytearray}, None), ou (None, code d'erreur). Les valeurs sont à
    effacer par l'appelant (`wipe`). OSError si le pont est injoignable."""
    with _connect(5, path) as s:
        s.settimeout(timeout)
        s.sendall(_message_get(noms, commande, source, demander, type_))
        return _lire_valeurs(json.loads(_read_line(s)), s.recv_into)


# --------------------------------------------------------------------------
# Coffre d'une autre machine (réseau maillé)
# --------------------------------------------------------------------------

# Lancé par SSH sur la machine qui tient le coffre : relie l'entrée et la sortie standard à son
# socket (mêmes dossiers que `socket_paths`). Le secret ne passe que par le tuyau SSH chiffré.
RELAIS = r'''
import os, socket, sys, threading
uid = os.getuid()
dirs = [d for d in (os.environ.get("XDG_RUNTIME_DIR"), "/run/user/%d" % uid, "/tmp/ccs-%d" % uid) if d]
s = None
for d in dirs:
    try:
        s = socket.socket(socket.AF_UNIX)
        s.connect(os.path.join(d, "ccs", "coffre.sock"))
        break
    except OSError:
        s = None
if s is None:
    sys.stdout.buffer.write(b'{"ok": false, "error": "injoignable"}\n')
    sys.exit(0)
def entree():
    while True:
        data = os.read(0, 65536)
        if not data:
            break
        s.sendall(data)
threading.Thread(target=entree, daemon=True).start()
while True:
    data = s.recv(65536)
    if not data:
        break
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
'''


def ssh_argv(machine_id):
    """Commande SSH (réseau maillé, Ricochet en secours) qui relie au coffre de `machine_id`."""
    from . import distant
    ov = distant.load_overrides()
    m = next((m for m in distant.list_machines(overrides=ov)
              if machine_id in (m.id, getattr(m, "host", None))), None)
    if m is None:
        raise CoffreError("machine", f"machine inconnue : {machine_id}")
    return ["ssh", *distant.ssh_options(m, ov), distant.target(m, ov),
            "python3 -c " + shlex.quote(RELAIS)]


def fetch_distant(machine_id, noms, commande, source="distant", timeout=ASK_TIMEOUT_S + 30,
                  popen=subprocess.Popen, argv=None, demander=False, type_=None):
    """Comme `fetch`, mais au coffre de `machine_id` par SSH : il demande lui-même son ouverture
    aux appareils s'il est fermé. OSError si la machine est injoignable."""
    argv = argv or ssh_argv(machine_id)
    proc = popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        proc.stdin.write(_message_get(noms, commande, source, demander, type_))
        proc.stdin.flush()
        line = proc.stdout.readline(root_keeper.MAX_REQUEST)
        if not line:
            raise ConnectionError(f"{machine_id} injoignable")
        return _lire_valeurs(json.loads(line), proc.stdout.readinto)
    finally:
        timer.cancel()
        for f in (proc.stdin, proc.stdout):
            try:
                f.close()
            except OSError:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def ping(path=None):
    try:
        request("status", timeout=3, path=path)
        return True
    except (OSError, ValueError):
        return False


def ensure_bridge(spawn=None, wait_s=root_keeper.SPAWN_WAIT_S, sleep=time.sleep):
    """Vrai si le coffre du pont répond ; sinon lance le pont local et l'attend."""
    if ping():
        return True
    try:
        (spawn or root_keeper._spawn_bridge)()
    except OSError:
        return False
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        sleep(0.1)
        if ping():
            return True
    return False


# --------------------------------------------------------------------------
# ccs coffre
# --------------------------------------------------------------------------

USAGE = """usage : ccs coffre [etat]                 coffre initialisé, ouvert, temps restant
       ccs coffre lister                 entrées (jamais les valeurs)
       ccs coffre journal [N]            derniers accès
       ccs coffre fermer                 ferme le coffre tout de suite
       ccs coffre ajouter NOM [--type T] [--identifiant U] [--note N]   valeur demandée (jamais en argument)
       ccs coffre supprimer NOM
       ccs coffre demander NOM [--type T] [--note MOTIF]   valeur saisie sur un appareil, puis rangée
       ccs coffre lancer [--depuis MACHINE] [--env VAR=NOM]… [--stdin NOM] -- <commande…>
                                         --depuis : coffre d'une autre machine (réseau maillé)
       ccs coffre remplir NOM --cdp PORT [--onglet URL] [--champ-identifiant SEL] [--champ-motdepasse SEL]
                                         remplit la connexion dans le navigateur de test (Chrome CDP)
       lancer et remplir : une entrée absente est demandée aux appareils connectés, puis rangée
types : """ + ", ".join(TYPES)

NO_BRIDGE = "ccs coffre : le pont local de CCS ne répond pas (coffre injoignable)."
ERRORS = {"ferme": "le coffre est fermé : ouvre-le depuis la page Coffre de CCS.",
          "refuse": "demande refusée, abandonnée ou délai dépassé.",
          "inconnu": "entrée inconnue dans le coffre.",
          "absent": "le coffre n'est pas encore créé (page Coffre de CCS).",
          "nom": "nom invalide (lettres, chiffres, @ . _ -, 64 au plus).",
          "type": "type inconnu (" + ", ".join(TYPES) + ").",
          "valeur": "valeur vide ou trop longue."}


def _err(code):
    print(f"ccs coffre : {ERRORS.get(code, code)}", file=sys.stderr)


def _when(ts):
    if not ts:
        return "jamais"
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(ts))


def status_text(st):
    if not st.get("initialise"):
        return "Coffre pas encore créé (page Coffre de CCS)."
    nb = st.get("nb")
    if st.get("ouvert") and st.get("permanent"):
        lines = ["Coffre ouvert en permanence" + (f" : {nb} entrées." if nb is not None else ".")]
    elif st.get("ouvert"):
        m = max(1, round((st.get("restant") or 0) / 60))
        lines = [f"Coffre ouvert : encore {m} min" + (f", {nb} entrées." if nb is not None else ".")]
    else:
        lines = ["Coffre fermé."]
    d = st.get("demande")
    if isinstance(d, dict):
        quoi = "valeur de " if d.get("type") == "valeur" else ""
        lines.append(f"Demande en attente : {d.get('commande')} "
                     f"({quoi}{', '.join(d.get('noms') or [])})")
    return "\n".join(lines)


def ajouter_distant(machine_id, nom, valeur, note=None, popen=subprocess.Popen, argv=None,
                    timeout=30):
    """Range une valeur (octets) dans le coffre de `machine_id` par SSH. Vrai si ajoutée."""
    argv = argv or ssh_argv(machine_id)
    proc = popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        msg = json.dumps({"op": "add", "nom": nom, "type": "motdepasse", "note": note,
                          "valeur": bytes(valeur).decode("utf-8")}).encode("utf-8") + b"\n"
        proc.stdin.write(msg)
        proc.stdin.flush()
        line = proc.stdout.readline(root_keeper.MAX_REQUEST)
        return bool(line) and json.loads(line).get("ok") is True
    finally:
        timer.cancel()
        for f in (proc.stdin, proc.stdout):
            try:
                f.close()
            except OSError:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def _read_value(stdin=None):
    stdin = stdin or sys.stdin
    if stdin.isatty():
        v = getpass.getpass("Valeur (non affichée) : ")
        if v != getpass.getpass("Encore une fois : "):
            print("ccs coffre : les deux saisies diffèrent.", file=sys.stderr)
            return None
        return v
    v = stdin.read()
    return v[:-1] if v.endswith("\n") else v


def _opts(args, spec):
    """Options `--nom valeur` (répétables si `spec[nom]` est une liste) ; (options, reste)."""
    opts = {k: ([] if isinstance(v, list) else v) for k, v in spec.items()}
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            rest.extend(args[i:])
            break
        key = a[2:] if a.startswith("--") else None
        if key in spec:
            if i + 1 >= len(args):
                raise ValueError(f"valeur manquante après {a}")
            if isinstance(spec[key], list):
                opts[key].append(args[i + 1])
            else:
                opts[key] = args[i + 1]
            i += 2
            continue
        if a.startswith("--"):
            raise ValueError(f"option inconnue {a}")
        rest.append(a)
        i += 1
    return opts, rest


def _ici():
    return root_keeper.machine_name()


def run_lancer(args, ensure=ensure_bridge, fetch_fn=fetch, popen=subprocess.Popen,
               fetch_distant_fn=None):
    fetch_distant_fn = fetch_distant_fn or fetch_distant
    try:
        opts, rest = _opts(args, {"env": [], "stdin": None, "depuis": None})
    except ValueError as e:
        print(f"ccs coffre lancer : {e}\n{USAGE}", file=sys.stderr)
        return 2
    if not rest or rest[0] != "--" or len(rest) < 2:
        print(f"ccs coffre lancer : la commande se donne après « -- »\n{USAGE}", file=sys.stderr)
        return 2
    cmd = rest[1:]
    env_map = []
    for item in opts["env"]:
        var, sep, nom = item.partition("=")
        if not sep or not ENV_RE.fullmatch(var) or not NOM_RE.fullmatch(nom):
            print(f"ccs coffre lancer : --env attend VAR=NOM (reçu « {item} »)", file=sys.stderr)
            return 2
        env_map.append((var, nom))
    if opts["stdin"] is not None and not NOM_RE.fullmatch(opts["stdin"]):
        print("ccs coffre lancer : --stdin attend un nom d'entrée", file=sys.stderr)
        return 2
    noms = list(dict.fromkeys([n for _v, n in env_map] + ([opts["stdin"]] if opts["stdin"] else [])))
    if not noms:
        print("ccs coffre lancer : rien à prendre dans le coffre (--env ou --stdin)", file=sys.stderr)
        return 2
    depuis = opts["depuis"]
    if depuis:
        try:
            vals, code = fetch_distant_fn(depuis, noms, shlex.join(cmd), source=f"cli:{_ici()}",
                                          demander=True)
        except CoffreError as e:
            print(f"ccs coffre lancer : {e}", file=sys.stderr)
            return 2
        except (OSError, ValueError):
            print(f"ccs coffre lancer : coffre de {depuis} injoignable.", file=sys.stderr)
            return 2
    else:
        if not ensure():
            print(NO_BRIDGE, file=sys.stderr)
            return 2
        try:
            vals, code = fetch_fn(noms, shlex.join(cmd), demander=True)
        except (OSError, ValueError):
            print(NO_BRIDGE, file=sys.stderr)
            return 2
    if vals is None:
        _err(code)
        return 1
    try:
        env = {os.fsencode(k): os.fsencode(v) for k, v in os.environ.items()}
        for var, nom in env_map:
            env[var.encode()] = bytes(vals[nom])
        try:
            proc = popen(cmd, env=env, stdin=subprocess.PIPE if opts["stdin"] else None)
        except OSError:
            print(f"ccs coffre lancer : commande introuvable : {cmd[0]}", file=sys.stderr)
            return 127
        env = None
        if opts["stdin"]:
            try:
                proc.stdin.write(vals[opts["stdin"]])
                proc.stdin.close()
            except OSError:
                pass
        try:
            return proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
            return 130
    finally:
        for b in vals.values():
            wipe(b)


# Remplissage d'un formulaire de connexion dans le navigateur de test (Chrome par CDP).
CHAMP_IDENTIFIANT = ("input[autocomplete=username], input[type=email], input[name*=user i], "
                     "input[name*=login i], input[id*=user i], input[id*=login i], input[type=text]")
CHAMP_MOTDEPASSE = "input[type=password]"
_FOCUS_JS = ("(() => {{ const e = document.querySelector({sel}); if (!e) return false; e.focus();"
             " if (e.select) e.select(); return true; }})()")


def _cdp_page(port, onglet=None):
    """Connexion CDP à l'onglet de type page (le premier, ou celui dont l'URL contient `onglet`)
    du Chrome local qui écoute sur `port` ; (cdp, url)."""
    from . import market
    pages = [t for t in market.http_json(port, "/json") if t.get("type") == "page"
             and t.get("webSocketDebuggerUrl")]
    if onglet:
        pages = [t for t in pages if onglet in (t.get("url") or "")]
    if not pages:
        raise CoffreError("onglet", "aucun onglet ouvert" + (f" sur « {onglet} »" if onglet else ""))
    return market.Cdp(market.WebSocket(pages[0]["webSocketDebuggerUrl"])), pages[0].get("url") or ""


def _saisir(cdp, selecteur, texte):
    """Écrit `texte` dans le champ `selecteur` comme une frappe (Input.insertText) : la valeur
    ne passe jamais dans du code exécuté par la page."""
    if not cdp.evaluate(_FOCUS_JS.format(sel=json.dumps(selecteur))):
        return False
    cdp.call("Input.insertText", {"text": texte})
    return True


def run_remplir(args, req=request, ensure=ensure_bridge, fetch_fn=fetch, page_fn=_cdp_page):
    try:
        opts, rest = _opts(args, {"cdp": None, "onglet": None, "champ-identifiant": None,
                                  "champ-motdepasse": None})
    except ValueError as e:
        print(f"ccs coffre remplir : {e}\n{USAGE}", file=sys.stderr)
        return 2
    if len(rest) != 1 or not NOM_RE.fullmatch(rest[0]) or not (opts["cdp"] or "").isdecimal():
        print(f"ccs coffre remplir : NOM et --cdp PORT attendus\n{USAGE}", file=sys.stderr)
        return 2
    nom, port = rest[0], int(opts["cdp"])
    if not ensure():
        print(NO_BRIDGE, file=sys.stderr)
        return 2
    try:
        cdp, url = page_fn(port, opts["onglet"])
    except CoffreError as e:
        print(f"ccs coffre remplir : {e}", file=sys.stderr)
        return 2
    except (OSError, ValueError, Exception) as e:  # noqa: BLE001 — Chrome absent ou CDP refusé
        print(f"ccs coffre remplir : navigateur injoignable sur le port {port} "
              f"({type(e).__name__}).", file=sys.stderr)
        return 2
    vals = None
    try:
        try:
            vals, code = fetch_fn([nom], f"remplir {url}"[:200], demander=True,
                                  type_="identifiants")
        except (OSError, ValueError):
            print(NO_BRIDGE, file=sys.stderr)
            return 2
        if vals is None:
            _err(code)
            return 1
        ident = next((e.get("identifiant") for e in (req("list").get("entrees") or [])
                      if e.get("nom") == nom), None)
        rempli = []
        if ident:
            if _saisir(cdp, opts["champ-identifiant"] or CHAMP_IDENTIFIANT, ident):
                rempli.append("identifiant")
        if _saisir(cdp, opts["champ-motdepasse"] or CHAMP_MOTDEPASSE,
                   bytes(vals[nom]).decode("utf-8", "replace")):
            rempli.append("mot de passe")
        else:
            print("ccs coffre remplir : aucun champ de mot de passe dans la page.", file=sys.stderr)
            return 1
        print(f"Rempli ({', '.join(rempli)}) sur {url.split('?')[0]}")
        return 0
    except Exception as e:  # noqa: BLE001 — erreur CDP : jamais de secret dans le message
        print(f"ccs coffre remplir : échec dans le navigateur ({type(e).__name__}).", file=sys.stderr)
        return 1
    finally:
        if vals:
            for b in vals.values():
                wipe(b)
        try:
            cdp.close()
        except Exception:  # noqa: BLE001
            pass


def run_demander(args, req=request, ensure=ensure_bridge):
    """`ccs coffre demander` : la valeur est saisie sur un appareil ; elle ne passe pas ici."""
    try:
        opts, rest = _opts(args, {"type": "motdepasse", "note": None})
    except ValueError as e:
        print(f"ccs coffre demander : {e}", file=sys.stderr)
        return 2
    if len(rest) != 1 or not NOM_RE.fullmatch(rest[0]):
        print("ccs coffre demander : un NOM attendu (la valeur se saisit sur un appareil)",
              file=sys.stderr)
        return 2
    nom = rest[0]
    if nom == "root" or nom.startswith("root@"):
        print("ccs coffre demander : un mot de passe root se donne par « ccs root » (vérifié par sudo).",
              file=sys.stderr)
        return 2
    if opts["type"] not in TYPES:
        _err("type")
        return 2
    if not ensure():
        print(NO_BRIDGE, file=sys.stderr)
        return 2
    ici = os.getcwd()
    home = os.path.expanduser("~")
    if ici == home or ici.startswith(home + os.sep):
        ici = "~" + ici[len(home):]
    try:
        res = req("demander", timeout=ASK_TIMEOUT_S + 30, nom=nom, type=opts["type"],
                  note=opts["note"], commande=f"ccs coffre demander {nom} (dans {ici})",
                  source="cli")
    except (OSError, ValueError):
        print(NO_BRIDGE, file=sys.stderr)
        return 2
    if not res.get("ok"):
        _err(res.get("error") or "refuse")
        return 1
    print(f"Entrée « {nom} » déjà dans le coffre." if res.get("existe")
          else f"Entrée « {nom} » rangée dans le coffre.")
    return 0


def command(argv, req=request, ensure=ensure_bridge, fetch_fn=fetch, popen=subprocess.Popen,
            read_value=_read_value, journal_path_=None, fetch_distant_fn=None, page_fn=None):
    """`ccs coffre …` (arguments après « coffre »)."""
    argv = list(argv)
    word = argv[0] if argv else "etat"
    args = argv[1:]
    if word in ("-h", "--help", "aide"):
        print(USAGE)
        return 0
    if word in ("etat", "état", "status"):
        try:
            print(status_text(req("status")))
        except (OSError, ValueError):
            print(NO_BRIDGE, file=sys.stderr)
            return 2
        return 0
    if word == "journal":
        try:
            limite = int(args[0]) if args else 20
        except ValueError:
            limite = 20
        rows = lire_journal(limite, journal_path_)
        if not rows:
            print("Journal du coffre vide.")
        for e in rows:
            extra = " ".join(x for x in (e.get("source") and f"[{e['source']}]",
                                         e.get("commande")) if x)
            print(f"{_when(e.get('at'))}  {e.get('action', '?'):9} {e.get('nom') or '-'}  {extra}".rstrip())
        return 0
    if word == "remplir":
        return run_remplir(args, req=req, ensure=ensure, fetch_fn=fetch_fn, page_fn=page_fn or _cdp_page)
    if word == "lancer":
        return run_lancer(args, ensure=ensure, fetch_fn=fetch_fn, popen=popen,
                          fetch_distant_fn=fetch_distant_fn)
    if word == "demander":
        return run_demander(args, req=req, ensure=ensure)
    try:
        if word == "lister":
            res = req("list")
            if res.get("error"):
                _err(res["error"])
                return 1
            entrees = res.get("entrees") or []
            if not entrees:
                print("Coffre vide.")
            for e in entrees:
                ident = f" ({e['identifiant']})" if e.get("identifiant") else ""
                print(f"{e['nom']:24} {e.get('type', ''):12}{ident}  dernier usage : {_when(e.get('utilise'))}")
            return 0
        if word == "fermer":
            had = req("lock").get("had")
            print("Coffre fermé." if had else "Le coffre était déjà fermé.")
            return 0
        if word == "supprimer":
            if len(args) != 1:
                print(USAGE, file=sys.stderr)
                return 2
            res = req("delete", nom=args[0])
            if not res.get("ok"):
                _err(res.get("error") or "inconnu")
                return 1
            print(f"Entrée « {args[0]} » supprimée.")
            return 0
        if word == "ajouter":
            try:
                opts, rest = _opts(args, {"type": "motdepasse", "identifiant": None, "note": None})
            except ValueError as e:
                print(f"ccs coffre ajouter : {e}", file=sys.stderr)
                return 2
            if len(rest) != 1:
                print("ccs coffre ajouter : un NOM, la valeur est demandée ensuite (jamais en argument)",
                      file=sys.stderr)
                return 2
            nom = rest[0]
            if not NOM_RE.fullmatch(nom):
                _err("nom")
                return 2
            if opts["type"] not in TYPES:
                _err("type")
                return 2
            if not ensure():
                print(NO_BRIDGE, file=sys.stderr)
                return 2
            valeur = read_value()
            if not valeur:
                print("ccs coffre ajouter : valeur vide, rien ajouté.", file=sys.stderr)
                return 1
            res = req("add", nom=nom, type=opts["type"], identifiant=opts["identifiant"],
                      note=opts["note"], valeur=valeur)
            valeur = None
            if not res.get("ok"):
                _err(res.get("error") or "ferme")
                return 1
            print(f"Entrée « {nom} » rangée dans le coffre.")
            return 0
    except (OSError, ValueError):
        print(NO_BRIDGE, file=sys.stderr)
        return 2
    print(f"ccs coffre : action inconnue « {word} »\n{USAGE}", file=sys.stderr)
    return 2
