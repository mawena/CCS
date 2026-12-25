"""Masquage des secrets dans un texte libre (commande, message d'erreur, ligne de fichier),
pour le journal des actions et la recherche.

On masque large : mieux vaut cacher un mot de trop qu'écrire un mot de passe. Sont couverts les
affectations (`TOKEN=…`, `password: …`), les options (`--password=…`, `--token …`, `-pXxx`,
`-u nom:motdepasse`), les identifiants dans une URL, les en-têtes d'authentification, les clés
privées et les jetons reconnaissables à leur forme. En cas d'erreur, tout le texte est masqué.
"""

import re

MASK = "***"

# Une valeur de shell : suite de morceaux entre guillemets ou non (`'"'"'mot de passe'"'"'`).
_VALUE = r"""(?:"(?:\\.|[^"\\])*(?:"|$)|'[^']*(?:'|$)|[^\s"';&|<>]+)+"""

_SECRET_WORD = (r"(?:pass(?:word|wd|phrase)?|pwd|secret|token|jeton|api[-_]?key|apikey|access[-_]?key|"
                r"private[-_]?key|client[-_]?key|credentials?|cred|auth(?!or)|cookie|mdp|mot[-_]de[-_]passe|"
                r"_key|key_|(?<![a-z])key(?![a-z]))")

_PEM = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)", re.S)
# identifiants dans une URL, même tronquée avant le « @ »
_URL = re.compile(r"""\b([a-z][a-z0-9+.-]*://)[^\s/"'@]*(?::[^\s/"'@]*)?@""", re.I)
_URL_CUT = re.compile(r"""\b([a-z][a-z0-9+.-]*://[^\s/"':@]+):(?!\d+(?:[/\s"']|$))[^\s/"'@]+…""", re.I)
_HEADER = re.compile(r"""\b((?:proxy-)?authorization|x-api-key|x-auth-token|x-goog-api-key|api-key|"""
                     r"""private-token|set-cookie|cookie)(["']?\s*[:=]\s*)[^"'\r\n]+""", re.I)
_BEARER = re.compile(r"\b(bearer|basic)(\s+)[A-Za-z0-9._~+/=-]{8,}", re.I)
# NOM=valeur, "nom": "valeur", ?token=valeur, --password=valeur
_ASSIGN = re.compile(r"""((?:[A-Za-z0-9_.-]*?)""" + _SECRET_WORD +
                     r"""[A-Za-z0-9_.-]*["']?\s*(?:=|:(?!//))\s*)(?!\*\*\*)(""" + _VALUE + r""")""", re.I)
# --password valeur (option et valeur séparées)
_LONG_OPT = re.compile(r"""(?<!\S)(--?[A-Za-z0-9-]*""" + _SECRET_WORD + r"""[A-Za-z0-9-]*\s+)(?!-)(""" +
                       _VALUE + r""")""", re.I)
_USER_OPT = re.compile(r"""(?<!\S)((?:-u|--user|-U|--proxy-user)(?:\s+|=)?["']?[^\s:"']+:)(""" + _VALUE + r""")""")
# outils dont « -p » (ou « -a » pour redis) est un mot de passe
_PASS_TOOLS = re.compile(r"\b(sshpass|mysql|mysqldump|mysqladmin|mariadb|mariadb-dump|mongo|mongosh|"
                         r"mongodump|redis-cli|7z|7za|zip|unzip|sqlcmd|smbclient|plink|pscp)\b|"
                         r"\b(?:docker|podman|skopeo)\s+login\b")
_P_TOOL = re.compile(r"""(?<!\S)(-[pPa]\s*)(?!-)(""" + _VALUE + r""")""")
# ailleurs : « -pXxx » collé, sauf des lettres seules (`cp -pr`) ou un port (`-p2222`)
_P_GLUED = re.compile(r"""(?<!\S)(-p)(?=["']?(?:[^\s"']*[^A-Za-z0-9\s"'/.,:=_-]|\d+[A-Za-z]|"""
                      r"""[A-Za-z]+\d))(""" + _VALUE + r""")""")
_PASS_ARG = re.compile(r"""\b(pass:)(""" + _VALUE + r""")""")
# `echo motdepasse | sudo -S …`, `… | docker login --password-stdin`, `… | chpasswd`
_PIPED = re.compile(r"""\b((?:echo|printf)\s+(?:-[neE]+\s+)?)([^|\n]+?)(\s*\|\s*[^|\n]*?"""
                    r"""(?:sudo\s[^|\n]*-[A-Za-z]*S|-stdin|--stdin|chpasswd|passwd|\blogin\b))""")
_HERE = re.compile(r"""(<<<\s*)(""" + _VALUE + r""")""")
_TOKENS = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|sk_(?:live|test)_[A-Za-z0-9]{10,}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}|xox[abposr]-[A-Za-z0-9-]{10,}|"
    r"AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|ya29\.[0-9A-Za-z_-]{20,}|"
    r"hf_[A-Za-z0-9]{25,}|tskey-[A-Za-z0-9-]{10,}|hskey-[A-Za-z0-9-]{10,}|npm_[A-Za-z0-9]{30,}|"
    r"a[ks]-[A-Za-z0-9]{20,}|tk_[A-Za-z0-9]{20,}|"
    r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,})")
# longue chaîne mélangée (clé brute) : majuscules, minuscules et chiffres, sans « / »
_BLOB = re.compile(r"(?<![A-Za-z0-9+/_=-])(?=[A-Za-z0-9+_=-]*[a-z])(?=[A-Za-z0-9+_=-]*[A-Z])"
                   r"(?=[A-Za-z0-9+_=-]*\d)[A-Za-z0-9+_=-]{40,}(?![A-Za-z0-9+/_=-])")


def _keep(*groups):
    return lambda m: "".join(m.group(g) for g in groups) + MASK


def mask(text):
    """`text` sans ses secrets reconnaissables."""
    if not text:
        return ""
    try:
        text = str(text)
        text = _PEM.sub(MASK, text)
        text = _URL.sub(lambda m: m.group(1) + MASK + "@", text)
        text = _URL_CUT.sub(lambda m: m.group(1) + ":" + MASK + "…", text)
        text = _HEADER.sub(_keep(1, 2), text)
        text = _BEARER.sub(_keep(1, 2), text)
        text = _PIPED.sub(lambda m: m.group(1) + MASK + m.group(3), text)
        text = _HERE.sub(_keep(1), text)
        text = _ASSIGN.sub(_keep(1), text)
        text = _LONG_OPT.sub(_keep(1), text)
        text = _USER_OPT.sub(_keep(1), text)
        text = _PASS_ARG.sub(_keep(1), text)
        if _PASS_TOOLS.search(text):
            text = _P_TOOL.sub(_keep(1), text)
        text = _P_GLUED.sub(_keep(1), text)
        text = _TOKENS.sub(MASK, text)
        return _BLOB.sub(MASK, text)
    except Exception:  # noqa: BLE001 — au moindre doute, rien n'est montré
        return MASK


def clip(text, limit=300):
    """Masque **puis** raccourcit sur une ligne (l'inverse laisserait des secrets coupés)."""
    text = " ".join(mask(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"
