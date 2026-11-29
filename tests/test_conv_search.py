"""Recherche dans le texte de toutes les conversations (conv_search) : accents et casse ignorés,
extraits et surlignages justes, résultats d'outils ignorés, bornes de nombre et de temps."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from ccs_app import conv_search


def line(kind, text=None, **extra):
    if kind == "user":
        d = {"type": "user", "uuid": extra.pop("uuid", "u"), "timestamp": "2026-11-15T10:00:00Z",
             "message": {"role": "user", "content": text}}
    else:
        d = {"type": "assistant", "uuid": "a-line", "timestamp": "2026-11-15T10:01:00Z",
             "message": {"id": extra.pop("msg_id", "msg_1"), "role": "assistant",
                         "content": [{"type": "text", "text": text}]}}
    d.update(extra)
    return json.dumps(d) + "\n"


class ConvSearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def conv(self, name, *lines, cwd="/p"):
        path = self.dir / f"{name}.jsonl"
        path.write_text("".join(lines), encoding="utf-8")
        return SimpleNamespace(session_id=name, cwd=cwd, title=f"Titre {name}", path=str(path), updated_at=1.0)

    def test_accents_and_case_are_ignored_and_marks_point_at_the_words(self):
        c = self.conv("a", line("user", "Le Déploiement de la PAGE d'accueil", uuid="u1"))
        r = conv_search.search_all("deploiement page", convs=[c])
        self.assertEqual(r["count"], 1)
        hit = r["results"][0]["hits"][0]
        text = hit["excerpt"]
        self.assertEqual([text[s:e] for s, e in hit["marks"]], ["Déploiement", "PAGE"])
        self.assertEqual((hit["role"], hit["msg_id"]), ("user", "u1"))

    def test_every_word_must_be_in_the_same_message(self):
        c = self.conv("a", line("user", "chat noir"), line("assistant", "chien blanc"))
        self.assertEqual(conv_search.search_all("chat chien", convs=[c])["count"], 0)
        self.assertEqual(conv_search.search_all("chien", convs=[c])["count"], 1)

    def test_assistant_text_counts_tool_results_and_sidechains_do_not(self):
        tool = json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": "zorglub dans un outil"}]}}) + "\n"
        c = self.conv("a", tool, line("user", "zorglub d'un sous-agent", isSidechain=True),
                      line("assistant", "Réponse : zorglub trouvé", msg_id="msg_9"))
        r = conv_search.search_all("zorglub", convs=[c])
        self.assertEqual([(h["role"], h["msg_id"]) for h in r["results"][0]["hits"]], [("assistant", "msg_9")])

    def test_excerpt_is_cut_around_the_first_word_on_one_line(self):
        text = "a" * 300 + "\nmot\n" + "b" * 300
        out, marks = conv_search.excerpt(text, ["mot"])
        self.assertTrue(out.startswith("…") and out.endswith("…"))
        self.assertNotIn("\n", out)
        self.assertEqual([out[s:e] for s, e in marks], ["mot"])
        self.assertLess(len(out), conv_search.CONTEXT * 3 + 3)

    def test_expanding_folds_keep_marks_on_the_original_text(self):
        out, marks = conv_search.excerpt("Straße fermée", ["strasse"])
        self.assertEqual([out[s:e] for s, e in marks], ["Straße"])

    def test_short_query_returns_nothing(self):
        c = self.conv("a", line("user", "a b c"))
        self.assertEqual(conv_search.search_all(" a ", convs=[c])["results"], [])

    def test_limits_mark_the_answer_partial(self):
        convs = [self.conv(str(i), *(line("user", f"bonjour {j}", uuid=f"u{j}") for j in range(5))) for i in range(4)]
        r = conv_search.search_all("bonjour", convs=convs, limit=4)
        self.assertEqual(r["count"], 4)
        self.assertEqual([len(x["hits"]) for x in r["results"]], [conv_search.PER_CONV, 1])
        self.assertTrue(r["partial"])
        # derniers messages d'abord
        self.assertEqual(r["results"][0]["hits"][0]["msg_id"], "u4")
        ticks = iter(range(100))
        r = conv_search.search_all("bonjour", convs=convs, seconds=0.1, clock=lambda: next(ticks))
        self.assertTrue(r["partial"])
        self.assertEqual(r["scanned"], 0)

    def test_project_filter_and_unreadable_files(self):
        a = self.conv("a", line("user", "bonjour"), cwd="/a")
        b = self.conv("b", line("user", "bonjour"), cwd="/b")
        gone = SimpleNamespace(session_id="x", cwd="/a", title="", path=str(self.dir / "absent.jsonl"), updated_at=0)
        r = conv_search.search_all("bonjour", convs=[gone, a, b], project="/a")
        self.assertEqual([x["session_id"] for x in r["results"]], ["a"])
        self.assertEqual(r["scanned"], 2)


if __name__ == "__main__":
    unittest.main()
