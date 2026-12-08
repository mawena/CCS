"""Zone de saisie du chat, comme celle de l'extension Claude Code de VS Code.

Entrée envoie, Maj+Entrée va à la ligne ; `@` propose des fichiers, `/` des commandes ; une
image collée ou glissée devient une vignette ; un fichier glissé insère `@chemin` ; Échap
arrête Claude pendant qu'il travaille. Les messages écrits pendant ce temps rejoignent la file
(`TabState.queue`, tenue par l'onglet et par la page Terminaux) : ce module n'en montre que
les lignes.
"""

import os
import re

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
gi.require_version("GtkSource", "5")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, GtkSource, Pango  # noqa: E402

from .. import chat_quote, voice  # noqa: E402
from ..saved_messages import SCOPES, Saved  # noqa: E402
from .chat_messages import install_css  # noqa: E402
from .common import in_thread  # noqa: E402

IMAGE_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
             ".webp": "image/webp"}
IMAGE_MAX_BYTES = 10 * 1024 * 1024
MAX_CHOICES = 12
FILE_TOKEN = re.compile(r"(?:^|\s)@([^\s@]*)$")
COMMAND_TOKEN = re.compile(r"^/([^\s/]*)$")

# Indications dans le texte gris de la zone vide (plus de ligne à part sous la saisie).
HINT_IDLE = "Écris à Claude…  (@ fichiers · / commandes · ↑ précédents · Maj+Tab : droits)"
HINT_PERMISSION = "Claude attend ton accord : 1 Autoriser · 2 Toujours · 3 Refuser — ou écris"
AZERTY_DIGITS = "&é\"'(-è_ç"   # rangée du haut d'un clavier français, sans Maj : 1 à 9


def digit_key(keyval):
    """« 1 » à « 9 » pour une touche chiffre (rangée du haut, pavé numérique, ou rangée du haut
    d'un clavier AZERTY sans Maj), sinon None."""
    char = chr(Gdk.keyval_to_unicode(keyval) or 0)
    if char in "123456789" and char != "\0":
        return char
    # les lettres (é, è, ç) ne comptent pas : « écris… » ne doit jamais répondre « Toujours »
    if char and char in AZERTY_DIGITS and not char.isalpha():
        return str(AZERTY_DIGITS.index(char) + 1)
    return None


HINT_QUESTION = "Claude te pose une question : 1, 2, 3… choisissent — ou écris ta réponse"
HINT_BUSY = "Claude travaille — écris quand même, Entrée envoie · Échap arrête"
SEND_TIP = "Envoyer (Entrée) · Maj+Entrée : nouvelle ligne"
MIC_TIP = "Dicter (Whisper, sur cette machine)"


def _command(item):
    """(nom, description) d'une commande annoncée par Claude Code (texte, couple ou dict)."""
    if isinstance(item, dict):
        return str(item.get("name") or item.get("command") or ""), str(item.get("description") or "")
    if isinstance(item, (tuple, list)):
        return str(item[0]), str(item[1]) if len(item) > 1 else ""
    return str(item), ""


class InputHistory:
    """Messages déjà envoyés dans ce chat, rappelés par Haut / Bas comme dans le terminal
    Claude Code (sans GTK : testable seul). `entries` va du plus ancien au plus récent ;
    `pos` vaut None hors parcours, sinon l'index du message rappelé. Le brouillon en cours est
    gardé au premier Haut et rendu quand on redescend après le plus récent."""

    def __init__(self):
        self.entries = []
        self.pos = None
        self.draft = ""
        self._seeded = False

    @staticmethod
    def _clean(texts):
        out = []
        for text in texts:
            text = (text or "").strip()
            if text and (not out or out[-1] != text):
                out.append(text)
        return out

    def seed(self, texts):
        """Messages de l'historique affiché (du plus ancien au plus récent), placés avant ceux
        envoyés depuis ; une seule fois : les relectures du journal les redonneraient."""
        if self._seeded:
            return
        self._seeded = True
        old = self._clean(texts)
        if old and self.entries and old[-1] == self.entries[0]:
            old.pop()
        self.entries = old + self.entries
        if self.pos is not None:
            self.pos += len(old)

    def add(self, text):
        """Message envoyé : en tête de la liste, et le parcours repart de zéro."""
        text = (text or "").strip()
        if text and (not self.entries or self.entries[-1] != text):
            self.entries.append(text)
        self.reset()

    def reset(self):
        self.pos, self.draft = None, ""

    def older(self, current):
        """Texte à montrer après Haut (None : rien de plus ancien)."""
        if not self.entries or self.pos == 0:
            return None
        if self.pos is None:
            self.draft = current
            self.pos = len(self.entries)
        self.pos -= 1
        return self.entries[self.pos]

    def newer(self):
        """Texte à montrer après Bas (None : hors parcours) ; après le plus récent, le brouillon."""
        if self.pos is None:
            return None
        self.pos += 1
        if self.pos >= len(self.entries):
            draft = self.draft
            self.reset()
            return draft
        return self.entries[self.pos]


class Composer(Gtk.Box):
    """Zone de saisie. Signaux : `send(text, images)` (images : liste de (type, octets)),
    `stop()`, et pour la file de messages `queue-edit(index, texte, ancien)`,
    `queue-move(index, delta)`, `queue-remove(index)`, `queue-send-now(index)`."""

    __gsignals__ = {
        "send": (GObject.SignalFlags.RUN_FIRST, None, (str, object)),
        "stop": (GObject.SignalFlags.RUN_FIRST, None, ()),
        # Maj+Tab : droits suivants (Demander → Modifications acceptées → Plan), comme VS Code
        "cycle-rights": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "queue-edit": (GObject.SignalFlags.RUN_FIRST, None, (int, str, str)),
        "queue-move": (GObject.SignalFlags.RUN_FIRST, None, (int, int)),
        "queue-remove": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        "queue-send-now": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        # messages enregistrés modifiés par l'utilisateur : la liste complète (`Saved`)
        "saved-changed": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        # dictée impossible ou ratée : le message à montrer dans le fil
        "voice-error": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, base_dir=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=12, margin_end=12,
                         margin_top=6, margin_bottom=4)
        install_css()
        GtkSource.init()
        self.base_dir = base_dir
        self.busy = False
        self.permission_keys = None   # autorisation en attente : 1, 2, 3 y répondent
        self.images = []                 # [(type MIME, octets)]
        self.files = []                  # fichiers joints (chemins absolus) : `@chemin` à l'envoi
        self._commands = []              # [(nom, description)]
        self.saved = []                  # messages enregistrés (`Saved`)
        self.saved_buttons = {}          # nom → bouton « insérer » du menu ☆
        self._files = lambda: []
        self.quote = None                # message cité par le prochain envoi : (auteur, texte)
        self.sent_quote = None           # la citation du message en cours d'envoi (signal `send`)
        self._token = None               # (type, début, fin) de la complétion en cours
        self._queue_shown = None
        self.history = InputHistory()    # Haut / Bas : messages déjà envoyés

        self._build_queue()

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["ccs-composer"])
        self.thumbs = Gtk.Box(spacing=8, visible=False, margin_start=2, margin_top=2)
        card.append(Gtk.ScrolledWindow(child=self.thumbs, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                       hscrollbar_policy=Gtk.PolicyType.AUTOMATIC, propagate_natural_height=True))
        # Message cité (« Répondre » sur un message du fil) : au-dessus du texte, avec « Annuler »
        self.quote_bar = Gtk.Box(spacing=6, visible=False, css_classes=["ccs-quote-bar"], margin_bottom=2)
        quote_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        self.quote_title = Gtk.Label(xalign=0, css_classes=["ccs-quote-author"])
        self.quote_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["ccs-subtle"])
        quote_col.append(self.quote_title)
        quote_col.append(self.quote_label)
        self.quote_cancel = Gtk.Button(icon_name="window-close-symbolic", css_classes=["flat", "circular"],
                                       valign=Gtk.Align.CENTER, tooltip_text="Annuler la citation (Échap)")
        self.quote_cancel.connect("clicked", lambda *_: (self.clear_quote(), self.focus()))
        self.quote_bar.append(quote_col)
        self.quote_bar.append(self.quote_cancel)
        card.append(self.quote_bar)
        self.view = GtkSource.View(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False, top_margin=6,
                                   bottom_margin=6, left_margin=6, right_margin=6, hexpand=True)
        self.buffer = self.view.get_buffer()
        self.buffer.set_highlight_syntax(False)
        self.buffer.connect("changed", self._on_changed)
        # Le tampon garde sinon le schéma clair par défaut : texte noir sur fond sombre.
        style = Adw.StyleManager.get_default()
        self.set_dark(style.get_dark())
        style.connect("notify::dark", lambda sm, _p: self.set_dark(sm.get_dark()))
        overlay = Gtk.Overlay(hexpand=True, child=Gtk.ScrolledWindow(
            child=self.view, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
            min_content_height=40, max_content_height=220))
        self.placeholder = Gtk.Label(label=HINT_IDLE, xalign=0, halign=Gtk.Align.START,
                                     valign=Gtk.Align.START, margin_start=12, margin_top=12,
                                     ellipsize=Pango.EllipsizeMode.END, css_classes=["ccs-subtle"],
                                     can_target=False)
        overlay.add_overlay(self.placeholder)

        self.stop_button = Gtk.Button(icon_name="media-playback-stop-symbolic", css_classes=["circular"],
                                      tooltip_text="Arrêter Claude (Échap)", visible=False)
        self.stop_button.connect("clicked", lambda *_: self.emit("stop"))
        self.send_button = Gtk.Button(icon_name="go-up-symbolic", css_classes=["circular", "suggested-action"],
                                      tooltip_text=SEND_TIP)
        self.send_button.connect("clicked", lambda *_: self.submit())
        self.attach_button = Gtk.Button(icon_name="mail-attachment-symbolic", css_classes=["circular", "flat"],
                                        tooltip_text="Joindre des fichiers (ou glisse-les ici)")
        self.attach_button.connect("clicked", self.choose_files)
        # Boutons à droite du texte, comme dans VS Code : pas de ligne à part sous la saisie.
        buttons = Gtk.Box(spacing=6, valign=Gtk.Align.END, margin_bottom=4, margin_end=2)
        self.star_button = Gtk.MenuButton(icon_name="starred-symbolic", css_classes=["circular", "flat"],
                                          tooltip_text="Mes messages enregistrés")
        self.star_popover = Gtk.Popover()
        self.star_button.set_popover(self.star_popover)
        buttons.append(self.star_button)
        buttons.append(self.attach_button)
        # Dictée par Whisper local : le bouton n'existe que si faster-whisper et un outil
        # d'enregistrement sont là. Appui : enregistrer ; nouvel appui : transcrire dans la saisie.
        self.recorder = None
        self.mic_button = None
        if voice.can_dictate():
            self.mic_button = Gtk.Button(icon_name="audio-input-microphone-symbolic", css_classes=["circular", "flat"],
                                         tooltip_text=MIC_TIP)
            self.mic_button.connect("clicked", lambda *_: self.toggle_dictation())
            buttons.append(self.mic_button)
        buttons.append(self.stop_button)
        buttons.append(self.send_button)
        self.input_row = Gtk.Box(spacing=6)
        self.input_row.append(overlay)
        self.input_row.append(buttons)
        card.append(self.input_row)
        self.card = card
        self.append(card)

        self._build_popover()
        self._build_saved_menu()
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.view.add_controller(keys)
        drop = Gtk.DropTarget(actions=Gdk.DragAction.COPY)
        drop.set_gtypes([Gdk.FileList, str])
        drop.connect("enter", lambda *_: (self.card.add_css_class("drop"), Gdk.DragAction.COPY)[1])
        drop.connect("leave", lambda *_: self.card.remove_css_class("drop"))
        drop.connect("drop", self._on_drop)
        self.card.add_controller(drop)

    def do_dispose(self):
        self.popover.unparent()
        Gtk.Box.do_dispose(self)

    # ---- file de messages ----------------------------------------------------------------

    def _build_queue(self):
        self.queue_count = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        show = Gtk.Button(label="Afficher", css_classes=["flat"])
        show.connect("clicked", lambda *_: self.toggle_queue(True))
        strip = Gtk.Box(spacing=8, css_classes=["ccs-queue-strip"])
        for w in (Gtk.Image(icon_name="mail-send-symbolic"), self.queue_count, show):
            strip.append(w)
        self.queue_strip = Gtk.Revealer(child=strip)

        head = Gtk.Box(spacing=8)
        head.append(Gtk.Label(label="Messages en attente", xalign=0, css_classes=["heading"]))
        self.queue_status = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END,
                                      css_classes=["dim-label", "caption"])
        head.append(self.queue_status)
        fold = Gtk.Button(icon_name="pan-down-symbolic", css_classes=["flat"], tooltip_text="Replier")
        fold.connect("clicked", lambda *_: self.toggle_queue(False))
        head.append(fold)
        self.queue_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["ccs-queue"])
        box.append(head)
        box.append(self.queue_rows)
        self.queue_rev = Gtk.Revealer(child=box)
        self.append(self.queue_strip)
        self.append(self.queue_rev)

    def toggle_queue(self, show=None):
        show = (not self.queue_rev.get_reveal_child()) if show is None else show
        self.queue_rev.set_reveal_child(show)
        self._queue_strip_update()
        if not show:
            self.focus()

    def _queue_strip_update(self):
        self.queue_strip.set_reveal_child(bool(self._queue_shown) and not self.queue_rev.get_reveal_child())

    def set_queue(self, queue, reason=None):
        """Montre la file (`TabState.queue`) et pourquoi elle attend. Les lignes ne sont refaites
        que si la file a changé, pour ne pas interrompre une modification en cours."""
        queue = list(queue)
        n = len(queue)
        count = "1 message en attente" if n == 1 else f"{n} messages en attente"
        self.queue_count.set_label(count + (f" — {reason}" if reason else ""))
        self.queue_status.set_label(reason or ("" if queue else "Aucun message en attente."))
        changed = queue != self._queue_shown
        self._queue_shown = queue
        if not queue:
            self.queue_rev.set_reveal_child(False)
        self._queue_strip_update()
        if not changed:
            return
        _clear = self.queue_rows
        while (child := _clear.get_first_child()) is not None:
            _clear.remove(child)
        for i, text in enumerate(queue):
            row = Gtk.Box(spacing=4, css_classes=["ccs-queue-row"])
            row.append(Gtk.Label(label=f"{i + 1}.", css_classes=["dim-label"]))
            label = Gtk.EditableLabel(text=text, hexpand=True, tooltip_text="Cliquer pour modifier")
            label.connect("notify::editing", lambda w, _p, i=i, old=text: None if w.get_editing()
                          else self.emit("queue-edit", i, w.get_text(), old))
            row.append(label)
            for icon, tip, signal, args, sensitive in (
                    ("go-up-symbolic", "Monter", "queue-move", (i, -1), i > 0),
                    ("mail-send-symbolic", "Envoyer maintenant", "queue-send-now", (i,), True),
                    ("edit-delete-symbolic", "Retirer", "queue-remove", (i,), True)):
                b = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["flat"], sensitive=sensitive)
                b.connect("clicked", lambda _b, s=signal, a=args: self.emit(s, *a))
                row.append(b)
            self.queue_rows.append(row)

    # ---- état ----------------------------------------------------------------------------

    def set_dark(self, dark):
        """Schéma de couleurs du texte saisi, lisible en clair comme en sombre."""
        manager = GtkSource.StyleSchemeManager.get_default()
        for name in (("Adwaita-dark", "classic-dark") if dark else ("Adwaita", "classic")):
            scheme = manager.get_scheme(name)
            if scheme:
                self.buffer.set_style_scheme(scheme)
                return

    def set_busy(self, busy):
        """Pendant que Claude travaille : bouton Arrêter ; Entrée envoie quand même."""
        self.busy = bool(busy)
        self.stop_button.set_visible(self.busy)
        self._update_hint()

    def set_permission_keys(self, handler, question=False):
        """`handler(touche) -> bool` tant qu'une autorisation (ou une question) attend : 1, 2, 3
        y répondent quand la saisie est vide. None : plus rien en attente."""
        self.permission_keys = handler
        self._question = bool(question)
        self._update_hint()

    def _update_hint(self):
        hint = ((HINT_QUESTION if getattr(self, "_question", False) else HINT_PERMISSION)
                if getattr(self, "permission_keys", None)
                else HINT_BUSY if self.busy else HINT_IDLE)
        self.placeholder.set_label(hint)
        self.send_button.set_tooltip_text(SEND_TIP + (" · même pendant que Claude travaille" if self.busy else ""))

    def set_enabled(self, enabled):
        self.view.set_editable(bool(enabled))
        self.send_button.set_sensitive(bool(enabled))

    def set_base_dir(self, base_dir):
        self.base_dir = base_dir

    # -- dictée --

    def toggle_dictation(self):
        if self.mic_button is None or not self.mic_button.get_sensitive():
            return
        if self.recorder is not None:
            self._end_dictation()
            return
        recorder = voice.Recorder()
        try:
            recorder.start()
        except (OSError, RuntimeError) as e:
            self.emit("voice-error", f"Dictée impossible : {e}")
            return
        self.recorder = recorder
        self.mic_button.set_icon_name("media-record-symbolic")
        self.mic_button.add_css_class("destructive-action")
        self.mic_button.remove_css_class("flat")
        self.mic_button.set_tooltip_text("Arrêter et écrire le texte dicté")

    def cancel_dictation(self):
        """Enregistrement abandonné (onglet fermé) : rien n'est transcrit."""
        if self.recorder is not None:
            self._end_dictation(keep=False)

    def _end_dictation(self, keep=True):
        recorder, self.recorder = self.recorder, None
        button = self.mic_button
        button.set_icon_name("audio-input-microphone-symbolic")
        button.remove_css_class("destructive-action")
        button.add_css_class("flat")
        path = recorder.stop() if recorder else None
        if not keep or not path:
            button.set_tooltip_text(MIC_TIP)
            if path:
                os.unlink(path)
            return
        button.set_sensitive(False)
        button.set_tooltip_text("Transcription en cours…")

        def work():
            try:
                return voice.transcribe(path), None
            except Exception as e:            # modèle absent, fichier illisible… : dit dans le fil
                return "", str(e)
            finally:
                try:
                    os.unlink(path)
                except OSError:
                    pass

        def done(result):
            text, error = result
            button.set_sensitive(True)
            button.set_tooltip_text(MIC_TIP)
            if error:
                self.emit("voice-error", f"La dictée n'a pas pu être transcrite : {error}")
            elif text:
                before = self.text
                sep = "" if not before or before[-1].isspace() else " "
                self.buffer.place_cursor(self.buffer.get_end_iter())
                self.insert_text(sep + text)
                self.focus()
        in_thread(work, done)

    def focus(self):
        GLib.idle_add(lambda: (self.view.grab_focus(), False)[1])

    @property
    def text(self):
        return self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), False)

    def set_text(self, text):
        self.buffer.set_text(text)

    def insert_text(self, text):
        self.buffer.insert_at_cursor(text)

    def clear(self):
        self.buffer.set_text("")
        self.images.clear()
        self.files.clear()
        self.clear_quote()
        self._refresh_thumbs()
        self._close_popover()

    def restore(self, text, images=(), quote=None):
        """Remet un message que l'onglet n'a pas pu envoyer (avec le message qu'il citait)."""
        self.buffer.set_text(text)
        self.images[:] = list(images)
        self._refresh_thumbs()
        if quote:
            self.set_quote(*quote)

    def set_quote(self, author, text):
        """Le prochain message répondra à `text` (message de `author` : `chat_quote.CLAUDE` ou
        `chat_quote.ME`), montré au-dessus de la saisie."""
        self.quote = (author, text)
        self.quote_title.set_label("Réponse à Claude" if author == chat_quote.CLAUDE else "Réponse à ton message")
        self.quote_label.set_label(chat_quote.one_line(text, 200))
        self.quote_bar.set_visible(True)

    def clear_quote(self):
        self.quote = None
        self.quote_bar.set_visible(False)

    def submit(self):
        """Envoie le texte, les images et les fichiers joints (en références `@chemin`, que
        Claude lit) : ne fait rien si tout est vide."""
        text, images = self.text.strip(), list(self.images)
        if self.files:
            refs = " ".join(f"@{self._shown_path(f)}" for f in self.files)
            text = f"{text}\n\n{refs}" if text else refs
        if not text and not images:
            return False
        quote = self.quote
        self.history.add(text)
        self.clear()
        self.sent_quote = quote          # lu par l'onglet pendant le signal
        try:
            self.emit("send", text, images)
        finally:
            self.sent_quote = None
        return True

    def _on_changed(self, *_):
        self.placeholder.set_visible(self.buffer.get_char_count() == 0)
        self._update_completion()

    # ---- images --------------------------------------------------------------------------

    def add_image(self, media_type, data):
        self.images.append((media_type, bytes(data)))
        self._refresh_thumbs()

    def _refresh_thumbs(self):
        while (child := self.thumbs.get_first_child()) is not None:
            self.thumbs.remove(child)
        for i, (_t, data) in enumerate(self.images):
            overlay = Gtk.Overlay()
            try:
                texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
                overlay.set_child(Gtk.Picture(paintable=texture, content_fit=Gtk.ContentFit.COVER,
                                              width_request=72, height_request=72, css_classes=["ccs-thumb"]))
            except GLib.Error:
                overlay.set_child(Gtk.Image(icon_name="image-x-generic-symbolic", pixel_size=48))
            close = Gtk.Button(icon_name="window-close-symbolic", css_classes=["circular", "osd"],
                               halign=Gtk.Align.END, valign=Gtk.Align.START, tooltip_text="Retirer l'image")
            close.connect("clicked", lambda _b, i=i: self._remove_image(i))
            overlay.add_overlay(close)
            self.thumbs.append(overlay)
        for i, path in enumerate(self.files):
            chip = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER, css_classes=["ccs-chip"],
                           tooltip_text=path)
            chip.append(Gtk.Image(icon_name="text-x-generic-symbolic"))
            chip.append(Gtk.Label(label=os.path.basename(path), ellipsize=Pango.EllipsizeMode.MIDDLE,
                                  max_width_chars=24))
            close = Gtk.Button(icon_name="window-close-symbolic", css_classes=["circular", "flat"],
                               tooltip_text="Retirer le fichier")
            close.connect("clicked", lambda _b, i=i: self._remove_file(i))
            chip.append(close)
            self.thumbs.append(chip)
        self.thumbs.set_visible(bool(self.images or self.files))

    def _remove_file(self, index):
        if 0 <= index < len(self.files):
            del self.files[index]
            self._refresh_thumbs()

    def add_file(self, path):
        """Joint un fichier (étiquette avec ✕) ; il part en référence `@chemin` avec le message."""
        path = os.path.abspath(path)
        if path not in self.files:
            self.files.append(path)
            self._refresh_thumbs()

    def _shown_path(self, path):
        """Chemin relatif au projet s'il y est, sinon absolu."""
        if self.base_dir and path.startswith(str(self.base_dir).rstrip("/") + "/"):
            return os.path.relpath(path, self.base_dir)
        return path

    def choose_files(self, *_):
        """Bouton trombone : choisir un ou plusieurs fichiers à joindre."""
        dialog = Gtk.FileDialog(title="Joindre des fichiers")
        if self.base_dir:
            dialog.set_initial_folder(Gio.File.new_for_path(str(self.base_dir)))
        root = self.get_root()

        def done(d, res):
            try:
                files = d.open_multiple_finish(res)
            except GLib.Error:
                return   # annulé
            for i in range(files.get_n_items() if files is not None else 0):
                path = files.get_item(i).get_path()
                if path:
                    self.add_path(path)
            self.focus()
        dialog.open_multiple(root if isinstance(root, Gtk.Window) else None, None, done)

    def _remove_image(self, index):
        if 0 <= index < len(self.images):
            del self.images[index]
            self._refresh_thumbs()

    def _paste_image(self):
        """Colle l'image du presse-papiers ; faux s'il n'y en a pas (le collage de texte suit)."""
        clipboard = self.get_clipboard()
        formats = clipboard.get_formats()
        if not formats.contain_gtype(Gdk.Texture) or formats.contain_gtype(str):
            return False

        def done(cb, result):
            try:
                texture = cb.read_texture_finish(result)
                if texture is not None:
                    self.add_image("image/png", texture.save_to_png_bytes().get_data())
            except GLib.Error:
                pass
        clipboard.read_texture_async(None, done)
        return True

    def _on_drop(self, _target, value, _x, _y):
        self.card.remove_css_class("drop")
        paths = []
        if isinstance(value, Gdk.FileList):
            paths = [f.get_path() for f in value.get_files() if f.get_path()]
        elif isinstance(value, str):
            for line in value.splitlines():
                line = line.strip()
                if line.startswith("file://"):
                    line = Gio.File.new_for_uri(line).get_path() or ""
                if line.startswith("/"):
                    paths.append(line)
        for path in paths:
            self.add_path(path)
        self.focus()
        return bool(paths)

    def add_path(self, path):
        """Un fichier glissé ou choisi : une image devient une vignette, le reste un fichier
        joint (étiquette, envoyé en référence `@chemin`)."""
        media = IMAGE_EXT.get(os.path.splitext(path)[1].lower())
        if media:
            try:
                if os.path.getsize(path) <= IMAGE_MAX_BYTES:
                    with open(path, "rb") as fh:
                        self.add_image(media, fh.read())
                    return
            except OSError:
                pass
        self.add_file(path)

    def insert_reference(self, path):
        """Insère `@chemin` (relatif au projet s'il y est) à la position du curseur."""
        rel = path
        if self.base_dir and path.startswith(str(self.base_dir).rstrip("/") + "/"):
            rel = os.path.relpath(path, self.base_dir)
        before = self.text[:self.buffer.get_iter_at_mark(self.buffer.get_insert()).get_offset()]
        lead = "" if not before or before[-1].isspace() else " "
        self.buffer.insert_at_cursor(f"{lead}@{rel} ")

    # ---- complétion ----------------------------------------------------------------------

    def set_commands(self, commands):
        """Commandes proposées après `/` (annoncées par Claude Code, plus les personnalisées)."""
        seen, out = set(), []
        for item in commands or ():
            name, desc = _command(item)
            name = name.lstrip("/")
            if name and name not in seen:
                seen.add(name)
                out.append((name, desc))
        self._commands = sorted(out)

    # ---- messages enregistrés ------------------------------------------------------------

    def set_saved(self, items):
        """Messages enregistrés proposés après `/` (section « Mes messages ») et par le menu ☆."""
        self.saved = list(items or ())
        self._build_saved_menu()

    def _build_saved_menu(self):
        self.saved_buttons = {}
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6, margin_bottom=6,
                      margin_start=6, margin_end=6)
        if not self.saved:
            box.append(Gtk.Label(label="Aucun message enregistré.", css_classes=["dim-label"],
                                 margin_start=6, margin_end=6))
        for item in self.saved:
            row = Gtk.Box(spacing=2)
            insert = Gtk.Button(label=item.name if item.scope == "global" else f"{item.name} (projet)",
                                hexpand=True, css_classes=["flat"], tooltip_text=item.text[:300])
            insert.get_child().set_halign(Gtk.Align.START)
            insert.connect("clicked", lambda _b, n=item.name: (self.star_popover.popdown(),
                                                               self.insert_saved(n)))
            edit = Gtk.Button(icon_name="document-edit-symbolic", css_classes=["flat", "circular"],
                              tooltip_text="Modifier")
            edit.connect("clicked", lambda _b, it=item: (self.star_popover.popdown(),
                                                         self.edit_saved_dialog(it)))
            drop = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat", "circular"],
                              tooltip_text="Supprimer")
            drop.connect("clicked", lambda _b, n=item.name: (self.star_popover.popdown(),
                                                             self.delete_saved(n)))
            for w in (insert, edit, drop):
                row.append(w)
            box.append(row)
            self.saved_buttons[item.name] = insert
        box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        add = Gtk.Button(label="Ajouter le texte saisi…", css_classes=["flat"])
        add.get_child().set_halign(Gtk.Align.START)
        add.connect("clicked", lambda _b: (self.star_popover.popdown(), self.edit_saved_dialog(None)))
        box.append(add)
        self.star_popover.set_child(box)

    def insert_saved(self, name):
        item = next((s for s in self.saved if s.name == name), None)
        if item is None:
            return False
        self.buffer.begin_user_action()
        self.buffer.insert_at_cursor(item.text)
        self.buffer.end_user_action()
        self.view.grab_focus()
        return True

    def add_saved(self, name, text, scope="global"):
        name = name.strip()
        if not name or scope not in SCOPES:
            return False
        self.saved = [s for s in self.saved if not (s.name == name and s.scope == scope)]
        self.saved.append(Saved(name, text, scope))
        self._saved_done()
        return True

    def update_saved(self, old_name, name, text, scope):
        self.saved = [s for s in self.saved if s.name != old_name]
        return self.add_saved(name, text, scope)

    def delete_saved(self, name):
        self.saved = [s for s in self.saved if s.name != name]
        self._saved_done()

    def _saved_done(self):
        self._build_saved_menu()
        self.emit("saved-changed", list(self.saved))

    def edit_saved_dialog(self, item):
        """Ajouter (texte saisi) ou modifier un message enregistré."""
        name = Gtk.Entry(placeholder_text="Nom", text=item.name if item else "")
        body = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=4, bottom_margin=4,
                            left_margin=6, right_margin=6)
        body.get_buffer().set_text(item.text if item else self.text)
        scroll = Gtk.ScrolledWindow(min_content_height=90, max_content_height=200, child=body)
        scroll.add_css_class("card")
        scope = Gtk.DropDown.new_from_strings(["Commun à tous les projets", "Ce projet seulement"])
        scope.set_selected(1 if item and item.scope == "projet" else 0)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for w in (name, scroll, scope):
            box.append(w)
        d = Adw.AlertDialog(heading="Modifier le message" if item else "Enregistrer ce message",
                            extra_child=box)
        d.add_response("cancel", "Annuler")
        d.add_response("ok", "Enregistrer")
        d.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def done(_d, response):
            if response != "ok":
                return
            buf = body.get_buffer()
            text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
            chosen = SCOPES[scope.get_selected()]
            if item:
                self.update_saved(item.name, name.get_text(), text, chosen)
            else:
                self.add_saved(name.get_text(), text, chosen)
        d.connect("response", done)
        d.present(self.get_root())

    def set_file_source(self, source):
        """`source()` renvoie les fichiers du projet (chemins relatifs) proposés après `@`."""
        self._files = source

    def _build_popover(self):
        self.choices = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["navigation-sidebar"])
        self.choices.connect("row-activated", lambda _l, row: self._accept(row))
        self.choices.set_header_func(self._choice_header)
        scroll = Gtk.ScrolledWindow(child=self.choices, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                    propagate_natural_height=True, max_content_height=240, min_content_width=360)
        self.popover = Gtk.Popover(child=scroll, autohide=False, has_arrow=False, position=Gtk.PositionType.TOP)
        self.popover.set_parent(self.card)
        self.popover.set_halign(Gtk.Align.START)

    @staticmethod
    def _choice_header(row, before):
        """En-têtes de la complétion de `/` : « Mes messages » puis « Commandes »."""
        kind = getattr(row, "kind", None)
        before_kind = getattr(before, "kind", None) if before is not None else None
        title = {"saved": "Mes messages", "command": "Commandes"}.get(kind)
        if title and kind != before_kind and (kind == "saved" or before_kind == "saved"):
            row.set_header(Gtk.Label(label=title, xalign=0, margin_start=8, margin_top=4,
                                     css_classes=["dim-label", "caption-heading"]))
        else:
            row.set_header(None)

    def _close_popover(self):
        self._token = None
        self.popover.popdown()

    def popover_visible(self):
        return self.popover.get_visible()

    def _update_completion(self):
        cursor = self.buffer.get_iter_at_mark(self.buffer.get_insert())
        before = self.buffer.get_text(self.buffer.get_start_iter(), cursor, False)
        offset = cursor.get_offset()
        items, token = [], None
        m = COMMAND_TOKEN.match(before)
        if m and (self._commands or self.saved):
            q = m.group(1).lower()
            token = ("/", 0, offset)
            mine = [("★ " + s.name, " ".join(s.text.split())[:80], s.text, "saved") for s in self.saved
                    if q in s.name.lower()]
            mine.sort(key=lambda it: not it[0][2:].lower().startswith(q))
            items = [("/" + n, d, "/" + n + " ", "command") for n, d in self._commands if q in n.lower()
                     ][:MAX_CHOICES]
            items.sort(key=lambda it: not it[0][1:].lower().startswith(q))
            items = mine[:MAX_CHOICES] + items
        else:
            m = FILE_TOKEN.search(before)
            if m:
                q = m.group(1).lower()
                token = ("@", offset - len(m.group(1)) - 1, offset)
                try:
                    files = list(self._files() or ())
                except Exception:  # noqa: BLE001 — une source de fichiers ne doit jamais bloquer la saisie
                    files = []
                hits = [f for f in files if q in f.lower()]
                hits.sort(key=lambda f: (not os.path.basename(f).lower().startswith(q), len(f)))
                items = [(os.path.basename(f) or f, os.path.dirname(f), "@" + f + " ", "file")
                         for f in hits[:MAX_CHOICES]]
        if not items:
            self._close_popover()
            return
        self._token = token
        while (child := self.choices.get_first_child()) is not None:
            self.choices.remove(child)
        for title, sub, insert, kind in items:
            row = Gtk.ListBoxRow()
            row.insert_text = insert
            row.kind = kind
            box = Gtk.Box(spacing=10, margin_start=6, margin_end=6, margin_top=3, margin_bottom=3)
            box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"] if token[0] == "/" else []))
            box.append(Gtk.Label(label=sub, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                 css_classes=["ccs-subtle"]))
            row.set_child(box)
            self.choices.append(row)
        self.choices.select_row(self.choices.get_row_at_index(0))
        if not self.popover.get_visible():
            self.popover.popup()

    def _move_choice(self, delta):
        row = self.choices.get_selected_row()
        index = (row.get_index() if row else -1) + delta
        count = 0
        while self.choices.get_row_at_index(count) is not None:
            count += 1
        if count:
            self.choices.select_row(self.choices.get_row_at_index(index % count))

    def _accept(self, row=None):
        row = row or self.choices.get_selected_row()
        if row is None or self._token is None:
            return False
        _kind, start, end = self._token
        a, b = self.buffer.get_iter_at_offset(start), self.buffer.get_iter_at_offset(end)
        self._close_popover()
        self.buffer.begin_user_action()
        self.buffer.delete(a, b)
        self.buffer.insert(self.buffer.get_iter_at_offset(start), row.insert_text)
        self.buffer.end_user_action()
        return True

    # ---- clavier -------------------------------------------------------------------------

    def set_history(self, texts):
        """Amorce Haut / Bas avec les messages de l'utilisateur déjà affichés (plus ancien
        d'abord)."""
        self.history.seed(texts)

    def _recall(self, up):
        """Haut sur la première ligne (Bas sur la dernière), sans sélection : message précédent
        (suivant). Faux si la touche doit garder son rôle normal."""
        if self.buffer.get_has_selection():
            return False
        # lignes affichées (un long paragraphe replié en compte plusieurs) : Haut remonte
        # d'abord dans le texte, puis seulement depuis la première ligne rappelle un message
        edge = self.buffer.get_iter_at_mark(self.buffer.get_insert())
        if up:
            self.view.backward_display_line_start(edge)
            if not edge.is_start():
                return False
        else:
            self.view.forward_display_line_end(edge)
            if not edge.is_end():
                return False
        text = self.history.older(self.text) if up else self.history.newer()
        if text is None:
            return False
        self.buffer.set_text(text)
        self.buffer.place_cursor(self.buffer.get_end_iter())
        self._close_popover()            # pas de complétion ouverte par un message rappelé
        return True

    def _on_key(self, _ctrl, keyval, _code, state):
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if self.popover.get_visible():
            if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
                self._move_choice(1 if keyval == Gdk.KEY_Down else -1)
                return True
            if keyval in (Gdk.KEY_Tab, Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not shift:
                return self._accept()
            if keyval == Gdk.KEY_Escape:
                self._close_popover()
                return True
        if keyval == Gdk.KEY_ISO_Left_Tab or (keyval == Gdk.KEY_Tab and shift):
            self.emit("cycle-rights")
            return True
        handler = getattr(self, "permission_keys", None)
        if handler and not ctrl and self.buffer.get_char_count() == 0:
            key = digit_key(keyval)
            if key and handler(key):
                return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not shift:
            self.submit()
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_Down) and not (state & Gtk.accelerator_get_default_mod_mask()):
            if self._recall(keyval == Gdk.KEY_Up):
                return True
        if keyval == Gdk.KEY_Escape and self.quote:
            self.clear_quote()               # d'abord la citation ; Échap une 2e fois arrête Claude
            return True
        if keyval == Gdk.KEY_Escape and self.busy:
            self.emit("stop")
            return True
        if ctrl and keyval in (Gdk.KEY_v, Gdk.KEY_V) and not shift:
            return self._paste_image()
        return False
