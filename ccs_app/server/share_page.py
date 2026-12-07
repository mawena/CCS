"""Page HTML publique d'un lien de partage (phase 78) : Markdown de la conversation rendu en
HTML sûr, sans script ni ressource externe. Tout le texte est échappé avant la mise en forme
(titres, blocs de code, code en ligne, gras, listes, citations, paragraphes) : aucune balise
venue de la conversation ne passe."""

import html
import re

STYLE = """
:root{color-scheme:light dark}
body{font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;max-width:820px;margin:0 auto;padding:24px 16px 64px;background:#fbfbfa;color:#1d1d1f}
h1{font-size:1.6em;margin:.2em 0 .4em}h2{font-size:1.15em;margin:1.6em 0 .4em;padding-top:.6em;border-top:1px solid #ddd}
pre{background:#f0f0ee;padding:10px 12px;border-radius:8px;overflow-x:auto;font-size:.9em}
code{font-family:ui-monospace,"SFMono-Regular",Menlo,monospace;font-size:.92em;background:#f0f0ee;padding:0 .25em;border-radius:4px}
pre code{background:none;padding:0}
blockquote{margin:.6em 0;padding:.2em .9em;border-left:3px solid #bbb;color:#555}
hr{border:0;border-top:1px solid #ddd;margin:1.2em 0}
footer{margin-top:3em;font-size:.85em;color:#777}
@media (prefers-color-scheme:dark){body{background:#161618;color:#e6e6e6}pre,code{background:#232326}
h2,hr{border-color:#333}blockquote{border-color:#555;color:#aaa}footer{color:#999}}
"""

NOT_FOUND = ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
             "<meta name=\"robots\" content=\"noindex, nofollow\"><title>Lien introuvable</title></head>"
             "<body><p>Ce lien de partage n'existe pas, a expiré ou a été révoqué.</p></body></html>")


def _inline(text):
    """Une ligne : échappée, puis code en ligne et gras."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if len(p) > 1 and p.startswith("`") and p.endswith("`"):
            out.append(f"<code>{html.escape(p[1:-1])}</code>")
        else:
            esc = html.escape(p)
            out.append(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc))
    return "".join(out)


def markdown_to_html(md):
    out, para, items, quote = [], [], [], []
    code = None                                   # lignes du bloc de code en cours

    def flush():
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            items.clear()
        if quote:
            out.append("<blockquote>" + "<br>".join(_inline(x) for x in quote) + "</blockquote>")
            quote.clear()

    for line in md.splitlines():
        if code is not None:
            if line.strip().startswith("```"):
                out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
                code = None
            else:
                code.append(line)
            continue
        s = line.strip()
        if s.startswith("```"):
            flush()
            code = []
        elif not s:
            flush()
        elif s == "---":
            flush()
            out.append("<hr>")
        elif m := re.match(r"(#{1,6})\s+(.*)", s):
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
        elif s.startswith(("- ", "* ")):
            if para or quote:
                flush()
            items.append(s[2:])
        elif s.startswith(">"):
            if para or items:
                flush()
            quote.append(s[1:].strip())
        else:
            if items or quote:
                flush()
            para.append(line)
    if code is not None:                          # bloc non fermé : rendu tel quel
        out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
    flush()
    return "\n".join(out)


def render(title, markdown):
    """Page complète (chaîne HTML)."""
    return ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta name=\"robots\" content=\"noindex, nofollow\">"
            "<meta name=\"referrer\" content=\"no-referrer\">"
            f"<title>{html.escape(title or 'Conversation')}</title><style>{STYLE}</style></head><body>"
            f"<main>{markdown_to_html(markdown)}</main>"
            "<footer>Conversation partagée en lecture seule depuis CCS.</footer></body></html>")
