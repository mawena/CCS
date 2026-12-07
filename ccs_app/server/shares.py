"""Liens de partage en lecture seule, tenus par `ccs-auth` (fichier root, 0600).

Un partage associe un jeton aléatoire long à une conversation (chemin du journal `.jsonl`)
d'un compte, avec une date d'expiration et un état révoqué. L'entrée est indexée par
l'empreinte SHA-256 du jeton, et la recherche se fait en temps constant. Le jeton est gardé
en clair dans l'entrée (fichier lisible par root seul) pour que son auteur puisse recopier
le lien depuis la liste.
"""

import hmac
import json
import os
import secrets
import time

from .tokens import session_hash

MIN_HOURS = 1
MAX_HOURS = 720                 # 30 jours
KEEP_DEAD = 7 * 86400           # une entrée expirée ou révoquée est purgée après 7 jours
MAX_PER_USER = 200


def ticket_message(share_hash, conversation, expires):
    """Texte que signe le ticket d'une page de partage (HMAC par la clé du pont du compte) :
    une seule conversation, une seule échéance."""
    return f"share\0{share_hash}\0{conversation}\0{int(expires)}".encode()


class ShareStore:
    def __init__(self, path, clock=time.time):
        self.path = path
        self.clock = clock
        self._data = {}
        self._mtime = None

    # ---- fichier (même schéma que TokenStore) ---------------------------------------

    def _load(self):
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            self._data, self._mtime = {}, None
            return
        if self._mtime == (st.st_mtime_ns, st.st_size):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self._data = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            self._data = {}
        self._mtime = (st.st_mtime_ns, st.st_size)

    def _save(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False)
        os.replace(tmp, self.path)
        st = os.stat(self.path)
        self._mtime = (st.st_mtime_ns, st.st_size)

    @staticmethod
    def _alive(entry, now):
        return isinstance(entry, dict) and not entry.get("revoked") and entry.get("expires", 0) > now

    def _purge(self, now):
        dead = [h for h, e in self._data.items()
                if not isinstance(e, dict) or (not self._alive(e, now)
                                               and now - e.get("expires", 0) > KEEP_DEAD)]
        for h in dead:
            del self._data[h]
        return bool(dead)

    # ---- opérations ------------------------------------------------------------------

    @staticmethod
    def valid_hours(hours):
        return isinstance(hours, int) and not isinstance(hours, bool) and MIN_HOURS <= hours <= MAX_HOURS

    def create(self, user, conversation, hours, title=""):
        """Nouveau partage ; renvoie l'entrée (avec le jeton). `hours` doit être valide."""
        if not self.valid_hours(hours):
            raise ValueError("durée invalide")
        self._load()
        now = self.clock()
        self._purge(now)
        if sum(1 for e in self._data.values() if e.get("user") == user and self._alive(e, now)) >= MAX_PER_USER:
            raise OverflowError("trop de partages actifs")
        token = secrets.token_urlsafe(32)
        entry = {"token": token, "user": user, "conversation": conversation,
                 "title": str(title)[:200], "created": int(now),
                 "expires": int(now) + hours * 3600, "revoked": False}
        self._data[session_hash(token)] = entry
        self._save()
        return dict(entry)

    def lookup(self, token):
        """Partage valide (ni expiré ni révoqué) pour ce jeton, sinon None. La clé est une
        empreinte, puis le jeton stocké est comparé en temps constant."""
        if not isinstance(token, str) or not token:
            return None
        self._load()
        h = session_hash(token)
        entry = self._data.get(h)
        if not isinstance(entry, dict):
            return None
        if not hmac.compare_digest(str(entry.get("token", "")).encode(), token.encode()):
            return None
        if not self._alive(entry, self.clock()):
            return None
        return dict(entry, hash=h)

    def list(self, user):
        """Partages actifs de ce compte, du plus récent au plus ancien."""
        self._load()
        now = self.clock()
        out = [dict(e) for e in self._data.values() if e.get("user") == user and self._alive(e, now)]
        return sorted(out, key=lambda e: e.get("created", 0), reverse=True)

    def revoke(self, user, token):
        self._load()
        entry = self._data.get(session_hash(str(token)))
        if (not isinstance(entry, dict) or entry.get("user") != user
                or not hmac.compare_digest(str(entry.get("token", "")).encode(), str(token).encode())
                or entry.get("revoked")):
            return False
        entry["revoked"] = True
        self._purge(self.clock())
        self._save()
        return True
