"""Market : chercher sur Facebook Marketplace au Togo (phase 45) ; les autres sites de Lomé
(CoinAfrique, Assigamé, boutiques en ligne) sont dans `market_sites.py`.

Le chat Market est une session Claude ouverte dans un dossier dédié (`~/.local/share/ccs/market/`,
voir `workspace()`), par l'option « Market » de la feuille « Nouvelle session » ; Claude y appelle les commandes `ccs market search|seller|item|status|login`
(`market_cli`), qui pilotent ici un Chrome sans interface.

Chemin des requêtes : **directement depuis le VPS** (lp-work n'est plus utilisé depuis le
24/12/2026). Facebook voit donc une adresse de centre de données et peut demander une
vérification d'identité.

Session Facebook : le compte personnel de Charles. Il se connecte lui-même dans le Firefox web
du VPS (projet Navi, https://navi.mawena.cloud, derrière Portier) ; `login` lit ensuite les
seuls cookies de Facebook du profil Firefox (`cookies.sqlite`, non chiffré). Ils sont gardés dans
`~/.config/ccs/market/session.json` (600), jamais affichés ni journalisés, puis réinjectés dans un
Chrome sans interface à chaque commande (`Network.setCookies`) et remis à jour à la fin. Une
session obtenue ailleurs (ancienne connexion par lp-work) n'est jamais rejouée.

Vie privée : la liste des discussions Messenger est elle aussi un `div[role="dialog"]` ; on ne
prend jamais « le premier dialogue » (`choose_dialog`), on ne lit ni ne garde rien de Messenger.

Rythme humain : 6 à 8 s après chaque page, 1,5 à 3 s entre deux défilements, peu de pages par
question ; images bloquées ; Chrome est fermé après chaque commande (RAM du VPS).
"""

import base64
import dataclasses
import glob
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import struct
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import core

FB = "https://www.facebook.com"
DEFAULTS = {
    "city": "lome",                      # ville de la recherche Marketplace
    "chrome": "",                        # Chrome du VPS (vide : navigateurs de Playwright)
    "firefox_profile": "",             # motif du profil Firefox (vide : celui de Navi)
    "page_delay": [6.0, 8.0],            # pause après une page (s)
    "scroll_delay": [1.5, 3.0],          # pause entre deux défilements (s)
    "search_rounds": 4,                  # défilements au plus pour une recherche
    "search_limit": 60,                  # annonces gardées au plus pour une recherche
    "seller_limit": 600,                 # annonces gardées au plus pour un vendeur
    "seller_rounds": 200,
    "patience": 5,                       # défilements sans nouveauté avant d'arrêter
    # Ubuntu 24.04 interdit les espaces de noms aux programmes sans profil AppArmor : le bac à
    # sable de Chrome ne démarre pas (comme Playwright, on s'en passe ; true si un profil existe)
    "sandbox": False,
}
BLOCKED = ["*.jpg*", "*.jpeg*", "*.png*", "*.webp*", "*.gif*", "*.mp4*", "*.m4a*",
           "*scontent*.fbcdn.net/*", "*video*.fbcdn.net/*"]
LOGIN_WAIT_S = 600
NAVI_URL = "https://navi.mawena.cloud"
# profils du Firefox de Navi (conteneur linuxserver : /config est le HOME)
FIREFOX_PROFILES = ("~/Work/Navi/donnees/firefox/.config/mozilla/firefox/*",
                    "~/Work/Navi/donnees/firefox/.mozilla/firefox/*")
ORIGIN = "vps"                          # seules les sessions ouvertes depuis le VPS sont rejouées


class MarketError(Exception):
    """Erreur montrée telle quelle (message en français, sans secret)."""


class SessionError(MarketError):
    pass


def config_dir():
    return core.ccs_dir("config") / "market"


def config():
    """Réglages : DEFAULTS, surchargés par `~/.config/ccs/market/config.json` (facultatif)."""
    cfg = dict(DEFAULTS)
    raw = core.load_json(config_dir() / "config.json")
    for k, v in raw.items():
        if k in cfg and (type(v) is type(cfg[k]) or (isinstance(cfg[k], float) and isinstance(v, int))):
            cfg[k] = v
    if os.environ.get("CCS_MARKET_CHROME"):
        cfg["chrome"] = os.environ["CCS_MARKET_CHROME"]
    return cfg


# ---------------------------------------------------------------- session (cookies)

def session_path():
    return config_dir() / "session.json"


def _facebook_cookie(c):
    dom = str(c.get("domain") or "").lstrip(".").lower()
    return dom == "facebook.com" or dom.endswith(".facebook.com")


def save_session(cookies, user_agent, path=None):
    """Cookies de Facebook seulement, fichier 600 dans un dossier 700, écrit d'un coup."""
    path = Path(path or session_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    keep = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite")
    data = {"origin": ORIGIN, "user_agent": user_agent or "", "saved_at": int(time.time()),
            "cookies": [{k: c[k] for k in keep if k in c} for c in cookies if _facebook_cookie(c)]}
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return len(data["cookies"])


def load_session(path=None):
    data = core.load_json(path or session_path())
    if data.get("origin") != ORIGIN:
        return None
    return data if isinstance(data.get("cookies"), list) else None


def logged_in(cookies, now=None):
    """Session utilisable : `c_user` et `xs` présents et pas expirés."""
    now = time.time() if now is None else now
    names = {c.get("name") for c in cookies or ()
             if _facebook_cookie(c) and (not c.get("expires") or c["expires"] <= 0 or c["expires"] > now)}
    return {"c_user", "xs"} <= names


def require_session():
    s = load_session()
    if not s or not logged_in(s["cookies"]):
        raise SessionError("Pas de session Facebook (ou session expirée) : lance `ccs market login` "
                           f"après t'être connecté à Facebook sur {NAVI_URL}.")
    return s


# ---------------------------------------------------------------- WebSocket et CDP

class WebSocket:
    """Client WebSocket minimal (RFC 6455, texte seulement, sans extension) : CDP ne demande pas
    plus, et le paquet `websockets` n'est pas une dépendance de CCS."""

    def __init__(self, url, timeout=30):
        u = urllib.parse.urlsplit(url)
        if u.scheme != "ws" or u.hostname not in ("127.0.0.1", "localhost"):
            raise MarketError("CDP : seulement ws:// en local")
        self.sock = socket.create_connection((u.hostname, u.port or 80), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path + (f"?{u.query}" if u.query else "")
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{u.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(1)
            if not chunk:
                raise MarketError("CDP : poignée de main refusée")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise MarketError("CDP : poignée de main refusée")
        self.buf = b""

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise MarketError("CDP : connexion fermée")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _frame(self, opcode, payload):
        n = len(payload)
        head = bytes([0x80 | opcode])
        head += (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n)
                 if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send(self, text):
        self._frame(0x1, text.encode())

    def recv(self):
        parts = []
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            op = b0 & 0x0F
            if op == 0x8:
                raise MarketError("CDP : connexion fermée")
            if op == 0x9:
                self._frame(0xA, data)
                continue
            if op in (0x0, 0x1, 0x2):
                parts.append(data)
                if b0 & 0x80:
                    return b"".join(parts).decode("utf-8", "replace")

    def close(self):
        try:
            self._frame(0x8, b"")
        except OSError:
            pass
        self.sock.close()


class Cdp:
    """Appels CDP (`call`) sur un transport qui a `send(text)` et `recv() → text`."""

    def __init__(self, ws):
        self.ws = ws
        self.ids = 0

    def call(self, method, params=None):
        self.ids += 1
        mid = self.ids
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise MarketError(f"CDP {method} : {msg['error'].get('message', 'erreur')}")
                return msg.get("result") or {}

    def evaluate(self, expr):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                           "awaitPromise": True})
        if r.get("exceptionDetails"):
            raise MarketError("Lecture de la page impossible (script refusé).")
        return (r.get("result") or {}).get("value")

    def close(self):
        self.ws.close()


def http_json(port, path, timeout=5):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
        return json.loads(r.read().decode())


# ---------------------------------------------------------------- Chrome du VPS

def find_chrome(cfg=None, home=None):
    """Chrome sans interface : réglage `chrome`, sinon navigateurs de Playwright (le plus
    récent, le Chromium complet d'abord : moins repérable), sinon chromium / google-chrome du système."""
    cfg = cfg or config()
    if cfg.get("chrome"):
        return cfg["chrome"] if os.access(cfg["chrome"], os.X_OK) else None
    base = Path(home or Path.home()) / ".cache" / "ms-playwright"

    def ver(p):
        m = re.search(r"-(\d+)/", p)
        return int(m.group(1)) if m else 0
    for pattern in ("chromium-*/chrome-linux*/chrome",
                    "chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell"):
        found = sorted(glob.glob(str(base / pattern)), key=ver, reverse=True)
        found = [p for p in found if os.access(p, os.X_OK)]
        if found:
            return found[0]
    for name in ("chromium", "chromium-browser", "google-chrome"):
        if shutil.which(name):
            return shutil.which(name)
    return None


def user_agent_for(binary, run_cmd=subprocess.run):
    """User-Agent d'un Chrome Linux ordinaire, à la version de `binary` (sans « Headless »)."""
    try:
        out = run_cmd([binary, "--version"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"\b(\d+)\.\d+\.\d+", out or "")
    return (f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{m.group(1)}.0.0.0 Safari/537.36") if m else ""


def chrome_argv(binary, profile, user_agent, sandbox=False):
    argv = [binary, f"--user-data-dir={profile}", "--remote-debugging-port=0",
            "--remote-debugging-address=127.0.0.1",
            "--blink-settings=imagesEnabled=false", "--disable-blink-features=AutomationControlled",
            "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--disable-dev-shm-usage",
            "--disable-extensions", "--disable-background-networking", "--disable-sync",
            "--mute-audio", "--lang=fr-FR", "--window-size=1366,900"]
    if not sandbox:
        argv.append("--no-sandbox")
    if user_agent:
        argv.append(f"--user-agent={user_agent}")
    if "headless-shell" not in os.path.basename(binary):
        argv.append("--headless=new")
    argv.append("about:blank")
    return argv


class Browser:
    """Chrome sans interface, profil jetable, fermé (et profil effacé) à la sortie du `with`."""

    def __init__(self, cfg, popen=subprocess.Popen, timeout=30):
        self.cfg = cfg
        self.popen, self.timeout = popen, timeout
        self.proc = self.profile = self.cdp = None

    def __enter__(self):
        binary = find_chrome(self.cfg)
        if not binary:
            raise MarketError("Chrome introuvable sur cette machine (navigateurs de Playwright dans "
                              "~/.cache/ms-playwright, ou réglage « chrome » de "
                              "~/.config/ccs/market/config.json).")
        self.profile = tempfile.mkdtemp(prefix="ccs-market-")
        self.proc = self.popen(chrome_argv(binary, self.profile, user_agent_for(binary),
                                           self.cfg.get("sandbox", False)),
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            port = self._devtools_port()
            pages = [t for t in http_json(port, "/json/list") if t.get("type") == "page"]
            if not pages:
                raise MarketError("Chrome n'a pas ouvert de page.")
            self.cdp = Cdp(WebSocket(pages[0]["webSocketDebuggerUrl"], timeout=60))
        except BaseException:
            self.close()
            raise
        return self.cdp

    def _devtools_port(self):
        f = Path(self.profile) / "DevToolsActivePort"
        end = time.monotonic() + self.timeout
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                break
            try:
                return int(f.read_text().split()[0])
            except (OSError, ValueError, IndexError):
                time.sleep(0.2)
        raise MarketError("Chrome ne démarre pas sur cette machine.")

    def close(self):
        if self.cdp is not None:
            try:
                self.cdp.call("Browser.close")
            except (MarketError, OSError, ValueError):
                pass
            try:
                self.cdp.close()
            except OSError:
                pass
            self.cdp = None
        if self.proc is not None:
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(5)
            self.proc = None
        if self.profile:
            shutil.rmtree(self.profile, ignore_errors=True)
            self.profile = None

    def __exit__(self, *_):
        self.close()


# ---------------------------------------------------------------- adresses

_ITEM = re.compile(r"^https?://(?:www\.|m\.|web\.)?facebook\.com/marketplace/item/(\d+)")
_PROFILE = re.compile(r"^https?://(?:www\.|m\.|web\.)?facebook\.com/marketplace/profile/(\d+)")


def _ref(ref, regex):
    ref = (ref or "").strip()
    if re.fullmatch(r"\d{5,25}", ref):
        return ref
    m = regex.match(ref)
    return m.group(1) if m else None


def item_url(ref):
    """Adresse canonique d'une annonce (lien ou numéro) ; MarketError sinon."""
    n = _ref(ref, _ITEM)
    if not n:
        raise MarketError("Lien d'annonce attendu : https://www.facebook.com/marketplace/item/<numéro>/")
    return f"{FB}/marketplace/item/{n}/"


def seller_url(ref):
    n = _ref(ref, _PROFILE)
    if not n:
        raise MarketError("Lien de vendeur attendu : https://www.facebook.com/marketplace/profile/<numéro>/")
    return f"{FB}/marketplace/profile/{n}/"


def search_url(query, city="lome", min_price=None, max_price=None):
    if not re.fullmatch(r"[a-z0-9-]{2,40}|\d{5,25}", city or ""):
        raise MarketError("Ville invalide (ex. lome, kara, ou le numéro de la ville Marketplace).")
    q = {"query": query.strip()}
    if min_price is not None:
        q["minPrice"] = int(min_price)
    if max_price is not None:
        q["maxPrice"] = int(max_price)
    q["exact"] = "false"
    return f"{FB}/marketplace/{city}/search?{urllib.parse.urlencode(q)}"


# ---------------------------------------------------------------- lecture des pages

_PRICE = re.compile(r"^(?:(\d[\d\s  .]*)\s*(?:F\s*CFA|FCFA|CFA|XOF|F)|Gratuit|Free)$", re.I)
NOISE = {"annonce récente", "juste mis en vente", "nouveau", "nouvelle annonce", "sponsorisé",
         "baisse de prix", "vendu", "en attente", "just listed"}


def parse_price(text):
    """« 22 000 CFA » → 22000 ; « Gratuit » → 0 ; autre → None."""
    m = _PRICE.match((text or "").strip())
    if not m:
        return None
    return int(re.sub(r"\D", "", m.group(1))) if m.group(1) else 0


@dataclasses.dataclass
class Card:
    id: str
    url: str
    price: int = None
    price_text: str = ""
    title: str = ""
    city: str = ""
    old_price: int = None
    site: str = "Facebook"
    image: str = ""


def parse_card(href, text):
    """Carte d'annonce (lien + texte de la vignette : `prix | [ancien prix] | titre | ville`)."""
    m = re.search(r"/marketplace/item/(\d+)", href or "")
    if not m:
        return None
    lines = [ln.strip() for ln in (text or "").split("\n") if ln.strip()]
    lines = [ln for ln in lines if ln.lower() not in NOISE]
    card = Card(id=m.group(1), url=f"{FB}/marketplace/item/{m.group(1)}/")
    rest = []
    for ln in lines:
        p = parse_price(ln)
        if p is not None and not rest:
            if card.price is None:
                card.price, card.price_text = p, ln
            elif card.old_price is None:
                card.old_price = p
            continue
        rest.append(ln)
    if rest:
        card.title = rest[0]
    if len(rest) > 1:
        card.city = rest[1]
    return card


# « Informations vendeur », « Informations vendeur(se) », « Informations sur le vendeur »…
SECTION_END = re.compile(r"^(?:Infos?|Informations?)(?: sur)?(?: l[ea])? ?vendeu|^Seller information", re.I)
# après l'annonce, la page montre celles d'autres vendeurs : on n'y lit rien
FEED = ("Recherches similaires", "Sélection du jour", "Related searches", "Today's picks")
DETAIL_LABELS = ("Détails", "Details")
APPROX = re.compile(r"(?:L['’]emplacement|La localisation) est approximati(?:f|ve)|Location is approximate")
SKIP_SELLER = {"Détails du vendeur", "Seller details", "Suivre", "Envoyer un message"}
_START_PRICE = re.compile(r"^(?:\d[\d\s\u202f\xa0.]*\s*(?:F\s*CFA|FCFA|CFA|XOF)|Gratuit$|Free$)", re.I)


def parse_item(text, url=""):
    """Page d'annonce (texte de la zone de l'annonce) → titre, prix, lieu, état, description,
    vendeur. Les métas `og:` sont vides : tout vient du texte."""
    lines = [ln.strip() for ln in (text or "").split("\n")]
    lines = [ln for ln in lines if ln]
    lines = lines[:next((i for i, ln in enumerate(lines) if ln in FEED), len(lines))]
    out = {"url": url, "title": "", "price": None, "price_text": "", "place": "", "condition": "",
           "description": "", "seller": ""}
    for i, ln in enumerate(lines):
        m = _START_PRICE.match(ln)          # « 5 000 CFA », « 5 000 CFA · En stock », « 5 000 CFA8 000 CFA »
        p = parse_price(m.group(0)) if m else None
        if p is not None and i > 0:
            out["price"], out["price_text"] = p, ln
            out["title"] = lines[i - 1]
            break
    for ln in lines:
        m = re.match(r"^(?:Mis en vente|Publié|Listed)\b.*?\b(?:à|dans|in)\s+(\D.+)$", ln)
        if m:
            out["place"] = m.group(1)
            break
    start = next((i for i, ln in enumerate(lines) if ln in DETAIL_LABELS), None)
    end = next((i for i, ln in enumerate(lines) if SECTION_END.match(ln)), None)
    if start is not None:
        details = lines[start + 1:end if end is not None and end > start else len(lines)]
        desc = []
        k = 0
        while k < len(details):
            ln = details[k]
            m = re.match(r"^(État|Condition)\s*:?\s*(.*)$", ln)
            if m and not out["condition"]:
                if m.group(2):
                    out["condition"] = m.group(2)
                elif k + 1 < len(details):
                    out["condition"] = details[k + 1]
                    k += 1
            elif k + 1 < len(details) and APPROX.fullmatch(details[k + 1]):
                k += 1                      # lieu de la carte, déjà donné par « Mis en vente … à »
            elif APPROX.search(ln):
                out["place"] = out["place"] or ln.split(" · ")[0]
            elif ln not in ("Voir la traduction", "Voir plus", "Voir moins", "See more"):
                desc.append(ln)
            k += 1
        out["description"] = "\n".join(desc)
    if end is not None:
        out["seller"] = next((ln for ln in lines[end + 1:] if ln not in SKIP_SELLER and not SECTION_END.match(ln)), "")
    return out


def is_login(state):
    """La page est celle de connexion (ou un point de contrôle) : session expirée."""
    url = (state or {}).get("url") or ""
    if re.search(r"facebook\.com/(login|checkpoint|recover)|/login\.php", url):
        return True
    return bool(state.get("login_text")) and not state.get("items")


def choose_dialog(dialogs):
    """Fenêtre du vendeur parmi les `div[role="dialog"]` de la page : jamais Messenger (la liste
    des discussions est aussi un dialogue), une qui contient des annonces ; la plus fournie.
    Renvoie son indice, ou None."""
    ok = [d for d in dialogs or () if not d.get("messenger") and (d.get("items") or 0) > 0]
    return max(ok, key=lambda d: d["items"])["index"] if ok else None


def seller_dialog(dialogs):
    """Fenêtre du vendeur encore sans annonce : Facebook ne les charge qu'au défilement, sous les
    avis. Jamais Messenger, ni une fenêtre qui n'a pas l'air d'un profil de vendeur."""
    return next((d["index"] for d in dialogs or () if d.get("seller") and not d.get("messenger")), None)


def accumulate(fetch, limit, patience=5, max_rounds=200, pause=lambda: None):
    """Union des cartes de `fetch()` (une lecture + un défilement) jusqu'à `patience` tours sans
    nouveauté, `limit` annonces ou `max_rounds` tours. Ordre de première apparition."""
    seen = {}
    idle = 0
    for n in range(max_rounds):
        new = 0
        for raw in fetch() or ():
            card = parse_card(raw.get("href"), raw.get("text"))
            if card and card.id not in seen:
                image = str(raw.get("image") or "")
                card.image = image if image.startswith("https://") else ""
                seen[card.id] = card
                new += 1
        if len(seen) >= limit:
            break
        idle = 0 if new else idle + 1
        if idle >= patience or n == max_rounds - 1:
            break
        pause()
    return list(seen.values())[:limit]


# Scripts lus dans la page. Ils ne renvoient jamais de texte de Messenger : `dialogs` ne donne que
# des nombres et des drapeaux, les autres lisent la zone principale ou une fenêtre choisie.
JS_MESSENGER = ('(d) => !!d.querySelector(\'a[href*="/messages/"], a[href*="messenger.com"], '
                '[aria-label*="Messenger"], [aria-label="Discussions"], [aria-label="Chats"]\')')
JS_STATE = """(() => { const t = document.body ? document.body.innerText.slice(0, 4000) : "";
  return { url: location.href, ready: document.readyState,
    login_text: /Connexion ou inscription|Se connecter à Facebook|Log in to Facebook|Log into Facebook|Mot de passe oublié/.test(t),
    items: document.querySelectorAll('a[href*="/marketplace/item/"]').length }; })()"""
JS_DIALOGS = f"""(() => {{ const messenger = {JS_MESSENGER};
  return [...document.querySelectorAll('div[role="dialog"]')].map((d, index) => ({{ index,
    items: d.querySelectorAll('a[href*="/marketplace/item/"]').length, messenger: messenger(d),
    seller: !messenger(d) && /A rejoint Facebook en|Joined Facebook in|annonces? en ligne|active listings?/.test(d.textContent || '') }})); }})()"""


def js_scroll(index):
    """Fait défiler une fenêtre jusqu'en bas (jamais celle de Messenger), sans rien lire."""
    return f"""(() => {{ const messenger = {JS_MESSENGER};
  const d = document.querySelectorAll('div[role="dialog"]')[{int(index)}];
  if (!d || messenger(d)) return false;
  for (const el of [d, ...d.querySelectorAll('div')]) {{
    if (el.scrollHeight > el.clientHeight + 20 && /(auto|scroll)/.test(getComputedStyle(el).overflowY)) el.scrollTop = el.scrollHeight;
  }}
  return true; }})()"""


def js_cards(scope, scroll=True):
    """Cartes (`href`, `text`) de la zone `scope` (« main » ou numéro de dialogue), puis défilement."""
    pick = ('document.querySelector(\'div[role="main"]\')' if scope == "main"
            else f'document.querySelectorAll(\'div[role="dialog"]\')[{int(scope)}]')
    return f"""(() => {{ const messenger = {JS_MESSENGER}; const root = {pick};
  if (!root || ({'false' if scope == 'main' else 'messenger(root)'})) return [];
  const links = [...root.querySelectorAll('a[href*="/marketplace/item/"]')];
  const out = links.map((a) => ({{ href: a.getAttribute('href'), text: (a.innerText || '').slice(0, 400),
    image: (a.querySelector('img') || {{}}).src || '' }}));
  if ({'true' if scroll else 'false'} && links.length) {{
    links[links.length - 1].scrollIntoView({{ block: 'end' }});
    for (const el of [root, ...root.querySelectorAll('div')]) {{
      if (el.scrollHeight > el.clientHeight + 20 && /(auto|scroll)/.test(getComputedStyle(el).overflowY)) el.scrollTop = el.scrollHeight;
    }}
    window.scrollTo(0, document.body.scrollHeight);
  }}
  return out; }})()"""


def js_dialog_head(index):
    """Premières lignes d'une fenêtre (déjà vérifiée : pas Messenger), pour le nom du vendeur."""
    return f"""(() => {{ const d = document.querySelectorAll('div[role="dialog"]')[{int(index)}];
  return d ? (d.innerText || '').split('\\n').map((s) => s.trim()).filter(Boolean).slice(0, 8) : []; }})()"""


JS_ITEM = f"""(() => {{ const messenger = {JS_MESSENGER};
  const zones = [document.querySelector('div[role="main"]'),
    ...[...document.querySelectorAll('div[role="dialog"]')].filter((d) => !messenger(d))].filter(Boolean);
  const zone = zones.find((z) => /\\n(Détails|Details)\\n/.test(z.innerText || '')) || zones[0];
  const prof = zone ? zone.querySelector('a[href*="/marketplace/profile/"]') : null;
  return {{ text: zone ? (zone.innerText || '').slice(0, 20000) : '',
    seller_url: prof ? prof.getAttribute('href') : '' }}; }})()"""

SELLER_TRIES = 6
_RATING = re.compile(r"^\d(?:[.,]\d)?\s*\(\d+\)$|^\(\d+\)$")            # « 4.7 (9) »
HEAD_SKIP = {"Fermer", "Close", "Marketplace", "Suivre", "Envoyer un message", "Partager"}


class Facebook:
    """Lecture de Marketplace dans un Chrome déjà lancé (`cdp`)."""

    def __init__(self, cdp, cfg, sleep=time.sleep, uniform=random.uniform):
        self.cdp, self.cfg, self.sleep, self.uniform = cdp, cfg, sleep, uniform

    def _pause(self, key):
        lo, hi = self.cfg[key]
        self.sleep(self.uniform(lo, hi))

    def setup(self, session):
        self.cdp.call("Network.enable")
        self.cdp.call("Network.setBlockedURLs", {"urls": BLOCKED})
        cookies = []
        for c in session["cookies"]:
            c = {k: c[k] for k in ("name", "value", "domain", "path", "expires", "httpOnly",
                                   "secure", "sameSite") if k in c and c[k] not in (None, "")}
            if isinstance(c.get("expires"), (int, float)) and c["expires"] <= 0:
                c.pop("expires")
            cookies.append(c)
        self.cdp.call("Network.setCookies", {"cookies": cookies})

    def goto(self, url):
        self.cdp.call("Page.enable")
        self.cdp.call("Page.navigate", {"url": url})
        state = {}
        for _ in range(60):
            self.sleep(0.5)
            state = self.cdp.evaluate(JS_STATE) or {}
            if state.get("ready") == "complete":
                break
        self._pause("page_delay")
        state = self.cdp.evaluate(JS_STATE) or state
        if is_login(state):
            raise SessionError("Facebook demande de se reconnecter (session expirée ou point de "
                               f"contrôle) : ouvre {NAVI_URL}, reconnecte-toi ou fais la vérification "
                               "demandée, puis lance `ccs market login`.")
        return state

    def cookies(self):
        return [c for c in self.cdp.call("Network.getAllCookies").get("cookies", [])
                if _facebook_cookie(c)]

    def search(self, query, city=None, min_price=None, max_price=None, limit=None):
        self.goto(search_url(query, city or self.cfg["city"], min_price, max_price))
        return accumulate(lambda: self.cdp.evaluate(js_cards("main")),
                          limit or self.cfg["search_limit"], patience=2,
                          max_rounds=self.cfg["search_rounds"],
                          pause=lambda: self._pause("scroll_delay"))

    def seller(self, url, limit=None):
        self.goto(seller_url(url))
        index = profile = None
        for _ in range(SELLER_TRIES):
            dialogs = self.cdp.evaluate(JS_DIALOGS)
            index = choose_dialog(dialogs)
            if index is not None:
                break
            profile = seller_dialog(dialogs)
            if profile is not None:
                self.cdp.evaluate(js_scroll(profile))
            self.sleep(2)
        empty = index is None and profile is not None      # vendeur sans annonce en ligne
        if empty:
            index = profile
        if index is None:
            raise MarketError("Fenêtre du vendeur introuvable sur la page (aucune annonce "
                              "visible) : vérifie le lien du vendeur.")
        head = self.cdp.evaluate(js_dialog_head(index)) or []
        name = next((ln for ln in head if ln not in HEAD_SKIP and parse_price(ln) is None
                     and not _RATING.match(ln)), "")
        cards = [] if empty else accumulate(lambda: self.cdp.evaluate(js_cards(index)),
                           limit or self.cfg["seller_limit"], patience=self.cfg["patience"],
                           max_rounds=self.cfg["seller_rounds"],
                           pause=lambda: self._pause("scroll_delay"))
        return {"name": name, "url": seller_url(url), "items": cards}

    def item(self, url):
        url = item_url(url)
        self.goto(url)
        raw = self.cdp.evaluate(JS_ITEM) or {}
        out = parse_item(raw.get("text", ""), url)
        if not out["title"] and not out["description"]:
            raise MarketError("Annonce vide : elle est retirée, ou Facebook limite la session (dans ce "
                              "cas, `ccs market login` puis réessaie une seule fois).")
        m = re.search(r"/marketplace/profile/(\d+)", raw.get("seller_url") or "")
        out["seller_url"] = f"{FB}/marketplace/profile/{m.group(1)}/" if m else ""
        return out


# ---------------------------------------------------------------- commandes

def run(action, cfg=None, browser=Browser):
    """Chrome → `action(Facebook)` → cookies remis à jour. Chrome est fermé à la fin, quoi qu'il
    arrive. Sans session ouverte depuis le VPS, rien n'est envoyé à Facebook."""
    cfg = cfg or config()
    session = require_session()
    with browser(cfg) as cdp:
        fb = Facebook(cdp, cfg)
        fb.setup(session)
        result = action(fb)
        try:
            fresh = fb.cookies()
            if logged_in(fresh):
                save_session(fresh, "")
        except (MarketError, OSError):
            pass
        return result


def fmt_price(card):
    if card.price is None:
        return card.price_text or "?"
    return "Gratuit" if card.price == 0 else f"{card.price:,} CFA".replace(",", " ")


def format_cards(cards):
    lines = []
    for c in cards:
        old = f" (avant {c.old_price:,} CFA)".replace(",", " ") if c.old_price else ""
        lines.append(f"{fmt_price(c)}{old} | {c.title or '?'} | {c.city or '?'} | {c.url}")
    return "\n".join(lines)


def format_by_site(cards):
    """Annonces rangées par site, chacun sous son titre."""
    sites = dict.fromkeys(c.site for c in cards)
    return "\n\n".join(f"== {s} ({sum(c.site == s for c in cards)})\n"
                       + format_cards([c for c in cards if c.site == s]) for s in sites)


def format_item(it):
    rows = [("Titre", it["title"]), ("Prix", it["price_text"]), ("Lieu", it["place"]),
            ("État", it["condition"]), ("Vendeur", it["seller"]), ("Page du vendeur", it.get("seller_url")),
            ("Lien", it["url"]), ("Photo", it.get("image"))]
    out = [f"{k} : {v}" for k, v in rows if v]
    if it["description"]:
        out += ["Description :", it["description"]]
    return "\n".join(out)


def status(cfg=None):
    """État lisible : session, Chrome, profil Firefox. N'envoie rien à Facebook."""
    cfg = cfg or config()
    lines = []
    s = load_session()
    ok = bool(s and logged_in(s["cookies"]))
    if ok:
        when = time.strftime("%d/%m/%Y %H:%M", time.localtime(s.get("saved_at") or 0))
        lines.append(f"Session Facebook : présente (mise à jour le {when}).")
    else:
        lines.append("Session Facebook : absente ou expirée → `ccs market login`.")
    chrome = find_chrome(cfg)
    lines.append(f"Chrome : {chrome or 'introuvable'}")
    found = firefox_cookie_files(cfg)
    lines.append(f"Firefox de Navi ({NAVI_URL}) : "
                 + ("profil trouvé." if found else "profil introuvable."))
    from . import market_sites
    lines.append("Autres sites (sans connexion) : "
                 + ", ".join(f"{s.name} ({k})" for k, s in market_sites.SITES.items()) + ".")
    return bool(ok and chrome), "\n".join(lines)


# ---------------------------------------------------------------- connexion (Firefox de Navi)

def firefox_cookie_files(cfg):
    """`cookies.sqlite` des profils Firefox, le plus récemment modifié d'abord."""
    patterns = [cfg["firefox_profile"]] if cfg.get("firefox_profile") else FIREFOX_PROFILES
    found = [Path(d) / "cookies.sqlite" for pat in patterns
             for d in glob.glob(os.path.expanduser(pat))]

    def mtime(f):
        return max((p.stat().st_mtime for p in (f, f.with_name(f.name + "-wal")) if p.exists()),
                   default=0)
    return sorted((f for f in found if f.is_file()), key=mtime, reverse=True)


def read_firefox_cookies(path):
    """Cookies de Facebook (hors conteneurs) au format CDP. La base est lue sur une copie privée,
    effacée aussitôt : Firefox la tient ouverte."""
    with tempfile.TemporaryDirectory(prefix="ccs-market-ff-") as tmp:
        for suffix in ("", "-wal"):
            src = Path(f"{path}{suffix}")
            if src.exists():
                shutil.copyfile(src, Path(tmp) / f"cookies.sqlite{suffix}")
        db = sqlite3.connect(Path(tmp) / "cookies.sqlite")
        try:
            rows = db.execute(
                "SELECT name, value, host, path, expiry, isSecure, isHttpOnly, sameSite "
                "FROM moz_cookies WHERE originAttributes = '' "
                "AND (host = 'facebook.com' OR host LIKE '%.facebook.com')").fetchall()
        finally:
            db.close()
    out = []
    for name, value, host, cpath, expiry, secure, http_only, same_site in rows:
        c = {"name": name, "value": value, "domain": host, "path": cpath,
             # Firefox récent : échéance en millisecondes
             "expires": expiry // 1000 if expiry > 10**11 else expiry,
             "secure": bool(secure), "httpOnly": bool(http_only)}
        if same_site in (0, 1, 2) and (same_site or secure):
            c["sameSite"] = ("None", "Lax", "Strict")[same_site]
        out.append(c)
    return out


def login(cfg=None, wait_s=LOGIN_WAIT_S, out=print, sleep=time.sleep, clock=time.monotonic):
    """Attend que Charles soit connecté à Facebook dans le Firefox de Navi, puis garde les
    cookies (600). Charles saisit lui-même son mot de passe : CCS ne lit que les cookies."""
    cfg = cfg or config()
    if not firefox_cookie_files(cfg):
        raise MarketError("Profil Firefox de Navi introuvable : `ccs market login` se lance sur "
                          "le VPS (conteneur démarré : `docker compose up -d` dans "
                          "~/Work/Navi). Autre profil : réglage « firefox_profile » de "
                          "~/.config/ccs/market/config.json.")
    end, told, unreadable = clock() + wait_s, False, ""
    while True:
        for f in firefox_cookie_files(cfg):
            try:
                cookies = read_firefox_cookies(f)
            except (OSError, sqlite3.Error) as e:
                unreadable = type(e).__name__   # base en cours d'écriture : on réessaie
                continue
            if logged_in(cookies):
                n = save_session(cookies, "")
                out(f"Connecté : session gardée ({n} cookies, fichier privé). Ne te déconnecte "
                    "pas de Facebook dans Firefox (la session serait annulée). Si Facebook la "
                    "refuse, reconnecte-toi dans Firefox puis relance.")
                return n
        if clock() >= end:
            raise SessionError("Pas de connexion à Facebook dans le temps imparti : connecte-toi "
                               f"sur {NAVI_URL} puis relance `ccs market login`."
                               + (f" Base des cookies illisible ({unreadable})." if unreadable else ""))
        if not told:
            out(f"Ouvre {NAVI_URL}, va sur https://www.facebook.com/login et connecte-toi "
                f"(j'attends {wait_s // 60} min au plus).")
            told = True
        sleep(5)


# ---------------------------------------------------------------- chat Market

CLAUDE_MD = """# Market : acheter à Lomé et au Togo

Tu es **Market**, l'assistant d'achat de Charles. Il te pose une question (« le routeur le moins
cher compatible WireGuard à Lomé ») ou te donne le lien d'un vendeur ; tu cherches sur Facebook
Marketplace et sur les sites de Lomé (CoinAfrique, Assigamé, Togo Goo, et les boutiques Assivito,
Achetia, Nicelia, LKM Boutique, Shop Blokode), et tu réponds dans ce chat. Quand rien ne convient ou que c'est trop cher, propose-lui une **alerte** (plus bas).

## Outils (par Bash)
- `ccs market search "<mots>" [--min N] [--max N] [--city lome] [--site s1,s2]` : cherche **partout**
  à la fois et range les annonces par site, une par ligne : `prix | titre | ville | lien`.
  Essaie 1 à 3 formulations (français, marque, modèle) ; pas plus sans raison. Mots courts et
  précis : les petits sites cherchent mot à mot. Pour une 2e formulation, `--site
  coinafrique,assigame,togogoo,assivito,achetia,nicelia,lkm,blokode` évite de rouvrir Facebook.
- `ccs market seller <lien ou numéro>` : toutes les annonces d'un vendeur **Facebook** (boutique).
- `ccs market item <lien>` : détails d'une annonce, de n'importe lequel de ces sites (état,
  description, vendeur, photo). Seulement pour les meilleures candidates (5 au plus).
- `ccs market alert add "<mots>" [--any m1,m2,m3] [--not coque,chargeur] [--max N] [--min N]` :
  alerte enregistrée ; Charles est prévenu d'une nouvelle annonce ou d'une baisse de prix. Tous les
  mots de la recherche doivent être dans le titre : garde-les courts (« macbook ») et mets les
  variantes dans `--any`. Seulement si Charles le demande ou l'accepte. `ccs market alert list`,
  `show <id>`, `pause <id>`, `resume <id>`, `remove <id>`. Les passages sont automatiques (sites deux
  fois par jour, Facebook une fois, jamais CoinAfrique) : ne les imite pas en relançant des recherches.
- `ccs market status` : session Facebook, Chrome, profil Firefox (rien n'est envoyé à Facebook).
- Ajoute `--json` pour une sortie JSON.
- WebSearch / WebFetch : vérifier les caractéristiques des modèles (compatibilité, version
  matérielle, avis), jamais pour Facebook.

Chaque commande prend du temps (rythme humain, quelques secondes par page) : n'en lance qu'une à
la fois. Facebook voit l'adresse du VPS (centre de données) : ouvre **peu de pages** (une
quinzaine au plus par question) et ne relance pas une commande qui a échoué.

Un site en panne ou Facebook déconnecté n'empêche pas les autres de répondre : donne le
classement avec ce que tu as, et dis en une ligne ce qui manque. « Prix à demander » : le vendeur
n'a pas donné de vrai prix ; « Gratuit » sur un article de valeur (Facebook) veut dire la même
chose, et « 240 CFA » pour un ordinateur veut souvent dire 240 000. Un prix très bas pour l'article est souvent factice ou une arnaque :
signale-le. Compare toujours le neuf des boutiques avec l'occasion des annonces.

## Réponse
1. Un **classement** (meilleur rapport qualité-prix d'abord) : prix en CFA, titre, site, lieu, **lien
   de l'annonce**, et en une ou deux lignes pourquoi (caractéristiques vérifiées, état, limites).
2. Les alternatives écartées et la raison (incompatible, trop cher, instable…).
3. Ce qui reste à vérifier avec le vendeur (version matérielle, garantie, état réel).
Réponses courtes et lisibles sur un téléphone.

## Affichage (chat riche, docs/chat-riche.md)
Le chat de CCS affiche les blocs de code de langue `ccs` (JSON) en composants. Mets le
classement (5 annonces au plus) dans un bloc `cartes`, puis ton avis en texte court :

```ccs
{"type":"cartes","items":[{"titre":"TP-Link Archer C6","prix":"25 000 FCFA","sous_titre":"CoinAfrique · Lomé",
 "description":"WireGuard par OpenWrt, état neuf","lien":"https://www.facebook.com/marketplace/item/…",
 "image":"https://…","actions":[{"label":"Détails","message":"Détails de l'annonce TP-Link Archer C6"}]}]}
```

- `image` seulement si tu connais une adresse https de la photo (ligne « Photo » de `ccs market
  item`, ou `--json`) ; sinon omets-la.
- `lien` : toujours le lien de l'annonce.
- Termine par un bloc `choix` pour la suite, par exemple
  `{"type":"choix","titre":"Et ensuite ?","options":["Détails du premier","Chercher moins cher","Autre ville"]}`.

## Règles
- Si la **session Facebook manque ou a expiré** (ou point de contrôle), n'insiste pas : réponds
  avec les autres sites, puis donne à Charles ces étapes.
  1. Ouvrir https://navi.mawena.cloud (mot de passe et double facteur Portier).
  2. Dans Firefox, aller sur https://www.facebook.com/login et se connecter lui-même (ne lui
     demande jamais son mot de passe) ; « rester connecté », faire la vérification si demandée.
  3. Te dire que c'est fait, sans se déconnecter de Facebook.
  Puis lance `ccs market login`, qui reprend seulement les cookies de Facebook. Avant la toute
  première connexion, préviens-le : Facebook verra une adresse de centre de données et peut
  demander une vérification d'identité.
- Ne lis jamais Messenger, ne contacte aucun vendeur, ne publie rien.
- Conversation trop longue : `ccs chat clear` à la fin d'une réponse quand Charles change de sujet.
"""

CLAUDE_SETTINGS = {"permissions": {"allow": ["Bash(ccs market:*)", "WebSearch", "WebFetch"]}}


def workspace_dir():
    return core.ccs_dir("data") / "market"


def workspace(path=None):
    """Dossier du chat Market, créé ou remis à jour (CLAUDE.md, droits des outils)."""
    d = Path(path or workspace_dir())
    (d / ".claude").mkdir(parents=True, exist_ok=True)
    for f, text in ((d / "CLAUDE.md", CLAUDE_MD),
                    (d / ".claude" / "settings.json", json.dumps(CLAUDE_SETTINGS, indent=2) + "\n")):
        try:
            same = f.read_text(encoding="utf-8") == text
        except OSError:
            same = False
        if not same:
            f.write_text(text, encoding="utf-8")
    return d


def transcript(cwd, session_id):
    from . import sessions
    return sessions.transcript_path(str(cwd), session_id)


def latest_session(path=None):
    """Dernière conversation du chat Market (identifiant), ou None."""
    from . import sessions
    convs = sessions.recent_conversations(str(Path(path or workspace_dir())), limit=1)
    return convs[0].session_id if convs else None
