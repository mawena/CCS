"""Onglet de chat : messages, zone de saisie et barre, reliés au moteur `chat_engine`.

Pour la page Terminaux, un `ChatTab` se présente comme un `TerminalTab` (même interface :
`state`, `panel`, `page`, `focus`, `hang_up`, `update_page`, `attention`, `refresh_queue`,
`toggle_queue`, `send_auto`, `show_notice`, `apply_colors`, `set_title`, `spawn`,
`foreground_busy`, `queue_reason`, `limits_done`) et tient à jour un `terminal.TabState` :
la file de messages, la reprise après une limite et les alertes marchent sans changement.

Signaux : `open-file(path, line)` et `show-diff(path, ancien, nouveau)`, pour l'espace de
session (panneau Fichiers).
"""

import base64
import dataclasses
import os
import re
import threading
import time
import uuid

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from .. import chat_engine, codex_engine, chat_options, chat_protocol as proto, context_alert, file_history, preview  # noqa: E402
from .. import chat_quote, message_tags, roadmap, saved_messages, sessions, settings, shell_command  # noqa: E402
from .. import subagents, terminal, token_use  # noqa: E402
from ..chat_options import ChatOptions  # noqa: E402
from ..server import events as bridge_events  # noqa: E402
from .chat_bar import ChatBar  # noqa: E402
from .chat_composer import Composer  # noqa: E402
from . import phone_hub  # noqa: E402
from . import chat_messages  # noqa: E402
from .chat_messages import MessageList, PermissionCard, TodosBar, tool_label, tool_target  # noqa: E402
from .common import in_thread  # noqa: E402

SUSPEND_CHECK_S = 60
FILE_SCAN_MAX = 20_000
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "dist", "build", "target", "site-packages"}
LINK_LINE = re.compile(r"^(?P<path>.*?)(?::(?P<line>\d+)(?::\d+)?|#L(?P<hl>\d+))?$")
NOT_STARTED = ("stopped", "suspended")


def scan_files(root, limit=FILE_SCAN_MAX):
    """Fichiers du projet (chemins relatifs), sans dossiers cachés ni dépendances."""
    out = []
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(names):
            if not name.startswith("."):
                out.append(os.path.relpath(os.path.join(base, name), root))
                if len(out) >= limit:
                    return out
    return out


def _thousands(n):
    """12 345 → « 12 345 » (espace insécable fine)."""
    return f"{int(n):,}".replace(",", "\u202f")


class _NoTerm:
    """Ce que la page Terminaux attend d'un `tab.term` (changement de police du bureau) : rien."""

    def set_font(self, _font):
        pass


AGENT_TOOLS = ("Task", "Agent")   # outils qui lancent un sous-agent


JOURNAL_TAIL = 2 * 1024 * 1024   # fin du journal relue pour les avis de fin des sous-agents de fond


class _Agent:
    """Un sous-agent lancé par Claude dans ce chat : sa pastille et sa vue."""

    def __init__(self, name, messages, view, pill, spinner, icon, background=False):
        self.name, self.messages, self.view, self.pill = name, messages, view, pill
        self.spinner, self.icon = spinner, icon
        self.background = background
        self.done = False
        self.card = None


def _duration(seconds):
    """Durée lisible : « 42 s », « 3 min 05 », « 1 h 02 » (comme le volet web)."""
    if seconds is None:
        return ""
    if seconds < 60:
        return f"{max(0, round(seconds))} s"
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} min {round(seconds % 60):02d}"
    return f"{minutes // 60} h {minutes % 60:02d}"


def is_slash_command(text):
    """Commande de Claude Code (`/clear`, `/compact`…) : un `/` suivi d'une lettre, en tête."""
    return re.match(r"\s*/[A-Za-z]", text or "") is not None


class ChatTab(Gtk.Box):
    """Un chat (voir le docstring du module)."""

    __gsignals__ = {
        "open-file": (GObject.SignalFlags.RUN_FIRST, None, (str, int)),
        "show-diff": (GObject.SignalFlags.RUN_FIRST, None, (str, str, str)),
        # une action de Claude (nom de l'outil, entrée) : l'espace de session suit le projet
        "tool-used": (GObject.SignalFlags.RUN_FIRST, None, (str, object)),
    }

    def __init__(self, owner, launch, options=None, history_path=None, claude=None, environ=None,
                 engine_factory=None, remote=None, history_reader=None, bridged=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.owner = owner
        self.remote = remote                      # nom du serveur CCS d'un chat distant
        self.bridged = bridged                    # chat local tenu par le pont local (vu partout)
        self._history_reader = history_reader
        self.launch = launch
        self.options = options if options is not None else chat_options.from_args(launch.extra_args)
        self.state = terminal.TabState("claude", launch.cwd, launch.title, launch.session_id,
                                       extra_args=launch.extra_args)
        self.page = None
        self.limits_done = set()
        self.queue_reason = None
        self.term = _NoTerm()
        self._turn_done = False
        self._pending = None        # (texte, images, citation) envoyé, sans tour terminé : rendu si le démarrage échoue
        self._error_notice = None
        self._closed = False
        self._files = None
        self._thinking = False

        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        self.messages = MessageList(on_diff=lambda p, o, n: self.emit("show-diff", p, o, n),
                                    on_open=lambda p, line: self.emit("open-file", p, line),
                                    on_link=self.open_link, base_dir=launch.cwd,
                                    on_older=self._show_older, on_rewind=self.rewind_from_bubble,
                                    on_reply=self._on_reply, on_tag=self._on_tag,
                                    on_send=lambda text: self._on_send(None, text, ()))
        self.composer = Composer(base_dir=launch.cwd)
        self.bar = ChatBar()
        self.bar.set_options(self.options)
        self.messages_overlay = Gtk.Overlay(child=self.messages, vexpand=True)
        self.messages_overlay.add_overlay(self.messages.new_button)   # « ↓ Nouveaux messages »
        # Sous-agents : une pastille par sous-agent au-dessus du fil, chacun sa vue (comme VS Code).
        self.agents = {}                                              # tool_use_id -> _Agent
        self._turn_started, self._cost_seen = None, 0.0               # bilan de chaque tour
        self.view_stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.view_stack.add_named(self.messages_overlay, "principale")
        self.agent_pills = Gtk.Box(spacing=6)
        self.main_pill = Gtk.ToggleButton(label="Conversation principale", active=True,
                                          css_classes=["pill", "small"])
        self.main_pill.connect("toggled", lambda b: b.get_active() and self.show_agent(None))
        self.agent_pills.append(self.main_pill)
        # Volet « Travaux » : arbre des sous-agents (imbrication, état, durée, étapes), en direct
        self.works = subagents.Subagents()
        self.works_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=8,
                                  margin_bottom=8, margin_start=8, margin_end=8)
        self.works_pop = Gtk.Popover(child=Gtk.ScrolledWindow(child=self.works_list, min_content_width=380,
                                                              max_content_height=520, propagate_natural_height=True))
        self.works_pop.connect("show", lambda *_a: self._works_refresh())
        self.works_btn = Gtk.MenuButton(label="Travaux", popover=self.works_pop, css_classes=["pill", "small"],
                                        tooltip_text="Arbre des sous-agents de la conversation")
        self.agent_bar = Gtk.Box(spacing=6, visible=False, margin_start=12, margin_end=12, margin_top=6)
        self.agent_bar.append(Gtk.ScrolledWindow(child=self.agent_pills, hexpand=True,
                                                 vscrollbar_policy=Gtk.PolicyType.NEVER,
                                                 propagate_natural_height=True))
        self.agent_bar.append(self.works_btn)
        self.todos_bar = TodosBar()           # liste de tâches épinglée au-dessus de la saisie
        self.progress_bar = Gtk.Box(visible=False, margin_start=12, margin_end=12, margin_top=4)
        self._progress_timer = None           # relecture différée de l'avancement (`ccs chat avancement`)
        self.offline_banner = Adw.Banner(title="Serveur injoignable : reconnexion…", revealed=False)
        self._roadmap_task = None             # (chemin, texte, phase) de la tâche lancée d'un clic
        self._phone_ids = {}                  # id de demande du chat → id de demande du téléphone
        self._shells = []                     # commandes `!` en cours (ShellRun)
        self._shell_notes = []                # sorties à joindre au prochain message
        self._context_heavy = False           # contexte au-dessus du seuil (alerte déjà montrée)
        self._cache_expired = None            # CacheExpired pas encore suivi d'un tour : confirmer l'envoi
        self._auto_compact = context_alert.AutoCompact()   # compactage automatique (chat local)
        self.task_banner = Gtk.Box(spacing=8, visible=False, margin_start=12, margin_end=12,
                                   margin_top=4, margin_bottom=4)
        self.task_banner.add_css_class("toolbar")
        self.task_banner_label = Gtk.Label(label="Tâche finie ?", xalign=0, hexpand=True, wrap=True)
        self.task_check = Gtk.Button(label="Cocher", css_classes=["suggested-action"])
        self.task_later = Gtk.Button(label="Pas encore")
        for w in (self.task_banner_label, self.task_check, self.task_later):
            self.task_banner.append(w)
        self.task_check.connect("clicked", lambda _b: self._check_task_box())
        self.task_later.connect("clicked", lambda _b: self.task_banner.set_visible(False))
        self._build_search()
        self._build_tags_panel()
        for w in (self.offline_banner, self.search_bar, self.tags_panel, self.agent_bar, self.view_stack,
                  self.progress_bar, self.todos_bar, self.task_banner, self.composer, self.bar):
            self.panel.append(w)
        self.append(self.panel)

        self.composer.set_file_source(self._file_source)
        self.composer.connect("send", self._on_send)
        self.composer.connect("saved-changed", self._on_saved_changed)
        in_thread(lambda: saved_messages.load(launch.cwd), self._set_saved)
        self.composer.connect("cycle-rights", lambda *_: self.bar.cycle_rights())
        self.composer.connect("stop", lambda *_: self.stop_turn())
        self.composer.connect("voice-error", lambda _c, text: self.messages.add_notice(text, "warning"))
        self.composer.connect("queue-edit", lambda _c, i, text, old: self.edit_message(i, text, old))
        self.composer.connect("queue-move", lambda _c, i, d: self.move_message(i, d))
        self.composer.connect("queue-remove", lambda _c, i: self.remove_message(i))
        self.composer.connect("queue-send-now", lambda _c, i: self.send_message_now(i))
        self.bar.connect("changed", self._on_options)

        on_event = lambda ev: GLib.idle_add(self._dispatch, ev)  # noqa: E731
        if engine_factory is not None:      # chat d'un serveur CCS (même interface que le local)
            self.engine = engine_factory(launch.cwd, launch.session_id, self.options, on_event)
        else:
            self.engine = codex_engine.make_session(launch.cwd, launch.session_id, self.options,
                                                    on_event=on_event, claude=claude, environ=environ)
        self._history_path = history_path
        self._load_history(history_path)
        self._tags_sid = None                 # conversation dont les étiquettes sont chargées
        self.reload_tags()
        GLib.timeout_add_seconds(SUSPEND_CHECK_S, self._tick)

    # ---- historique ----------------------------------------------------------------------

    def _load_history(self, history_path, then=None):
        path = history_path
        if path is None and self.state.session_id:
            path = sessions.transcript_path(self.state.cwd, self.state.session_id)
        reader = self._history_reader or preview.read_messages
        if path is None or (self._history_reader is None and not os.path.exists(path)):
            if then is not None:
                then()
            return

        def read():
            try:
                messages = reader(path)
            except (OSError, ValueError):
                return [], {}
            pics = {}                                # images jointes, relues du journal local
            if self._history_reader is None:
                for m in messages:
                    if getattr(m, "images", 0) and m.uuid:
                        try:
                            pics[m.uuid] = [(i["media_type"], base64.b64decode(i["data"]))
                                            for i in preview.read_images(path, m.uuid)]
                        except (OSError, ValueError):
                            pass
            return messages, pics

        def show(result):
            messages, pics = result
            if messages and not self._closed:
                self.messages.load_history(messages, pics)
                # Haut / Bas dans la saisie : les messages déjà envoyés de cette conversation
                self.composer.set_history([chat_quote.source_text(m.text or "") for m in messages
                                           if m.role == preview.USER])
            if then is not None and not self._closed:
                then()
        in_thread(read, show)

    def _show_older(self):
        """« Afficher » les messages retirés par l'élagage : le fil est relu depuis le journal
        (les plus anciens se construisent en remontant). Pas pendant un tour : le fil vivant
        porte la réponse en cours."""
        if self._engine_busy():
            self.messages.older_label.set_label("Disponible quand Claude aura fini de répondre.")
            return
        self.messages.reset()
        self._load_history(self._history_path)

    # ---- interface attendue par TerminalsPage --------------------------------------------

    def spawn(self, launch=None):
        """« Lance » l'onglet : le chat est prêt, mais `claude` ne démarre qu'au premier envoi."""
        if launch is not None:
            self.launch = launch
            if launch.session_id and launch.session_id != self.engine.session_id:
                self.engine.session_id = launch.session_id
                self.state.session_id = launch.session_id
        st = self.state
        st.exit_status, st.state, st.waiting_for = None, "idle", None
        st.running = True
        st.busy_since = st.typed_at = st.sent_at = st.queued_at = st.limit_at = None
        st.state_since = time.time()
        self._turn_done = False
        self._dismiss_error()
        self.composer.set_enabled(True)
        self.owner.changed(self)
        self.owner.emit("tab-started", self)

    def relaunch(self):
        """Après une erreur de démarrage : le message qui n'est pas parti revient dans la zone
        de saisie, le prochain envoi relance `claude` (`--resume`)."""
        self.spawn()
        self.focus()

    def focus(self):
        self.composer.focus()

    def foreground_busy(self):
        return False

    def hang_up(self):
        """Ferme le chat : `claude` s'arrête (stdin fermé, puis SIGTERM, puis SIGKILL), la
        conversation est déjà enregistrée par Claude Code."""
        self._closed = True
        self._settle_phone()
        for run in list(self._shells):
            run.stop()
        engine = self.engine
        threading.Thread(target=engine.stop, daemon=True).start()
        self.composer.cancel_dictation()
        reading = chat_messages.SPEAKER.key
        if reading is not None and reading.is_ancestor(self.messages):
            chat_messages.SPEAKER.stop()

    def detach(self):
        """Fermeture de l'application : un chat tenu par le pont local continue d'y tourner (les
        autres appareils le suivent) ; sinon, comme `hang_up`."""
        detach = getattr(self.engine, "detach", None) if self.bridged else None
        if detach is None:
            self.hang_up()
            return
        self._closed = True
        self._settle_phone()
        for run in list(self._shells):
            run.stop()
        detach()

    def suspend_if_idle(self, idle_s):
        """Met `claude` en veille s'il est resté au repos `idle_s` secondes."""
        return self.engine.suspend_if_idle(time.time(), idle_s)

    def _tick(self):
        if self._closed:
            return False
        try:
            minutes = int(settings.load_settings().get("chat", {}).get("idle_suspend_min", 0))
        except (TypeError, ValueError, AttributeError):
            minutes = 0
        if minutes > 0 and self.engine.suspend_if_idle(time.time(), minutes * 60):
            self.state.pid = None
        return True

    def apply_colors(self, dark):
        self.messages.set_dark(dark)
        self.composer.set_dark(dark)

    def set_account(self, name, color, usage=None):
        """Compte et couleur montrés à droite de la barre."""
        self.bar.set_account(name, color, usage)

    def show_notice(self, text):
        self.messages.add_notice(text, "info")
        self.attention()

    def set_title(self, title):
        if title and title != self.state.title:
            self.state.title = title
            self.update_page()
            self.owner.schedule_save()

    def attention(self):
        if self.page and not (self.owner.shown(self) and self.owner.on_screen()):
            self.page.set_needs_attention(True)
            self.owner.update_badge()

    def display_title(self):
        return f"{self.state.title} · {self.remote}" if self.remote else self.state.title

    def remote_state(self, state):
        """État de la connexion au serveur d'un chat distant : bandeau pendant une coupure."""
        if state == "offline":
            self.offline_banner.set_title("Pont local injoignable : reconnexion…" if self.bridged
                                          else "Serveur injoignable : reconnexion…")
            self.offline_banner.set_revealed(True)
        elif state == "auth":
            self.offline_banner.set_title("Le serveur refuse ce PC : appaire-le de nouveau (Réglages → Serveurs CCS).")
            self.offline_banner.set_revealed(True)
        elif state in ("online", "reconnected"):
            self.offline_banner.set_revealed(False)

    def update_page(self):
        if self.page is None:
            return
        self.page.set_title(self.display_title())
        where = sessions.project_name(self.state.cwd)
        self.page.set_tooltip("\n".join([self.state.title, f"{where} · {self.state.cwd}"]))
        loading, icon, tooltip = terminal.indicator(self.state)
        self.page.set_loading(loading)
        self.page.set_indicator_icon(Gio.ThemedIcon.new(icon) if icon else None)
        self.page.set_indicator_tooltip(tooltip or "")
        if self.owner.is_split():
            self.owner.split_view.update(self)

    # ---- envoi ---------------------------------------------------------------------------

    def _engine_busy(self):
        return self.engine.state in ("busy", "permission", "starting")

    def _on_send(self, _composer, text, images, quoted=None, confirmed=False):
        """Entrée dans la zone de saisie : envoi tout de suite, même pendant que Claude travaille
        (la CLI le lit en cours de route ou juste après ; la page n'a rien à mettre en file)."""
        self.state.typed_at = time.time()
        if not confirmed:
            quoted = self.composer.sent_quote   # message cité par « Répondre » : (auteur, texte)
        if (self._cache_expired is not None and not confirmed and not is_slash_command(text)
                and not text.lstrip().startswith("!")):
            self._confirm_expired(text, images, quoted)
            return
        command = text.strip()[1:].strip() if text.lstrip().startswith("!") and not images else ""
        if command:
            self._run_shell(command)        # une commande `!` ne part pas chez Claude
            if quoted:
                self.composer.set_quote(*quoted)    # la citation attend le prochain message
            return
        if is_slash_command(text) and not images:
            # `/clear`, `/compact`… : la CLI ne les reconnaît qu'en tête du message, seuls ;
            # sorties `!` et citation attendent le prochain message.
            if not self._send(text.strip()):
                self.composer.restore(text, images, quoted)
            elif quoted:
                self.composer.set_quote(*quoted)
            return
        prefix = "".join(self._shell_notes)
        if not self._send(text, images, prefix=prefix, quoted=quoted):
            self.composer.restore(text, images, quoted)
        else:
            self._shell_notes = []

    def _on_reply(self, author, text):
        """« Répondre » sur un message du fil : il est cité au-dessus de la saisie."""
        self.composer.set_quote(author, text)
        self.composer.focus()

    def _run_shell(self, command):
        """Commande `!` : lancée dans le dossier du projet, montrée dans une carte ; sa sortie
        est ajoutée en tête du prochain message envoyé à Claude."""
        card = self.messages.add_shell_card(command)
        run = shell_command.ShellRun(command, self.launch.cwd,
                                     dispatch=lambda f: GLib.idle_add(lambda: (f(), False)[1]))
        self._shells.append(run)

        def done(code, text, truncated):
            if run in self._shells:
                self._shells.remove(run)
            card.set_output(code, text, truncated)
            shown = text + ("\n[sortie tronquée]" if truncated else "")
            self._shell_notes.append(
                f"J'ai lancé `{command}` dans le dossier du projet (code {code}) :\n```\n{shown}\n```\n\n")
        card.stop_button.connect("clicked", lambda _b: run.stop())
        run.start(done)

    def _send(self, text, images=(), prefix="", quoted=None):
        """Envoie au moteur et montre la bulle ; faux si Claude ne démarre pas. Pendant un tour,
        le message part aussi tout de suite (bulle marquée « envoyé pendant que Claude travaille »).
        `quoted` (auteur, texte) : message cité, placé en tête du texte envoyé (`chat_quote.compose`)."""
        during = self._engine_busy()
        self.todos_bar.new_turn()
        if not during and not self.state.running:
            self.spawn()
        sent, shown = prefix + text, text
        if quoted:
            sent, shown = chat_quote.compose(*quoted, sent), chat_quote.compose(*quoted, shown)
        # identifiant du message, repris par Claude Code pour sa ligne du journal (étiquettes)
        uid = str(uuid.uuid4())
        if not self.engine.send(sent, images, uuid=uid):
            if not self._engine_busy():
                self._start_failed("Claude Code n'a pas pu démarrer.")
            return False
        self.messages.add_user(shown, images, during=during, msg_id=uid)
        if during:
            return True
        self._turn_started = time.time()
        self._pending = (text, list(images), quoted)
        self._turn_done = False
        self._on_state(chat_engine.StateChanged("busy"))   # tout de suite : la page lit cet état
        return True

    def send_auto(self, text):
        """Envoi décidé par l'application (reprise après une limite, file de messages, « créer
        une feuille de route »). Un chat sans processus — c'est le cas de tout chat ouvert ou
        rouvert par la page Sessions — le lance comme un envoi au clavier (`_send`) ; seule une
        conversation ouverte ailleurs (lecture seule) refuse."""
        if getattr(self, "elsewhere_pid", None):
            return False
        if not self._send(text):
            return False
        self.state.sent_at = time.time()
        return True

    # ---- messages enregistrés ------------------------------------------------------------

    def _set_saved(self, items):
        if not self._closed:
            self.composer.set_saved(items)

    def _on_saved_changed(self, _composer, items):
        """Le menu ☆ a changé la liste : chaque portée (commune, projet) est réécrite."""
        cwd = self.launch.cwd

        def work():
            for scope in saved_messages.SCOPES:
                try:
                    saved_messages.save(scope, saved_messages.with_hidden(scope, items, cwd), cwd)
                except (OSError, ValueError):
                    pass
        in_thread(work, lambda _r: None)

    # ---- chercher dans le fil (Ctrl+F) ---------------------------------------------------

    def _build_search(self):
        self.search_bar = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry(hexpand=True, placeholder_text="Chercher dans la conversation")
        self.find_label = Gtk.Label(label="", width_chars=14)
        self.find_label.add_css_class("dim-label")
        prev = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Précédent (Maj+Entrée)",
                          css_classes=["flat"])
        nxt = Gtk.Button(icon_name="go-down-symbolic", tooltip_text="Suivant (Entrée)",
                         css_classes=["flat"])
        box = Gtk.Box(spacing=6)
        for w in (self.search_entry, self.find_label, prev, nxt):
            box.append(w)
        self.search_bar.set_child(box)
        self.search_bar.connect_entry(self.search_entry)
        self.search_entry.connect("search-changed", self._find_changed)
        self.search_entry.connect("activate", lambda _e: self.find_step(1))
        prev.connect("clicked", lambda _b: self.find_step(-1))
        nxt.connect("clicked", lambda _b: self.find_step(1))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._find_key)
        self.search_entry.add_controller(keys)
        self.search_bar.connect("notify::search-mode-enabled", self._find_mode)
        shortcuts = Gtk.ShortcutController()
        shortcuts.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("<Control>f"),
                                            action=Gtk.CallbackAction.new(
                                                lambda *_a: (self.open_find(), True)[1])))
        self.add_controller(shortcuts)

    def open_find(self):
        self.search_bar.set_search_mode(True)
        self.search_entry.grab_focus()

    def _find_mode(self, bar, _p):
        if not bar.get_search_mode():
            self.messages.find_clear()
            self.find_label.set_label("")

    def _find_key(self, _ctrl, keyval, _code, state):
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & Gdk.ModifierType.SHIFT_MASK:
            self.find_step(-1)
            return True
        return False

    def _find_changed(self, entry):
        query = entry.get_text()
        if not query.strip():
            self.messages.find_clear()
            self.find_label.set_label("")
        elif self.messages.trimmed():
            # fil élagué : relire le journal d'abord (comme « Afficher »), sauf pendant un tour
            if self._engine_busy():
                self.find_label.set_label("Disponible quand Claude aura fini de répondre.")
                self._run_find(query, keep_label=True)
            else:
                self.messages.reset()
                self._load_history(self._history_path, then=lambda: self._run_find(query))
        else:
            self._run_find(query)

    def _run_find(self, query, keep_label=False):
        if query != self.search_entry.get_text():
            return                                  # la saisie a changé depuis
        n = self.messages.find(query)
        if keep_label:
            return
        self.find_label.set_label(f"{self.messages.find_position()} / {n}" if n else "Aucun résultat")

    def find_step(self, direction):
        if direction > 0:
            self.messages.find_next()
        else:
            self.messages.find_prev()
        n = self.messages.find_count()
        if n:
            self.find_label.set_label(f"{self.messages.find_position()} / {n}")

    # ---- étiquettes sur les messages -----------------------------------------------------

    def _build_tags_panel(self):
        """Volet « Étiquettes » (Ctrl+Maj+E) : les messages étiquetés, groupés par étiquette ; un
        clic défile jusqu'au message."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=12, margin_end=12,
                      margin_top=6, margin_bottom=6)
        head = Gtk.Box(spacing=6)
        head.append(Gtk.Label(label="Étiquettes", xalign=0, hexpand=True, css_classes=["heading"]))
        close = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Fermer (Ctrl+Maj+E)",
                           css_classes=["flat", "circular"])
        close.connect("clicked", lambda _b: self.toggle_tags(False))
        head.append(close)
        box.append(head)
        self.tags_note = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], visible=False)
        box.append(self.tags_note)
        self.tags_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.append(Gtk.ScrolledWindow(child=self.tags_list, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      propagate_natural_height=True, max_content_height=260))
        box.append(Gtk.Separator())
        self.tags_panel = Gtk.Revealer(child=box, reveal_child=False,
                                       transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        shortcuts = Gtk.ShortcutController()
        shortcuts.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("<Control><Shift>e"),
                                            action=Gtk.CallbackAction.new(
                                                lambda *_a: (self.toggle_tags(), True)[1])))
        self.add_controller(shortcuts)

    def toggle_tags(self, show=None):
        show = not self.tags_panel.get_reveal_child() if show is None else show
        self.tags_panel.set_reveal_child(show)
        if show:
            self._set_tags_note("")
            self._fill_tags_panel()
            self.reload_tags()            # à jour (étiquettes posées ailleurs, suggestions)

    def _set_tags_note(self, text):
        self.tags_note.set_label(text)
        self.tags_note.set_visible(bool(text))

    def _fill_tags_panel(self):
        child = self.tags_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.tags_list.remove(child)
            child = nxt
        groups = message_tags.by_tag(self.messages.tagged())
        if not groups:
            self.tags_list.append(Gtk.Label(
                label="Aucun message étiqueté. Survolez un message et cliquez sur l'étiquette pour en poser une.",
                xalign=0, wrap=True, css_classes=["dim-label"]))
            return
        for tag, items in groups:
            self.tags_list.append(Gtk.Label(label=f"{tag} ({len(items)})", xalign=0, margin_top=4,
                                            css_classes=["heading"]))
            for msg_id, entry in items:
                who = "Vous" if message_tags.clean_role(entry.get("role")) == message_tags.USER else "Claude"
                line = Gtk.Label(label=f"{who} : {entry.get('excerpt') or '…'}", xalign=0,
                                 ellipsize=Pango.EllipsizeMode.END)
                button = Gtk.Button(child=line, css_classes=["flat"], tooltip_text="Aller au message")
                button.msg_id = msg_id
                button.connect("clicked", lambda b: self.go_to_message(b.msg_id))
                self.tags_list.append(button)

    def go_to_message(self, msg_id, again=True):
        """Défile jusqu'au message étiqueté ; fil élagué : relu d'abord depuis le journal."""
        if self.messages.show_message(msg_id):
            self._set_tags_note("")
            return True
        if again and self.messages.trimmed():
            if self._engine_busy():
                self._set_tags_note("Ce message n'est plus affiché : disponible quand Claude aura fini de répondre.")
            else:
                self.messages.reset()
                self._load_history(self._history_path, then=lambda: self.go_to_message(msg_id, again=False))
            return False
        self._set_tags_note("Ce message n'est pas dans le fil (conversation compactée, ou journal pas encore lu).")
        return False

    def _tags_session(self):
        sid = getattr(self.engine, "session_id", None) or self.state.session_id
        return sid if message_tags.valid_session(sid) else None

    def reload_tags(self):
        """Étiquettes de la conversation : fichier local (dans un fil) ou serveur du chat."""
        sid = self._tags_session()
        self._tags_sid = sid
        if sid is None:
            return

        def apply(messages, known):
            if self._closed or sid != self._tags_session():
                return
            self.messages.set_tags(messages)
            self.messages.known_tags = list(known)
            if self.tags_panel.get_reveal_child():
                self._fill_tags_panel()
        if self.remote or self.bridged:
            load = getattr(self.engine, "load_tags", None)
            if load is not None:
                load(lambda messages, known: apply(messages, known))
            return
        in_thread(lambda: (message_tags.load(sid), message_tags.known_tags()), lambda r: apply(*r))

    def _on_tag(self, msg_id, tags, text, role):
        """« Étiqueter » validé sur un message du fil."""
        sid = self._tags_session()
        if sid is None or not message_tags.valid_message(msg_id):
            self.messages.add_notice("Étiquettes possibles une fois la conversation enregistrée "
                                     "(après la première réponse de Claude).", "warning")
            return

        def done(entry, error=None):
            if error is not None:
                self.messages.add_notice(f"Étiquettes non enregistrées : {error}", "error")
                return
            self._apply_tags(sid, msg_id, entry)
        if self.remote or self.bridged:
            setter = getattr(self.engine, "set_tags", None)
            if setter is not None:
                setter(msg_id, tags, text, role, callback=done)
            return

        def work():
            try:
                return message_tags.set_tags(sid, msg_id, tags, text, role), None
            except (OSError, ValueError) as e:
                return None, str(e)
        in_thread(work, lambda r: done(*r))

    def _apply_tags(self, sid, msg_id, entry):
        if self._closed or sid != self._tags_session():
            return
        self.messages.update_tags(msg_id, entry)
        known = {t.casefold() for t in self.messages.known_tags}
        self.messages.known_tags += [t for t in (entry or {}).get("tags") or () if t.casefold() not in known]
        if self.tags_panel.get_reveal_child():
            self._fill_tags_panel()

    def _on_tags_changed(self, ev):
        """Étiquettes changées sur le serveur du chat (ici ou sur un autre appareil)."""
        self._apply_tags(ev.session_id, ev.msg_id, ev.entry)

    # ---- revenir en arrière --------------------------------------------------------------

    def journal_info(self):
        """(journal, identifiant de session) de la conversation, ou None (pas encore écrite,
        ou chat d'un serveur distant)."""
        sid = getattr(self.engine, "session_id", None)
        if not sid or self.remote:
            return None
        return sessions.transcript_path(self.launch.cwd, sid), sid

    def rewind_from_bubble(self, row):
        """Menu d'une bulle : le k-ième message du fil (compté depuis la fin) est le k-ième du
        journal ; relu au moment du clic."""
        info = self.journal_info()
        k = self.messages.user_index_from_end(row)
        if info is None or k is None:
            self.show_notice("Retour en arrière impossible : conversation introuvable.")
            return
        in_thread(lambda: file_history.user_messages(info[0]), lambda users: self._rewind_at(users, k))

    def _rewind_at(self, users, k):
        if k >= len(users):
            self.show_notice("Retour en arrière impossible : ce message n'est pas dans le journal.")
            return
        self.rewind_to(users[len(users) - 1 - k].message_id)

    def rewind_to(self, message_id):
        """Ouvre la confirmation du retour à l'état d'avant `message_id`."""
        info = self.journal_info()
        if info is None:
            self.show_notice("Retour en arrière impossible : conversation introuvable.")
            return
        transcript, sid = info
        no_snapshot = object()

        def work():
            snaps = file_history.read(transcript)
            if snaps is None:
                return None
            try:
                return file_history.rewind_plan(snaps, sid, message_id)
            except file_history.NoSnapshot:
                return no_snapshot

        def show(plan):
            if plan is None:
                self.show_notice("Format de l'historique des fichiers inconnu : retour impossible "
                                 "(voir « ccs doctor »).")
            elif plan is no_snapshot:
                self.show_notice("Retour en arrière impossible : Claude Code n'a pas gardé "
                                 "d'instantané des fichiers pour ce message.")
            elif not plan:
                self.show_notice("Aucun fichier à remettre : tout est déjà comme avant ce message.")
            else:
                self._confirm_rewind(plan, lambda: in_thread(
                    lambda: file_history.apply(plan), lambda _r: self.show_notice(
                        f"{len(plan)} fichier(s) remis comme avant ce message.")))
        in_thread(work, show)

    def _confirm_rewind(self, plan, on_yes):
        """Liste les fichiers touchés ; ceux modifiés depuis par l'utilisateur sont marqués."""
        lines = []
        for step in plan:
            mark = " (supprimé)" if step.content is None else ""
            if step.user_edited:
                mark += " — modifié depuis par toi"
            lines.append(f"• {step.path}{mark}")
        d = Adw.AlertDialog(heading="Revenir à avant ce message ?",
                            body="Ces fichiers seront remis comme avant ce message :\n" + "\n".join(lines)
                                 + "\nC'est définitif.")
        d.add_response("cancel", "Annuler")
        d.add_response("ok", "Revenir en arrière")
        d.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE)
        d.connect("response", lambda _d, r: on_yes() if r == "ok" else None)
        d.present(self.get_root())

    def do_roadmap_task(self, path, text, phase_title):
        """« Faire maintenant » depuis la feuille de route : demande la tâche à Claude. À la fin du
        tour, si la case n'est pas cochée, un bandeau propose de la cocher. Faux si la tâche
        n'existe plus ou si l'envoi est refusé."""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                rm = roadmap.parse(f.read())
        except OSError:
            return False
        task = roadmap.locate(rm, text, phase_title)
        phase = next((p for p in rm.phases if p.title == phase_title), None)
        if task is None or phase is None:
            return False
        self.task_banner.set_visible(False)
        if not self.send_auto(roadmap.task_prompt(task, phase)):
            return False
        self._roadmap_task = (path, text, phase_title)
        return True

    def _after_roadmap_turn(self):
        """Fin d'un tour sans erreur d'une tâche lancée d'un clic : la case est-elle cochée ?"""
        info, self._roadmap_task = self._roadmap_task, None
        if info is None:
            return
        path, text, phase = info

        def read():
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    return roadmap.locate(roadmap.parse(f.read()), text, phase)
            except OSError:
                return None

        def show(task):
            if task is not None and not task.done and not self._closed:
                self._roadmap_task = (path, text, phase)
                self.task_banner_label.set_label(f"Tâche finie ? « {text} »")
                self.task_banner.set_visible(True)
        in_thread(read, show)

    def _check_task_box(self):
        info = self._roadmap_task
        self.task_banner.set_visible(False)
        if info is None:
            return
        path, text, phase = info

        def work():
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    task = roadmap.locate(roadmap.parse(f.read()), text, phase)
            except OSError:
                return False
            return task is not None and (task.done or roadmap.toggle(path, task.line, task.text))
        in_thread(work, lambda ok: ok or self.show_notice("La feuille de route a changé : case non cochée."))
        self._roadmap_task = None

    def stop_turn(self):
        """Bouton Arrêter (Échap) : interrompt le tour ; la CLI s'arrête puis repart au message suivant."""
        if self._engine_busy():
            self.engine.interrupt()

    # ---- options -------------------------------------------------------------------------

    def _on_options(self, _bar, options):
        old = self.options
        self.options = options
        self.engine.set_options(options)
        what = []
        if options.model != old.model:
            what.append("Modèle changé")
        if options.effort != old.effort or options.ultracode != old.ultracode:
            what.append("Effort changé")
        if options.rights != old.rights:
            what.append("Droits changés")
        if what:
            self.messages.add_notice(" · ".join(what) + " : pris en compte au prochain message.")
        self.owner.schedule_save()

    # ---- file de messages (même gestion que TerminalTab) ----------------------------------

    def refresh_queue(self):
        self.composer.set_queue(self.state.queue, self.queue_reason)

    def toggle_queue(self, show=None):
        self.composer.toggle_queue(show)

    def set_queue(self, queue, added=False):
        if queue != self.state.queue:
            self.state.queue[:] = queue
            if added:
                self.state.queued_at = time.time()
            self.owner.queue_changed(self)
        self.refresh_queue()

    def edit_message(self, index, text, old):
        if 0 <= index < len(self.state.queue) and self.state.queue[index] == old:
            self.set_queue(terminal.queue_edit(self.state.queue, index, text))

    def move_message(self, index, delta):
        self.set_queue(terminal.queue_move(self.state.queue, index, delta))

    def remove_message(self, index):
        self.set_queue(terminal.queue_remove(self.state.queue, index))

    def send_message_now(self, index):
        st = self.state
        if not 0 <= index < len(st.queue):
            return
        if self.send_auto(st.queue[index]):   # même pendant un tour : la CLI le lit
            self.set_queue(terminal.queue_remove(st.queue, index))
        else:   # jamais en silence : le bandeau de la file dit pourquoi rien n'est parti
            self.queue_reason = ("Conversation ouverte ailleurs : rien n'est envoyé."
                                 if getattr(self, "elsewhere_pid", None)
                                 else "Envoi impossible : Claude Code n'a pas démarré.")
            self.refresh_queue()

    # ---- événements du moteur ------------------------------------------------------------

    def _dispatch(self, ev):
        """Un événement du moteur (déjà ramené dans la boucle GTK)."""
        # heure de l'événement venu d'un serveur distant (rattrapage du tampon), sinon maintenant
        self.messages.event_ts = getattr(getattr(self, "engine", None), "event_ts", None)
        if hasattr(self, "works"):
            self.works.feed(ev)
        parent = getattr(ev, "parent_id", None)
        if parent and parent in getattr(self, "agents", {}):
            self._agent_event(self.agents[parent], ev)
            return False
        if isinstance(ev, proto.ToolResult) and ev.tool_id in getattr(self, "agents", {}):
            self._agent_done(ev.tool_id)
        if isinstance(ev, proto.TaskNotice):
            if ev.tool_id in getattr(self, "agents", {}):
                self._agent_done(ev.tool_id, notice=True)
            return False
        if self._closed and not isinstance(ev, (chat_engine.StateChanged, chat_engine.ProcessExited)):
            return False
        handler = {
            chat_engine.StateChanged: self._on_state,
            chat_engine.UserSent: lambda e: self.messages.add_user(   # envoyé d'un autre appareil
                e.text, (), during=self._engine_busy(), msg_id=getattr(e, "uuid", "") or "",
                ts=self.messages.event_ts),
            chat_engine.TagsChanged: self._on_tags_changed,
            chat_engine.ProcessExited: self._on_exited,
            chat_engine.ContextUsage: self._on_context,
            chat_engine.CacheExpired: self._on_cache_expired,
            chat_engine.OptionRefused: self._on_option_refused,
            chat_engine.UnhandledRequest: lambda e: self.messages.add_notice(
                f"Claude Code a posé une question que CCS ne sait pas encore afficher ({e.subtype}"
                + (f" — {e.summary}" if e.summary else "") + ") : réponse « non pris en charge », "
                "pour qu'il ne reste pas bloqué.", "warning"),
            proto.Status: self._on_status,
            proto.Init: self._on_init,
            proto.Hello: self._on_hello,
            proto.TextDelta: lambda e: self._text(e, delta=True),
            proto.AssistantText: lambda e: self._text(e, delta=False),
            proto.Thinking: self._on_thinking,
            proto.ToolUse: self._on_tool,
            proto.ToolResult: lambda e: (self.messages.set_tool_result(e), self._refresh_progress()),
            proto.Todos: lambda e: self.todos_bar.update(e.items),
            proto.PermissionRequest: self._on_permission,
            bridge_events.PermissionSettled: self._on_settled,
            proto.TurnResult: self._on_result,
            proto.LocalCommand: self._on_local,
            proto.Compacted: self._on_compacted,
            proto.ConversationReset: lambda e: self.messages.add_reset_separator(e.trigger == chat_engine.CLEAR_TRIGGER),
            bridge_events.Notice: lambda e: self.messages.add_notice(   # note du serveur du chat
                e.text, e.kind if e.kind in ("warning", "error") else "info"),
            proto.Retrying: lambda e: self.messages.set_busy(
                True, f"Nouvelle tentative (essai {e.attempt}, dans {e.delay_s:.0f} s)…"),
        }.get(type(ev))
        if handler is not None:
            handler(ev)
        return False

    def _on_state(self, ev):
        if not (self.remote or self.bridged):
            self._auto_note(self._auto_compact.on_state(ev.state))
        st, now = self.state, time.time()
        previous = st.state
        waiting_for = None
        if ev.state in ("busy", "starting"):
            new = "busy"
        elif ev.state == "permission":
            new, waiting_for = "waiting", "permission"
        elif ev.state == "idle" and self._turn_done:
            new, waiting_for = "waiting", "input"  # fin de réponse : Claude attend la suite
        else:
            new = "idle"
        if new == "busy" and previous != "busy":
            st.busy_since = now
            self.messages.last_reply = None
        elif previous == "busy" and ev.state == "idle":
            self._read_reply()
        if new != previous or st.state_since is None:
            st.state_since = now
        st.state, st.waiting_for = new, waiting_for
        st.pid, st.started_at = self.engine.pid, self.engine.started_at or st.started_at
        busy = new == "busy"
        self.composer.set_busy(busy or waiting_for == "permission")
        if not busy:
            self._thinking = False
        self.messages.set_busy(busy, "Claude travaille…")
        if new == "waiting":
            self.attention()
        self.owner.changed(self)
        self.owner.emit("tab-state-changed", self)

    def _read_reply(self):
        """Fin d'un tour : sa dernière réponse est lue à voix haute si le réglage le demande."""
        seg, self.messages.last_reply = self.messages.last_reply, None
        if seg is None or not seg.text.strip() or not chat_messages.voice.can_speak():
            return
        if not settings.load_settings().get("chat", {}).get("read_aloud", False):
            return
        chat_messages.read_aloud(seg.bubble)

    def _on_init(self, ev):
        if ev.session_id and ev.session_id != self.state.session_id:
            self.state.session_id = ev.session_id
            self.owner.changed(self)
        if self._tags_session() != self._tags_sid:
            self.reload_tags()

    def _on_status(self, ev):
        """Mode de droits réellement en vigueur, confirmé par la CLI : la barre le reflète."""
        mode = "manual" if ev.permission_mode in (None, "default") else ev.permission_mode
        if mode != self.options.rights:
            self.options = dataclasses.replace(self.options, rights=mode)
            self.bar.set_options(self.options)
            self.owner.schedule_save()

    def _on_option_refused(self, ev):
        what = "Les droits" if ev.what == "set_permission_mode" else "Le modèle"
        self.messages.add_notice(f"{what} : Claude Code a refusé le changement en direct ; il sera "
                                 "appliqué en relançant la conversation au prochain message.", "warning")

    def _on_hello(self, ev):
        self.composer.set_commands(ev.commands)
        try:
            models = chat_options.merge_hello(ev) or chat_options.MODELS
        except (TypeError, ValueError, AttributeError):
            models = chat_options.MODELS
        self.bar.set_choices(models, chat_options.efforts_for, chat_options.ultracode_possible)

    def _text(self, ev, delta):
        if delta:
            self.messages.append_delta(ev.msg_id, ev.text)
        else:
            self.messages.finish_assistant(ev.msg_id, ev.text)

    def _on_thinking(self, _ev):
        self._thinking = True
        self.messages.set_busy(True, "Claude réfléchit…")

    def _on_tool(self, ev):
        if ev.name in proto.TODO_TOOLS:
            return  # la liste de tâches a sa propre carte (événement Todos)
        card = self.messages.add_tool(ev)
        self.messages.set_busy(True, f"{tool_label(ev.name)}…")
        self.emit("tool-used", ev.name, dict(ev.input or {}))
        if ev.name in AGENT_TOOLS and not ev.parent_id:
            self._new_agent(ev, card)

    # ---- sous-agents ----------------------------------------------------------------------

    def _new_agent(self, ev, card):
        """Un sous-agent démarre : sa pastille, sa vue (fil en lecture seule), et « Voir » sur sa carte."""
        data = ev.input or {}
        name = str(data.get("description") or data.get("subagent_type") or "Sous-agent")[:60]
        messages = MessageList(on_diff=lambda p, o, n: self.emit("show-diff", p, o, n),
                               on_open=lambda p, line: self.emit("open-file", p, line),
                               on_link=self.open_link, base_dir=self.launch.cwd)
        view = Gtk.Overlay(child=messages, vexpand=True)
        view.add_overlay(messages.new_button)
        pill_box = Gtk.Box(spacing=6)
        spinner = Gtk.Spinner(spinning=True)
        icon = Gtk.Image(icon_name="emblem-ok-symbolic", visible=False)
        pill_box.append(spinner)
        pill_box.append(icon)
        pill_box.append(Gtk.Label(label=name, ellipsize=Pango.EllipsizeMode.END, max_width_chars=28))
        pill = Gtk.ToggleButton(child=pill_box, group=self.main_pill, css_classes=["pill", "small"],
                                tooltip_text=f"Sous-agent : {name}")
        agent = _Agent(name, messages, view, pill, spinner, icon,
                       background=bool(data.get("run_in_background")))
        self.agents[ev.tool_id] = agent
        self.view_stack.add_named(view, ev.tool_id)
        pill.connect("toggled", lambda b, tid=ev.tool_id: b.get_active() and self.show_agent(tid))
        self.agent_pills.append(pill)
        self.agent_bar.set_visible(True)
        agent.card = card
        if card is not None:
            see = Gtk.Button(label="Voir le sous-agent", halign=Gtk.Align.START, css_classes=["flat"])
            see.connect("clicked", lambda *_b, tid=ev.tool_id: self.show_agent(tid))
            card.append(see)

    def show_agent(self, tool_id):
        """Affiche la vue d'un sous-agent, ou la conversation principale (`None`)."""
        agent = self.agents.get(tool_id) if tool_id else None
        if agent is None:
            self.view_stack.set_visible_child(self.messages_overlay)
            if not self.main_pill.get_active():
                self.main_pill.set_active(True)
            self._tidy_pills()
            return
        agent.pill.set_visible(True)          # un sous-agent fini se rouvre depuis sa carte
        self.agent_bar.set_visible(True)
        self.view_stack.set_visible_child(agent.view)
        if not agent.pill.get_active():
            agent.pill.set_active(True)
        self._tidy_pills()

    def _tidy_pills(self):
        """Comme VS Code : un sous-agent fini quitte la barre (sa carte dans le fil garde « Voir
        le sous-agent ») ; il n'y reste que ceux qui travaillent et celui qu'on regarde. La barre
        disparaît quand il ne reste que la conversation principale."""
        shown = self.view_stack.get_visible_child()
        left = False
        for agent in self.agents.values():
            keep = not agent.done or agent.view is shown
            agent.pill.set_visible(keep)
            left = left or keep
        self.agent_bar.set_visible(bool(self.agents))   # « Travaux » reste joignable
        self.works_btn.set_label(f"Travaux ({len(self.agents)})" if not left else "Travaux")

    # ---- volet « Travaux » ------------------------------------------------------------------

    _WORKS_STATES = {"running": "en cours", "done": "terminé", "failed": "échoué", "stopped": "arrêté"}
    _WORKS_ICONS = {"done": "emblem-ok-symbolic", "failed": "dialog-error-symbolic",
                    "stopped": "media-playback-stop-symbolic"}

    def _works_refresh(self):
        """Redessine l'arbre ; relu toutes les 2 s tant que le volet est ouvert."""
        child = self.works_list.get_first_child()
        while child is not None:
            self.works_list.remove(child)
            child = self.works_list.get_first_child()
        roots = subagents.tree(self.works.items())
        engine = {"codex": "Codex", "direct": "IA locale"}.get(getattr(self.engine, "engine", "claude"), "Claude")
        head = Gtk.Label(label=f"Conversation · {engine}", xalign=0, css_classes=["heading"])
        self.works_list.append(head)
        if not roots:
            self.works_list.append(Gtk.Label(
                label="Les sous-agents lancés par la conversation apparaîtront ici, en arbre,\n"
                      "avec leur état, leur durée et leurs étapes.", xalign=0, css_classes=["dim-label"]))
        for node in roots:
            self._works_node(node, 0)
        if self.works_pop.get_visible():
            GLib.timeout_add_seconds(2, lambda: self.works_pop.get_visible() and self._works_refresh() and False)
        return False

    def _works_node(self, node, depth):
        row = Gtk.Box(spacing=8, margin_start=16 * depth)
        if node["state"] == "running":
            row.append(Gtk.Spinner(spinning=True))
        else:
            icon = Gtk.Image(icon_name=self._WORKS_ICONS.get(node["state"], "emblem-ok-symbolic"))
            icon.add_css_class({"done": "success", "failed": "error"}.get(node["state"], "dim-label"))
            row.append(icon)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        text.append(Gtk.Label(label=node["name"], xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              max_width_chars=48, css_classes=["heading"]))
        facts = [self._WORKS_STATES.get(node["state"], node["state"]), _duration(node["duration"]),
                 f"{node['steps']} étape{'s' if node['steps'] > 1 else ''}" if node["steps"] else "",
                 "de fond" if node["background"] else ""]
        text.append(Gtk.Label(label=" · ".join(f for f in facts if f), xalign=0, css_classes=["caption", "dim-label"]))
        if node["state"] == "running" and node["last"]:
            text.append(Gtk.Label(label=node["last"], xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                  max_width_chars=56, css_classes=["caption", "monospace"]))
        row.append(text)
        button = Gtk.Button(child=row, css_classes=["flat"], tooltip_text=node["summary"] or node["name"])
        button.connect("clicked", lambda *_b, tid=node["id"]: (self.works_pop.popdown(), self.show_agent(tid)))
        self.works_list.append(button)
        for child in node["children"]:
            self._works_node(child, depth + 1)

    def _agent_event(self, agent, ev):
        """Événement émis par un sous-agent : dans sa vue, pas dans le fil principal."""
        if isinstance(ev, proto.ToolUse):
            if ev.name not in proto.TODO_TOOLS:
                agent.messages.add_tool(ev)
            self.emit("tool-used", ev.name, dict(ev.input or {}))
        elif isinstance(ev, proto.ToolResult):
            agent.messages.set_tool_result(ev)
        elif isinstance(ev, proto.AssistantText):
            agent.messages.finish_assistant(ev.msg_id, ev.text)

    def _agent_done(self, tool_id, notice=False):
        """Fin d'un sous-agent : son résultat (premier plan) ou son avis de fin (arrière-plan, qui
        rend la main tout de suite : son résultat immédiat ne compte pas)."""
        agent = self.agents.get(tool_id)
        if agent is None or agent.done or (agent.background and not notice):
            return
        agent.done = True
        agent.spinner.set_spinning(False)
        agent.spinner.set_visible(False)
        agent.icon.set_visible(True)
        if agent.background and agent.card is not None:
            agent.card.append(Gtk.Label(label="✓ Sous-agent terminé", xalign=0,
                                        css_classes=["caption", "dim-label"]))
        self._tidy_pills()

    def _permission_key(self, key):
        card = self.messages.pending_permission()
        done = card is not None and card.answer_key(key)
        self._sync_permission_keys()
        return done

    def _sync_permission_keys(self):
        """1, 2, 3 répondent dans la saisie tant qu'une autorisation attend (comme VS Code)."""
        card = self.messages.pending_permission()
        question = card is not None and card.req.tool_name == proto.QUESTION_TOOL and hasattr(card, "answers")
        self.composer.set_permission_keys(self._permission_key if card is not None else None,
                                          question=question)

    def _on_permission(self, ev):
        known = self.messages._perms.get(ev.request_id)
        if known is not None and not known.answered:     # demande d'un sous-agent, rappelée en fin de tour
            return
        card = self.messages.add_permission(ev, self._answer, on_questions=self._answer_questions)
        self._notify_phone(ev, card)
        self._sync_permission_keys()
        self.messages.set_busy(False)
        self.attention()

    def _answer_questions(self, request_id, answers):
        self.engine.answer_questions(request_id, answers)
        GLib.idle_add(lambda: (self._sync_permission_keys(), False)[1])

    def _notify_phone(self, ev, card):
        """Notification du téléphone avec « Autoriser » / « Refuser » (si activée dans les
        réglages) ; la réponse verte du téléphone revient par `_phone_answer`."""
        hub = phone_hub.get()
        if hub is None or not isinstance(card, PermissionCard):
            return
        detail = tool_target(ev.tool_name, ev.input, self.launch.cwd)
        pid = hub.notify(ev.tool_name, sessions.project_name(self.state.cwd), detail,
                         lambda decision, rid=ev.request_id: self._phone_answer(rid, decision))
        if pid is not None:
            self._phone_ids[ev.request_id] = pid

    def _phone_answer(self, request_id, decision):
        """Réponse venue du téléphone (déjà vérifiée) : la carte la montre, le moteur la reçoit."""
        card = self.messages._perms.get(request_id)
        if self._closed or not isinstance(card, PermissionCard) or card.answered:
            return
        card.resolve(decision)
        card.verdict.set_label(card.verdict.get_label() + " — depuis le téléphone")
        self._answer(request_id, decision)

    def _settle_phone(self, request_id=None):
        """Plus de réponse du téléphone pour cette demande (ou pour toutes)."""
        hub = phone_hub.get()
        ids = [request_id] if request_id is not None else list(self._phone_ids)
        for rid in ids:
            pid = self._phone_ids.pop(rid, None)
            if pid is not None and hub is not None:
                hub.settle(pid)

    def _on_settled(self, ev):
        """Chat distant : demande réglée sur un autre appareil (web, téléphone) ou par nous."""
        known = ev.decision in ("allow", "always", "deny", "cancelled")
        card = self.messages._perms.get(ev.request_id)
        if card is None or card.answered:
            return
        self.messages.resolve_permission(ev.request_id, ev.decision if known else "Répondu")
        if hasattr(card, "verdict"):
            card.verdict.set_label(card.verdict.get_label() + " — depuis un autre appareil")
        self._settle_phone(ev.request_id)
        GLib.idle_add(lambda: (self._sync_permission_keys(), False)[1])

    def _answer(self, request_id, decision, message=""):
        self._settle_phone(request_id)
        self.engine.answer(request_id, decision, message)
        GLib.idle_add(lambda: (self._sync_permission_keys(), False)[1])

    def _on_local(self, ev):
        if ev.text and ev.text.strip():
            self.messages.add_notice(ev.text.strip())
        self.engine.request_context()            # `/compact`, `/clear` : le contexte a changé

    def _on_compacted(self, ev):
        self._auto_compact.on_compacted()
        before = f" ({_thousands(ev.pre_tokens)} jetons avant)" if isinstance(ev.pre_tokens, int) else ""
        self.messages.add_notice(f"Conversation compactée{before}.")

    def _check_background(self):
        """Filet : si la CLI ne redonne pas l'avis de fin d'un sous-agent de fond dans son flux,
        il est de toute façon écrit dans le journal de la conversation. Relu à chaque fin de tour
        (fin du fichier seulement, dans un fil)."""
        waiting = [tid for tid, a in self.agents.items() if a.background and not a.done]
        session_id = self.engine.session_id or self.state.session_id
        if not waiting or not session_id:
            return
        path = sessions.transcript_path(self.state.cwd, session_id)

        def read():
            try:
                with open(path, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    f.seek(max(0, f.tell() - JOURNAL_TAIL))
                    return proto.journal_notices(f.read())
            except (OSError, TypeError):
                return []

        def apply(notices):
            if self._closed:
                return
            for n in notices:
                if n.tool_id in waiting:
                    self.engine.background_finished(n.tool_id)
                    self._agent_done(n.tool_id, notice=True)
        in_thread(read, apply)

    def _on_cache_expired(self, ev):
        """Le cache de la conversation a expiré : le prochain message relira tout le contexte au
        prix fort. Note avec « Compacter » et « Nouvelle session » ; l'envoi suivant demande
        confirmation (`_confirm_expired`)."""
        self._cache_expired = ev
        self.messages.add_notice(ev.text, "warning", action=[
            ("Compacter", lambda: self.send_auto("/compact")),
            ("Nouvelle session", self._new_session_here)])

    def _new_session_here(self):
        if self.remote:
            opener = getattr(self.owner, "open_remote_chat", None)
            if opener is not None:
                opener(self.remote, self.launch.cwd)
            return
        # Comme au web : le dialogue « Nouvelle session », dossier déjà choisi
        ask = getattr(getattr(self.owner, "window", None), "new_session", None)
        if ask is not None:
            ask(self.launch.cwd)
            return
        opener = getattr(self.owner, "open_chat", None)
        if opener is not None:
            opener(self.launch.cwd)

    def _confirm_expired(self, text, images, quoted):
        """Message tapé après l'expiration du cache : envoyer quand même, compacter d'abord (le
        message revient dans la saisie), ou annuler."""
        ev = self._cache_expired
        self.composer.restore(text, images, quoted)
        dialog = Adw.AlertDialog(heading="Cache expiré",
                                 body=f"Ce message relira {token_use.fmt_tokens(ev.context)} tokens au prix fort.")
        dialog.add_response("cancel", "Annuler")
        dialog.add_response("compact", "Compacter d'abord")
        dialog.add_response("send", "Envoyer quand même")
        dialog.set_response_appearance("compact", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("compact")
        dialog.set_close_response("cancel")

        def answered(_d, response):
            if response == "compact":
                self.send_auto("/compact")
            elif response == "send":
                self._cache_expired = None
                self.composer.clear()
                self._on_send(None, text, images, quoted, confirmed=True)
        dialog.connect("response", answered)
        dialog.present(self)

    def _refresh_progress(self):
        """Barres « Tâche » et « Global » au-dessus de la saisie, relues du journal un peu après
        chaque résultat d'outil et chaque fin de tour (chats locaux ; ceux d'un serveur distant
        les montrent dans la liste « En cours » de la page Sessions)."""
        if self._progress_timer is not None:
            GLib.source_remove(self._progress_timer)

        def fire():
            self._progress_timer = None
            info = self.journal_info()
            if info is None:
                return GLib.SOURCE_REMOVE
            from .. import avancement
            from .remote_machine import progress_box
            in_thread(lambda: avancement.read(info[0]) if avancement.setting() else None,
                      lambda p: self._show_progress(progress_box(p)))
            return GLib.SOURCE_REMOVE

        self._progress_timer = GLib.timeout_add(1500, fire)

    def _show_progress(self, box):
        child = self.progress_bar.get_first_child()
        if child is not None:
            self.progress_bar.remove(child)
        if box is not None:
            box.set_orientation(Gtk.Orientation.HORIZONTAL)
            box.set_spacing(12)
            self.progress_bar.append(box)
        self.progress_bar.set_visible(box is not None)

    def _on_result(self, ev):
        self._turn_done = True
        self._refresh_progress()
        self._cache_expired = None
        self._auto_compact.on_turn(ev.ok and not ev.interrupted and not getattr(ev, "is_limit", False))
        self._check_background()
        self._pending = None
        # bilan du tour : durée et coût de CE tour (la CLI donne un total cumulé sur la session)
        total = ev.cost_usd if isinstance(ev.cost_usd, (int, float)) else None
        turn_cost = (total - self._cost_seen) if total is not None and total >= self._cost_seen else total
        if total is not None:
            self._cost_seen = total
        if ev.ok and not ev.interrupted and self._turn_started is not None:
            self.messages.add_turn_footer(time.time() - self._turn_started, turn_cost, getattr(ev, "usage", None))
        self._turn_started = None
        if ev.interrupted:
            self.messages.add_notice("Arrêté.")
        elif getattr(ev, "is_limit", False):
            self.messages.add_notice("Limite d'usage atteinte : " + (ev.text or "attends la fin de la période "
                                     "ou change de compte."), "warning")
        elif not ev.ok:
            self.messages.add_notice(ev.text or "Claude n'a pas pu finir sa réponse.", "error")
        if ev.ok and not ev.interrupted and not getattr(ev, "is_limit", False):
            self._after_roadmap_turn()
        else:
            self._roadmap_task = None
        self.messages.cancel_permissions()
        self._settle_phone()
        self._sync_permission_keys()
        self.messages.trim()                     # longue session : mémoire bornée
        self.engine.request_context()

    def _on_context(self, ev):
        cfg = context_alert.config(settings.load_settings())
        threshold = cfg["threshold_tokens"]
        pct = threshold * 100 / ev.maximum if ev.maximum else None
        self.bar.set_context(ev.percentage, pct, ev.total)
        if self.remote or self.bridged:  # chat tenu par un pont : il compacte et l'écrit dans le fil
            auto = ev.auto_compact
        else:
            auto = context_alert.auto_on(cfg)
            self._auto_compact_step(cfg, ev.total)
        if auto:                        # la note du compactage remplace l'alerte et son bouton
            self._context_heavy = False
            return
        over = ev.total >= threshold
        if over and not self._context_heavy and cfg["enabled"]:
            # franchissement du seuil vers le haut : une seule fois, jusqu'à ce que le contexte retombe
            gain = context_alert.compact_gain(ev.total)
            self.messages.add_notice(
                f"Contexte lourd : {_thousands(ev.total)} jetons. Compacter libérerait environ "
                f"{_thousands(gain)} jetons (estimation).", "warning",
                action=("Compacter", lambda: self.send_auto("/compact")))
        self._context_heavy = over

    def _auto_compact_step(self, cfg, tokens):
        """Compactage automatique d'un chat local : au-delà du seuil, `/compact` part tout seul si
        Claude est au repos (jamais pendant un tour, ni dans une conversation ouverte ailleurs)."""
        kind = self._auto_compact.measured(cfg, tokens)
        if kind == "compact":
            ok = (not getattr(self, "elsewhere_pid", None)
                  and self.engine.send_if_idle(context_alert.COMPACT_COMMAND))
            self._auto_compact.sent(ok)
            if not ok:
                return
            self.state.sent_at = time.time()
        self._auto_note(kind, tokens)

    def _auto_note(self, kind, tokens=0):
        if kind:
            self.messages.add_notice(*context_alert.auto_note(kind, tokens))

    def _on_exited(self, ev):
        self.state.pid = None
        if ev.requested or ev.code == 0:
            return
        text = "Claude Code s'est arrêté" + (f" (code {ev.code})" if ev.code is not None else "") + "."
        tail = (ev.stderr_tail or "").strip()
        self._start_failed(text + (f"\n{tail}" if tail else ""))

    def _start_failed(self, text):
        """Erreur de démarrage ou arrêt inattendu : encart avec la fin de stderr et « Relancer »."""
        self.state.running = False
        self.state.state, self.state.waiting_for = None, None
        self.state.exit_status = 1
        self.messages.set_busy(False)
        self.messages.cancel_permissions()
        self._sync_permission_keys()
        self._dismiss_error()
        self._error_notice = self.messages.add_notice(text, "error", action=("Relancer", self.relaunch))
        if self._pending and not self.composer.text.strip():
            self.composer.restore(*self._pending)
        self._pending = None
        self.composer.set_busy(False)
        self.attention()
        self.owner.changed(self)
        self.owner.emit("tab-exited", self, 1)

    def _dismiss_error(self):
        if self._error_notice is not None and self._error_notice.get_parent() is not None:
            self._error_notice.set_visible(False)
        self._error_notice = None

    # ---- liens et fichiers ---------------------------------------------------------------

    def open_link(self, uri):
        """Lien d'un message : adresse web dans le navigateur, fichier du projet dans le panneau."""
        if re.match(r"^(https?|mailto):", uri):
            Gtk.UriLauncher(uri=uri).launch(self.get_root(), None, None)
            return
        if uri.startswith("file://"):
            uri = Gio.File.new_for_uri(uri).get_path() or uri
        m = LINK_LINE.match(uri)
        path, line = m.group("path"), int(m.group("line") or m.group("hl") or 0)
        full = path if path.startswith("/") else os.path.join(self.state.cwd, path)
        if os.path.isfile(full):
            self.emit("open-file", full, line)

    def _file_source(self):
        """Fichiers proposés après `@` : listés une fois en arrière-plan (la liste du panneau
        Fichiers la remplace par `composer.set_file_source`)."""
        if self._files is None:
            self._files = []
            root = self.state.cwd

            def done(files):
                self._files = files
                if not self._closed:
                    self.composer._update_completion()
            in_thread(lambda: scan_files(root), done)
        return self._files

    def set_file_source(self, source):
        self.composer.set_file_source(source)
