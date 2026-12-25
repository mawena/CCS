"""Version web : conversation vocale (chat-vocal.js) — boucle écoute, envoi au silence, lecture de
la réponse, réécoute, avec une fausse reconnaissance et une fausse synthèse, exécutée dans node."""

import unittest

from tests.test_web_voice import NODE, run

FLUX = r"""
const { ConversationVocale } = await import("./chat-vocal.js");
const tick = () => new Promise((r) => setTimeout(r, 0));
const cv = new ConversationVocale({ sendText: async () => true });
cv.open();
cv.turnStart();                       // le tour a commencé : on écoute la réponse
const said = () => spoken.map((u) => u.text).filter(Boolean);    // sans le déblocage vide
const end = async () => { spoken.at(-1).onend(); await tick(); };
"""


@unittest.skipUnless(NODE, "node absent")
class VocalWebTest(unittest.TestCase):
    def test_boucle_complete(self):
        out = run(r"""
const { ConversationVocale } = await import("./chat-vocal.js");
const tick = () => new Promise((r) => setTimeout(r, 0));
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
await tick();
log.push(cv.phase);
spoken.at(-1).onend();
await tick();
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

    def test_lit_au_fil_du_flux_sans_relire(self):
        out = run(FLUX + r"""
const log = [];
cv.partial("m1", "La version 2.31 est là. Elle"); await tick();
log.push(cv.phase);
cv.partial("m1", " marche.\n```ccs\n{}\n```\nFin"); await tick();
await end();                          // première phrase dite : la deuxième suit
await end();                          // file vide, tour en cours : pas de micro
log.push(cv.phase);
cv.complete("m1", "La version 2.31 est là. Elle marche.\n```ccs\n{}\n```\nFin."); await tick();
log.push(cv.phase);
cv.turnEnd({ raw: "La version 2.31 est là." }); await tick();
log.push(cv.phase);
await end();
log.push(cv.phase);
cv.close();
out = { log, said: said() };
""")
        self.assertEqual(out["said"], ["La version 2.31 est là.", "Elle marche.", "Fin."])
        self.assertEqual(out["log"], ["speak", "think", "speak", "speak", "listen"])

    def test_coupure_de_parole_vide_la_file(self):
        out = run(FLUX + r"""
const log = [];
cv.partial("m1", "Un. Deux. Tr"); await tick();
cv.tap(); await tick();
log.push(cv.phase);                   // le tour continue : le micro reste fermé
cv.partial("m1", "ois. Quatre. "); cv.complete("m2", "Cinq."); await tick();
cv.turnEnd({ raw: "Cinq." }); await tick();
log.push(cv.phase);
cv.close();
out = { log, said: said(), cancelled: cancelled > 0 };
""")
        self.assertEqual(out, {"log": ["think", "listen"], "said": ["Un. Deux."], "cancelled": True})

    def test_micro_coupe_ignore_la_suite(self):
        out = run(FLUX + r"""
cv.partial("m1", "Un. Deux"); await tick();
cv.toggleMute(); await tick();
cv.complete("m1", "Un. Deux."); cv.turnEnd({ raw: "Un. Deux." }); await tick();
out = { phase: cv.phase, said: said() };
cv.close();
""")
        self.assertEqual(out, {"phase": "paused", "said": ["Un."]})

    def test_accord_demande_pendant_la_lecture(self):
        out = run(FLUX + r"""
cv.complete("m1", "Je lance la commande."); await tick();
cv.permission();
await end();
const asked = cv.phase;
cv.turnStart();
out = { asked, after: cv.phase };
cv.close();
""")
        self.assertEqual(out, {"asked": "permission", "after": "think"})

    def test_voix_neuronale_en_file(self):
        out = run(r"""
const played = [], calls = [];
globalThis.Audio = class { play() { if (!this.src.startsWith("data:")) { played.push(this.src); setTimeout(() => this.onended?.(), 0); } return Promise.resolve(); } pause() {} };
let n = 0;
globalThis.URL.createObjectURL = () => `blob:${n++}`;
globalThis.URL.revokeObjectURL = () => {};
const w = await import("./voice.js?neuronale");
w.useNeuralVoice({ call: async (m, p) => { calls.push(p.text); return { data: btoa("abc"), done: true }; } });
let ended = 0;
const s = w.speakStream({ onEnd: () => { ended += 1; } });
s.add(["Un.", "Deux."]);
await new Promise((r) => setTimeout(r, 20));
s.add(["Trois."]); s.finish();
await new Promise((r) => setTimeout(r, 20));
out = { calls, played, ended };
""")
        self.assertEqual(out, {"calls": ["Un. Deux.", "Trois."], "played": ["blob:0", "blob:1"], "ended": 1})


PIEGES = r"""
const { phrases, PhrasesEnFlux } = await import("./phrases.js");
"""


@unittest.skipUnless(NODE, "node absent")
class PhrasesTest(unittest.TestCase):
    def test_pieges_de_decoupage(self):
        out = run(PIEGES + r"""
out = [
  "La version 2.31 sort. Voir M. Dupont, p. ex. demain etc. et après.",
  "Lis https://a.fr/b.c?x=1. Puis `git add . && git commit` ici.",
  "## Titre\n- un. deux\n2. trois\n> cité\n---\n| a | b |\n|---|---|",
  "Avant.\n```ccs\n{\"a\": 1}. Non. \n```\n~~~~\n```\nnon\n~~~~\nAprès.",
  "Vraiment ?! Oui... « Fini. » **Gras.** Voir [la doc](https://x.fr).",
].map((t) => phrases(t));
""")
        self.assertEqual(out, [
            ["La version 2.31 sort.", "Voir M. Dupont, p. ex. demain etc. et après."],
            ["Lis lien.", "Puis git add . && git commit ici."],
            ["Titre", "un. deux", "trois", "cité", "a, b"],
            ["Avant.", "Après."],
            ["Vraiment ?!", "Oui...", "« Fini. »", "Gras.", "Voir la doc."],
        ])

    def test_flux_caractere_par_caractere(self):
        out = run(PIEGES + r"""
const texte = "M. Martin a 2.31 ans. Voir https://a.fr/x.y ici !\n```py\nprint('a. B')\n```\n1. Un point. Deux\n| c | d |\nOui. Oui.";
const f = new PhrasesEnFlux();
const avant = [];
for (const c of texte) avant.push(...f.morceau("m", c));
const fin = f.complet("m", texte);
out = { avant, fin, entier: phrases(texte), rejeu: f.complet("m", texte) };
""")
        self.assertEqual(out["avant"] + out["fin"], out["entier"])
        self.assertEqual(out["fin"], ["Oui."])
        self.assertEqual(out["rejeu"], [])
        self.assertIn("M. Martin a 2.31 ans.", out["avant"])

    def test_second_bloc_de_texte_du_meme_message(self):
        out = run(PIEGES + r"""
const f = new PhrasesEnFlux();
out = [f.morceau("m", "Un. "), f.complet("m", "Un."), f.morceau("m", "Deux. Tr"),
       f.complet("m", "Deux. Trois."), f.morceau("x", "Reste sans fin"), f.reste()];
""")
        self.assertEqual(out, [[], ["Un."], ["Deux."], ["Trois."], [], ["Reste sans fin"]])


if __name__ == "__main__":
    unittest.main()
