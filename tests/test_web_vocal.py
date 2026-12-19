"""Version web : conversation vocale (chat-vocal.js) — boucle écoute, envoi au silence, lecture de
la réponse, réécoute, avec une fausse reconnaissance et une fausse synthèse, exécutée dans node."""

import unittest

from tests.test_web_voice import NODE, run


@unittest.skipUnless(NODE, "node absent")
class VocalWebTest(unittest.TestCase):
    def test_boucle_complete(self):
        out = run(r"""
const { ConversationVocale } = await import("./chat-vocal.js");
const sent = [];
const chat = { sendText: async (t) => { sent.push(t); return true; } };
let closed = 0;
const cv = new ConversationVocale(chat, { onClose: () => { closed += 1; } });
cv.open();
const log = [cv.phase];
// l'utilisateur parle puis se tait : l'envoi part tout seul
recs[0].onresult({ results: [[{ transcript: "bonjour" }]] });
await new Promise((r) => setTimeout(r, 1800));
log.push(cv.phase);
// le tour se termine avec une réponse : elle est lue, puis l'écoute reprend
cv.turnEnd({ raw: "Salut **toi**." });
log.push(cv.phase);
spoken.at(-1).onend();
log.push(cv.phase);
// couper le micro puis le rouvrir
cv.toggleMute(); log.push(cv.phase);
cv.toggleMute(); log.push(cv.phase);
cv.close();
out = { sent, log, spoken: spoken.map((u) => u.text), closed, dom: document.body.children.length };
""")
        self.assertEqual(out["sent"], ["bonjour"])
        self.assertEqual(out["log"], ["listen", "think", "speak", "listen", "paused", "listen"])
        self.assertIn("Salut toi.", out["spoken"])
        self.assertEqual(out["closed"], 1)

    def test_reponse_sans_texte_reecoute(self):
        out = run(r"""
const { ConversationVocale } = await import("./chat-vocal.js");
const cv = new ConversationVocale({ sendText: async () => true });
cv.open();
cv.phase = "think";
cv.turnEnd(null);
out = cv.phase; cv.close();
""")
        self.assertEqual(out, "listen")


if __name__ == "__main__":
    unittest.main()
