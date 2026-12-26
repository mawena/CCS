"""Version web : panneau de Jarvis ouvert depuis un chat (jarvis.js), exécuté dans node."""

import unittest

from tests.test_web_voice import NODE, run

DEPART = r"""
const vue = document.createElement("div"); vue.id = "view";
const main = document.createElement("div"); main.append(vue); document.body.append(main);
document.getElementById = (id) => (id === "view" ? vue : null);
globalThis.innerHeight = 800; globalThis.innerWidth = 1600;
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
globalThis.location = { hash: "" };
const ecoutes = [];
const avant = globalThis.addEventListener;
globalThis.addEventListener = (n, f) => { if (n === "message") ecoutes.push(f); else avant?.(n, f); };
const J = await import("./jarvis.js");
const api = { call: async () => ({ url: "https://jarvis.exemple.fr" }) };
const ancre = { getClientRects: () => [1], getBoundingClientRect: () => ({ top: 600 }) };
const session = { id: "abc-1", nom: "Site", projet: "site", machine: "" };
const recus = [];
const pret = (origin = "https://jarvis.exemple.fr") => {
  const f = main.querySelector("iframe");
  f.contentWindow ||= { postMessage: (m, o) => recus.push([m.ccs, o]) };
  ecoutes.forEach((e) => e({ source: f.contentWindow, origin, data: { jarvis: "pret" } }));
};
"""


@unittest.skipUnless(NODE, "node absent")
class JarvisWebTest(unittest.TestCase):
    def test_panneau_dit_la_session_une_fois_la_page_prete(self):
        out = run(DEPART + r"""
const chat = {}; let fermes = 0;
await J.ouvrirPanneau(api, { proprio: chat, session, ancre, onClose: () => { fermes += 1; } });
pret("https://autre.fr");
const avantPret = recus.length;
pret();
const cadre = main.querySelector("iframe");
const ouvert = [J.jarvisOuvert(chat), J.jarvisOuvert({}), main.querySelector(".jarvis-hote").hidden];
J.fermer({});                                   // un autre chat qui se ferme n'y touche pas
const encore = J.jarvisOuvert(chat);
J.fermer(chat);
await J.ouvrirPanneau(api, { proprio: {}, session: null, ancre });
out = { avantPret, recus, ouvert, encore, fermes, memeCadre: cadre === main.querySelector("iframe") };
""")
        s = {"id": "abc-1", "nom": "Site", "projet": "site", "machine": ""}
        o = "https://jarvis.exemple.fr"
        self.assertEqual(out["avantPret"], 0)
        self.assertEqual(out["recus"], [[{"compact": True, "session": s, "parler": True}, o],
                                        [{"compact": False, "session": None, "parler": False}, o],
                                        [{"compact": True, "session": None, "parler": True}, o]])
        self.assertEqual((out["ouvert"], out["encore"], out["fermes"], out["memeCadre"]), ([True, False, False], True, 1, True))

    def test_largeur_du_panneau(self):
        out = run(DEPART + r"""
out = [J.largeurPanneau(null, 1600), J.largeurPanneau("500", 1600), J.largeurPanneau("900", 1200), J.largeurPanneau("10", 1600)];
""")
        self.assertEqual(out, [420, 500, 480, 320])

    def test_agrandir_garde_la_conversation(self):
        out = run(DEPART + r"""
await J.ouvrirPanneau(api, { proprio: {}, session, ancre });
pret();
main.querySelectorAll(".jarvis-tete button")[0].click();
out = { dernier: recus.at(-1)[0], hash: location.hash, panneau: main.querySelector(".jarvis-hote").classList.contains("panneau") };
""")
        self.assertNotIn("parler", out["dernier"])
        self.assertEqual((out["dernier"]["compact"], out["hash"], out["panneau"]), (False, "#/jarvis", False))


if __name__ == "__main__":
    unittest.main()
