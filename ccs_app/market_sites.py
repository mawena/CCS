"""Market : les autres sites d'annonces et boutiques en ligne de Lomé (phase 124).

`ccs market search` interroge, en plus de Facebook Marketplace (`market.py`), des sites publics
qui se lisent sans compte ni navigateur. Chaque site est une petite classe : `search` donne des
`Card` (comme Facebook), `item` les détails d'une annonce. Ajouter un site = une classe dans `SITES`.

Règles : une ou deux pages par site et par question, nom de client honnête (`USER_AGENT`), aucun
compte, aucun contact avec un vendeur. Un site qui bloque les robots (Togo Papel, Loozap, Jumia,
Afribaba) n'est pas interrogé : on ne contourne rien.

Un site en panne n'empêche jamais les autres de répondre (`search_all`).
"""

import concurrent.futures
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from .market import Card, MarketError

USER_AGENT = "Mozilla/5.0 (compatible; CCS-Market)"
TIMEOUT_S = 20
MAX_BYTES = 4_000_000
FACEBOOK = "facebook"
ENOUGH = 8              # assez d'annonces avec tous les mots : les réponses partielles sont écartées
STOPWORDS = {"a", "au", "aux", "avec", "de", "des", "du", "en", "et", "la", "le", "les", "lome", "l", "d",
             "ou", "par", "pas", "cher", "pour", "sans", "sur", "togo", "un", "une"}


# ---------------------------------------------------------------- outils

class _SameSite(urllib.request.HTTPRedirectHandler):
    """Une redirection ne sort jamais du site demandé (ni de https)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if new.scheme != "https" or new.hostname != old.hostname:
            raise MarketError(f"redirection refusée vers {new.hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    """Texte d'une page publique (https)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9"})
    try:
        with urllib.request.build_opener(_SameSite).open(req, timeout=TIMEOUT_S) as r:
            return r.read(MAX_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise MarketError(f"réponse {e.code}") from None
    except (OSError, ValueError) as e:
        raise MarketError(f"injoignable ({type(e).__name__})") from None


def fetch_json(url, get):
    try:
        return json.loads(get(url))
    except ValueError:
        raise MarketError("réponse illisible") from None


def plain(fragment):
    """Texte d'un bout de HTML."""
    text = re.sub(r"<(?:br|/p|/li|/div)\b[^>]*>", "\n", str(fragment or ""), flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    lines = (re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def amount(text):
    """« 12 500 CFA », « 75,000CFA », « 350000.00 » ou 95000 → entier ; prix factice (0, 1, 10 :
    « à débattre ») ou absent → None."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        value = int(text)
    else:
        digits = re.sub(r"[.,]\d{2}$", "", re.sub(r"[^\d.,]", "", plain(text)))
        value = int(re.sub(r"\D", "", digits) or 0)
    return value if value >= 100 else None


def words(text):
    """Mots utiles, sans accent ni pluriel : « Écrans de téléphones » → [ecran, telephone]."""
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    out = []
    for w in re.findall(r"[a-z0-9]+", text):
        if w not in STOPWORDS:
            out.append(w[:-1] if len(w) > 3 and w[-1] in "sx" else w)
    return out


def score(query, text):
    """Part des mots cherchés présents dans le texte (0 à 1)."""
    wanted = set(words(query))
    if not wanted:
        return 1.0
    found = words(text)
    have = set(found) | {a + b for a, b in zip(found, found[1:])}          # « play station » = playstation
    return sum(w in have or (len(w) > 4 and any(h.startswith(w) for h in found)) for w in wanted) / len(wanted)


def select(cards, query, min_price=None, max_price=None, limit=None):
    """Annonces qui répondent à la question, les plus proches d'abord. Sans prix connu, une
    annonce reste (prix à demander) ; hors des bornes, elle part."""
    seen, kept = set(), []
    for c in cards:
        s = score(query, c.title)
        if c.url in seen or s < 0.5:
            continue
        if c.price is not None and ((min_price and c.price < min_price) or (max_price and c.price > max_price)):
            continue
        seen.add(c.url)
        kept.append((s, c))
    if sum(s == 1 for s, _c in kept) >= ENOUGH:
        kept = [x for x in kept if x[0] == 1]
    kept.sort(key=lambda x: (-x[0], x[1].price is None))
    return [c for _s, c in kept][:limit or None]


def products(page):
    """Fiches `Product` (schema.org) d'une page."""
    out = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("@type") == "Product":
                out.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            walk(json.loads(raw))
        except ValueError:
            continue
    return out


def details(url, title="", price=None, place="", condition="", description="", seller="", image=""):
    """Même forme que `market.parse_item`, plus la photo."""
    shown = f"{price:,} CFA".replace(",", " ") if price else "à demander"
    image = urllib.parse.quote(image, safe=":/?&=%,+~@!;()")          # « TV 600.webp » : espace dans le lien
    return {"url": url, "title": title, "price": price, "price_text": shown, "place": place,
            "condition": condition, "description": description, "seller": seller, "seller_url": "",
            "image": image}


# ---------------------------------------------------------------- sites

class Site:
    key = name = host = kind = ""
    city = "Lomé"                       # lieu quand le site ne le précise pas

    def __init__(self, get=fetch, sleep=time.sleep):
        self.get, self.sleep = get, sleep

    @property
    def base(self):
        return f"https://{self.host}"

    def card(self, url, title, price, city="", image="", old_price=None):
        url = urllib.parse.urljoin(self.base + "/", url)
        price = amount(price)
        old = amount(old_price)
        return Card(id=url, url=url, price=price, price_text="" if price else "Prix à demander",
                    title=" ".join(plain(title).split()), city=plain(city) or self.city,
                    old_price=old if old and price and old > price else None, site=self.name,
                    image=urllib.parse.urljoin(self.base + "/", image) if image else "")

    def cards(self, query, min_price, max_price):
        raise NotImplementedError

    def search(self, query, min_price=None, max_price=None, limit=None):
        return select(self.cards(query, min_price, max_price), query, min_price, max_price, limit)

    def item(self, url):
        """Détails par la fiche schema.org de la page (valable pour la plupart des sites)."""
        page = self.get(url)
        found = products(page)
        if not found:
            raise MarketError(f"{self.name} : annonce introuvable (retirée ?)")
        p = found[0]
        offer = p.get("offers") or {}
        offer = offer[0] if isinstance(offer, list) and offer else offer
        offer = offer if isinstance(offer, dict) else {}
        image = p.get("image") or ""
        image = image[0] if isinstance(image, list) and image else image
        image = image.get("url", "") if isinstance(image, dict) else str(image)
        area = offer.get("areaServed")
        state = str(offer.get("availability") or "")
        return details(url, plain(p.get("name")), amount(offer.get("price")),
                       area if isinstance(area, str) else self.city,
                       "épuisé" if state.endswith("OutOfStock") else "", plain(p.get("description")),
                       "" if self.kind == "annonces" else self.name, image)


def _q(text):
    return urllib.parse.quote_plus(text)


class CoinAfrique(Site):
    key, name, host, kind = "coinafrique", "CoinAfrique", "tg.coinafrique.com", "annonces"
    city = "Togo"
    PAGES = 2
    CARD = '<div class="card ad__card'

    def _results(self, url):
        """Page de résultats. Le site a de courtes pannes (erreur 500 ou liste vide) : un seul
        nouvel essai, après une pause."""
        try:
            page = self.get(url)
            if self.CARD in page:
                return page
        except MarketError:
            pass
        self.sleep(3)
        return self.get(url)

    def cards(self, query, min_price, max_price):
        out = []
        params = f"keyword={urllib.parse.quote(query)}"
        params += f"&price_min={int(min_price)}" if min_price else ""
        params += f"&price_max={int(max_price)}" if max_price else ""
        for n in range(1, self.PAGES + 1):
            try:
                page = self._results(f"{self.base}/search?{params}" + (f"&page={n}" if n > 1 else ""))
            except MarketError:
                if out:
                    break                             # la première page suffit
                raise
            found = 0
            for block in re.split(r'<div class="card ad__card\b', page)[1:]:
                link = re.search(r'href="(/annonce/[^"]+)"\s+title="([^"]*)"', block)
                if not link:
                    continue
                found += 1
                price = re.search(r'class="ad__card-price">(.*?)</p>', block, re.S)
                place = re.search(r'class="ad__card-location">.*?<span>(.*?)</span>', block, re.S)
                img = re.search(r'<img class="ad__card-img" src="([^"]+)"', block)
                out.append(self.card(link.group(1), link.group(2), price.group(1) if price else "",
                                     place.group(1) if place else "", img.group(1) if img else ""))
            if not found or f"page={n + 1}" not in page:
                break
        return out

    def item(self, url):
        page = self.get(url)
        title = re.search(r'<h1 class="title title-ad[^>]*>(.*?)</h1>', page, re.S)
        if not title:
            raise MarketError("CoinAfrique : annonce introuvable (retirée ?)")
        price = re.search(r'<p class="price">(.*?)</p>', page, re.S)
        place = re.search(r'data-address="([^"]+)" data-user-address', page)
        text = re.search(r'ad__info__box-descriptions">\s*<p class="title">.*?</p>(.*?)</div>', page, re.S)
        seller = re.search(r'class="profile-card__content"><p class="username">(.*?)</p>', page, re.S)
        img = re.search(r'https://images\.coinafrique\.com/[^"\')\s]+', page)
        return details(url, plain(title.group(1)), amount(price.group(1)) if price else None,
                       plain(place.group(1)) if place else self.city,
                       "neuf" if 'class="isNew-option"' in page else "",
                       plain(text.group(1)) if text else "", plain(seller.group(1)) if seller else "",
                       img.group(0) if img else "")


class Assigame(Site):
    key, name, host, kind = "assigame", "Assigamé", "www.assigame.com", "annonces"

    def cards(self, query, min_price, max_price):
        page = self.get(f"{self.base}/togo?s={_q(query)}")
        out = []
        for block in page.split('data-testid="listing-item"')[1:]:
            link = re.search(r'<a href="([^"]+)" aria-label="([^"]*)"', block)
            if not link:
                continue
            # « Titre, 810 000 CFA, Lomé » : le titre peut contenir des virgules
            parts = html.unescape(link.group(2)).rsplit(", ", 2)
            title, price, city = parts if len(parts) == 3 else (parts[0], "", "")
            img = re.search(r'<img src="(https://[^"]+)"', block)
            out.append(self.card(link.group(1), title, price, city, img.group(1) if img else ""))
        return out


class TogoGoo(Site):
    """Petit site : sa recherche par mots est sans effet, on lit donc la liste des annonces."""
    key, name, host, kind = "togogoo", "Togo Goo", "tggoo.tg", "annonces"
    PAGES = 3

    def cards(self, query, min_price, max_price):
        out = []
        for n in range(1, self.PAGES + 1):
            page = self.get(f"{self.base}/categories" + (f"?page={n}" if n > 1 else ""))
            for block in page.split('class="listing-card"')[1:]:
                link = re.search(r'<h3>\s*<a href="([^"?]+)[^"]*"[^>]*>(.*?)</a>', block, re.S)
                if not link:
                    continue
                price = re.search(r'class="listing-price">(.*?)</div>', block, re.S)
                place = re.search(r'class="listing-location">(.*?)</span>\s*</span>', block, re.S)
                img = re.search(r'<img src="([^"]+)"', block)
                out.append(self.card(link.group(1), link.group(2), price.group(1) if price else "",
                                     place.group(1) if place else "", img.group(1) if img else ""))
            if f"page={n + 1}" not in page:
                break
        return out


class Assivito(Site):
    key, name, host, kind = "assivito", "Assivito", "www.assivito.com", "boutique"

    def _api(self, params):
        data = fetch_json(f"{self.base}/wp-json/wc/store/v1/products?{params}", self.get)
        return [p for p in data if isinstance(p, dict)] if isinstance(data, list) else []

    def cards(self, query, min_price, max_price):
        out = []
        for p in self._api(f"search={_q(query)}&per_page=50"):
            prices, images = p.get("prices") or {}, p.get("images") or [{}]
            out.append(self.card(p.get("permalink") or "", p.get("name"), prices.get("price"),
                                 image=images[0].get("thumbnail") or "", old_price=prices.get("regular_price")))
        return out

    def item(self, url):
        slug = urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
        found = self._api(f"slug={_q(slug)}") if slug else []
        if not found:
            raise MarketError("Assivito : article introuvable (retiré ?)")
        p = found[0]
        images = p.get("images") or [{}]
        text = "\n".join(t for t in (plain(p.get("short_description")), plain(p.get("description"))) if t)
        return details(url, plain(p.get("name")), amount((p.get("prices") or {}).get("price")), self.city,
                       "" if p.get("is_in_stock", True) else "épuisé", text, self.name,
                       images[0].get("src") or "")


class Achetia(Site):
    key, name, host, kind = "achetia", "Achetia", "achetia.com", "boutique"

    def cards(self, query, min_price, max_price):
        data = fetch_json(f"{self.base}/api/products?q={_q(query)}", self.get)
        data = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
        return [self.card(f"/produit/{p.get('id')}", p.get("name"), p.get("price"), image=p.get("image") or "",
                          old_price=p.get("oldPrice")) for p in data if isinstance(p, dict) and p.get("id")]

    def item(self, url):
        ident = urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
        p = fetch_json(f"{self.base}/api/products/{urllib.parse.quote(ident, safe='')}", self.get)
        if not isinstance(p, dict) or not p.get("name"):
            raise MarketError("Achetia : article introuvable (retiré ?)")
        text = plain(p.get("description"))
        if amount(p.get("creditPrice")):
            text = f"{text}\nÀ crédit : {p['creditPrice']:,} CFA".replace(",", " ").strip()
        return details(url, plain(p["name"]), amount(p.get("price")), self.city, "", text, self.name,
                       urllib.parse.urljoin(self.base, p.get("image") or "") if p.get("image") else "")


class Nicelia(Site):
    key, name, host, kind = "nicelia", "Nicelia", "nicelia.com", "boutique"

    def cards(self, query, min_price, max_price):
        data = fetch_json(f"{self.base}/api/v1/products?search={_q(query)}", self.get)
        out = []
        for p in data.get("data") or [] if isinstance(data, dict) else []:
            v = p.get("default_variant") or {}
            if not p.get("slug") or p.get("is_out_of_stock"):
                continue
            images = p.get("images") or [{}]
            out.append(self.card(f"/catalogue/{p['slug']}", p.get("name"), v.get("price"),
                                 image=urllib.parse.quote(images[0].get("image_url") or "", safe="/:"),
                                 old_price=v.get("crossed_price")))
        return out


class _Vitrine(Site):
    """Boutiques dont la page de résultats porte des vignettes `<article>` en clair."""

    def cards(self, query, min_price, max_price):
        page = self.get(f"{self.base}/boutique?q={_q(query)}")
        out = []
        for block in re.findall(r"<article\b.*?</article>", page, re.S):
            link = re.search(r'href="(/produit/[^"]+)"', block)
            title = re.search(r"<h3\b[^>]*>(.*?)</h3>", block, re.S)
            if not link or not title or "En rupture" in block:
                continue
            found = re.findall(r">\s*(\d[\d\s\u202f\xa0]*)(?:<!-- -->)?\s*F?\s*CFA", block)
            img = re.search(r'src="/_next/image\?url=([^"&]+)', block)
            out.append(self.card(link.group(1), title.group(1), found[0] if found else "",
                                 image=urllib.parse.unquote(img.group(1)) if img else "",
                                 old_price=found[1] if len(found) > 1 else None))
        return out


class Lkm(_Vitrine):
    key, name, host, kind = "lkm", "LKM Boutique", "www.lkmboutique.store", "boutique"


class Blokode(_Vitrine):
    key, name, host, kind = "blokode", "Shop Blokode", "shop.blokode.com", "boutique"


SITES = {s.key: s for s in (CoinAfrique, Assigame, TogoGoo, Assivito, Achetia, Nicelia, Lkm, Blokode)}


# ---------------------------------------------------------------- toutes les recherches

def parse_sites(text):
    """« coinafrique,facebook » → clés ; vide : tous les sites, Facebook compris."""
    known = [FACEBOOK, *SITES]
    if not text:
        return known
    keys = [k.strip().lower() for k in text.split(",") if k.strip()]
    bad = [k for k in keys if k not in known]
    if bad or not keys:
        raise MarketError(f"Site inconnu : {', '.join(bad) or '?'}. Sites : {', '.join(known)}.")
    return list(dict.fromkeys(keys))


def search_all(keys, query, min_price=None, max_price=None, limit=None, get=fetch):
    """Interroge les sites en parallèle → (annonces, erreurs {nom du site: message})."""
    sites = [SITES[k](get) for k in keys if k != FACEBOOK]
    cards, errors = [], {}
    if not sites:
        return cards, errors
    with concurrent.futures.ThreadPoolExecutor(len(sites)) as pool:
        jobs = [(s, pool.submit(s.search, query, min_price, max_price, limit)) for s in sites]
        for s, job in jobs:
            try:
                cards += job.result()
            except MarketError as e:
                errors[s.name] = str(e)
            except Exception as e:                    # page changée : ce site seul est perdu
                errors[s.name] = f"page illisible ({type(e).__name__})"
    return cards, errors


def site_for(url):
    """Site d'un lien d'annonce, ou None (Facebook, inconnu)."""
    u = urllib.parse.urlsplit(url or "")
    host = (u.hostname or "").removeprefix("www.")
    if u.scheme != "https":
        return None
    return next((s for s in SITES.values() if s.host.removeprefix("www.") == host), None)


def item(url, get=fetch):
    cls = site_for(url)
    if cls is None:
        raise MarketError("Lien inconnu : donne le lien d'une annonce de "
                          + ", ".join(["Facebook", *(s.name for s in SITES.values())]) + ".")
    # l'hôte est celui du site connu, jamais celui du lien tel quel
    u = urllib.parse.urlsplit(url)
    return cls(get).item(urllib.parse.urlunsplit(("https", cls.host, u.path, u.query, "")))
