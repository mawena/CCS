"""Zone de saisie : messages enregistrés (complétion de `/` et menu ☆). Sous Xvfb."""

import unittest

from tests.helpers import gui_ready

GTK = gui_ready()
if GTK:
    from gi.repository import GLib, Gtk
    from ccs_app.gui.chat_composer import Composer
    from ccs_app.saved_messages import Saved


def spin(ms=100):
    ctx = GLib.MainContext.default()
    end = GLib.get_monotonic_time() + ms * 1000
    while GLib.get_monotonic_time() < end:
        while ctx.iteration(False):
            pass


@unittest.skipUnless(GTK, "affichage graphique requis (CCS_GUI_TESTS=1 sous xvfb-run)")
class SavedInComposerTest(unittest.TestCase):
    def setUp(self):
        self.c = Composer()
        self.win = Gtk.Window()
        self.win.set_child(self.c)
        self.win.present()
        self.addCleanup(self.win.destroy)
        self.saved = [Saved("revue", "Fais une revue du code.\nSois précis.", "global"),
                      Saved("merci", "Merci beaucoup !", "projet")]

    def rows(self):
        out, row = [], self.c.choices.get_row_at_index(0)
        while row is not None:
            out.append(row)
            row = self.c.choices.get_row_at_index(len(out))
        return out

    def test_slash_lists_saved(self):
        self.c.set_commands([("help", "aide"), ("revue-pr", "revue de PR")])
        self.c.set_saved(self.saved)
        self.c.set_text("/rev")
        spin()
        rows = self.rows()
        self.assertEqual([r.kind for r in rows], ["saved", "command"])    # « Mes messages » d'abord
        self.assertEqual(rows[0].insert_text, "Fais une revue du code.\nSois précis.")
        self.assertIsNotNone(rows[0].get_header())                        # en-tête « Mes messages »
        self.c._accept(rows[0])
        self.assertEqual(self.c.text, "Fais une revue du code.\nSois précis.")

    def test_slash_lists_saved_without_commands(self):
        self.c.set_saved(self.saved)
        self.c.set_text("/")
        spin()
        self.assertEqual(len(self.rows()), 2)

    def test_star_menu_inserts(self):
        self.c.set_saved(self.saved)
        self.c.set_text("Avant : ")
        self.c.saved_buttons["merci"].emit("clicked")
        self.assertEqual(self.c.text, "Avant : Merci beaucoup !")

    def test_add_edit_delete_emit_changes(self):
        changes = []
        self.c.connect("saved-changed", lambda _c, items: changes.append([(s.name, s.scope) for s in items]))
        self.c.add_saved("a", "A", "global")
        self.c.update_saved("a", "b", "B", "projet")
        self.c.delete_saved("b")
        self.assertEqual(changes, [[("a", "global")], [("b", "projet")], []])
        self.assertFalse(self.c.add_saved("  ", "vide"))

    def test_star_menu_without_messages(self):
        self.assertEqual(self.c.saved_buttons, {})


@unittest.skipUnless(GTK, "affichage graphique requis (CCS_GUI_TESTS=1 sous xvfb-run)")
class QuoteInComposerTest(unittest.TestCase):
    """Message cité au-dessus de la saisie (« Répondre » sur un message du fil)."""

    def setUp(self):
        self.c = Composer()
        self.win = Gtk.Window()
        self.win.set_child(self.c)
        self.win.present()
        self.addCleanup(self.win.destroy)
        self.sent = []
        self.c.connect("send", lambda c, text, images: self.sent.append((text, c.sent_quote)))

    def test_bar_shows_the_quoted_message(self):
        self.assertFalse(self.c.quote_bar.get_visible())
        self.c.set_quote("claude", "Deux options :\n\n- A\n- B")
        self.assertTrue(self.c.quote_bar.get_visible())
        self.assertEqual(self.c.quote_title.get_label(), "Réponse à Claude")
        self.assertEqual(self.c.quote_label.get_label(), "Deux options : - A - B")
        self.c.set_quote("moi", "x")
        self.assertEqual(self.c.quote_title.get_label(), "Réponse à ton message")

    def test_submit_hands_the_quote_to_the_tab_and_clears_it(self):
        self.c.set_quote("claude", "A ou B ?")
        self.c.set_text("La B")
        self.assertTrue(self.c.submit())
        self.assertEqual(self.sent, [("La B", ("claude", "A ou B ?"))])
        self.assertIsNone(self.c.quote)
        self.assertIsNone(self.c.sent_quote)                       # seulement pendant le signal
        self.assertFalse(self.c.quote_bar.get_visible())

    def test_quote_alone_is_not_sent(self):
        self.c.set_quote("claude", "A ou B ?")
        self.assertFalse(self.c.submit())
        self.assertEqual(self.c.quote, ("claude", "A ou B ?"))

    def test_cancel_button_and_escape(self):
        from gi.repository import Gdk
        self.c.set_quote("claude", "A ou B ?")
        self.c.quote_cancel.emit("clicked")
        self.assertIsNone(self.c.quote)
        self.c.set_quote("claude", "A ou B ?")
        self.c.busy = True
        stops = []
        self.c.connect("stop", lambda *_: stops.append(1))
        self.assertTrue(self.c._on_key(None, Gdk.KEY_Escape, 0, 0))    # d'abord la citation
        self.assertEqual((self.c.quote, stops), (None, []))
        self.assertTrue(self.c._on_key(None, Gdk.KEY_Escape, 0, 0))    # puis l'arrêt de Claude
        self.assertEqual(stops, [1])

    def test_restore_brings_the_quote_back(self):
        self.c.restore("texte", (), ("moi", "message cité"))
        self.assertEqual((self.c.text, self.c.quote), ("texte", ("moi", "message cité")))
        self.assertTrue(self.c.quote_bar.get_visible())
        self.c.clear()
        self.assertIsNone(self.c.quote)


class InputHistoryTest(unittest.TestCase):
    """Logique pure de Haut / Bas (sans affichage)."""

    def setUp(self):
        from ccs_app.gui.chat_composer import InputHistory
        self.h = InputHistory()

    def test_walk_back_and_return_to_draft(self):
        for t in ("un", "deux", "trois"):
            self.h.add(t)
        self.assertEqual(self.h.older("brouillon"), "trois")
        self.assertEqual(self.h.older("trois modifié"), "deux")
        self.assertEqual(self.h.older("deux"), "un")
        self.assertIsNone(self.h.older("un"))                 # rien de plus ancien
        self.assertEqual(self.h.newer(), "deux")
        self.assertEqual(self.h.newer(), "trois")
        self.assertEqual(self.h.newer(), "brouillon")          # brouillon intact
        self.assertIsNone(self.h.newer())                     # hors parcours
        self.assertEqual(self.h.entries, ["un", "deux", "trois"])

    def test_no_empty_nor_consecutive_duplicates(self):
        for t in ("a", "a", "  ", "", "b", "a"):
            self.h.add(t)
        self.assertEqual(self.h.entries, ["a", "b", "a"])

    def test_empty_history(self):
        self.assertIsNone(self.h.older("x"))
        self.assertIsNone(self.h.newer())

    def test_seed_goes_before_sent_messages_once(self):
        self.h.add("nouveau")
        self.h.seed(["vieux", "", "vieux", " moyen ", "nouveau"])
        self.assertEqual(self.h.entries, ["vieux", "moyen", "nouveau"])
        self.h.seed(["autre"])                                 # relecture du journal : ignorée
        self.assertEqual(self.h.entries, ["vieux", "moyen", "nouveau"])

    def test_send_resets_walk(self):
        self.h.add("a")
        self.h.add("b")
        self.h.older("")
        self.h.add("c")
        self.assertIsNone(self.h.pos)
        self.assertEqual(self.h.older(""), "c")


@unittest.skipUnless(GTK, "affichage graphique requis (CCS_GUI_TESTS=1 sous xvfb-run)")
class HistoryKeysTest(unittest.TestCase):
    """Haut / Bas dans la zone de saisie."""

    def setUp(self):
        self.c = Composer()
        self.win = Gtk.Window()
        self.win.set_child(self.c)
        self.win.present()
        self.addCleanup(self.win.destroy)
        self.c.set_history(["ancien"])
        for t in ("premier", "second"):
            self.c.set_text(t)
            self.c.submit()

    def key(self, name, state=0):
        from gi.repository import Gdk
        return self.c._on_key(None, getattr(Gdk, "KEY_" + name), 0, state)

    def cursor_offset(self):
        return self.c.buffer.get_iter_at_mark(self.c.buffer.get_insert()).get_offset()

    def test_up_down_walk_and_restore_draft(self):
        self.c.set_text("brouillon")
        self.assertTrue(self.key("Up"))
        self.assertEqual(self.c.text, "second")
        self.assertEqual(self.cursor_offset(), len("second"))     # curseur en fin de texte
        self.assertTrue(self.key("Up"))
        self.assertTrue(self.key("Up"))
        self.assertEqual(self.c.text, "ancien")
        self.assertFalse(self.key("Up"))                          # plus rien : touche normale
        self.assertTrue(self.key("Down"))
        self.assertTrue(self.key("Down"))
        self.assertTrue(self.key("Down"))
        self.assertEqual(self.c.text, "brouillon")
        self.assertFalse(self.key("Down"))

    def test_only_on_first_or_last_line(self):
        self.c.set_text("ligne 1\nligne 2")
        self.c.buffer.place_cursor(self.c.buffer.get_end_iter())
        spin()
        self.assertFalse(self.key("Up"))                          # curseur sur la 2e ligne
        self.c.buffer.place_cursor(self.c.buffer.get_start_iter())
        self.assertFalse(self.key("Down"))                        # curseur sur la 1re ligne
        self.assertTrue(self.key("Up"))
        self.assertEqual(self.c.text, "second")

    def test_not_with_selection_or_modifier(self):
        from gi.repository import Gdk
        self.c.set_text("abc")
        self.c.buffer.select_range(self.c.buffer.get_start_iter(), self.c.buffer.get_end_iter())
        self.assertFalse(self.key("Up"))
        self.c.buffer.place_cursor(self.c.buffer.get_end_iter())
        self.assertFalse(self.key("Up", Gdk.ModifierType.SHIFT_MASK))
        self.assertFalse(self.key("Up", Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(self.c.text, "abc")

    def test_completion_list_keeps_priority(self):
        self.c.set_commands([("help", "aide"), ("hello", "salut")])
        self.c.set_text("/h")
        spin()
        self.assertTrue(self.c.popover_visible())
        self.assertTrue(self.key("Up"))
        self.assertEqual(self.c.text, "/h")                       # la liste a bougé, pas le texte

    def test_editing_recalled_message_keeps_history(self):
        self.key("Up")
        self.c.set_text("second modifié")
        self.c.submit()
        self.assertEqual(self.c.history.entries, ["ancien", "premier", "second", "second modifié"])
        self.assertIsNone(self.c.history.pos)


if __name__ == "__main__":
    unittest.main()
