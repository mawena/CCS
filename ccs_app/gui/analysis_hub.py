"""Onglet Analyse : l'analyse (où part l'usage, conseils), l'historique (courbes, journal des
bascules), la recherche et le journal des actions sur toutes les machines, derrière un sélecteur."""

from gi.repository import Gtk

from .analysis import AnalysisPage
from .common import load_state
from .history import HistoryPage
from .parc_pages import JournalPage, RecherchePage

SUBS = ("analysis", "history", "search", "journal")


class AnalysisHub(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.analysis = AnalysisPage(window)
        self.history = HistoryPage(window)
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_titled(self.analysis, "analysis", "Analyse")
        self.stack.add_titled(self.history, "history", "Historique")
        self.search = RecherchePage(window)
        self.journal = JournalPage()
        self.stack.add_titled(self.search, "search", "Recherche")
        self.stack.add_titled(self.journal, "journal", "Journal")
        self.switcher = Gtk.StackSwitcher(stack=self.stack, halign=Gtk.Align.CENTER,
                                          margin_top=10, margin_bottom=4)
        self.append(self.switcher)
        self.append(self.stack)
        self.stack.connect("notify::visible-child-name", lambda *_: self.on_shown())

    def current(self):
        return self.stack.get_visible_child_name()

    def show(self, sub=None):
        """Choisit une partie de `SUBS` (None : celle déjà affichée)."""
        if sub in SUBS:
            self.stack.set_visible_child_name(sub)
        self.on_shown()

    def on_shown(self):
        """Charge la partie visible (l'onglet vient d'être affiché, ou la partie a changé)."""
        if self.current() == "history":
            self.history.render(load_state(), self.window.store)
        elif self.current() == "search":
            self.search.entry.grab_focus()
        elif self.current() == "journal":
            self.journal.ensure_loaded()
        else:
            self.analysis.ensure_loaded()

    def reload(self, state, store, visible):
        """Nouveau relevé : la partie visible se met à jour (si l'onglet est affiché), l'autre
        garde la dernière version pour son prochain affichage."""
        if visible and self.current() == "analysis":
            self.analysis.budgets.refresh()
        if visible and self.current() == "history":
            self.history.render(state, store)
        else:
            self.history.last = (state, store)
