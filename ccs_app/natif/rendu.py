"""Markdown → blocs simples que QML dessine avec des éléments natifs (textes, code, tableaux).

Le texte passe en « texte enrichi » de Qt, toujours échappé : rien de ce qu'écrit Claude n'est
interprété. `@code@` et `@lien@` sont remplacés par QML selon le thème clair ou sombre."""

import json
import posixpath
import re
from urllib.parse import quote

from .. import markdown_render as md

SAFE_LINKS = ("http://", "https://", "mailto:")
FILE_LINK = re.compile(r"ccs-file:([^\"#]+)#(\d+)")
AUDIO = ("mp3", "ogg", "wav", "m4a", "opus")
VIDEO = ("mp4", "webm", "mov")
_REF = re.compile(r"^(/?[\w@+.-]+(?:/[\w@+.-]+)*)(?::(\d+)(?::\d+)?)?$")
_IN_TEXT = re.compile(r"(^|[^\w/.@+-])(\.?/?[\w@+.-]+(?:/[\w@+.-]+)*\.[A-Za-z0-9]+)(?::(\d+)(?::\d+)?)?")


class Contexte:
    """Dossier du chat et fichiers de son projet : un chemin cité devient un lien, un son ou une
    vidéo gagne un lecteur (comme `chat-links.js` et `chat-rich.js`)."""

    def __init__(self, cwd="", files=()):
        self.cwd, self.files, self.medias = cwd.rstrip("/"), frozenset(files), []

    def ref(self, text):
        """(chemin relatif, ligne) si `text` désigne un fichier du projet."""
        m = _REF.match(text.strip())
        if not m or not self.files:
            return None
        path = m[1]
        if path.startswith("/"):
            if not path.startswith(self.cwd + "/"):
                return None
            path = path[len(self.cwd) + 1:]
        elif path.startswith("./"):
            path = path[2:]
        return (path, int(m[2] or 0)) if ".." not in path.split("/") and path in self.files else None

    def media(self, src, title=""):
        kind, where = media_kind(src), resolve(src, self.cwd)
        if kind and where and all(m.get("ou") != where for m in self.medias):
            self.medias.append({"t": "media", "genre": kind, "ou": where, "titre": title or basename(src)})
        return bool(kind and where)


def basename(src):
    return next((x for x in reversed(re.split(r"[?#]", src or "")[0].split("/")) if x), "")


def media_kind(src):
    m = re.search(r"\.([a-z0-9]+)$", re.split(r"[?#]", src or "")[0], re.I)
    ext = m[1].lower() if m else ""
    return "audio" if ext in AUDIO else "video" if ext in VIDEO else ""


def resolve(src, cwd):
    """{url} en https, {path} pour un fichier de la machine ; None pour tout le reste."""
    s = (src or "").strip()
    if s.lower().startswith("https://"):
        return {"url": s}
    if not s or re.match(r"^([a-z][\w+.-]*:|//)", s, re.I):
        return None
    path = posixpath.normpath(s if s.startswith("/") else f"{cwd}/{s}")
    return {"path": path} if path.startswith("/") and path != "/" else None


def component(text):
    """Bloc ```ccs valide (JSON, type connu), sinon None : il reste un bloc de code."""
    try:
        spec = json.loads(text)
    except ValueError:
        return None
    if not isinstance(spec, dict):
        return None
    need = {"choix": "options", "formulaire": "champs", "cartes": "items"}
    kind = spec.get("type")
    if kind == "carte":
        return spec if spec.get("titre") else None
    items = spec.get(need.get(kind) or "")
    return spec if isinstance(items, list) and items else None


def esc(text):
    return md.escape(text).replace('"', "&quot;")


def _file(path, line, inner):
    return f'<a style="@lien@" href="ccs-file:{quote(path)}#{line or 0}">{inner}</a>'


def _linked(text, ctx):
    """Texte courant : les fichiers du projet cités deviennent des liens."""
    out, at = [], 0
    for m in _IN_TEXT.finditer(text) if ctx.files else ():
        ref = ctx.ref(m[0][len(m[1]):])
        if ref:
            start = m.start() + len(m[1])
            out += [esc(text[at:start]), _file(*ref, esc(m[0][len(m[1]):]))]
            at = m.end()
    return "".join(out) + esc(text[at:])


def spans(items, ctx=None):
    ctx = ctx or Contexte()
    out = []
    for s in items:
        if not s.text:
            continue
        part = (esc(s.text) if s.code or s.link else _linked(s.text, ctx)).replace("\n", "<br>")
        if s.code:
            part = f'<span style="@code@">{part}</span>'
            ref = None if s.link else ctx.ref(s.text)
            if ref:
                part = _file(*ref, part)
            if not s.link:
                ctx.media(s.text.strip())
        if s.bold:
            part = f"<b>{part}</b>"
        if s.italic:
            part = f"<i>{part}</i>"
        if s.strike:
            part = f"<s>{part}</s>"
        if s.link and s.link.lower().startswith(SAFE_LINKS):
            part = f'<a style="@lien@" href="{esc(s.link)}">{part}</a>'
            ctx.media(s.link, s.text)
        elif s.link and not s.link.startswith(("#", "?")) and not ctx.media(s.link, s.text):
            where = resolve(s.link, ctx.cwd)
            if where and "path" in where:             # fichier de la machine : téléchargé d'un clic
                part = f'<a style="@lien@" href="ccs-dl:{quote(where["path"])}">{part} ⤓</a>'
        out.append(part)
    return "".join(out)


def _flat(blocks, level, out, ctx, quote_=False):
    def text(items):
        return spans(items, ctx)

    def players():
        out.extend(ctx.medias)
        ctx.medias = []

    for b in blocks:
        if isinstance(b, md.Heading):
            out.append({"t": "titre", "n": min(b.level, 4), "html": text(b.spans)})
        elif isinstance(b, md.Paragraph):
            html = text(b.spans)
            if html:
                out.append({"t": "citation" if quote_ else "texte", "html": html, "niveau": level})
        elif isinstance(b, md.Code):
            spec = component(b.text) if b.lang == "ccs" else None
            out.append({"t": "ccs", "spec": spec} if spec
                       else {"t": "code", "lang": b.lang, "texte": b.text, "niveau": level})
        elif isinstance(b, md.Table):
            out.append({"t": "tableau", "tete": [text(c) for c in b.header],
                        "lignes": [[text(c) for c in r] for r in b.rows]})
        elif isinstance(b, md.Rule):
            out.append({"t": "ligne"})
        elif isinstance(b, md.Image):
            if not ctx.media(b.src, b.alt):
                out.append({"t": "image", "ou": resolve(b.src, ctx.cwd) or {}, "alt": b.alt or basename(b.src)})
        elif isinstance(b, md.Quote):
            _flat(b.blocks, level, out, ctx, True)
        elif isinstance(b, md.ListBlock):
            for i, item in enumerate(b.items):
                mark = f"{b.start + i}." if b.ordered else "•"
                if item.checked is not None:
                    mark = "☑" if item.checked else "☐"
                inner = list(item.blocks)
                first = inner.pop(0) if inner and isinstance(inner[0], md.Paragraph) else None
                out.append({"t": "puce", "marque": mark, "niveau": level,
                            "html": text(first.spans) if first else ""})
                _flat(inner, level + 1, out, ctx, quote_)
        players()
    return out


def blocks(text, ctx=None):
    ctx = Contexte(ctx.cwd, ctx.files) if ctx else Contexte()
    try:
        return _flat(md.parse(text or ""), 0, [], ctx)
    except Exception:                    # jamais de message perdu pour un Markdown inattendu
        return [{"t": "texte", "html": esc(text or "").replace("\n", "<br>"), "niveau": 0}]
