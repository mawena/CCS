"""Application native Qt : fil, Markdown, sources ; interface chargée si PyQt6 est là."""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from ccs_app.natif import fil, liens, rendu

ROOT = Path(__file__).resolve().parent.parent
QML = ROOT / "ccs_app" / "natif" / "qml"


def ev(kind, seq=0, **data):
    return {"seq": seq, "ts": 1.0, "event": {"type": kind, **data}}


class FilTest(unittest.TestCase):
    def setUp(self):
        self.ops = []
        self.fil = fil.Fil(lambda op, i: self.ops.append((op, i)))

    def kinds(self):
        return [x["genre"] for x in self.fil.items]

    def test_streamed_text_then_final(self):
        self.fil.receive(ev("TextDelta", 1, msg_id="m", text="Bon"))
        self.fil.receive(ev("TextDelta", 2, msg_id="m", text="jour"))
        self.assertEqual(self.fil.items[0]["blocs"], [])            # dessiné au prochain passage
        self.fil.flush()
        self.assertEqual(self.fil.items[0]["blocs"][0]["html"], "Bonjour")
        self.fil.receive(ev("AssistantText", 3, msg_id="m", text="Bonjour **toi**"))
        self.assertEqual(len(self.fil.items), 1)
        self.assertIn("<b>toi</b>", self.fil.items[0]["blocs"][0]["html"])

    def test_event_already_seen_is_ignored(self):
        self.fil.receive(ev("Notice", 5, text="a"))
        self.assertIsNone(self.fil.receive(ev("Notice", 5, text="a")))
        self.assertEqual(len(self.fil.items), 1)

    def test_tools_are_grouped_and_settled(self):
        self.fil.receive(ev("ToolUse", 1, tool_id="a", name="Bash", input={"command": "ls\npwd"}))
        self.fil.receive(ev("ToolUse", 2, tool_id="b", name="Edit",
                            input={"file_path": "/x", "old_string": "1", "new_string": "2"}))
        self.fil.receive(ev("ToolResult", 3, tool_id="a", text="ok"))
        self.assertEqual(self.kinds(), ["outils"])
        bash, edit = self.fil.items[0]["outils"]
        self.assertEqual((bash["nom"], bash["cible"], bash["fini"], bash["resultat"]), ("Commande", "ls", True, "ok"))
        self.assertEqual([d["signe"] for d in edit["diff"]], ["-", "+"])
        self.assertFalse(edit["fini"])

    def test_subagent_work_stays_in_its_card(self):
        self.fil.receive(ev("ToolUse", 1, tool_id="a", name="Read", input={}, parent_id="p"))
        self.assertEqual(self.fil.items, [])

        self.fil.receive(ev("ToolUse", 2, tool_id="p", name="Task", input={"description": "Relire"}))
        self.fil.receive(ev("ToolUse", 3, tool_id="b", name="Read", input={"file_path": "/x"}, parent_id="p"))
        self.assertEqual(self.kinds(), ["agent"])
        self.assertEqual([x["genre"] for x in self.fil.agents["p"]["fil"].items], ["outils"])

    def test_permission_disappears_when_settled_elsewhere(self):
        self.fil.receive(ev("PermissionRequest", 1, request_id="r", tool_name="Bash", input={"command": "rm x"}))
        self.assertEqual((self.kinds(), self.fil.items[0]["cible"]), (["permission"], "rm x"))
        self.fil.receive(ev("PermissionSettled", 2, request_id="r"))
        self.assertEqual(self.fil.items, [])

    def test_question(self):
        self.fil.receive(ev("PermissionRequest", 1, request_id="r", tool_name="AskUserQuestion", input={
            "questions": [{"question": "Q ?", "multiSelect": True, "options": [{"label": "A"}]}]}))
        self.assertEqual(self.fil.items[0]["questions"],
                         [{"question": "Q ?", "multi": True, "options": [{"label": "A", "detail": ""}]}])

    def test_own_message_is_not_doubled(self):
        self.fil.own.add("n")
        self.fil.user("salut")
        self.fil.receive(ev("UserSent", 1, text="salut", nonce="n"))
        self.fil.receive(ev("UserSent", 2, text="du téléphone", nonce="autre"))
        self.assertEqual([x["texte"] for x in self.fil.items], ["salut", "du téléphone"])

    def test_agent_request_survives_the_turn(self):
        ask = lambda rid, agent: {"event": {"type": "PermissionRequest", "request_id": rid, "agent_id": agent,  # noqa: E731
                                            "tool_name": "Bash", "input": {"command": "ls"}}}
        for item in (ask("a", None), ask("b", "ag"), {"event": {"type": "TurnResult", "ok": True}}, ask("b", "ag")):
            self.fil.receive(item)
        self.assertEqual(list(self.fil.perms), ["b"])
        self.assertEqual([i["id"] for i in self.fil.items if i["genre"] == "permission"], ["b"])
        self.fil.receive({"event": {"type": "TurnResult", "interrupted": True}})
        self.assertEqual(self.fil.perms, {})

    def test_history_goes_above(self):
        self.fil.receive(ev("Notice", 1, text="maintenant"))
        self.fil.history([{"role": "user", "text": "avant"},
                          {"role": "tool", "tool": {"name": "Bash", "target": "ls", "result": "x"}},
                          {"role": "assistant", "text": "fait"}])
        self.assertEqual(self.kinds(), ["moi", "outils", "claude", "note"])
        self.assertEqual(self.ops[-1], ("reset", 0))

    def test_failed_turn_and_limit(self):
        self.fil.receive(ev("TurnResult", 1, ok=False, text="panne"))
        self.fil.receive(ev("TurnResult", 2, ok=False, is_limit=True))
        self.assertEqual([x["niveau"] for x in self.fil.items], ["error", "warning"])


class RenduTest(unittest.TestCase):
    def test_html_is_escaped(self):
        html = rendu.blocks('<img src="http://x/y"> & `<b>`')[0]["html"]
        self.assertNotIn("<img", html)
        self.assertIn("&lt;b&gt;", html)

    def test_unsafe_link_stays_text(self):
        self.assertNotIn("href", json.dumps(rendu.blocks("[x](javascript:alert(1))")))
        self.assertIn('href="https://a.b"', rendu.blocks("[x](https://a.b)")[0]["html"])

    def test_blocks(self):
        kinds = [b["t"] for b in rendu.blocks("# T\n\n- a\n  - b\n\n```py\nx\n```\n\n|a|b|\n|-|-|\n|1|2|\n\n> q\n\n---")]
        self.assertEqual(kinds, ["titre", "puce", "puce", "code", "tableau", "citation", "ligne"])


class LiensTest(unittest.TestCase):
    servers = [SimpleNamespace(url="https://a", name="A", token="t")]

    def test_default_source(self):
        self.assertEqual(liens.default_source("", self.servers), "https://a")
        self.assertEqual(liens.default_source("local", self.servers), "local")
        self.assertEqual(liens.default_source("https://parti", []), "local")

    def test_machine_goes_in_the_address(self):
        t = liens.transport("https://a", "pc 1", items=self.servers)
        self.assertIn("&machine=pc%201", t.address())
        with self.assertRaises(LookupError):
            liens.transport("https://b", items=self.servers)


class InterfaceTest(unittest.TestCase):
    def test_icons_used_exist(self):
        icons = json.loads((ROOT / "ccs_app" / "natif" / "icones.json").read_text(encoding="utf-8"))
        used = set()
        for f in QML.glob("*.qml"):
            text = f.read_text(encoding="utf-8")
            used |= set(re.findall(r'\b(?:icone|nom): "([a-z0-9-]+)"', text))
        used |= set(fil.ICONS.values())
        self.assertEqual(used - set(icons), set())

    def test_no_web_engine(self):
        for f in [*QML.glob("*.qml"), *(ROOT / "ccs_app" / "natif").glob("*.py")]:
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"QtWebEngine|WebView|gi\.repository", f.name)

    def test_functions_missing_from_qt(self):
        """Le moteur JavaScript de Qt ignore ces fonctions : l'erreur n'apparaît qu'à l'usage."""
        missing = (r"\.(flat|flatMap|at|replaceAll|findLast|findLastIndex|toSorted|toReversed|matchAll|trimEnd|"
                   r"trimStart|allSettled|hasOwn)\(|Object\.fromEntries|structuredClone|\bIntl\.|globalThis")
        for f in [*QML.glob("*.qml"), *QML.glob("*.js")]:
            self.assertNotRegex(f.read_text(encoding="utf-8"), missing, f.name)

    def test_ids_are_not_hidden_by_item_properties(self):
        """« id: x » : dans un délégué, « x » désigne la position de l'élément, pas l'objet."""
        for f in QML.glob("*.qml"):
            ids = set(re.findall(r"(?<!\w)id: *(\w+) *(?:[;}\n]|//)", f.read_text(encoding="utf-8")))
            self.assertEqual(ids & {"x", "y", "width", "height", "data", "parent", "text", "color", "state"}, set(), f.name)

    def run_window(self, script):
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "HOME": home, "QT_QPA_PLATFORM": "offscreen", "XDG_RUNTIME_DIR": home}
            r = subprocess.run([sys.executable, str(ROOT / "tests" / script)], env=env, cwd=ROOT,
                               capture_output=True, text=True, timeout=90)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"), r.stderr[-3000:])
        self.assertNotRegex(r.stderr, r"\.qml:\d+")

    @unittest.skipUnless(importlib.util.find_spec("PyQt6"), "PyQt6 absent")
    def test_every_page_loads_without_warning(self):
        self.run_window("natif_charge.py")

    @unittest.skipUnless(importlib.util.find_spec("PyQt6"), "PyQt6 absent")
    def test_tabs_move_and_buttons_answer(self):
        self.run_window("natif_gestes.py")


if __name__ == "__main__":
    unittest.main()
