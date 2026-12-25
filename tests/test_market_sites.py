"""Sites de Lomé (`market_sites`) : lecture des pages, tri, pannes. Aucun accès réseau."""

import json
import unittest

from ccs_app import market
from ccs_app import market_sites as ms

COIN_CARD = """<div class="card ad__card round small hoverable"><a class="card-image" href="/annonce/{cat}/{slug}"
 title="{title}" data-x="3"><img class="ad__card-img" src="https://images.coinafrique.com/thumb_1.jpg" alt=""></a>
 <p class="ad__card-price"><a href="#">{price}<span>CFA</span></a></p>
 <p class="ad__card-location"><i class="material-icons">location_on</i><span>Lomé, Togo</span></p></div>"""
COIN = "".join(COIN_CARD.format(cat="telephones", slug=s, title=t, price=p) for s, t, p in (
    ("iphone-13-1", "iPhone 13 &amp; boîte", "170 000"), ("chargeur-2", "Chargeur voiture", "12 500"),
    ("iphone-x-3", "Iphone X", "1")))
COIN_ITEM = """<div class="ad__info__box"><p class="price">200 000 CFA</p><h1 class="title title-ad hide">iPhone  14 </h1>
<span data-address="Lomé, Togo" data-user-address="Togo"></span><div class="isNew-option"></div></div>
<div class="ad__info__box ad__info__box-descriptions"><p class="title">Détails du produit</p><p>128 Go<br>garantie</p></div>
<img src="https://images.coinafrique.com/1.jpg"><div class="profile-card__content"><p class="username"><a href="/profil/x">Ama</a></p></div>"""
ASSIGAME = """<article data-testid="listing-item"><a href="/lome/x/iphone-17__ab" aria-label="iPhone 17, 256 Go, 810 000 CFA, Lomé"></a>
<img src="https://gw.assigame.com/a.jpg"></article>"""
GOO = """<article class="listing-card"><img src="https://tggoo.tg/a.jpg"><div class="listing-price"> 75,000CFA </div>
<h3><a href="https://tggoo.tg/categories/t/motorola-1000273?return_to=x">MOTOROLA G</a></h3>
<span class="listing-location"> <span>Vogan</span> </span></article>"""
VITRINE = """<article><a href="/produit/a07"><img src="/_next/image?url=https%3A%2F%2Fx.odoo.com%2F1&amp;w=3"></a>
<h3 class="t">Samsung A07</h3><p>65 500 FCFA</p><p>75 000 CFA</p></article>
<article><a href="/produit/a17"></a><h3>Samsung A17</h3><p>95 000 CFA</p><span>En rupture</span></article>"""


def ld(**offer):
    return ('<script type="application/ld+json">' + json.dumps({"@graph": [{"@type": "WebPage"}, {
        "@type": "Product", "name": "Télé", "description": "4K", "image": ["https://x/TV 600.webp"],
        "offers": {"price": "350000.00", **offer}}]}) + "</script>")


class ToolsTest(unittest.TestCase):
    def test_amount(self):
        for text, value in (("12 500 CFA", 12500), ("75,000CFA", 75000), ("350000.00", 350000), (95000, 95000),
                            ("5\u202f000", 5000), ("1", None), ("0", None), ("", None), (None, None),
                            ("Prix sur demande", None), ("10,000,000CFA", 10000000)):
            self.assertEqual(ms.amount(text), value, text)

    def test_score(self):
        self.assertEqual(ms.score("écrans de téléphone", "Ecran telephone neuf"), 1)
        self.assertEqual(ms.score("mac mini", "Minifrigo"), 0)
        self.assertEqual(ms.score("routeur wifi à Lomé", "Routeur Cudy"), 0.5)

    def test_select(self):
        card = lambda t, p, u: market.Card(id=u, url=u, title=t, price=p)  # noqa: E731
        cards = [card("Mini frigo", 5000, "a"), card("Mac mini", None, "b"), card("Mac mini M1", 90000, "c"),
                 card("Mac mini M2", 400000, "d"), card("Mac mini M1", 90000, "c"), card("Vélo", 1000, "e")]
        self.assertEqual([c.url for c in ms.select(cards, "mac mini", max_price=100000)], ["c", "b", "a"])
        self.assertEqual(len(ms.select(cards, "mac mini", limit=1)), 1)

    def test_sites(self):
        self.assertEqual(ms.parse_sites(None), ["facebook", *ms.SITES])
        self.assertEqual(ms.parse_sites("LKM, coinafrique,lkm"), ["lkm", "coinafrique"])
        for bad in ("amazon", ","):
            with self.assertRaises(ms.MarketError):
                ms.parse_sites(bad)

    def test_only_known_hosts(self):
        self.assertIs(ms.site_for("https://assigame.com/lome/x"), ms.Assigame)
        for bad in ("http://achetia.com/produit/1", "https://achetia.com.evil.example/1", "", None,
                    "https://www.facebook.com/marketplace/item/1234567/", "https://127.0.0.1/"):
            self.assertIsNone(ms.site_for(bad), bad)
        with self.assertRaises(ms.MarketError):
            ms.item("https://evil.example/x", get=lambda u: self.fail("page ouverte"))
        seen = []
        ms.item("https://user@nicelia.com:8443/catalogue/tele#x", get=lambda u: seen.append(u) or ld())
        self.assertEqual(seen, ["https://nicelia.com/catalogue/tele"])

    def test_redirect_stays_on_site(self):
        req = ms.urllib.request.Request("https://achetia.com/a")
        for bad in ("http://achetia.com/b", "https://127.0.0.1/"):
            with self.assertRaises(ms.MarketError):
                ms._SameSite().redirect_request(req, None, 302, "", {}, bad)
        self.assertIsNotNone(ms._SameSite().redirect_request(req, None, 302, "", {}, "https://achetia.com/b"))


class SitesTest(unittest.TestCase):
    def one(self, cls, page, query):
        cards = cls(lambda u: page, sleep=lambda s: None).search(query)
        self.assertTrue(all(c.site == cls.name and c.url.startswith(cls("").base + "/") for c in cards))
        return cards

    def test_coinafrique(self):
        cards = self.one(ms.CoinAfrique, COIN, "iphone")
        self.assertEqual([(c.title, c.price, c.city) for c in cards],
                         [("iPhone 13 & boîte", 170000, "Lomé, Togo"), ("Iphone X", None, "Lomé, Togo")])
        self.assertEqual(cards[1].price_text, "Prix à demander")
        it = ms.item("https://tg.coinafrique.com/annonce/t/iphone-14-1", get=lambda u: COIN_ITEM)
        self.assertEqual((it["title"], it["price"], it["condition"], it["description"], it["seller"]),
                         ("iPhone 14", 200000, "neuf", "128 Go\ngarantie", "Ama"))
        with self.assertRaises(ms.MarketError):
            ms.item("https://tg.coinafrique.com/annonce/x", get=lambda u: "")

    def test_coinafrique_short_outage(self):
        urls, waits = [], []

        def get(url):
            urls.append(url)
            if "page=2" in url or len(urls) == 1:
                raise ms.MarketError("réponse 500")
            return COIN + '<a href="?page=2">'
        cards = ms.CoinAfrique(get, sleep=waits.append).search("iphone", max_price=200000)
        self.assertEqual(len(cards), 2)                       # la page 2 en panne ne perd pas la page 1
        self.assertEqual((len(urls), waits), (4, [3, 3]))     # un seul nouvel essai par page
        self.assertIn("price_max=200000", urls[0])

    def test_other_sites(self):
        c, = self.one(ms.Assigame, ASSIGAME, "iphone")
        self.assertEqual((c.title, c.price, c.city), ("iPhone 17, 256 Go", 810000, "Lomé"))
        c, = self.one(ms.TogoGoo, GOO, "motorola")
        self.assertEqual((c.url, c.price, c.city), ("https://tggoo.tg/categories/t/motorola-1000273", 75000, "Vogan"))
        for cls in (ms.Lkm, ms.Blokode):
            c, = self.one(cls, VITRINE, "samsung")            # l'article en rupture est écarté
            self.assertEqual((c.title, c.price, c.old_price, c.image),
                             ("Samsung A07", 65500, 75000, "https://x.odoo.com/1"))
        c, = self.one(ms.Assivito, json.dumps([{"name": "HP &amp; sac", "permalink": "https://www.assivito.com/tkg/hp/",
                                                "prices": {"price": "0", "regular_price": "0"}, "images": []}]), "hp")
        self.assertEqual((c.title, c.price), ("HP & sac", None))
        c, = self.one(ms.Achetia, json.dumps([{"id": "9b", "name": "TV 32", "price": 62000, "oldPrice": 70000,
                                               "image": "/uploads/a.jpg"}]), "tv")
        self.assertEqual((c.url, c.old_price, c.image),
                         ("https://achetia.com/produit/9b", 70000, "https://achetia.com/uploads/a.jpg"))
        c, = self.one(ms.Nicelia, json.dumps({"data": [
            {"slug": "tele", "name": "Télé", "default_variant": {"price": "125000.00", "crossed_price": None},
             "images": [{"image_url": "/assets/TV 600.webp"}]},
            {"slug": "vide", "name": "Télé 2", "is_out_of_stock": True}]}), "télé")
        self.assertEqual((c.price, c.image), (125000, "https://nicelia.com/assets/TV%20600.webp"))

    def test_items(self):
        it = ms.item("https://nicelia.com/catalogue/tele",
                     get=lambda u: ld(availability="https://schema.org/OutOfStock"))
        self.assertEqual((it["price"], it["condition"], it["image"]), (350000, "épuisé", "https://x/TV%20600.webp"))
        self.assertIn("Prix : 350 000 CFA", market.format_item(it))
        it = ms.item("https://www.assivito.com/tkg/hp-850/", get=lambda u: json.dumps(
            [{"name": "HP", "prices": {"price": "0"}, "short_description": "<p>i5<br />8 Go</p>"}])
            if u.endswith("?slug=hp-850") else self.fail(u))
        self.assertEqual((it["price_text"], it["description"]), ("à demander", "i5\n8 Go"))
        it = ms.item("https://achetia.com/produit/9b", get=lambda u: json.dumps(
            {"name": "TV", "price": 62000, "creditPrice": 74400, "description": ""})
            if u.endswith("/api/products/9b") else self.fail(u))
        self.assertEqual(it["description"], "À crédit : 74 400 CFA")
        with self.assertRaises(ms.MarketError):
            ms.item("https://tggoo.tg/x", get=lambda u: "<html>")

    def test_one_broken_site_does_not_stop_the_others(self):
        def get(url):
            if "achetia" in url:
                raise ms.MarketError("réponse 500")
            if "nicelia" in url:
                return "<html>"
            if "assivito" in url:
                return '[{"name": "x", "images": 3}]'
            return VITRINE
        cards, errors = ms.search_all(["achetia", "nicelia", "assivito", "lkm"], "samsung", get=get)
        self.assertEqual([c.site for c in cards], ["LKM Boutique"])
        self.assertEqual(set(errors), {"Achetia", "Nicelia", "Assivito"})
        self.assertEqual(ms.search_all(["facebook"], "x", get=get), ([], {}))


if __name__ == "__main__":
    unittest.main()
