"""Accueil du web (accueil.js), dans node avec le faux DOM."""

import shutil
import unittest

from tests import test_web_quota_badge as outil

PRELUDE = outil.PRELUDE.replace("./quota-badge.js", "./accueil.js")


def run(body):
    avant, outil.PRELUDE = outil.PRELUDE, PRELUDE
    try:
        return outil.run(body)
    finally:
        outil.PRELUDE = avant


ETAT = r"""
const S = (name, state, plus = {}) => ({ name, state, state_label: state, kind: "chat", session_id: "s-" + name, cwd: "/p/" + name, project: name, machine: "vps", machine_name: "VPS", local_machine: true, started: 1, ...plus });
const reseau = { machines: [{ id: "vps", name: "VPS", online: true, load: 3, cores: 6, mem_used: 1, mem_total: 4 }, { id: "pc", name: "PC", online: false }],
  sessions: [S("repos", "idle"), S("travail", "working"), S("attend", "waiting", { machine: "pc", local_machine: false }), S("veille", "suspended")], errors: [] };
const brief = { rendez_vous: [{ titre: "Dentiste", debut: "2026-12-27 15:00", fin: "2026-12-27 16:00", lieu: "Lomé" }], nombre_rendez_vous: 1,
  rappels: [{ texte: "Appeler", quand: "2026-12-27 09:00" }], non_lus: 5, a_lire: 1, ecartes: { lettres_d_information: 4 },
  messages_a_lire: [{ par: "courriel", de: '"Ama K" <ama@x.tg>', sujet: "<b>Devis</b>" }], sessions_terminees: ["nuit"], travaux: [], erreurs: [] };
const texte = (n) => n.textContent;
"""


@unittest.skipUnless(shutil.which("node"), "node absent")
class AccueilTest(unittest.TestCase):
    def test_calculs(self):
        out = run(ETAT + r"""
const r = M.rangerSessions(reseau.sessions, 0);
out = [r.montrees.map((x) => x.name), r.reste, M.phrase(reseau, brief), M.phrase(null, null), M.expediteur('"Ama K" <ama@x.tg>'), M.expediteur("<a@b>"),
  M.expediteur("ama"), M.charge(reseau.machines[0]), M.charge(reseau.machines[1]), M.salut(new Date(2026, 0, 1, 20)), M.salut(new Date(2026, 0, 1, 8))];
""")
        self.assertEqual(out[0], ["attend", "travail"])
        self.assertEqual(out[1], 2)
        self.assertEqual(out[2], "1 session attend ta réponse · 1 au travail · 1 rendez-vous aujourd'hui · 1 message à lire")
        self.assertEqual(out[3:7], ["", "Ama K", "a@b", "ama"])
        self.assertEqual(out[7:], ["processeur 50 % · mémoire 25 %", "hors ligne", "Bonsoir", "Bonjour"])

    def test_page_et_panne_partielle(self):
        out = run(ETAT + r"""
const page = async (panne) => {
  const root = document.createElement("div");
  const api = { on: () => () => {}, call: async (m) => {
    if (m === panne) throw new Error("en panne");
    return m === "jarvis.state" ? reseau : m === "jarvis.live" ? brief : { cards: [{ name: "perso", active: true, main: [{ label: "Session", percent: 40 }] }] };
  } };
  const fin = M.mountAccueil(root, api);
  await settle(); await settle();
  fin();
  return texte(root);
};
out = [await page(null), await page("jarvis.live"), await page("jarvis.state")];
""")
        tout, sans_brief, sans_reseau = out
        for mot in ("attend", "Dentiste", "15:00", "Appeler", "<b>Devis</b>", "Ama K", "perso", "4 messages sans urgence écartés", "nuit"):
            self.assertIn(mot, tout)
        self.assertLess(tout.index("Appeler"), tout.index("Dentiste"))
        self.assertIn("en panne", sans_brief)
        self.assertIn("travail", sans_brief)
        self.assertIn("Dentiste", sans_reseau)
        self.assertIn("Sessions indisponibles", sans_reseau)


if __name__ == "__main__":
    unittest.main()
