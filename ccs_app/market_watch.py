"""Alertes du Market : recherches enregistrées, relancées à rythme très bas, qui préviennent d'une
nouvelle annonce ou d'une baisse de prix. Et comparaison des annonces (doublons regroupés).

Décision de Charles (25/12/2026) : Facebook compris, à rythme très bas ; CoinAfrique jamais (son
robots.txt refuse les robots : il reste réservé aux questions posées dans le chat).

- sites de Lomé : deux passages par jour, dans la journée ;
- Facebook : un passage par jour au plus, à une heure qui varie, toutes les alertes dans le même
  Chrome avec de longues pauses, `FB_MAX` recherches au plus ;
- session Facebook expirée ou contrôlée : Facebook est mis en pause jusqu'à la prochaine
  `ccs market login`, sans aucun nouvel essai entre-temps.

Le premier passage sert de point de départ : il remplit la liste sans notifier. Aucun vendeur n'est
jamais contacté.
"""

import dataclasses
import fcntl
import hashlib
import logging
import random
import re
import time
import uuid
from contextlib import contextmanager
from datetime import datetime

from . import core, market, market_sites as sites

log = logging.getLogger("ccs.market_watch")

FACEBOOK = sites.FACEBOOK
SHOPS = tuple(k for k in sites.SITES if k != "coinafrique")
ALLOWED = (FACEBOOK, *SHOPS)
MAX_ALERTS = 12
FB_MAX = 5                       # recherches Facebook par passage, donc par jour
SHOPS_EVERY_S = 11 * 3600
FB_EVERY_S = 22 * 3600
RETRY_S = 3 * 3600               # après une panne passagère d'un site
SHOPS_HOURS = (7, 22)
FB_HOURS = (9, 20)
FB_GAP_S = (40.0, 90.0)          # pause entre deux recherches Facebook
DROP = 0.97                      # baisse signalée à partir de 3 %
SUSPECT = 0.15                   # sous 15 % du prix maximum : sans doute factice
SEEN_DAYS = 60
MAX_HITS = 60
NEW, LOWER = "nouveau", "baisse"


class WatchError(market.MarketError):
    pass


def path():
    return core.ccs_dir("data") / "market-alertes.json"


@contextmanager
def _locked(name="verrou", block=True):
    """Un seul écrivain à la fois (pont, chat Market et terminal partagent le fichier)."""
    p = path().with_name(f"market-alertes.{name}")
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(p, "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True


def load():
    d = core.load_json(path())
    alerts = d.get("alerts")
    return {"alerts": [a for a in alerts if isinstance(a, dict) and a.get("id")] if isinstance(alerts, list) else [],
            "facebook_paused": d.get("facebook_paused") or None}


def _update(fn):
    with _locked():
        d = load()
        out = fn(d)
        core.atomic_write_json(path(), d)
        return out


# ---------------------------------------------------------------- gestion

def _terms(value):
    if isinstance(value, str):
        value = value.split(",")
    return [str(v).strip()[:40] for v in value or [] if str(v).strip()][:12]


def parse_sites(value):
    keys = _terms(value) or list(ALLOWED)
    if "coinafrique" in keys:
        raise WatchError("CoinAfrique refuse les robots : pas d'alerte dessus, demande-le plutôt dans le chat.")
    bad = [k for k in keys if k not in ALLOWED]
    if bad:
        raise WatchError(f"Site inconnu : {', '.join(bad)}. Sites : {', '.join(ALLOWED)}.")
    return list(dict.fromkeys(keys))


def _price(value, name):
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not str(value).strip().isdigit() or not 0 < int(value) < 10**10:
        raise WatchError(f"Prix {name} invalide.")
    return int(value)


def add(query, any_of=(), none_of=(), min_price=None, max_price=None, site_keys=None, now=None):
    query = " ".join(str(query or "").split())[:100]
    if not sites.words(query):
        raise WatchError("Donne au moins un mot à chercher.")
    a = {"id": uuid.uuid4().hex[:8], "query": query, "any": _terms(any_of), "none": _terms(none_of),
         "min": _price(min_price, "minimum"), "max": _price(max_price, "maximum"), "sites": parse_sites(site_keys),
         "active": True, "created": now or time.time(), "last": {}, "ready": {}, "errors": {}, "seen": {}, "hits": []}
    if a["min"] and a["max"] and a["min"] > a["max"]:
        raise WatchError("Le prix minimum dépasse le maximum.")

    def work(d):
        if len(d["alerts"]) >= MAX_ALERTS:
            raise WatchError(f"{MAX_ALERTS} alertes au plus : supprimes-en une.")
        if FACEBOOK in a["sites"] and sum(FACEBOOK in x["sites"] for x in d["alerts"]) >= FB_MAX:
            raise WatchError(f"{FB_MAX} alertes au plus sur Facebook (rythme très bas) : choisis les autres sites.")
        d["alerts"].append(a)
        return a
    return _update(work)


def _find(d, alert_id):
    a = next((x for x in d["alerts"] if x["id"] == alert_id), None)
    if a is None:
        raise WatchError("Alerte introuvable.")
    return a


def remove(alert_id):
    _update(lambda d: d["alerts"].remove(_find(d, alert_id)))


def set_active(alert_id, active):
    def work(d):
        a = _find(d, alert_id)
        a["active"] = bool(active)
        return a
    return _update(work)


def public(a):
    """Alerte pour l'écran : sans la mémoire des annonces déjà vues."""
    return {**{k: v for k, v in a.items() if k != "seen"}, "known": len(a.get("seen") or {})}


def overview():
    d = load()
    return {"alerts": [public(a) for a in d["alerts"]], "facebook_paused": bool(d["facebook_paused"]),
            "sites": list(ALLOWED)}


# ---------------------------------------------------------------- tri des annonces

def _has(term, have):
    """Un critère peut avoir plusieurs mots (« 16 go », « m1 pro ») : tous présents."""
    return all(w in have for w in sites.words(term))


def matches(a, card):
    """Annonce qui répond vraiment à l'alerte (Facebook ajoute beaucoup de résultats « proches »)."""
    if sites.score(a["query"], card.title) < 1:
        return False
    found = sites.words(card.title)
    have = set(found) | {x + y for x, y in zip(found, found[1:])}
    if a["any"] and not any(_has(t, have) for t in a["any"]):
        return False
    if any(_has(t, have) for t in a["none"]):
        return False
    p = real_price(card)
    return p is None or not ((a["min"] and p < a["min"] and not suspect(a, p)) or (a["max"] and p > a["max"]))


def real_price(card):
    """Prix annoncé, ou None (« Gratuit », 1 CFA : prix à demander). « 350 » sur Facebook veut
    dire 350 000 : les vendeurs de Lomé comptent en milliers (voir `guessed`)."""
    if not card.price or card.price < 100:
        return None
    return card.price * 1000 if guessed(card) else card.price


def guessed(card):
    """Prix sans doute écrit en milliers : à vérifier, signalé comme tel."""
    return card.site == "Facebook" and 100 <= (card.price or 0) < 1000


def suspect(a, price):
    return bool(price and a["max"] and price < a["max"] * SUSPECT)


def _signature(card):
    """Même annonce republiée sous un autre lien : même site, mêmes mots, même prix."""
    text = f"{card.site}|{' '.join(sorted(set(sites.words(card.title))))}|{real_price(card)}"
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def absorb(a, cards, group, now):
    """Range les annonces lues ; renvoie les trouvailles à signaler (aucune au premier passage)."""
    first = not a["ready"].get(group)
    signatures = {s.get("sig") for s in a["seen"].values()}
    hits = []
    for c in cards:
        if not matches(a, c):
            continue
        price, sig = real_price(c), _signature(c)
        old = a["seen"].get(c.url)
        kind = None
        if old is None:
            kind = None if first or sig in signatures else NEW
        elif price and old.get("price") and price <= old["price"] * DROP and not suspect(a, price):
            kind = LOWER
        signatures.add(sig)
        a["seen"][c.url] = {"price": price or (old or {}).get("price"), "last": now, "sig": sig}
        if kind or (first and old is None):
            hits.append({"kind": kind or "", "at": now, "url": c.url, "title": c.title, "price": price,
                         "old": (old or {}).get("price") if kind == LOWER else None, "site": c.site, "city": c.city,
                         "image": c.image, "suspect": guessed(c) or suspect(a, price)})
    a["ready"][group] = True
    a["seen"] = {u: s for u, s in a["seen"].items() if now - s["last"] < SEEN_DAYS * 86400}
    urls = {h["url"] for h in hits}
    a["hits"] = (sorted(hits, key=lambda h: (not h["kind"], h["price"] is None, h["price"] or 0))
                 + [h for h in a["hits"] if h["url"] not in urls])[:MAX_HITS]
    return [h for h in hits if h["kind"]]


# ---------------------------------------------------------------- passages

def _hour_ok(now, hours):
    return hours[0] <= datetime.fromtimestamp(now).hour < hours[1]


def _fb_start(now):
    """Heure du passage Facebook, différente chaque jour (stable dans la journée)."""
    day = datetime.fromtimestamp(now).date().isoformat()
    span = (FB_HOURS[1] - FB_HOURS[0] - 1) * 60
    return FB_HOURS[0] * 60 + int(hashlib.sha1(day.encode()).hexdigest(), 16) % span


def _session_stamp():
    try:
        return market.session_path().stat().st_mtime
    except OSError:
        return 0


def due(d, now):
    """(alertes à passer sur les sites, alertes à passer sur Facebook)."""
    active = [a for a in d["alerts"] if a["active"]]

    def late(a, group, every):
        return now - a["last"].get(group, 0) >= (RETRY_S if a["errors"].get(group) else every)
    shops = [a for a in active if any(k != FACEBOOK for k in a["sites"]) and late(a, "shops", SHOPS_EVERY_S)
             and (_hour_ok(now, SHOPS_HOURS) or not a["ready"].get("shops"))]
    fb = []
    t = datetime.fromtimestamp(now)
    paused = d["facebook_paused"] and d["facebook_paused"] >= _session_stamp()
    if not paused and _hour_ok(now, FB_HOURS) and t.hour * 60 + t.minute >= _fb_start(now):
        # un seul passage par jour pour toutes les alertes, même après une erreur ou un ajout
        latest = max((a["last"].get(FACEBOOK, 0) for a in d["alerts"]), default=0)
        if now - latest >= FB_EVERY_S or datetime.fromtimestamp(latest).date() != t.date():
            fb = [a for a in active if FACEBOOK in a["sites"]][:FB_MAX]
    return shops, fb


def _store(alert_id, group, now, cards, error=""):
    """Enregistre un passage ; l'alerte a pu être supprimée ou changée entre-temps."""
    def work(d):
        a = next((x for x in d["alerts"] if x["id"] == alert_id), None)
        if a is None:
            return []
        a["last"][group] = now
        a["errors"].pop(group, None)
        if error:
            a["errors"][group] = error[:300]
        return [] if cards is None else absorb(a, cards, group, now)
    return _update(work)


def run_shops(alerts, now, search=None):
    out = []
    for a in alerts:
        keys = [k for k in a["sites"] if k in SHOPS]          # jamais CoinAfrique, quoi que dise le fichier
        cards, errors = (search or sites.search_all)(keys, a["query"], a["min"], a["max"], 40)
        text = " ; ".join(f"{n} : {t}" for n, t in errors.items())
        # tout en panne : on garde la liste ; un site en panne n'efface pas les autres
        found = _store(a["id"], "shops", now, None if len(errors) == len(keys) else cards, text)
        if found:
            out.append((a, found))
    return out


def run_facebook(alerts, now, run=None, sleep=time.sleep, uniform=random.uniform):
    out, done = [], set()
    cfg = {**market.config(), "search_rounds": 2, "search_limit": 40}

    def work(fb):
        for i, a in enumerate(alerts):
            if i:
                sleep(uniform(*FB_GAP_S))
            try:
                cards = fb.search(a["query"], None, a["min"], a["max"])
            except market.SessionError:
                raise
            except market.MarketError as e:
                cards, text = None, str(e)
            else:
                text = ""
            found = _store(a["id"], FACEBOOK, now, cards, text)
            done.add(a["id"])
            if found:
                out.append((a, found))
    if not alerts:
        return out, ""
    problem = ""
    try:
        (run or market.run)(work, cfg)
    except market.SessionError as e:
        problem = str(e)
        _update(lambda d: d.update(facebook_paused=now))
    except (market.MarketError, OSError, ValueError) as e:
        problem = str(e)
    else:
        _update(lambda d: d.update(facebook_paused=None))
    for a in alerts:
        if a["id"] not in done:
            _store(a["id"], FACEBOOK, now, None, problem or "Passage interrompu.")
    return out, problem


def tick(now=None, search=None, run=None, sleep=time.sleep, notify=None):
    """Un passage si l'heure est venue. Renvoie les trouvailles [(alerte, [trouvaille])]."""
    now = now or time.time()
    if not path().exists():
        return []
    with _locked("passage", block=False) as mine:
        if not mine:
            return []
        d = load()
        shops, fb = due(d, now)
        if not shops and not fb:
            return []
        found = run_shops(shops, now, search)
        more, problem = run_facebook(fb, now, run, sleep)
        found += more
        paused = bool(load()["facebook_paused"])
        for title, body, link in messages(found, problem if paused and not d["facebook_paused"] else ""):
            (notify or send)(title, body, link)
        return found


def first_pass(alert_id, now=None, search=None):
    """Juste après la création : lit les sites de Lomé (Facebook attend son passage du jour)."""
    d = load()
    run_shops([a for a in d["alerts"] if a["id"] == alert_id and any(k in SHOPS for k in a["sites"])],
              now or time.time(), search)
    return public(_find(load(), alert_id))


# ---------------------------------------------------------------- notifications

PAGE = "https://ccs.mawena.cloud/#/market"


def money(n):
    return "prix à demander" if n is None else f"{n:,} F".replace(",", " ")


def line(h):
    text = f"{h['title'][:80]} : {money(h['price'])}"
    if h["old"]:
        text += f" (avant {money(h['old'])})"
    if h["suspect"]:
        text += ", prix à vérifier"
    return f"{text} · {h['site']}"


def messages(found, problem=""):
    """[(titre, texte, lien)] : un message par alerte, pas un par annonce."""
    out = []
    for a, hits in found:
        new = sum(h["kind"] == NEW for h in hits)
        low = len(hits) - new
        what = " et ".join(t for t in (f"{new} nouvelle{'s' * (new > 1)} annonce{'s' * (new > 1)}" if new else "",
                                       f"{low} baisse{'s' * (low > 1)} de prix" if low else "") if t)
        hits = sorted(hits, key=lambda h: (h["suspect"], h["price"] is None, h["price"] or 0))
        body = "\n".join(line(h) + f"\n{h['url']}" for h in hits[:8])
        if len(hits) > 8:
            body += f"\n… et {len(hits) - 8} de plus."
        out.append((f"{a['query']} : {what}", body, hits[0]["url"] if len(hits) == 1 else PAGE))
    if problem:
        out.append(("Alertes Market : Facebook en pause", problem + "\nLes autres sites continuent.", PAGE))
    return out


def send(title, body, link, settings=None):
    """Sur le téléphone par ntfy s'il est réglé, sinon par courriel (boîte de Charles)."""
    from . import morning_report, phone
    from .settings import load_settings
    s = settings if settings is not None else load_settings()
    title = re.sub(r"\s+", " ", title)[:120]
    if phone.ready(s):
        ok, _why = phone.deliver(phone.config(s), phone.Message("market", title, body[:1500], 4, ("shopping_cart",)),
                                 click=link)
        if ok:
            return "ntfy"
    cfg = s.get("morning_report") if isinstance(s.get("morning_report"), dict) else {}
    try:
        morning_report.send_mail(title, f"{body}\n\nToutes les alertes : {PAGE}\n",
                                 cfg.get("to") or morning_report.DEFAULT_TO,
                                 cfg.get("from") or morning_report.DEFAULT_FROM)
        return "mail"
    except morning_report.SendError as e:
        log.warning("alerte Market non envoyée : %s", e)
        return ""


# ---------------------------------------------------------------- comparateur

CONDITIONS = (("cassé", r"cass[eé]|fissur|hs\b|panne|pi[eè]ces?\b"), ("neuf", r"\bneufs?\b|neuve|scell|jamais (?:utilis|servi)"),
              ("occasion", r"occasion|venant|d['’ ]europe|quasi|comme neuf|bon [eé]tat|propre"))


def condition(title):
    """État deviné d'après le titre (« » si rien ne le dit) : le détail de l'annonce tranche."""
    text = (title or "").lower()
    if re.search(r"comme neuf|quasi neuf|presque neuf", text):
        return "occasion"
    return next((name for name, rx in CONDITIONS if re.search(rx, text)), "")


def compare(cards):
    """Annonces regroupées par article : même titre à peu de chose près et prix proche (5 %), même
    sur des sites différents. Moins cher d'abord ; prix à demander à la fin."""
    groups = []
    for c in cards:
        words, price = set(sites.words(c.title)), real_price(c)
        offer = {**dataclasses.asdict(c), "price": price, "condition": condition(c.title),
                 "suspect": guessed(c)}
        for g in groups:
            union = g["words"] | words
            near = price == g["price"] or (price and g["price"] and abs(price - g["price"]) <= 0.05 * max(price, g["price"]))
            if union and len(g["words"] & words) / len(union) >= 0.8 and near and digits(words) == digits(g["words"]):
                g["offers"].append(offer)
                break
        else:
            groups.append({"words": words, "price": price, "offers": [offer]})
    out = []
    for g in groups:
        offers = sorted(g["offers"], key=lambda o: (o["price"] is None, o["price"] or 0))
        best = offers[0]
        out.append({**best, "image": best["image"] or next((o["image"] for o in offers if o["image"]), ""),
                    "condition": best["condition"] or next((o["condition"] for o in offers if o["condition"]), ""),
                    "others": offers[1:]})
    out.sort(key=lambda o: (o["price"] is None, o["price"] or 0))
    return out


def digits(words):
    """Mots avec un chiffre : « m1 » et « m2 », « 8go » et « 16go » ne sont jamais le même article."""
    return {w for w in words if any(c.isdigit() for c in w)}
