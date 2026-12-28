"""Sessions épinglées ou importantes (session_marks), et leur effet sur les listes (session_hub)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from ccs_app import session_hub, session_marks
from tests.test_session_hub import CONVS, HOME


class SessionMarksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_set_keep_and_forget(self):
        self.assertEqual(session_marks.set_mark("s1", pinned=True, now=10), {"pinned": 10, "important": False})
        session_marks.set_mark("s1", pinned=True, important=True, now=99)       # déjà épinglée : l'heure reste
        self.assertEqual(session_marks.load(), {"s1": {"pinned": 10, "important": True}})
        session_marks.set_mark("s1", pinned=False)
        self.assertEqual(session_marks.set_mark("s1", important=False), {})
        self.assertEqual(session_marks.load(), {})
        for bad in ("../x", "", None, "a b"):
            with self.assertRaises(ValueError):
                session_marks.set_mark(bad, pinned=True)

    def test_unreadable_file_is_empty(self):
        p = session_marks.path()
        p.parent.mkdir(parents=True, exist_ok=True)
        for text in ("{", "[]", json.dumps({"version": 9, "marks": {"a": {"pinned": 1}}}),
                     json.dumps({"version": 1, "marks": {"../a": {"pinned": 1}, "b": {"pinned": True}, "c": 3}})):
            p.write_text(text)
            self.assertEqual(session_marks.load(), {})

    def test_pin_follows_a_cleared_chat(self):
        session_marks.set_mark("old", pinned=True, important=True, now=5)
        self.assertTrue(session_marks.follow("old", "new"))
        self.assertEqual(session_marks.load(), {"old": {"pinned": 0, "important": True},
                                                "new": {"pinned": 5, "important": True}})
        session_marks.set_mark("p", pinned=True, now=7)
        session_marks.follow("p", "q")
        self.assertNotIn("p", session_marks.load())
        self.assertFalse(session_marks.follow("rien", "q"))
        self.assertFalse(session_marks.follow(None, "q"))

    def test_lists_put_pinned_first_and_filter_important(self):
        plain = session_hub.build(CONVS, [], home=HOME)
        last_conv, last_project = plain.conversations[-1], plain.entries[-1]
        marks = {last_project.cwd: {"pinned": 3, "important": True}}
        marked = {last_conv.session_id: {"pinned": 4, "important": True}}
        view = session_hub.build(CONVS, [], home=HOME, marks=marks, session_marked=marked)
        self.assertIs(view.conversations[0], last_conv)
        self.assertEqual(view.conversations[1:], plain.conversations[:-1])
        self.assertIs(view.entries[0].cwd, session_hub.ALL)
        self.assertEqual((view.entries[1].cwd, view.entries[1].important), (last_project.cwd, True))
        only = session_hub.build(CONVS, [], home=HOME, marks=marks, session_marked=marked, important=True)
        self.assertEqual(only.conversations, [last_conv])
        self.assertIn(last_project.cwd, [e.cwd for e in only.entries])
        self.assertTrue(only.filtering)


if __name__ == "__main__":
    unittest.main()
