"""Alertes du Market (`market_watch`) : tri, premier passage muet, nouveautés, baisses, rythme,
pause de Facebook, notifications, comparateur. Aucun réseau, aucune notification réelle."""

import argparse
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest import mock

from ccs_app import market, market_cli, market_watch as w

from .helpers import HomeTestCase

NOON = datetime(2026, 12, 28, 21, 0).timestamp() - 3600 * 1.5      # 19 h 30 : après toute heure tirée au sort
DAY = 86400


def card(title, price, url="u1", site="Assivito", **kw):
    return market.Card(id=url, url=f"https://x.test/{url}", price=price, title=title, site=site, **kw)


class Base(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.sent, self.shop, self.errors, self.asked = [], [], {}, []

    def search(self, keys, query, *_a):
        self.asked.append(tuple(keys))
        return list(self.shop), dict(self.errors)

    def tick(self, now, run=None):
        return w.tick(now, self.search, run or (lambda work, cfg: self.fail("Facebook appelé")), lambda _s: None,
                      lambda *m: self.sent.append(m))

    def alert(self, sites="assivito", **kw):
        return w.add(kw.pop("query", "macbook"), kw.pop("any_of", "m1,m2"), kw.pop("none_of", "coque"),
                     kw.pop("min_price", None), kw.pop("max_price", 300000), sites, now=NOON - DAY)


class MatchTest(Base):
    def test_matches(self):
        a = self.alert()
        for title, price, ok in (("MacBook Air M1 2020", 240000, True), ("Mac book pro M2", 250000, True),
                                 ("MacBook Pro 2015 i5", 100000, False), ("Coque MacBook M1", 5000, False),
                                 ("MacBook Air M1", 350000, False), ("MacBook Air M1", 0, True),
                                 ("iPhone 12", 90000, False)):
            self.assertEqual(w.matches(a, card(title, price)), ok, (title, price))
        self.assertFalse(w.matches(a, card("MacBook M1", 350, site="Facebook")))      # 350 000
        self.assertTrue(w.matches(a, card("MacBook M1", 240, site="Facebook")))

    def test_multi_word_terms(self):
        a = self.alert(any_of="16 go", none_of="")
        self.assertTrue(w.matches(a, card("MacBook 16 Go", 1000)))
        self.assertFalse(w.matches(a, card("MacBook 8 Go", 1000)))


class PassTest(Base):
    def test_first_pass_is_silent_then_new_then_lower(self):
        self.alert()
        self.shop = [card("MacBook Air M1", 250000)]
        self.assertEqual(self.tick(NOON), [])
        self.assertEqual(self.sent, [])
        self.assertEqual(len(w.overview()["alerts"][0]["hits"]), 1)
        self.shop.append(card("MacBook Pro M2", 280000, "u2"))
        self.assertEqual(self.tick(NOON + 3600), [])                    # trop tôt : rien n'est relancé
        self.assertEqual(len(self.asked), 1)
        self.tick(NOON + DAY)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("1 nouvelle annonce", self.sent[0][0])
        self.assertEqual(self.sent[0][2], "https://x.test/u2")
        self.shop = [card("MacBook Air M1", 200000), card("MacBook Pro M2", 279000, "u2")]
        self.tick(NOON + 2 * DAY)
        self.assertEqual(len(self.sent), 2)                             # 279 000 : baisse trop faible
        self.assertIn("1 baisse de prix", self.sent[1][0])
        self.assertIn("avant 250 000 F", self.sent[1][1])
        self.tick(NOON + 3 * DAY)
        self.assertEqual(len(self.sent), 2)                             # déjà signalée

    def test_republished_ad_is_not_new(self):
        self.alert()
        self.shop = [card("MacBook Air M1", 250000)]
        self.tick(NOON)
        self.shop = [card("Macbook AIR m1", 250000, "autre-lien")]
        self.tick(NOON + DAY)
        self.assertEqual(self.sent, [])

    def test_fake_price_is_not_a_drop(self):
        self.alert()
        self.shop = [card("MacBook Air M1", 250000)]
        self.tick(NOON)
        self.shop = [card("MacBook Air M1", 250)]
        self.tick(NOON + DAY)
        self.assertEqual(self.sent, [])

    def test_everything_down_keeps_silence_and_baseline(self):
        self.alert()
        self.errors = {"Assivito": "injoignable"}
        self.tick(NOON)
        self.errors, self.shop = {}, [card("MacBook Air M1", 250000)]
        self.tick(NOON + DAY)                                           # premier vrai passage : muet
        self.assertEqual(self.sent, [])
        self.assertEqual(w.overview()["alerts"][0]["errors"], {})

    def test_paused_or_removed(self):
        a = self.alert()
        w.set_active(a["id"], False)
        self.tick(NOON)
        self.assertEqual(self.asked, [])
        w.remove(a["id"])
        self.assertEqual(w.overview()["alerts"], [])
        with self.assertRaises(w.WatchError):
            w.remove(a["id"])

    def test_night(self):
        self.alert()
        self.tick(NOON)
        self.tick(datetime(2026, 12, 30, 3, 0).timestamp())
        self.assertEqual(len(self.asked), 1)


class FacebookTest(Base):
    def fb(self, results):
        self.runs = getattr(self, "runs", 0)

        def run(work, cfg):
            self.runs += 1
            self.assertLessEqual(cfg["search_rounds"], 2)
            work(mock.Mock(search=lambda q, *_a: results(q)))
        return run

    def test_once_a_day_one_browser(self):
        for q in ("macbook", "routeur"):
            self.alert("facebook", query=q, any_of="", none_of="")
        run = self.fb(lambda q: [card(f"{q} neuf", 20000, q, "Facebook")])
        self.tick(NOON, run)
        self.tick(NOON + 1800, run)
        self.alert("facebook", query="ecran", any_of="", none_of="")
        self.tick(NOON + 3600, run)                                     # ajoutée après : attend demain
        self.assertEqual(self.runs, 1)
        self.tick(NOON + DAY, run)
        self.assertEqual(self.runs, 2)

    def test_time_of_day_varies_within_hours(self):
        starts = {w._fb_start(NOON + i * DAY) for i in range(20)}
        self.assertGreater(len(starts), 10)
        self.assertTrue(all(9 * 60 <= s < 19 * 60 for s in starts))
        self.alert("facebook")
        self.tick(datetime(2026, 12, 28, 8, 0).timestamp())             # trop tôt : `run` ferait échouer le test

    def test_expired_session_pauses_until_login(self):
        self.alert("facebook")

        def expired(_work, _cfg):
            self.runs = getattr(self, "runs", 0) + 1
            raise market.SessionError("Facebook demande de se reconnecter")
        self.tick(NOON, expired)
        self.assertIn("Facebook en pause", self.sent[0][0])
        for i in range(1, 4):
            self.tick(NOON + i * DAY, expired)
        self.assertEqual((self.runs, len(self.sent)), (1, 1))            # ni nouvel essai, ni nouveau message
        with mock.patch.object(w, "_session_stamp", return_value=NOON + 4 * DAY - 60):
            self.tick(NOON + 4 * DAY, self.fb(lambda _q: []))
        self.assertFalse(w.overview()["facebook_paused"])

    def test_coinafrique_never(self):
        with self.assertRaises(w.WatchError):
            self.alert("coinafrique")
        self.assertNotIn("coinafrique", w.ALLOWED)
        a = self.alert()
        w._update(lambda d: w._find(d, a["id"])["sites"].append("coinafrique"))      # fichier modifié à la main
        self.tick(NOON)
        self.assertEqual(self.asked, [("assivito",)])

    def test_limits(self):
        for _ in range(w.FB_MAX):
            self.alert("facebook")
        with self.assertRaises(w.WatchError):
            self.alert("facebook")
        for bad in ({"max_price": "abc"}, {"max_price": -1}, {"min_price": 5, "max_price": 4}, {"query": " "}):
            with self.assertRaises(w.WatchError, msg=bad):
                self.alert(**bad)


class SendTest(Base):
    def test_phone_then_mail(self):
        with mock.patch("ccs_app.phone.ready", return_value=True), \
                mock.patch("ccs_app.phone.deliver", return_value=(True, "")) as ntfy, \
                mock.patch("ccs_app.morning_report.send_mail") as mail:
            self.assertEqual(w.send("t", "b", "https://l"), "ntfy")
            self.assertEqual(ntfy.call_args.kwargs["click"], "https://l")
            ntfy.return_value = (False, "panne")
            self.assertEqual(w.send("t", "b", "https://l"), "mail")
            self.assertTrue(mail.call_args.args[2].endswith("@mawena.cloud"))


class CompareTest(unittest.TestCase):
    def test_groups_across_sites(self):
        items = w.compare([card("MacBook Air M1 2020", 250000, "a"), card("Macbook air M1 2020", 245000, "b", "Facebook", image="https://i"),
                           card("MacBook Air M2 2020", 250000, "c"), card("MacBook Air M1 2020 cassé", 0, "d")])
        self.assertEqual([(i["title"], i["price"], len(i["others"])) for i in items],
                         [("Macbook air M1 2020", 245000, 1), ("MacBook Air M2 2020", 250000, 0),
                          ("MacBook Air M1 2020 cassé", None, 0)])
        self.assertEqual(items[2]["condition"], "cassé")

    def test_price_in_thousands_on_facebook(self):
        items = w.compare([card("MacBook M1", 350, "a", "Facebook"), card("MacBook M2", 240000, "b"), card("Câble", 500, "c")])
        self.assertEqual([(i["price"], i["suspect"]) for i in items], [(500, False), (240000, False), (350000, True)])

    def test_condition(self):
        for title, want in (("Neuf scellé", "neuf"), ("Comme neuf", "occasion"), ("Venant d'Europe", "occasion"), ("PC", "")):
            self.assertEqual(w.condition(title), want)


class CliTest(Base):
    def test_add_list_show_remove(self):
        parser = argparse.ArgumentParser()
        sub = parser.add_subparsers()
        market_cli.add_parser(sub, lambda s, n, h: s.add_parser(n, help=h),
                              lambda s, n, _o, h: s.add_parser(n, help=h))

        def go(*argv):
            args, out = parser.parse_args(["market", "alert", *argv]), io.StringIO()
            with redirect_stdout(out), mock.patch.object(w.sites, "search_all", self.search):
                self.assertEqual(args.func(args), 0)
            return out.getvalue()
        self.shop = [card("MacBook Air M1", 250000)]
        a = json.loads(go("add", "macbook", "--any", "m1,m2", "--not", "coque", "--max", "300000", "--json"))
        self.assertEqual((a["any"], a["none"], a["max"], len(a["hits"])), (["m1", "m2"], ["coque"], 300000, 1))
        self.assertIn(a["id"], go("list"))
        self.assertIn("250 000 F", go("show", a["id"]))
        self.assertIn("en pause", go("pause", a["id"]))
        go("resume", a["id"])
        go("remove", a["id"])
        self.assertIn("Aucune", go("list"))


if __name__ == "__main__":
    unittest.main()
