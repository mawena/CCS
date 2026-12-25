"""Page « Market » de la version web (market.js), dans node avec le faux DOM de tests/web_dom.mjs."""

import unittest

from tests import test_web_reseau as base

PRELUDE = r"""
import { installDom, settle } from "./web_dom.mjs";
installDom();
const M = await import("./market.js");
const annonce = (o = {}) => ({ kind: "", at: 1, url: "https://a.test/1", title: "MacBook M1", price: 240000, old: null,
  site: "Facebook", city: "Lomé", image: "", suspect: false, condition: "", others: [], ...o });
let out = null;
"""


def run(body):
    old, base.PRELUDE = base.PRELUDE, PRELUDE
    try:
        return base.run(body)
    finally:
        base.PRELUDE = old


@unittest.skipUnless(base.NODE, "node absent")
class MarketPageTest(unittest.TestCase):
    def test_price_sort_and_safe_links(self):
        out = run(r"""
const l = [annonce({ price: null, site: "B" }), annonce({ price: 5, site: "C" }), annonce({ price: 3, site: "A" })];
out = { prix: [M.prix(240000), M.prix(null)], asc: M.trier(l, "prix").map((o) => o.price),
  desc: M.trier(l, "prix-desc").map((o) => o.price), site: M.trier(l, "site").map((o) => o.site),
  mauvais: M.lienSur("javascript:alert(1)"), liens: M.fiche(annonce({ url: "javascript:alert(1)" }), () => {}).querySelectorAll("a").length };
""")
        self.assertEqual(out["prix"], ["240 000 F", "Prix à demander"])
        self.assertEqual((out["asc"], out["desc"], out["site"]), ([3, 5, None], [5, 3, None], ["A", "B", "C"]))
        self.assertIsNone(out["mauvais"])
        self.assertEqual(out["liens"], 0)

    def test_alerts_listed_and_facebook_pause_told(self):
        out = run(r"""
const api = { call: async () => ({ facebook_paused: true, alerts: [{ id: "a", query: "macbook", any: ["m1"], none: [], min: null,
  max: 300000, sites: ["facebook"], active: true, last: {}, errors: {}, hits: [annonce({ kind: "nouveau" })] }] }) };
const root = document.createElement("div");
const stop = M.mountMarket(root, api);
await settle();
out = { text: root.textContent, n: root.querySelectorAll(".market-alerte").length };
stop();
""")
        self.assertEqual(out["n"], 1)
        for t in ("1 signalée", "jusqu'à 300 000 F", "Facebook est en pause", "Nouveau"):
            self.assertIn(t, out["text"])


if __name__ == "__main__":
    unittest.main()
