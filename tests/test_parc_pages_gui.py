"""Pages Recherche et Journal du bureau (GTK, sous Xvfb)."""

import time
import unittest
from unittest import mock

from tests.helpers import HomeTestCase, gui_ready

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
    GTK = gui_ready()
except (ImportError, ValueError):
    GTK = False

if GTK:
    from ccs_app.gui import parc_pages
    from ccs_app.parc import Parc


def tous(w, genre, out=None):
    out = [] if out is None else out
    if isinstance(w, genre):
        out.append(w)
    c = w.get_first_child()
    while c is not None:
        tous(c, genre, out)
        c = c.get_next_sibling()
    return out


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class PagesTest(HomeTestCase):
    def parc(self, ici, ailleurs=None):
        def call(method, **p):
            return {"machines": []} if method == "machines.list" else (ailleurs or {})
        return Parc(call, lambda m, p: ici if m != "search_task" else {"lines": ["fin"]}, lambda: False, "pc", lambda fn: fn())

    def test_recherche(self):
        win = mock.Mock()
        r = {"conversations": [{"session_id": "s1", "cwd": "/p", "title": "Pont & <b>", "path": "/x", "hits": [
                {"role": "user", "excerpt": "le <pont>", "marks": [[3, 9]]}]}],
             "files": [{"root": "/p", "path": "a.py", "name": "a.py", "line": 4, "excerpt": "pont", "marks": [[0, 4]]}],
             "tasks": [{"kind": "task", "id": "1", "title": "T", "state": "done", "cwd": None}], "partial": {}}
        page = parc_pages.RecherchePage(win, self.parc(r, {"conversations": [dict(r["conversations"][0])]}), lambda fn: fn())
        page.entry.set_text("pont")
        page.chercher()
        rows = tous(page.corps, Adw.ActionRow)
        self.assertEqual(len(rows), 4)
        self.assertTrue(any("le <b>&lt;pont&gt;</b>" in x.get_label() for x in tous(rows[0], Gtk.Label)))
        self.assertIn("Ce PC : 3 résultats", page.etat.get_label())
        rows[0].emit("activated")
        win.open_claude.assert_called_once_with("/p", resume="s1", title="Pont & <b>")
        rows[1].emit("activated")
        win.files.open_file.assert_called_once_with("/p/a.py", 4)
        serveur = mock.Mock(url="https://ccs.exemple/")
        with mock.patch("ccs_app.remote.servers.load", return_value=[serveur]):
            rows[3].emit("activated")
        win.terminals.open_remote_chat.assert_called_once()
        page.type.set_selected(2)
        self.assertEqual(len(tous(page.corps, Adw.ActionRow)), 1)
        page.entry.set_text("p")
        page.chercher()
        self.assertEqual(tous(page.corps, Adw.ActionRow), [])

    def test_journal(self):
        now = time.time()
        ici = {"entries": [{"at": now, "type": "root", "action": "exécution", "result": "échec (1)", "machine": "pc", "command": "a && b"}]}
        ailleurs = {"entries": [{"at": now - 3 * 86400, "type": "compte", "action": "bascule", "name": "perso", "result": "ok", "machine": "vps"}]}
        page = parc_pages.JournalPage(self.parc(ici, ailleurs), lambda fn: fn())
        page.ensure_loaded()
        rows = tous(page.corps, Adw.ActionRow)
        self.assertEqual([r.get_title() for r in rows], ["exécution", "bascule · perso"])
        self.assertEqual(page.noms, ["pc", "vps"])
        page.machine.set_selected(2)
        self.assertEqual([r.get_title() for r in tous(page.corps, Adw.ActionRow)], ["bascule · perso"])

    def test_textes(self):
        self.assertEqual(parc_pages.surligner("a&b", [[0, 1], [0, 9]]), "<b>a</b>&amp;b")
        self.assertEqual([parc_pages.ton(t) for t in ("échec", "en attente", "ok")], ["error", "warning", "dim-label"])
        self.assertIsNone(parc_pages.depuis(None))
        self.assertEqual(parc_pages.depuis(7, 8 * 86400), 86400)


if __name__ == "__main__":
    unittest.main()
