#!/usr/bin/env python3
"""Assemble les manuels (simple et complet) en Markdown et en PDF (Chromium sans écran).
Usage : python3 scripts/manuel_build.py"""
import os
import re
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
D = Path(__file__).resolve().parent.parent / "docs" / "manuel"
CSS = """body{font:11pt/1.5 'DejaVu Sans',sans-serif;color:#1a1a1c;margin:0}h1{font-size:20pt;border-bottom:2px solid #1a1a1c;padding-bottom:4px}
h2{font-size:15pt;margin-top:22px}h3{font-size:12pt}code,pre{background:#f0f0f2;border-radius:4px;font-size:9.5pt}pre{padding:8px;white-space:pre-wrap}
code{padding:1px 4px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}img{max-width:100%;border:1px solid #ddd;border-radius:6px}
.tel img{max-height:520px}figure{margin:10px 0;break-inside:avoid}figcaption{font-size:9pt;color:#555}"""


def fig(f, legende, cls=""):
    return f'\n<figure class="{cls}"><img src="img/{f}"><figcaption>{legende}</figcaption></figure>\n'


GALERIE = "\n## Les écrans en images\n\nCaptures de la **version web** (les clients Windows, Android et iPhone affichent les mêmes écrans ; " \
          "les captures ci-dessous ont été prises sur un serveur de démonstration, avec de faux comptes).\n" \
    + fig("pc-01-connexion.png", "Connexion : identifiant et mot de passe.") \
    + fig("pc-02-double-authentification.png", "Première connexion : QR code et code à 6 chiffres.") \
    + fig("pc-03-accueil.png", "Accueil : comptes Claude, bilan de santé, tâches de nuit.") \
    + fig("pc-04-sessions.png", "Sessions : liste des projets et chat.") \
    + fig("pc-05-reseau.png", "Réseau : les machines pilotables.") \
    + fig("pc-06-fichiers.png", "Fichiers : parcourir, créer, envoyer.") \
    + fig("pc-07-jarvis.png", "Jarvis : pilotage à la voix.") \
    + fig("pc-08-analyse.png", "Analyse : consommation.") \
    + fig("pc-09-coffre.png", "Coffre : secrets.") \
    + fig("pc-10-reglages.png", "Réglages.") \
    + "\n### Sur téléphone\n\nLa navigation passe en barre flottante en bas ; le bouton **Plus** ouvre Jarvis, Analyse, Coffre, Réglages.\n" \
    + "".join(fig(f, l, "tel") for f, l in (("tel-01-connexion.png", "Connexion."), ("tel-03-accueil.png", "Accueil."),
            ("tel-04-sessions.png", "Sessions."), ("tel-05-reseau.png", "Réseau."), ("tel-06-fichiers.png", "Fichiers."),
            ("tel-07-plus.png", "Menu « Plus ».")))


def pdf(md, out):
    import markdown_it
    from playwright.sync_api import sync_playwright
    html = markdown_it.MarkdownIt("commonmark", {"html": True}).enable("table").render(md)
    page = D / ("_" + out.stem + ".html")
    page.write_text(f"<meta charset=utf-8><style>{CSS}</style>{html}")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(page.as_uri())
        pg.pdf(path=str(out), format="A4", margin={"top": "15mm", "bottom": "15mm", "left": "15mm", "right": "15mm"})
        b.close()
    page.unlink()


def main():
    simple = (D / "MANUEL-SIMPLE.md").read_text()
    (D / "MANUEL-SIMPLE.md").write_text(simple)
    pdf(simple, D / "MANUEL-SIMPLE.pdf")
    parts = [(D / n).read_text() for n in ("introduction.md", "web.md", "ubuntu.md", "windows.md", "android.md", "iphone.md")]
    parts.insert(2, GALERIE)  # juste après la version web
    full = "\n\n".join(parts)
    (D / "MANUEL-COMPLET.md").write_text(full)
    pdf(full, D / "MANUEL-COMPLET.pdf")


main()
