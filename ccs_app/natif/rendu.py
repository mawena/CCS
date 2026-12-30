"""Markdown → blocs simples que QML dessine avec des éléments natifs (textes, code, tableaux).

Le texte passe en « texte enrichi » de Qt, toujours échappé : rien de ce qu'écrit Claude n'est
interprété. `@code@` et `@lien@` sont remplacés par QML selon le thème clair ou sombre."""

from .. import markdown_render as md

SAFE_LINKS = ("http://", "https://", "mailto:", "/", "file://", "~", "./", "../")


def esc(text):
    return md.escape(text).replace('"', "&quot;")


def spans(items):
    out = []
    for s in items:
        if not s.text:
            continue
        part = esc(s.text).replace("\n", "<br>")
        if s.code:
            part = f'<span style="@code@">{part}</span>'
        if s.bold:
            part = f"<b>{part}</b>"
        if s.italic:
            part = f"<i>{part}</i>"
        if s.strike:
            part = f"<s>{part}</s>"
        if s.link and s.link.lower().startswith(SAFE_LINKS):
            part = f'<a style="@lien@" href="{esc(s.link)}">{part}</a>'
        out.append(part)
    return "".join(out)


def _flat(blocks, level, out, quote=False):
    for b in blocks:
        if isinstance(b, md.Heading):
            out.append({"t": "titre", "n": min(b.level, 4), "html": spans(b.spans)})
        elif isinstance(b, md.Paragraph):
            html = spans(b.spans)
            if html:
                out.append({"t": "citation" if quote else "texte", "html": html, "niveau": level})
        elif isinstance(b, md.Code):
            out.append({"t": "code", "lang": b.lang, "texte": b.text, "niveau": level})
        elif isinstance(b, md.Table):
            out.append({"t": "tableau", "tete": [spans(c) for c in b.header],
                        "lignes": [[spans(c) for c in r] for r in b.rows]})
        elif isinstance(b, md.Rule):
            out.append({"t": "ligne"})
        elif isinstance(b, md.Image):
            out.append({"t": "image", "src": b.src, "alt": b.alt})
        elif isinstance(b, md.Quote):
            _flat(b.blocks, level, out, True)
        elif isinstance(b, md.ListBlock):
            for i, item in enumerate(b.items):
                mark = f"{b.start + i}." if b.ordered else "•"
                if item.checked is not None:
                    mark = "☑" if item.checked else "☐"
                inner = list(item.blocks)
                first = inner.pop(0) if inner and isinstance(inner[0], md.Paragraph) else None
                out.append({"t": "puce", "marque": mark, "niveau": level,
                            "html": spans(first.spans) if first else ""})
                _flat(inner, level + 1, out, quote)
    return out


def blocks(text):
    try:
        return _flat(md.parse(text or ""), 0, [])
    except Exception:                    # jamais de message perdu pour un Markdown inattendu
        return [{"t": "texte", "html": esc(text or "").replace("\n", "<br>"), "niveau": 0}]
