"""Machines privées partagées par un super-administrateur : `{owner, machine, name, user}`.

Une machine ajoutée est privée à son propriétaire (elle vit dans son dossier personnel). Le
super-administrateur peut en ouvrir l'accès à un autre compte, qui travaille alors dessus avec
les identifiants du propriétaire ; il peut le retirer à tout moment. Fichier d'état de ccs-auth
(droits 600), relu quand il change.
"""

import json
import os


class GrantStore:
    def __init__(self, path):
        self.path = path

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return []
        return [g for g in data if isinstance(g, dict) and all(isinstance(g.get(k), str) and g[k]
                for k in ("owner", "machine", "user"))] if isinstance(data, list) else []

    def _save(self, grants):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(grants, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    def all(self):
        return self._load()

    def for_user(self, user):
        return [g for g in self._load() if g["user"] == user]

    def find(self, user, machine):
        return next((g for g in self._load() if g["user"] == user and g["machine"] == machine), None)

    def add(self, owner, machine, name, user):
        grants = [g for g in self._load() if not (g["user"] == user and g["machine"] == machine)]
        grants.append({"owner": owner, "machine": machine, "name": name or machine, "user": user})
        self._save(grants)

    def remove(self, owner, machine, user):
        grants = self._load()
        kept = [g for g in grants if not (g["owner"] == owner and g["machine"] == machine and g["user"] == user)]
        if len(kept) != len(grants):
            self._save(kept)
        return len(kept) != len(grants)

    def drop_owner(self, owner):
        """Plus super-administrateur : ses partages tombent."""
        grants = self._load()
        kept = [g for g in grants if g["owner"] != owner]
        if len(kept) != len(grants):
            self._save(kept)
