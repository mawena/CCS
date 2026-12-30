"""Images, sons, vidéos et fichiers d'un chat : lus sur sa machine par morceaux, gardés le temps de
l'application. Une image va à QML par `image://ccs/<clé>`, un son ou une vidéo par un fichier temporaire."""

import base64
import os
import shutil
import tempfile

CHUNK = 256 * 1024
MAX_LOCAL = 60 * 1024 * 1024
MAX_SEND = 200 * 1024 * 1024


class Medias:
    def __init__(self):
        self.images, self.known, self.waiting, self.n, self.folder = {}, {}, {}, 0, None

    def image(self, data):
        self.n += 1
        self.images[str(self.n)] = data
        return f"image://ccs/{self.n}"

    def file(self, data, name):
        if self.folder is None:
            self.folder = tempfile.mkdtemp(prefix="ccs-natif-")
        self.n += 1
        path = os.path.join(self.folder, f"{self.n}-{os.path.basename(name)}")
        with open(path, "wb") as f:
            f.write(data)
        return "file://" + path

    def read(self, ask, machine, path, callback, limit=MAX_LOCAL):
        """`callback(octets, erreur)` : fichier entier d'une machine."""
        parts = []

        def step(r, err):
            if err is not None:
                callback(None, getattr(err, "message", "") or str(err))
                return
            if (r.get("size") or 0) > limit:
                callback(None, "Fichier trop gros pour être affiché ici.")
                return
            data = base64.b64decode(r.get("data") or "")
            parts.append(data)
            if r.get("done") or not data:
                callback(b"".join(parts), "")
            else:
                ask(machine, "files.download", step, path=path, offset=sum(map(len, parts)))
        ask(machine, "files.download", step, path=path, offset=0)

    def load(self, ask, machine, path, image, callback):
        """`callback(adresse, erreur)` ; un fichier déjà lu n'est pas redemandé."""
        key = (machine, path)
        if key in self.known:
            callback(self.known[key], "")
            return
        self.waiting.setdefault(key, []).append(callback)
        if len(self.waiting[key]) > 1:
            return

        def got(data, err):
            if data is not None:
                self.known[key] = self.image(data) if image else self.file(data, path)
            for told in self.waiting.pop(key, []):
                told(self.known.get(key, ""), err)
        self.read(ask, machine, path, got)

    def close(self):
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)


def send(ask, machine, folder, name, path, progress, callback, replace=False):
    """Envoie un fichier de ce PC dans un dossier d'une machine ; `progress(%)` rend faux pour arrêter."""
    size = os.path.getsize(path)
    if size > MAX_SEND:
        callback(f"{name} : fichier trop lourd (200 Mo au plus).")
        return

    def step(offset):
        try:
            with open(path, "rb") as f:
                f.seek(offset)
                data = f.read(CHUNK)
        except OSError as e:
            callback(f"Fichier illisible : {e.strerror}")
            return
        end = offset + len(data)

        def done(_r, err):
            if err is not None:
                callback(getattr(err, "message", "") or str(err))
            elif progress(int(end / size * 100) if size else 100) and end < size:
                step(end)
            elif end >= size:
                callback("")
        ask(machine, "files.upload", done, dir=folder, name=name, offset=offset,
            data=base64.b64encode(data).decode("ascii"), last=end >= size, replace=replace)
    step(0)
