"""Colonne de gauche de la page Sessions : l'arbre des machines (pendant de la version web).

    ▾ 🖥 Ce poste                  [+]      ← machine pilotée, dépliée par défaut
        machine pilotée · 2 en cours
        Tous les projets       12           ← `ProjectList` (projets de ce poste)
        ● GiGit                 4
    ▸ ☁ vps                      [+]      ← serveur CCS appairé, avec sa connexion
        injoignable · 1 ouvert              (nœud grisé hors ligne)

Un nœud déplié montre les projets de sa machine ; l'état déplié est gardé
(`machine_tree.save`). Choisir un projet appelle `on_select(machine, cwd)` (cwd `hub.ALL` :
tous les projets). Les textes d'état viennent de la page (`set_status`) ; la logique est
dans `ccs_app.machine_tree` (pure, testée)."""

import os

from gi.repository import Gtk, Pango

from .. import machine_tree as mt
from .. import session_hub as hub

NOTHING = object()            # aucun projet choisi dans une liste (hub.ALL vaut None : « tous »)


class MachineNode(Gtk.Box):
    """Un nœud : en-tête (flèche, icône, nom, état, « + ») et ses projets dans un volet."""

    def __init__(self, machine, child, on_toggle, on_add):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["ccs-machine"])
        self.machine = machine
        head = Gtk.Box(spacing=6, margin_top=4, margin_bottom=2, margin_start=4, margin_end=4)
        self.arrow = Gtk.Button(css_classes=["flat", "ccs-machine-head"], hexpand=True,
                                tooltip_text="Déplier ou replier")
        inner = Gtk.Box(spacing=8)
        self.arrow_icon = Gtk.Image(icon_name="pan-end-symbolic")
        inner.append(self.arrow_icon)
        inner.append(Gtk.Image(icon_name="network-server-symbolic" if machine.server else "computer-symbolic"))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        texts.append(Gtk.Label(label=machine.name, xalign=0, css_classes=["heading"],
                               ellipsize=Pango.EllipsizeMode.END))
        self.status = Gtk.Label(xalign=0, css_classes=["caption", "dim-label"], ellipsize=Pango.EllipsizeMode.END)
        texts.append(self.status)
        inner.append(texts)
        self.arrow.set_child(inner)
        self.arrow.connect("clicked", lambda *_: on_toggle(machine.id))
        head.append(self.arrow)
        tip = "Ajouter un projet sur le serveur" if machine.server else "Nouvelle session sur ce poste"
        self.add_btn = Gtk.Button(icon_name="list-add-symbolic", css_classes=["flat"], valign=Gtk.Align.CENTER,
                                  tooltip_text=tip)
        self.add_btn.connect("clicked", lambda *_: on_add(machine.id))
        head.append(self.add_btn)
        self.append(head)
        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN, child=child)
        self.append(self.revealer)

    def set_open(self, opened):
        self.revealer.set_reveal_child(opened)
        self.arrow_icon.set_from_icon_name("pan-down-symbolic" if opened else "pan-end-symbolic")

    def is_open(self):
        return self.revealer.get_reveal_child()

    def set_status(self, text, offline):
        self.status.set_label(text)
        if offline:
            self.add_css_class("dim-label")
        else:
            self.remove_css_class("dim-label")
        self.offline = offline


class ServerProjects(Gtk.ListBox):
    """Projets d'un serveur : « Tous les projets » puis chacun (lus par la vue du serveur)."""

    def __init__(self, on_select):
        super().__init__(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["navigation-sidebar"])
        self.on_select = on_select
        self.syncing = False
        self.signature = None
        self.connect("row-selected", self.activated)
        self.show([], NOTHING)

    def show(self, projects, selected):
        signature = tuple(p.get("cwd") for p in projects)
        self.syncing = True
        try:
            if signature != self.signature:
                self.signature = signature
                while (child := self.get_first_child()) is not None:
                    self.remove(child)
                self.append(self.row(hub.ALL, "Tous les projets", None, True))
                for p in projects:
                    self.append(self.row(p["cwd"], p.get("name") or os.path.basename(p["cwd"].rstrip("/")),
                                         p["cwd"], False))
            self.select(selected)
        finally:
            self.syncing = False

    @staticmethod
    def row(cwd, name, tip, heading):
        row = Gtk.ListBoxRow(tooltip_text=tip)
        row.cwd = cwd
        row.set_child(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END, margin_start=4,
                                margin_top=3, margin_bottom=3, css_classes=["heading"] if heading else []))
        return row

    def select(self, cwd):
        """Sélectionne le projet `cwd` (hub.ALL : « Tous les projets », NOTHING : aucun)."""
        self.syncing, was = True, self.syncing
        try:
            row = self.get_first_child()
            while row is not None and (cwd is NOTHING or row.cwd != cwd):
                row = row.get_next_sibling()
            if row is None:
                self.unselect_all()
            else:
                self.select_row(row)
        finally:
            self.syncing = was

    def activated(self, _list, row):
        if not self.syncing and row is not None:
            self.on_select(row.cwd)


class MachineTree(Gtk.ScrolledWindow):
    """L'arbre : ce poste (sa `ProjectList`) puis un nœud par serveur appairé."""

    def __init__(self, projects, on_select, on_add, on_open=None):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.on_select, self.on_add, self.on_open = on_select, on_add, on_open
        self.state = mt.load()
        self.nodes, self.server_lists = {}, {}
        self.names = None
        self.current = (mt.LOCAL, None)        # (machine, projet) choisis
        # Projets de ce poste : la liste existante, à sa hauteur naturelle (l'arbre défile).
        self.projects = projects
        projects.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        projects.set_propagate_natural_height(True)
        projects.set_vexpand(False)
        projects.on_select = lambda cwd: self.choose(mt.LOCAL, cwd)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_bottom=8)
        self.set_child(self.box)
        self.show_machines([])

    def show_machines(self, server_names):
        """(Re)construit les nœuds si la liste des serveurs appairés a changé."""
        names = list(server_names)
        if names == self.names:
            return False
        self.names = names
        for node in self.nodes.values():
            node.revealer.set_child(None)
            self.box.remove(node)
        self.nodes = {}
        for m in mt.roots(names):
            if m.id == mt.LOCAL:
                child = self.projects
            else:
                child = self.server_lists.get(m.id) or ServerProjects(lambda cwd, i=m.id: self.choose(i, cwd))
                self.server_lists[m.id] = child
            node = MachineNode(m, child, self.toggle, self.on_add)
            node.set_open(mt.is_open(self.state, m.id))
            node.set_status(*mt.status(m))
            self.nodes[m.id] = node
            self.box.append(node)
        if self.current[0] not in self.nodes:
            self.current = (mt.LOCAL, None)
        return True

    # ---- dépliage --------------------------------------------------------------------------

    def toggle(self, machine):
        opened = mt.toggle(self.state, machine)
        mt.save(self.state)
        node = self.nodes.get(machine)
        if node is not None:
            node.set_open(opened)
        if opened and self.on_open is not None:
            self.on_open(machine)

    def open(self, machine):
        """Déplie un nœud (machine choisie par une adresse de projet ou un onglet)."""
        if machine in self.nodes and not mt.is_open(self.state, machine):
            self.toggle(machine)

    # ---- sélection -------------------------------------------------------------------------

    def choose(self, machine, cwd):
        self.mark(machine, cwd)
        self.on_select(machine, cwd)

    def mark(self, machine, cwd):
        """Montre le projet choisi dans la liste de sa machine, et aucun dans les autres."""
        self.current = (machine, cwd)
        for name, lst in self.server_lists.items():
            lst.select(cwd if name == machine else NOTHING)
        if machine != mt.LOCAL:
            self.projects.unselect()

    def set_projects(self, machine, projects):
        """Projets d'un serveur, lus par sa vue."""
        lst = self.server_lists.get(machine)
        if lst is not None:
            lst.show(projects, self.current[1] if self.current[0] == machine else NOTHING)

    def set_status(self, machine, text, offline):
        node = self.nodes.get(machine)
        if node is not None:
            node.set_status(text, offline)

    # ---- machines rattachées -----------------------------------------------------------------

    def sync_tabs(self, counts):
        """Rattache ou détache les machines selon leurs onglets ; état gardé s'il change."""
        if mt.sync_attached(self.state, counts):
            mt.save(self.state)

    def to_restore(self):
        return mt.to_restore(self.state, set(self.names or ()))
