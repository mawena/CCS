"""La feuille de route d'un projet : phases, barres, cases à cocher cliquables.

Lit `ROADMAP.md` (voir `ccs_app/roadmap.py`), le suit sur le disque et le coche au clic en ne
changeant qu'un caractère. Toute lecture ou écriture de fichier passe par un fil.
"""

import weakref
from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk

from .. import roadmap
from .common import in_thread

HIGHLIGHT_S = 20          # durée de la mise en valeur d'une case cochée par un autre
RELOAD_DELAY_MS = 150     # regroupe les rafales d'évènements du disque
OWN_WRITE_S = 2           # après un clic, les évènements du disque ne sont pas « externes »


def _version_key(version):
    return tuple(int(n) for n in "".join(c if c.isdecimal() else " " for c in version).split())


def latest_version(rm):
    """Version la plus haute parmi les phases finies, sinon None."""
    found = [p.version for p in rm.phases if p.finished and p.version]
    try:
        return max(found, key=_version_key) if found else None
    except ValueError:
        return found[-1] if found else None


def gauge(done, total):
    """Barre de progression (`Gtk.LevelBar`) d'une phase."""
    bar = Gtk.LevelBar(min_value=0, max_value=max(total, 1), value=done,
                       valign=Gtk.Align.CENTER, width_request=90)
    bar.add_css_class("ccs-gauge")
    if total and done == total:
        bar.add_css_class("ccs-gauge-ok")
    return bar


class RoadmapView(Gtk.Box):
    """`RoadmapView(cwd, on_ask_create=None, on_do_task=None, source=None)`.
    `on_do_task(task, phase, where)` : bouton ▶ des tâches non cochées ; `where` vaut « chat »
    ou « nuit ». `source` (facultatif, `RemoteRoadmap` d'une session distante) :
    `load(cwd, suivie)` et `toggle(path, line, text)` à la place du disque ; pas de suivi du
    disque (l'espace de session relit), pas de choix d'un fichier local."""

    def __init__(self, cwd, on_ask_create=None, on_do_task=None, source=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, vexpand=True, hexpand=True)
        self.cwd = str(cwd)
        self.source = source
        self.remote = bool(getattr(source, "remote", False))
        self._project = None             # dossier de projet (session distante : lu dans le fil)
        self.on_ask_create = on_ask_create
        self.on_do_task = on_do_task
        self.followed = None             # ROADMAP.md choisi ou suivi (prime sur celui de cwd)
        self.choose_button = None
        self.path = None                 # ROADMAP.md trouvé, ou None
        self.roadmap = None              # dernière feuille lue, ou None
        self.loaded = False
        self.phase_rows = []             # [(Phase, Adw.ExpanderRow)]
        self.task_rows = {}              # numéro de ligne -> ligne de la tâche
        self.header_title = self.header_info = self.ask_button = None
        self.last_toast = None
        self._expanded = {}              # titre de phase -> dépliée ou non
        self._highlight = {}             # numéro de ligne -> texte de la tâche allumée
        self._own_write = False
        self._reload_id = 0
        self._loading = False
        self._again = False
        self._monitor = None
        self._monitored = None

        self.toasts = Adw.ToastOverlay(vexpand=True, hexpand=True)
        self.append(self.toasts)
        self.reload()

    # ---- chargement ---------------------------------------------------------------

    def reload(self):
        """Relit la feuille de route dans un fil, puis met l'affichage à jour."""
        if self._loading:
            self._again = True
            return
        self._loading = True

        followed = self.followed
        if self.source is not None:
            source, cwd = self.source, self.cwd
            in_thread(lambda: source.load(cwd, followed), self._loaded)
            return

        def work():
            path = followed if followed is not None and followed.is_file() else roadmap.find(self.cwd)
            rm = None
            if path is not None:
                try:
                    rm = roadmap.parse(path.read_text(encoding="utf-8", errors="replace"), path)
                except OSError:
                    path = None
            return path, rm

        in_thread(work, self._loaded)

    def follow(self, path):
        """Suit ce ROADMAP.md (celui que Claude lit ou modifie, ou choisi à la main)."""
        path = Path(path)
        if path == self.followed:
            return
        self.followed = path
        self.reload()

    def set_root(self, cwd):
        """Nouveau dossier de projet : la feuille de route est cherchée depuis là."""
        self.cwd, self.followed = str(cwd), None
        self.reload()

    def choose(self, *_):
        """« Choisir une feuille de route… » : un ROADMAP.md (ou un autre .md) sur le disque."""
        dialog = Gtk.FileDialog(title="Choisir une feuille de route")
        md = Gtk.FileFilter(name="Feuilles de route (*.md)")
        md.add_pattern("*.md")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(md)
        dialog.set_filters(filters)
        dialog.set_initial_folder(Gio.File.new_for_path(self.cwd))

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return   # annulé
            if f is not None and f.get_path():
                self.follow(f.get_path())
        dialog.open(self.get_root() if isinstance(self.get_root(), Gtk.Window) else None, None, done)

    def _loaded(self, result):
        self._loading = False
        path, rm = result[:2]
        self._project = result[2] if len(result) > 2 else None
        before = self.roadmap
        self.path, self.roadmap, self.loaded = path, rm, True
        if before is not None and rm is not None and not self._own_write:
            for task in roadmap.newly_done(before, rm):
                self._highlight[task.line] = task.text
                GLib.timeout_add_seconds(HIGHLIGHT_S, self._unlight, task.line, task.text)
        self._highlight = {n: t for n, t in self._highlight.items()
                           if rm is not None and any(x.line == n and x.text == t and x.done
                                                     for p in rm.phases for x in p.tasks)}
        self._watch()
        self._build()
        if self._again:
            self._again = False
            self.reload()

    def _unlight(self, line, text):
        if self._highlight.get(line) == text:
            del self._highlight[line]
            row = self.task_rows.get(line)
            if row is not None:
                row.remove_css_class("ccs-just-done")
        return False

    # ---- suivi du disque ------------------------------------------------------------

    def _watch(self):
        if self.remote:
            return      # le fichier est sur le serveur
        folder = self.path.parent if self.path else Path(self.cwd)
        if self._monitored == folder:
            return
        self.close()
        try:
            monitor = Gio.File.new_for_path(str(folder)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
        except GLib.Error:
            return
        ref = weakref.ref(self)

        def changed(_m, file, other, _event):
            view = ref()
            if view is None:
                return
            names = {f.get_basename() for f in (file, other) if f is not None}
            if roadmap.FILENAME in names:
                view._schedule_reload()

        monitor.connect("changed", changed)
        self._monitor, self._monitored = monitor, folder

    def _schedule_reload(self):
        if self._reload_id:
            GLib.source_remove(self._reload_id)
        ref = weakref.ref(self)

        def fire():
            view = ref()
            if view is not None:
                view._reload_id = 0
                view.reload()
            return False

        self._reload_id = GLib.timeout_add(RELOAD_DELAY_MS, fire)

    def close(self):
        """Arrête le suivi du fichier."""
        if self._monitor is not None:
            self._monitor.cancel()
        self._monitor = self._monitored = None
        if self._reload_id:
            GLib.source_remove(self._reload_id)
            self._reload_id = 0

    # ---- affichage ------------------------------------------------------------------

    def toast(self, text):
        self.last_toast = text
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def _build(self):
        for phase, row in self.phase_rows:
            self._expanded[phase.title] = row.get_expanded()
        self.phase_rows, self.task_rows = [], {}
        self.header_title = self.header_info = self.ask_button = None
        self.toasts.set_child(self._empty() if self.roadmap is None else self._content())

    def _empty(self):
        project = self._project if self.source is not None else roadmap.is_project(self.cwd)
        page = Adw.StatusPage(
            icon_name="view-list-symbolic", vexpand=True, title="Pas de feuille de route",
            description=("Ce projet n'a pas de ROADMAP.md." if project else
                         "Ce dossier n'est pas un projet (pas de dépôt git). La feuille de route "
                         "du projet s'affichera dès que Claude en lira une, ou choisis-la."))
        buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER)
        if self.on_ask_create is not None and project:
            button = Gtk.Button(label="Demander à Claude d'en créer une", css_classes=["suggested-action", "pill"])
            button.connect("clicked", lambda _b: self.on_ask_create())
            buttons.append(button)
            self.ask_button = button
        self.choose_button = None
        if not self.remote:     # un fichier du disque local n'a pas de sens à distance
            self.choose_button = Gtk.Button(label="Choisir une feuille de route…",
                                            css_classes=["pill"])
            self.choose_button.connect("clicked", self.choose)
            buttons.append(self.choose_button)
        page.set_child(buttons)
        return page

    def _content(self):
        rm = self.roadmap
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        finished = sum(1 for p in rm.phases if p.finished)
        name = rm.title or (self.path.parent.name if self.path else "Projet")
        self.header_title = Gtk.Label(label=name, xalign=0, wrap=True, css_classes=["title-3"])
        version = latest_version(rm)
        plural = "phase finie" if finished <= 1 else "phases finies"
        parts = ([f"version {version}"] if version else []) + \
                [f"{finished} {plural} sur {len(rm.phases)}"]
        self.header_info = Gtk.Label(label=" · ".join(parts), xalign=0,
                                     css_classes=["ccs-subtle", "dim-label"])
        box.append(self.header_title)
        box.append(self.header_info)
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        for phase in rm.phases:
            listbox.append(self._phase_row(phase))
        box.append(listbox)
        return Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=box)

    def _phase_row(self, phase):
        row = Adw.ExpanderRow(title=GLib.markup_escape_text(phase.title))
        row.set_expanded(self._expanded.get(phase.title, not phase.finished))
        row.add_suffix(gauge(phase.done_count, phase.total))
        row.add_suffix(Gtk.Label(label=f"{phase.done_count}/{phase.total}",
                                 css_classes=["ccs-count"]))
        for task in phase.tasks:
            row.add_row(self._task_row(task, phase))
        self.phase_rows.append((phase, row))
        return row

    def _task_row(self, task, phase=None):
        row = Adw.ActionRow(title=GLib.markup_escape_text(task.text), title_lines=0)
        check = Gtk.CheckButton(active=task.done, valign=Gtk.Align.CENTER)
        row.add_prefix(check)
        if task.depth:
            check.set_margin_start(16 * task.depth)
        check.connect("toggled", self._clicked, task)
        row.set_activatable_widget(check)
        if self._highlight.get(task.line) == task.text:
            row.add_css_class("ccs-just-done")
        row.check = check
        row.play = None
        row.do_task = lambda where, task=task, phase=phase: self._do_task(task, phase, where)
        if self.on_do_task is not None and not task.done and phase is not None:
            row.play = self._play_button(row)
            row.add_suffix(row.play)
        self.task_rows[task.line] = row
        return row

    def _play_button(self, row):
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for label, where in (("Faire maintenant", "chat"), ("Mettre dans la file de nuit", "nuit")):
            b = Gtk.Button(label=label)
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, w=where: (pop.popdown(), row.do_task(w)))
            box.append(b)
        pop.set_child(box)
        button = Gtk.MenuButton(icon_name="media-playback-start-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text="Faire cette tâche", popover=pop)
        button.add_css_class("flat")
        return button

    def _do_task(self, task, phase, where):
        if self.on_do_task is not None and phase is not None:
            self.on_do_task(task, phase, where)

    # ---- clic sur une case ----------------------------------------------------------

    def _clicked(self, _check, task):
        if self.path is None:
            return
        path = self.path
        self._own_write = True
        GLib.timeout_add_seconds(OWN_WRITE_S, self._own_done)

        def finish(ok):
            if not ok:
                self.toast("La feuille de route a changé, relue")
            self.reload()

        toggle = self.source.toggle if self.source is not None else roadmap.toggle
        in_thread(lambda: toggle(path, task.line, task.text), finish)

    def _own_done(self):
        self._own_write = False
        return False
