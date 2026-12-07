"""Export d'une conversation en PDF, à partir de son Markdown (`preview.to_markdown`).

Deux chemins, sans dépendance nouvelle :
  - LibreOffice, s'il est installé (il sert déjà à la visionneuse des documents) : le Markdown
    devient un HTML simple (`markdown_to_html`), converti par `soffice --headless --convert-to pdf` ;
  - sinon, ou si la conversion échoue ou dure trop : un PDF texte minimal écrit en Python pur
    (`minimal_pdf`), en Courier, une page A4 après l'autre.
Le HTML ne reprend que ce que produit `to_markdown` et ce qu'écrit d'ordinaire Claude : titres,
paragraphes, listes, citations, blocs de code, tableaux, gras, italique, code, liens. Tout le
texte est échappé : rien du journal n'est interprété comme HTML.
"""

import html
import os
import re
import signal
import subprocess
import tempfile
import zlib
from pathlib import Path

SOFFICE_TIMEOUT = 90                 # secondes au plus pour LibreOffice
SOFFICE_MAX_HTML = 3 * 1024 * 1024   # au-delà, LibreOffice devient trop lent : PDF texte

# ---- Markdown → HTML ------------------------------------------------------------------

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_RULE = re.compile(r"^ {0,3}([-*_])(\s*\1){2,}\s*$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUMBER = re.compile(r"^(\s*)\d{1,9}[.)]\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")


def _inline(text):
    """Mise en forme d'une ligne : `code`, **gras**, *italique*, liens http(s). Texte échappé."""
    out, pos = [], 0
    # les morceaux de code d'abord : rien n'est interprété dedans
    for m in re.finditer(r"(`+)(.+?)\1(?!`)", text):
        out.append(_emphasis(text[pos:m.start()]))
        out.append(f"<code>{html.escape(m.group(2).strip() or m.group(2))}</code>")
        pos = m.end()
    out.append(_emphasis(text[pos:]))
    return "".join(out)


def _emphasis(text):
    text = html.escape(text, quote=False)
    text = _LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(?=\S)(.+?)(?<=\S)__", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])", r"<i>\1</i>", text)
    return text


def _cells(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def _blocks(lines):
    """HTML d'une suite de lignes Markdown (appelé aussi pour le contenu des citations)."""
    out, para, i = [], [], 0

    def flush():
        if para:
            out.append("<p>" + "<br>".join(_inline(p) for p in para) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        if fence:
            flush()
            mark, body = fence.group(1), []
            i += 1
            while i < len(lines) and not (lines[i].strip().startswith(mark[0] * len(mark))
                                          and not lines[i].strip().strip(mark[0])):
                body.append(lines[i])
                i += 1
            i += 1                                       # clôture (ou fin du texte)
            out.append(f"<pre>{html.escape(chr(10).join(body))}</pre>")
            continue
        if not line.strip():
            flush()
            i += 1
            continue
        heading = _HEADING.match(line)
        if heading:
            flush()
            n = len(heading.group(1))
            out.append(f"<h{n}>{_inline(heading.group(2))}</h{n}>")
            i += 1
            continue
        if _RULE.match(line):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if line.lstrip().startswith(">"):
            flush()
            quoted = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{_blocks(quoted)}</blockquote>")
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush()
            head = "".join(f"<th>{_inline(c)}</th>" for c in _cells(line))
            rows = []
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in _cells(lines[i])) + "</tr>")
                i += 1
            out.append(f"<table><tr>{head}</tr>{''.join(rows)}</table>")
            continue
        item = _BULLET.match(line) or _NUMBER.match(line)
        if item:
            flush()
            tag = "ul" if _BULLET.match(line) else "ol"
            items = []
            while i < len(lines):
                m = _BULLET.match(lines[i]) if tag == "ul" else _NUMBER.match(lines[i])
                if m:
                    items.append(m.group(2))
                elif lines[i].strip() and lines[i].startswith((" ", "\t")) and items:
                    items[-1] += " " + lines[i].strip()      # suite de l'élément
                else:
                    break
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(t)}</li>" for t in items) + f"</{tag}>")
            continue
        para.append(line.strip())
        i += 1
    flush()
    return "\n".join(out)


STYLE = """
body { font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif; font-size: 10pt; line-height: 1.35; }
h1 { font-size: 17pt; } h2 { font-size: 13pt; margin-top: 14pt; border-bottom: 1px solid #bbb; }
h3, h4, h5, h6 { font-size: 11pt; }
pre { font-family: 'DejaVu Sans Mono', 'Liberation Mono', monospace; font-size: 8pt;
      background: #f2f2f2; padding: 4pt; white-space: pre-wrap; }
code { font-family: 'DejaVu Sans Mono', 'Liberation Mono', monospace; font-size: 9pt; }
blockquote { color: #555; margin-left: 12pt; }
table { border-collapse: collapse; } th, td { border: 1px solid #999; padding: 2pt 4pt; }
"""


def markdown_to_html(md, title="Conversation"):
    """Document HTML complet (UTF-8) du Markdown `md`."""
    body = _blocks(str(md).replace("\r\n", "\n").split("\n"))
    return ("<!DOCTYPE html>\n<html lang=\"fr\"><head><meta charset=\"utf-8\">"
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head>\n"
            f"<body>\n{body}\n</body></html>\n")


# ---- PDF texte minimal, en Python pur ---------------------------------------------------

PAGE_W, PAGE_H, MARGIN = 595, 842, 50          # A4 en points
FONT_SIZE, LEADING = 9, 12
CHARS = int((PAGE_W - 2 * MARGIN) / (FONT_SIZE * 0.6))   # Courier : 0,6 em par caractère
LINES = int((PAGE_H - 2 * MARGIN) / LEADING)


def _wrap(line):
    """Coupe une ligne trop longue, aux espaces si possible."""
    if len(line) <= CHARS:
        return [line]
    out = []
    while len(line) > CHARS:
        cut = line.rfind(" ", CHARS // 2, CHARS + 1)
        cut = cut if cut > 0 else CHARS
        out.append(line[:cut])
        line = line[cut:].lstrip(" ") if cut < CHARS else line[cut:]
    return out + [line] if line else out


def _pdf_text(s):
    """Chaîne PDF littérale en WinAnsi (cp1252) ; caractère absent : « ? »."""
    raw = s.replace("\t", "    ").encode("cp1252", "replace")
    return b"(" + raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def minimal_pdf(text, title="Conversation"):
    """PDF (octets) du texte brut, en Courier ; les titres Markdown (« # … ») en gras."""
    lines = []
    for raw in str(text).replace("\r\n", "\n").split("\n"):
        bold = bool(re.match(r"#{1,6}\s", raw))
        lines += [(part, bold) for part in _wrap(raw)]
    pages = [lines[k:k + LINES] for k in range(0, len(lines), LINES)] or [[]]
    objects = []                                     # contenu de chaque objet, numéros à partir de 1

    def add(body):
        objects.append(body)
        return len(objects)

    catalog = add(b"")                               # rempli plus bas
    tree = add(b"")
    regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
    bold_font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")
    kids = []
    for page in pages:
        ops = [b"BT", f"{LEADING} TL".encode(), f"{MARGIN} {PAGE_H - MARGIN - FONT_SIZE} Td".encode()]
        current = None
        for part, bold in page:
            if bold != current:
                ops.append(f"/{'F2' if bold else 'F1'} {FONT_SIZE} Tf".encode())
                current = bold
            ops.append(_pdf_text(part) + b" Tj T*")
        ops.append(b"ET")
        stream = zlib.compress(b"\n".join(ops))
        content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream")
        kids.append(add(f"<< /Type /Page /Parent {tree} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                        f"/Resources << /Font << /F1 {regular} 0 R /F2 {bold_font} 0 R >> >> "
                        f"/Contents {content} 0 R >>".encode()))
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {tree} 0 R >>".encode()
    objects[tree - 1] = (f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] "
                         f"/Count {len(kids)} >>").encode()
    info = add(b"<< /Title " + _pdf_text(title) + b" /Producer (CCS) >>")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += (b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objects) + 1, catalog, info, xref))
    return bytes(out)


# ---- PDF par LibreOffice ---------------------------------------------------------------

def soffice_pdf(page_html, office, timeout=SOFFICE_TIMEOUT):
    """PDF (octets) du HTML par LibreOffice ; None si la conversion échoue ou dure trop.
    Profil jetable : pas de verrou partagé avec une session LibreOffice ouverte."""
    with tempfile.TemporaryDirectory(prefix="ccs-export-") as tmp:
        src = Path(tmp) / "conversation.html"
        src.write_text(page_html, encoding="utf-8")
        out = Path(tmp) / "out"
        profile = Path(tmp) / "profil"
        try:
            proc = subprocess.Popen(
                [office, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
                 "--convert-to", "pdf:writer_web_pdf_Export", "--outdir", str(out), str(src)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
        except OSError:
            return None
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)       # soffice lance ses propres enfants : tout le groupe
            except ProcessLookupError:
                pass
            proc.wait()
            return None
        made = out / "conversation.pdf"
        if proc.returncode != 0 or not made.is_file():
            return None
        data = made.read_bytes()
        return data if data.startswith(b"%PDF") else None


def to_pdf(md, title="Conversation", office=None):
    """PDF (octets) du Markdown : LibreOffice si `office` (chemin de soffice) est donné et que le
    document n'est pas trop gros, PDF texte minimal sinon ou en cas d'échec."""
    if office:
        page = markdown_to_html(md, title)
        if len(page.encode("utf-8")) <= SOFFICE_MAX_HTML:
            data = soffice_pdf(page, office)
            if data:
                return data
    return minimal_pdf(md, title)
