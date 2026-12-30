#!/usr/bin/env python3
"""Essai et captures de l'application native, sans écran (développement seulement).

    python3 scripts/web-essai.py --connecte --faux-claude --port 8434 &
    python3 scripts/natif-essai.py --port 8434 --sortie /tmp/natif [--clair] [--pages accueil,sessions]

Réglages dans un fichier jetable : ni la source ni les préférences de l'utilisateur ne changent."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


EXEMPLE = """## Ce qui change

Le service **redémarre seul** après une coupure ; voir `pont.py` et la [documentation](https://example.org).

1. Relire la configuration
2. Relancer le pont
   - sans couper les chats
   - ~~avec~~ sans mot de passe

- [x] Tests
- [ ] Publication

```python
def bonjour(nom):
    return f"Bonjour {nom}"   # exemple
```

| Machine | État | Charge |
|---|---|---|
| Serveur | en ligne | 12 % |
| Portable | **hors ligne**, éteint depuis hier soir, reviendra au prochain démarrage | |

> Une citation courte.

---

Fini."""


def exemple(chat):
    """Fil inventé : chaque sorte d'élément une fois."""
    diff = {"old_string": "a = 1\nb = 2", "new_string": "a = 1\nb = 3"}
    chat.fil.history([{"role": "user", "text": "Explique-moi ce qui change,\nen deux lignes.", "ts": 1767090000},
                      {"role": "tool", "tool": {"name": "Read", "target": "/srv/pont.py", "result": "…"}},
                      {"role": "tool", "tool": {"name": "Bash", "target": "ls -l", "result": "total 0"}},
                      {"role": "assistant", "text": EXEMPLE, "ts": 1767090060}])
    events = [{"type": "ToolUse", "tool_id": "t1", "name": "Edit", "input": {"file_path": "/srv/pont.py", **diff}},
              {"type": "ToolResult", "tool_id": "t1", "text": "Échec : fichier modifié", "is_error": True},
              {"type": "Notice", "text": "Cache expiré.", "kind": "warning"},
              {"type": "Todos", "items": [{"content": "Relire", "status": "completed"},
                                          {"content": "Corriger", "status": "in_progress"}]},
              {"type": "PermissionRequest", "request_id": "q", "tool_name": "AskUserQuestion", "input": {"questions": [
                  {"question": "Quelle version publier ?", "options": [
                      {"label": "3.7.0", "description": "Mineure : une nouvelle application"}, {"label": "4.0.0"}]}]}}]
    for ev in events:
        chat.receive({"event": ev})
    chat.change.emit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8434)
    parser.add_argument("--sortie", default="/tmp/natif")
    parser.add_argument("--pages", default="accueil,sessions,recherche,reseau,fichiers,comptes,projets,journal,reglages")
    parser.add_argument("--clair", action="store_true")
    parser.add_argument("--message", help="ouvre un chat dans le dossier --dossier et envoie ce message")
    parser.add_argument("--dossier", default=str(Path.home()))
    parser.add_argument("--conversation", help="session_id à reprendre")
    parser.add_argument("--exemple", action="store_true", help="fil inventé, avec chaque sorte d'élément")
    parser.add_argument("--taille", default="1360x860")
    args = parser.parse_args()
    from PyQt6.QtCore import QSettings, QTimer

    from ccs_app.natif import app, liens, pont
    from ccs_app.remote.servers import Server
    out = Path(args.sortie)
    out.mkdir(parents=True, exist_ok=True)
    prefs = QSettings(os.path.join(tempfile.mkdtemp(), "essai.ini"), QSettings.Format.IniFormat)
    prefs.setValue("ui/theme", "clair" if args.clair else "sombre")
    server = Server("Essai", f"http://127.0.0.1:{args.port}", "essai", "")
    names = [n for n in args.pages.split(",") if n]

    def ready(application, engine, bridge):
        win = engine.rootObjects()[0]
        width, height = (int(n) for n in args.taille.split("x"))
        win.resize(width, height)
        suffix = "-clair" if args.clair else ""

        def shot(name, then):
            win.grabWindow().save(str(out / f"{name}{suffix}.png"))
            then()

        def step(i=0):
            if i < len(names):
                win.setProperty("page", names[i])
                QTimer.singleShot(2500, lambda: shot(names[i], lambda: step(i + 1)))
            elif args.exemple:
                chat = bridge._add("exemple", args.dossier, "Exemple", None, None, {})
                chat.followed = True
                exemple(chat)
                bridge.chatsChange.emit()
                bridge.montrer(chat)
                QTimer.singleShot(2000, lambda: shot("exemple", application.quit))
            elif args.message or args.conversation:
                bridge.ouvrir(args.dossier, args.conversation or "", "", "{}")
                if args.message:
                    QTimer.singleShot(1500, lambda: list(bridge.chats.values())[-1].envoyerTexte(args.message))
                QTimer.singleShot(7000, lambda: shot("chat", application.quit))
            else:
                application.quit()
        QTimer.singleShot(2500, step)

    class Essai(pont.Pont):
        """La version d'essai refuse ces lectures (réservées aux administrateurs) : lues ici."""

        def __init__(self, **kw):
            super().__init__(**kw)
            self._source = server.url

        def ask_on(self, lien, method, callback=None, **params):
            from ccs_app import network, projets
            local = {"network.status": network.overview, "projets.list": projets.lister}.get(method)
            if local is None:
                super().ask_on(lien, method, callback, **params)
                return
            import threading
            threading.Thread(target=lambda: self._run.emit(callback, (local(), None)), daemon=True).start()
    make = lambda: Essai(transport=lambda _s, machine="", shared=False, as_user="": liens.ServerTransport(server, machine), settings=prefs)  # noqa: E731
    return app.main([sys.argv[0]], pont=make, ready=ready)


if __name__ == "__main__":
    sys.exit(main())
