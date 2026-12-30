// Un chat de la version web : fil (messages, Markdown rendu par le pont, cartes d'actions,
// sous-agents), autorisations et questions de Claude, liste de tâches épinglée, barre modèle /
// effort / droits, saisie avec images. Les événements arrivent numérotés : après une coupure, le
// chat redemande ce qu'il a manqué (`chat.attach` depuis son dernier numéro).
import { svgIcon, toolIcon } from "./icons.js";
import { choiceSheet, clear, contextMenu, copyText, defaultMenuItems, el, resizable, setHtml, toast } from "./dom.js";
import { ChangesPanel, rewindTo } from "./chat-changes.js";
import { InputHistory, onFirstLine, onLastLine, openShortcuts } from "./chat-history.js";
import { Completer } from "./chat-complete.js";
import { progressView } from "./progress.js";
import { contextAlert, contextLevel, fmtTokens, usageSummary } from "./chat-context.js";
import { diffCard, editDiffs } from "./chat-diff.js";
import { linkify } from "./chat-links.js";
import { enrich, resolveSrc } from "./chat-rich.js";
import { claudeNode, icon, quoteOf, REPLY_ICON, selectionIn, setMsgId, userNode } from "./chat-message.js";
import { CLAUDE, ME, compose, oneLine, sourceText } from "./chat-quote.js";
import { openTagSheet, TAG_ICON, TagsPanel, tagChips } from "./chat-tags.js";
import { WorksPanel } from "./chat-works.js";
import { openSavedSheet } from "./chat-saved.js";
import { FindBar } from "./chat-search.js";
import { openGallery } from "./chat-gallery.js";
import { chatKey, lastUser, removeChat, saveChat, snapshotMessages } from "./offline-store.js";
import { sendFile } from "./files-manage.js";
import { FilesPanel } from "./files.js";
import { shareConversation } from "./sessions-conv.js";
import { GitPanel } from "./git.js";
import { RoadmapPanel } from "./roadmap.js";
import { openViewer } from "./viewer.js";
import { fermer as fermerJarvis, jarvisOuvert, jarvisPossible, ouvrirPanneau } from "./jarvis.js";
import { autoRead, canDictate, canSpeak, dictate, dictationError, speak, speakingKey, stopSpeaking, unlockSpeech, useNeuralVoice } from "./voice.js";

// Paramètres de lancement de chaque conversation (modèle, effort, droits, fournisseur…), gardés
// après l'arrêt du chat : une reprise repart avec les mêmes.
const OPTS_KEY = "ccs-chat-options";
function optionsStore() { try { return JSON.parse(localStorage.getItem(OPTS_KEY)) || {}; } catch { return {}; } }
export function savedOptions(sessionId) { return (sessionId && optionsStore()[sessionId]) || null; }
function saveOptions(sessionId, opts) {
  if (!sessionId || !opts) return;
  const all = optionsStore();
  delete all[sessionId];
  all[sessionId] = opts;
  const keys = Object.keys(all);
  for (const k of keys.slice(0, Math.max(0, keys.length - 200))) delete all[k];   // les 200 plus récentes
  try { localStorage.setItem(OPTS_KEY, JSON.stringify(all)); } catch { /* stockage plein : tant pis */ }
}

const RIGHTS = [["manual", "Demander"], ["acceptEdits", "Modifications acceptées"], ["plan", "Plan"],
  ["bypassPermissions", "Tout autoriser"]];
// Maj+Tab : « Tout autoriser » n'en fait pas partie (comme au bureau, il demande une confirmation)
const CYCLE_RIGHTS = ["manual", "acceptEdits", "plan"];
const EFFORTS = [["", "Effort par défaut"], ["low", "Faible"], ["medium", "Moyen"], ["high", "Élevé"],
  ["xhigh", "Très élevé"], ["max", "Max"]];
const DRAWER_TITLES = { files: "Fichiers", roadmap: "Feuille de route", git: "Git", changes: "Changements de la session", tags: "Étiquettes", works: "Travaux" };
const HISTORY_LIMIT = 200;
const COPY_DELAY = 2000;        // copie hors ligne : 2 s après le dernier message affiché
const fr = (n) => Number(n).toLocaleString("fr-FR");
const TOOL_LABELS = { Read: "Lecture", Edit: "Modification", MultiEdit: "Modification", Write: "Écriture",
  Bash: "Commande", Grep: "Recherche", Glob: "Fichiers", WebFetch: "Page web", WebSearch: "Recherche web",
  Task: "Sous-agent", Agent: "Sous-agent", TodoWrite: "Tâches", Skill: "Skill", AskUserQuestion: "Question" };

function target(name, input) {
  const i = input || {};
  const first = (s) => (typeof s === "string" ? s.split("\n")[0] : "");
  if (name === "Bash") return first(i.command);
  if (["Read", "Write", "Edit", "MultiEdit", "NotebookEdit"].includes(name)) return i.file_path || i.notebook_path || "";
  if (name === "Grep" || name === "Glob") return `${i.pattern || ""}${i.path ? ` dans ${i.path}` : ""}`;
  if (name === "WebFetch") return i.url || "";
  if (name === "WebSearch") return i.query || "";
  if (name === "Task" || name === "Agent") return i.description || first(i.prompt);
  if (name === "Skill") return i.skill || "";
  const s = Object.values(i).find((v) => typeof v === "string" && v.trim());
  return first(s || "");
}

function readImage(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve({ media_type: file.type || "image/png", data: String(r.result).split(",")[1] });
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}

const EDIT_ICON = [["path", { d: "M12 20h9" }], ["path", { d: "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" }]];
const REWIND_ICON = [["path", { d: "M3 12a9 9 0 1 0 3-6.7L3 8" }], ["path", { d: "M3 3v5h5" }]];
// Chat qui a eu le focus en dernier : « / » et Ctrl+Échap hors saisie vont à sa saisie (vue partagée).
let activeChat = null;
const SPEAK_ICON = [["path", { d: "M11 5 6 9H2v6h4l5 4z" }], ["path", { d: "M15.5 8.5a5 5 0 0 1 0 7" }], ["path", { d: "M19 5a10 10 0 0 1 0 14" }]];
const DOWN_ICON = [["path", { d: "M12 5v14" }], ["path", { d: "m6 13 6 6 6-6" }]];

export class ChatView {
  // sessionId, options ({ model, effort, ultracode, rights }) : connus à l'ouverture ou au rattachement ;
  // host : { resume(view) } appelé par « Reprendre la conversation » quand le pont a perdu ce chat.
  constructor(root, api, { chatId, cwd, title, history, sessionId = null, options = null, host = null }) {
    this.api = api;
    useNeuralVoice(api);
    this.chatId = chatId;
    this.cwd = cwd;
    this.host = host;
    this.sessionId = sessionId;
    this.opts = null;            // dernières options connues du moteur (tout est renvoyé à chaque changement)
    this.optionsReady = false;   // les listes sont remplies avec les vraies options : on peut envoyer
    this.panels = new Map();     // volets : un panneau par type, gardé d'une ouverture à l'autre
    this.seq = 0;
    this.texts = new Map();      // msg_id → { node, text, timer }
    this.tools = new Map();      // tool_id → carte
    this.perms = new Map();      // request_id → carte
    this.agents = new Map();     // tool_id → sous-agent : { name, view, pill, mark, card, done, background }
    this.shownAgent = null;      // sous-agent dont on regarde la vue (null : la conversation)
    this.shells = new Map();     // run_id → { card, command } (commandes `!` en cours)
    this.shellEarly = new Map(); // fins de commande arrivées avant la réponse du pont
    this.shellNotes = [];        // sorties des commandes `!`, ajoutées en tête du prochain message
    this.images = [];
    this.docs = [];              // autres fichiers joints (PDF, Word…) : envoyés sur la machine, donnés par leur chemin
    this.offs = [];
    this.history = history ? newHistory(history) : null;
    this.workP = null;           // commandes `/` et réglage du contexte (work.commands)
    this.filesP = null;          // fichiers du projet (work.files)
    this.heavy = false;
    this.sending = false;
    this.draftKey = `ccs-draft:${cwd}|${chatId}`;      // identifiant du chat : unique d'un démarrage du pont à l'autre
    this.quote = null;           // message cité par la prochaine réponse : { author, text }
    this.quoteKey = `ccs-quote:${cwd}|${chatId}`;
    const reply = { key: "reply", label: "Répondre", icon: REPLY_ICON, run: (msg) => this.replyTo(msg) };
    const copy = { key: "copy", label: "Copier", icon: COPY_ICON, run: (msg) => this.copyMessage(msg) };
    const tag = { key: "tag", label: "Étiqueter", icon: TAG_ICON, run: (msg) => this.tagMessage(msg) };
    // Messages de l'utilisateur, comme l'extension VS Code : modifier (le texte revient dans la
    // saisie) et revenir à l'état des fichiers d'avant ce message (caché tant qu'il n'a pas d'uuid).
    this.msgActions = [reply, copy,
      { key: "edit", label: "Modifier", icon: EDIT_ICON, run: (msg) => this.editMessage(msg) },
      { key: "rewind", label: "Revenir avant", icon: REWIND_ICON, run: (msg) => this.rewindBefore(msg) }, tag];
    // Réponses de Claude : « Lire » en plus (synthèse vocale du système), si le navigateur la connaît.
    this.replyActions = [reply, copy, tag,
      ...(canSpeak() ? [{ key: "speak", label: "Lire", icon: SPEAK_ICON, run: (msg) => this.readAloud(msg) }] : [])];
    this.wasBusy = false;        // un tour de Claude est en cours : sa dernière réponse sera lue à la fin
    this.lastReply = null;
    this.tagMap = {};            // identifiant d'un message → { tags, role, excerpt, ts } (conversation en cours)
    this.knownTags = [];         // étiquettes déjà utilisées (suggestions)
    this.tagsSession = null;     // conversation dont les étiquettes sont chargées
    this.renderQuote = (node, markdown) => this.quoteHtml(node, markdown);

    this.state = el("span", { class: "chat-state", hidden: true }, "");
    // Arrêter : prend la place du bouton Envoyer pendant une réponse (même endroit, même taille)
    this.stopBtn = el("button", { type: "button", class: "stop", hidden: true, "aria-label": "Arrêter la réponse", title: "Arrêter (Échap)",
      onclick: () => this.call("chat.interrupt") }, svgIcon("stop", { size: 12 }), el("span", { class: "send-label" }, "Arrêter"));
    this.thread = el("div", { class: "thread", role: "log", "aria-live": "polite", tabindex: "-1" });
    // Suivre le bas du fil tant que l'utilisateur n'est pas remonté lire plus haut : le texte
    // rendu après coup (Markdown) agrandit le fil sans passer par append().
    this.follow = true;
    this.lastTop = 0;
    this.touching = false;
    // Bouton flottant : revient en bas du fil, visible seulement quand on en est loin.
    this.downBtn = el("button", { type: "button", class: "to-bottom", hidden: true, "aria-label": "Aller en bas",
      title: "Aller en bas", onclick: () => this.toBottom() }, icon(DOWN_ICON));
    this.watchThread();
    // Sous-agents : une pastille par sous-agent au-dessus du fil, chacun sa vue (comme sur le bureau).
    this.mainPill = el("button", { type: "button", class: "agent-pill active", onclick: () => this.showAgent(null) }, "Conversation");
    // Sous-agents finis : hors de la barre, mais dans « Terminés (n) », leur historique.
    this.historyBtn = el("button", { type: "button", class: "agent-pill agent-history-btn", hidden: true,
      "aria-expanded": "false", onclick: () => this.toggleAgentHistory() }, "Terminés");
    this.agentBar = el("div", { class: "agent-bar", hidden: true, role: "tablist", "aria-label": "Sous-agents" }, this.mainPill, this.historyBtn);
    this.agentHistory = el("div", { class: "agent-history", hidden: true, role: "list", "aria-label": "Sous-agents terminés" });
    this.thread.addEventListener("click", (e) => this.pick(e));
    this.thread.addEventListener("contextmenu", (e) => this.msgMenu(e));
    this.working = el("div", { class: "working", hidden: true, role: "status" }, el("span", { class: "spinner" }), el("span", {}, "Claude travaille…"));
    this.todos = el("div", { class: "todos", hidden: true });
    // grand écran : rappel de l'historique (Flèche haut) dans le texte d'attente ; pas au téléphone
    this.input = el("textarea", { rows: 1, "aria-label": "Message", enterkeyhint: "send", autocapitalize: "sentences", autocomplete: "off",
      placeholder: matchMedia("(max-width: 719px)").matches ? "Écris à Claude…" : "Écris à Claude… (↑ messages précédents)" });
    // Flèche haut / bas : messages de l'utilisateur dans ce fil (historique repris compris)
    this.recallHist = new InputHistory(() => [...this.thread.querySelectorAll(".msg.user")].map((m) => sourceText(m.raw || "")));
    this.thumbs = el("div", { class: "thumbs" });
    this.quoteBar = el("div", { class: "quote-bar", hidden: true });
    this.fileInput = el("input", { type: "file", multiple: true, hidden: true });
    this.rights = el("select", { "aria-label": "Droits" }, ...RIGHTS.map(([v, t]) => el("option", { value: v }, t)));
    this.effort = el("select", { "aria-label": "Effort" }, ...EFFORTS.map(([v, t]) => el("option", { value: v }, t)));
    this.model = el("select", { "aria-label": "Modèle" }, el("option", { value: "" }, "Modèle par défaut"));
    this.context = el("span", { class: "subtle context" }, "");
    this.summary = el("span", { class: "opt-summary subtle" }, "");
    // secours pris d'office quand Claude est plein (champ `fallback` de chat.open / chat.attach)
    this.fallback = null;
    this.fallbackBadge = el("span", { class: "fallback-badge", hidden: true }, "");
    for (const sel of [this.model, this.effort, this.rights]) sel.disabled = true;     // jusqu'aux vraies options
    // hors abonnement (profil API, OpenRouter…) : retour sur le compte Claude à la main
    this.accountBtn = el("button", { type: "button", class: "small", hidden: true, onclick: () => this.backToAccount() }, "Revenir sur le compte");
    this.bar = el("div", { class: "chat-bar", hidden: true }, this.model, this.effort, this.rights, this.accountBtn);
    this.optBtn = el("button", { type: "button", class: "small flat opt", "aria-expanded": "false", onclick: () => this.toggleOptions() },
      el("strong", {}, "Options"), this.summary);

    // Zone de saisie : une seule boîte (texte en haut, rangée d'outils dessous), puis le pied.
    const send = this.sendBtn = el("button", { class: "primary send", type: "submit", "aria-label": "Envoyer", title: "Envoyer" },
      svgIcon("arrow-up", { size: 18 }), el("span", { class: "send-label" }, "Envoyer"));
    const tool = (label, title, name, onclick, extra = "") => el("button", { class: `flat icon tool-btn${extra}`, type: "button",
      "aria-label": label, title, onclick }, svgIcon(name, { size: 18 }));
    const attach = tool("Joindre un fichier", "Joindre une image ou un document", "paperclip", () => this.fileInput.click());
    const saved = tool("Messages enregistrés", "Messages enregistrés", "star",
      () => openSavedSheet({ api: this.api, cwd: this.cwd, currentText: () => this.input.value, onInsert: (t) => this.insert(t) }));
    this.micBtn = canDictate() ? tool("Dicter", "Dicter", "mic", () => this.toggleDictation(), " mic") : null;
    this.micBtn?.setAttribute("aria-pressed", "false");
    this.jarvisBtn = jarvisPossible() ? tool("Parler à Jarvis", "Parler à Jarvis de cette session", "waves", () => this.toggleJarvis(), " jarvis-btn") : null;
    this.jarvisBtn?.setAttribute("aria-pressed", "false");
    // Deux rangées seulement : le texte, puis une rangée unique (outils et options à gauche ;
    // contexte, aide et envoi à droite). Les options s'ouvrent au-dessus de la boîte.
    const keysHelp = el("button", { type: "button", class: "flat keys-help", "aria-label": "Raccourcis clavier", title: "Raccourcis clavier",
      onclick: () => openShortcuts() }, "?");
    this.form = el("form", { class: "composer" },
      this.working, this.todos, this.quoteBar,
      this.bar,
      el("div", { class: "composer-box" },
        this.thumbs, this.input,
        el("div", { class: "composer-tools composer-foot" },
          el("div", { class: "tools-left" }, attach, saved, this.micBtn, this.jarvisBtn, el("span", { class: "tools-sep", "aria-hidden": "true" }), this.optBtn, this.fallbackBadge),
          el("div", { class: "tools-right" }, this.context, keysHelp, this.stopBtn, send))),
      this.fileInput);
    this.form.addEventListener("submit", (e) => { e.preventDefault(); this.send(); });
    this.completer = new Completer({ input: this.input, host: this.form, onChange: () => this.edited(),
      sources: { commands: async () => (await this.workInfo()).commands, files: async () => (await this.fileIndex()).list } });
    this.input.addEventListener("keydown", (e) => this.keydown(e));
    this.input.addEventListener("input", () => this.edited());
    this.input.addEventListener("paste", (e) => {
      const files = [...(e.clipboardData?.files || [])];
      if (files.length) { e.preventDefault(); this.addFiles(files); }
    });
    this.fileInput.addEventListener("change", () => { this.addFiles([...this.fileInput.files]); this.fileInput.value = ""; });
    for (const s of [this.rights, this.effort, this.model]) s.addEventListener("change", () => this.pushOptions());

    this.findbar = new FindBar({ blocks: () => [...this.thread.querySelectorAll(".msg, .tool")],
      ensureAll: () => this.loadFullHistory(), onClose: () => this.input.focus(),
      onJump: () => { this.follow = false; } });   // on lit un résultat : ne pas repartir en bas
    this.drawer = el("aside", { class: "drawer", hidden: true });
    resizable(this.drawer, "drawer", { min: 240, max: 1000 });
    this.menu = el("div", { class: "chat-menu", hidden: true });
    const items = [
      { label: "Fichiers", icon: "folder", run: () => this.openDrawer("files"), phone: true },
      { label: "Travaux", icon: "network", run: () => this.openDrawer("works") },
      { label: "Feuille de route", icon: "list", run: () => this.openDrawer("roadmap") },
      { label: "Git", icon: "split", run: () => this.openDrawer("git") },
      { label: "Changements", icon: "file", run: () => this.openDrawer("changes") },
      { label: "Étiquettes", icon: "tag", run: () => this.openDrawer("tags") },
      { label: "Chercher", icon: "search", run: () => this.findbar.show() },
      { label: "Galerie", icon: "image", run: () => this.openGallery() },
      { label: "Partager", icon: "upload", run: () => this.share() },
    ];
    const actions = el("div", { class: "chat-actions" });
    for (const it of items) {
      // en-tête : boutons fantômes en icône (libellé en infobulle) ; au téléphone, le menu « Plus » les nomme
      actions.append(el("button", { type: "button", class: `flat icon act${it.phone ? "" : " desk-only"}`, "aria-label": it.label, title: it.label,
        onclick: it.run }, svgIcon(it.icon, { size: 18 })));
      if (!it.phone) this.menu.append(el("button", { type: "button", class: "menu-item", onclick: () => { this.menu.hidden = true; it.run(); } },
        svgIcon(it.icon, { size: 16 }), el("span", {}, it.label)));
    }
    actions.append(el("button", { type: "button", class: "flat icon act phone-only", "aria-haspopup": "true", "aria-label": "Plus", title: "Plus",
      onclick: () => { this.menu.hidden = !this.menu.hidden; } }, svgIcon("ellipsis", { size: 18 })));
    this.node = el("section", { class: "chat" },
      el("header", { class: "chat-head" },
        el("button", { type: "button", class: "flat back-chat phone-only", "aria-label": "Retour aux sessions",
          title: "Retour aux sessions", onclick: () => this.host?.back?.() }, svgIcon("back", { size: 18 })),
        el("div", { class: "chat-title grow" }, el("strong", { class: "title" }, title || cwd),
          el("div", { class: "chat-sub" }, this.state, el("span", { class: "subtle cwd" }, cwd))),
        actions, this.menu),
      this.progressBox = el("div", { class: "chat-progress", hidden: true }),
      this.findbar.node,
      el("div", { class: "chat-body" }, this.drawer, el("div", { class: "chat-main" }, this.agentBar, this.agentHistory, el("div", { class: "thread-wrap" }, this.thread, this.downBtn), this.form)));
    this.node.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f") { e.preventDefault(); this.findbar.show(); }
    });
    this.node.addEventListener("focusin", () => { activeChat = this; });
    this.dropFiles();
    const globalKey = (e) => this.globalKey(e);
    document.addEventListener("keydown", globalKey);
    this.offs.push(() => { document.removeEventListener("keydown", globalKey); if (activeChat === this) activeChat = null; });
    const outside = (e) => { if (!this.menu.hidden && !this.menu.contains(e.target) && !e.target.closest?.(".chat-actions")) this.menu.hidden = true; };
    document.addEventListener("click", outside);
    this.offs.push(() => document.removeEventListener("click", outside));
    const selected = () => this.selectionChanged();
    document.addEventListener("selectionchange", selected);
    this.offs.push(() => document.removeEventListener("selectionchange", selected));
    root.append(this.node);

    this.input.value = this.loadDraft();
    this.loadQuote();
    this.grow();
    this.updateSummary();
    if (options) this.applyOptions(options);
    this.offs.push(api.on("chat.event", (d) => { if (d.chat_id === this.chatId) this.receive(d); }));
    this.offs.push(api.on("chat.tags", (d) => { if (d.session_id && d.session_id === this.sessionId) this.applyTag(d.msg_id, d.entry); }));
    this.loadTags();
    this.offs.push(api.on("shell.done", (d) => { if (d.chat_id === this.chatId) this.shellDone(d); }));
    this.offs.push(api.on("reconnected", () => { this.attach(); this.pollShells(); }));
    this.attach();                                   // l'historique suit le premier rattachement
  }

  setTitle(title) { const n = this.node.querySelector(".chat-title .title"); if (n) n.textContent = title; }

  // Copie hors ligne de ce chat (offline-store.js), quelques secondes après le dernier message.
  scheduleCopy() {
    if (this.dead) return;
    clearTimeout(this.copyTimer);
    this.copyTimer = setTimeout(() => this.saveCopy(), COPY_DELAY);
  }

  saveCopy() {
    clearTimeout(this.copyTimer);
    this.copyTimer = null;
    const session = this.sessionId || this.seenSession || "";
    const id = session || (this.chatId ? `chat:${this.chatId}` : "");
    if (!id) return;
    const machine = this.api.machine || "";
    // la conversation a reçu son identifiant : l'ancienne copie (clé provisoire) disparaît
    if (this.copyId && this.copyId !== id) removeChat(chatKey(lastUser(), machine, this.copyId)).catch(() => {});
    this.copyId = id;
    saveChat({ machine, id, title: this.node?.querySelector(".chat-title .title")?.textContent || "", cwd: this.cwd || "",
      sessionId: session, chatId: this.chatId || "", messages: snapshotMessages(this.thread) }).catch(() => {});
  }

  destroy() { if (this.copyTimer) this.saveCopy(); this.dead = true; this.dropDictation?.(); fermerJarvis(this); if (this.speaking()) stopSpeaking(); clearTimeout(this.ctxTimer); clearTimeout(this.progressTimer); for (const off of this.offs) off(); for (const { panel } of this.panels.values()) panel.destroy?.(); this.node.remove(); }

  // ---- saisie -----------------------------------------------------------------------------

  keydown(e) {
    if (this.completer.key(e)) return;
    const phone = matchMedia("(max-width: 719px)").matches;
    if (e.key === "Enter" && !e.shiftKey && !phone) { e.preventDefault(); this.send(); return; }
    if (e.key === "Tab" && e.shiftKey) {            // comme au bureau : Maj+Tab change les droits
      e.preventDefault();
      if (!this.optionsReady) return;
      this.rights.value = CYCLE_RIGHTS[(CYCLE_RIGHTS.indexOf(this.rights.value) + 1) % CYCLE_RIGHTS.length];   // « Tout autoriser » (hors liste) repart de « Demander »
      this.pushOptions();
      toast(`Droits : ${this.rights.selectedOptions[0].textContent}`);
      return;
    }
    if ((e.key === "ArrowUp" || e.key === "ArrowDown") && this.recall(e)) return;
    if (e.key === "Escape" && this.quote) { e.preventDefault(); this.clearQuote(); return; }
    if (e.key === "Escape" && !this.input.value && !this.stopBtn.hidden) this.call("chat.interrupt");
  }

  // Flèche haut sur la première ligne (ou bas sur la dernière), sans sélection ni touche de
  // modification : message précédent (ou suivant) de l'historique. Rend vrai si la touche est prise.
  recall(e) {
    if (e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return false;
    const { value } = this.input;
    const start = this.input.selectionStart ?? value.length;
    const end = this.input.selectionEnd ?? start;
    if (start !== end) return false;
    const up = e.key === "ArrowUp";
    if (up ? !(onFirstLine(value, start) || !value) : !onLastLine(value, start)) return false;
    const text = up ? this.recallHist.up(value) : this.recallHist.down();
    if (text === null) return false;
    e.preventDefault();
    this.input.value = text;
    this.input.setSelectionRange?.(text.length, text.length);
    this.grow();
    this.saveDraft();
    return true;
  }

  // Raccourcis hors de la saisie : Ctrl/Cmd+Échap ou « / » (hors champ de texte) vont à la saisie,
  // Ctrl/Cmd+/ ouvre l'aide. Seul le chat visible (le dernier utilisé en vue partagée) répond.
  globalKey(e) {
    if (e.defaultPrevented || !this.visible() || (activeChat && activeChat !== this && activeChat.visible())) return;
    if (document.querySelector?.("dialog[open]")) return;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && !e.shiftKey && !e.altKey && e.key === "/") { e.preventDefault(); openShortcuts(); return; }
    if (mod && !e.shiftKey && !e.altKey && e.key === "Escape") { e.preventDefault(); this.focusInput(); return; }
    if (e.key !== "/" || mod || e.altKey) return;
    const t = e.target;
    if (t?.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t?.tagName)) return;
    e.preventDefault();
    this.focusInput();
  }

  visible() {
    if (!this.node.isConnected) return false;
    for (let n = this.node; n && n.nodeType === 1; n = n.parentNode) if (n.hidden) return false;
    return true;
  }

  focusInput() {
    const end = this.input.value.length;
    this.input.focus();
    this.input.setSelectionRange?.(end, end);
  }

  edited() {
    this.grow();
    clearTimeout(this.draftTimer);
    this.draftTimer = setTimeout(() => this.saveDraft(), 300);
  }

  loadDraft() {
    try { return localStorage.getItem(this.draftKey) || ""; } catch { return ""; }
  }

  saveDraft() {
    try {
      if (this.input.value) localStorage.setItem(this.draftKey, this.input.value);
      else localStorage.removeItem(this.draftKey);
    } catch { /* stockage plein ou refusé : le brouillon est un confort */ }
  }

  // ---- répondre en citant un message -------------------------------------------------------

  // Clic dans le fil : déplie une citation, ou montre les actions du message touché (écran
  // tactile ; à la souris elles apparaissent au survol, un clic ne change rien).
  pick(e) {
    const t = e.target;
    const quoted = t.closest?.(".quoted");
    if (quoted) { if (!t.closest?.("a")) quoted.classList.toggle("open"); return; }   // un lien s'ouvre, sans déplier
    if (!matchMedia("(hover: none)").matches) return;
    if (t.closest?.("a, button, summary, input, select, textarea, label, .msg-actions")) return;
    const msg = t.closest?.(".msg");
    if (msg && selectionIn(msg)) return;             // une sélection de texte en cours n'est pas un choix
    this.showActions(msg, !msg?.classList.contains("picked"));
  }

  // Ouvre la rangée d'actions de `msg` (et ferme celle des autres) ; `on` faux : la referme.
  showActions(msg, on = true) {
    for (const m of this.thread.querySelectorAll(".msg.picked")) if (m !== msg || !on) m.classList.remove("picked");
    if (!msg || !on || msg.classList.contains("picked")) return;
    msg.classList.add("picked");
    // la rangée s'ouvre sous le message : sous le dernier, elle serait hors de l'écran
    msg.querySelector(".msg-actions")?.scrollIntoView({ block: "nearest" });
  }

  // Écran tactile : du texte sélectionné dans un message ouvre sa rangée d'actions, pour pouvoir
  // répondre en ne citant que ce passage (toucher le message déferait la sélection).
  selectionChanged() {
    if (!matchMedia("(hover: none)").matches) return;
    const sel = window.getSelection?.();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return;
    const where = sel.getRangeAt(0).commonAncestorContainer;
    const msg = (where?.nodeType === 1 ? where : where?.parentElement)?.closest?.(".msg");
    if (msg && this.thread.contains(msg)) this.showActions(msg);
  }

  // Clic droit sur un message : copier, répondre en citant (le passage sélectionné s'il y en a un),
  // étiqueter, lire ; puis les liens et images. Hors message : le menu par défaut (dom.js).
  msgMenu(e) {
    if (e.shiftKey) return;
    const msg = e.target.closest?.(".msg");
    if (!msg || !this.thread.contains(msg) || !msg.author || !msg.raw) return;
    const picked = selectionIn(msg.content);
    msg.selected = picked;
    const text = msg.author === ME ? sourceText(msg.raw) : msg.raw;
    const speak = msg.author === CLAUDE && this.replyActions.find((a) => a.key === "speak");
    contextMenu(e, [
      ...(picked ? [{ label: "Copier", run: () => copyText(picked.text) }] : []),
      { label: picked ? "Répondre en citant ce passage" : "Répondre en citant", run: () => this.replyTo(msg) },
      { label: "Copier le message", run: () => copyText(text) },
      { label: "Étiqueter", run: () => this.tagMessage(msg) },
      ...(speak ? [{ label: "Lire à voix haute", run: () => speak.run(msg) }] : []),
      null,
      ...defaultMenuItems(e).filter((it) => it?.label !== "Copier"),
    ]);
  }

  // Copier le texte du message (sans la citation, pour un message de l'utilisateur).
  copyMessage(msg) {
    msg.classList.remove("picked");
    copyText(msg.author === ME ? sourceText(msg.raw) : msg.raw);
  }

  // Le texte du message revient dans la saisie, pour le reprendre ; un brouillon différent reste
  // récupérable par « Annuler ».
  editMessage(msg) {
    msg.classList.remove("picked");
    const text = sourceText(msg.raw || "");
    const before = this.input.value;
    this.recallHist.reset();
    this.input.value = text;
    this.edited();
    this.focusInput();
    if (before.trim() && before !== text) {
      toast("Brouillon remplacé.", { action: { label: "Annuler", run: () => { this.input.value = before; this.edited(); this.focusInput(); } } });
    }
  }

  // Fichiers remis comme avant ce message (points de retour du pont, comme le volet Changements).
  async rewindBefore(msg) {
    msg.classList.remove("picked");
    if (!msg.msgId) return;
    if (await rewindTo(this.api, this.chatId, this.cwd, msg.msgId)) this.filesP = null;
  }

  replyTo(msg) {
    const q = quoteOf(msg);
    if (!q) return;
    msg.classList.remove("picked");
    this.setQuote(q);
    this.input.focus();
  }

  setQuote(quote, save = true) {
    this.quote = quote;
    clear(this.quoteBar).append(
      el("div", { class: "quote-bar-text", dataset: { author: quote.author === CLAUDE ? "Réponse à Claude" : "Réponse à ton message" } },
        oneLine(quote.text, 200)),
      el("button", { type: "button", class: "flat icon", "aria-label": "Annuler la citation", title: "Annuler la citation",
        onclick: () => { this.clearQuote(); this.input.focus(); } }, svgIcon("x", { size: 16 })));
    this.quoteBar.hidden = false;
    if (save) this.saveQuote();
  }

  clearQuote() {
    this.quote = null;
    clear(this.quoteBar);
    this.quoteBar.hidden = true;
    this.saveQuote();
  }

  // Comme le brouillon : la citation en cours survit à un rechargement de la page.
  saveQuote() {
    try {
      if (this.quote) localStorage.setItem(this.quoteKey, JSON.stringify(this.quote));
      else localStorage.removeItem(this.quoteKey);
    } catch { /* stockage plein ou refusé : un confort */ }
  }

  loadQuote() {
    try {
      const q = JSON.parse(localStorage.getItem(this.quoteKey) || "null");
      if (q && typeof q.text === "string" && q.text && [CLAUDE, ME].includes(q.author)) this.setQuote({ author: q.author, text: q.text }, false);
    } catch { /* citation illisible : ignorée */ }
  }

  insert(text) {
    const at = this.input.selectionStart ?? this.input.value.length;
    this.input.value = this.input.value.slice(0, at) + text + this.input.value.slice(this.input.selectionEnd ?? at);
    this.input.focus();
    this.edited();
  }

  grow() {
    this.input.style.height = "auto";
    // Boîte encore cachée (scrollHeight à 0) : garder la hauteur naturelle, sinon le texte d'attente est coupé.
    const h = this.input.scrollHeight;
    if (h) this.input.style.height = `${Math.min(h, 220)}px`;
    this.syncSend();
  }

  // Pendant une réponse, Arrêter remplace Envoyer ; Envoyer revient dès qu'il y a un texte à glisser.
  syncSend() {
    if (this.sendBtn) this.sendBtn.hidden = !this.stopBtn.hidden && !this.input.value.trim();
  }

  toggleOptions() {
    this.bar.hidden = !this.bar.hidden;
    this.optBtn.setAttribute("aria-expanded", String(!this.bar.hidden));
  }

  // nom du moteur à afficher : Codex (ChatGPT), IA locale (mode direct), sinon Claude
  who() {
    const is = (name) => this.opts?.provider === name || this.opts?.engine === name;
    return is("codex") ? "Codex" : is("direct") ? "l'IA locale" : "Claude";
  }

  updateSummary() {
    const who = this.who();
    this.input.placeholder = matchMedia("(max-width: 719px)").matches ? `Écris à ${who}…` : `Écris à ${who}… (↑ messages précédents)`;
    const label = (sel) => sel.selectedOptions[0]?.textContent || "";
    // autre fournisseur que Claude (OpenRouter…) : toujours visible
    const parts = [this.opts?.provider || "", this.model.value ? label(this.model) : "", this.effort.value ? label(this.effort) : "", label(this.rights)];
    this.summary.textContent = parts.filter(Boolean).join(" · ");
    this.accountBtn.hidden = !this.opts?.provider;
    // badge du secours, tant que la conversation y est encore (fournisseur changé : plus de badge)
    const fb = this.fallback;
    const on = Boolean(fb?.name && this.opts?.provider === fb.name);
    this.fallbackBadge.hidden = !on;
    if (on) this.fallbackBadge.textContent = `Secours : ${fb.name} (${fb.free ? "gratuit" : "facturé"})`;
  }

  async backToAccount() {
    this.accountBtn.disabled = true;
    try {
      const r = await this.call("chat.account");
      if (r?.options) this.applyOptions(r.options);
    } finally { this.accountBtn.disabled = false; }
  }

  // Remplit les trois listes avec les options réelles du chat (C2) ; n'écrase rien tant qu'elles manquent.
  applyOptions(o) {
    if (!o || typeof o !== "object") return;
    this.opts = { ...(this.opts || {}), ...o };
    saveOptions(this.sessionId, this.opts);
    const set = (sel, value) => {
      const v = value || "";
      if (v && ![...sel.options].some((op) => op.value === v)) sel.append(el("option", { value: v }, v));
      sel.value = v;
    };
    if ("model" in o) set(this.model, o.model);
    if ("effort" in o) set(this.effort, o.effort);
    if ("rights" in o) set(this.rights, o.rights === "default" ? "manual" : o.rights || "manual");
    this.markReady();
  }

  markReady() {
    this.optionsReady = true;
    for (const sel of [this.model, this.effort, this.rights]) sel.disabled = false;
    this.updateSummary();
  }

  pushOptions() {
    this.updateSummary();
    if (!this.optionsReady) return;
    this.opts = { ...(this.opts || {}), model: this.model.value || null, effort: this.effort.value || null, rights: this.rights.value };
    saveOptions(this.sessionId, this.opts);
    this.call("chat.options", { options: this.opts });
  }

  // Images (jointes au message, que Claude voit) et documents (PDF, Word, tableur… : envoyés sur la
  // machine dès qu'ils sont choisis ou déposés, Claude les lit par leur chemin).
  async addFiles(files) {
    const images = files.filter((f) => /^image\/(png|jpeg|gif|webp)$/.test(f.type) && f.size <= 5 * 1024 * 1024);
    if (images.length) await this.addImages(images);
    for (const f of files.filter((x) => !images.includes(x)).slice(0, 10)) {
      if (f.size > 200 * 1024 * 1024) { this.notice(`${f.name} : fichier trop lourd (200 Mo au plus).`, "warning"); continue; }
      this.addDoc(f);
    }
  }

  // Un document : l'envoi part tout de suite, l'étiquette montre l'avancement ; le retirer arrête
  // l'envoi au morceau suivant.
  addDoc(file) {
    const name = file.name.replace(/[/\0]/g, "_") || "fichier";
    const state = el("span", { class: "doc-state" }, "0 %");
    const chip = el("span", { class: "doc-chip uploading", title: file.name }, svgIcon("file", { size: 14 }), file.name, " ", state);
    const doc = { file, name, path: null, error: null, removed: false };
    this.docs.push(doc);
    const wrap = this.attachItem(chip, file.name, this.docs, doc, () => { doc.removed = true; });
    doc.done = (this.uploadQueue || Promise.resolve()).then(async () => {
      if (doc.removed) return;
      try {
        const dir = await (this.attachDir ||= this.api.call("files.attach_dir", {}).then((r) => r.dir));
        await sendFile(this.api, dir, name, file, {
          progress: (sent, total) => {
            if (doc.removed) throw new Error("retiré");
            state.textContent = `${total ? Math.floor((sent / total) * 100) : 100} %`;
          },
        });
        doc.path = `${dir}/${name}`;
        chip.classList.remove("uploading");
        state.textContent = "";
        state.append(svgIcon("check", { size: 12 }));
        state.title = "Envoyé sur la machine";
      } catch (e) {
        if (doc.removed) return;
        this.attachDir = null;                       // dossier peut-être perdu : un neuf au prochain essai
        doc.error = e.message;
        chip.classList.replace("uploading", "failed");
        state.textContent = "échec";
        state.title = e.message;
        wrap.title = `Envoi impossible : ${e.message}`;
      }
    });
    this.uploadQueue = doc.done;                     // un fichier après l'autre : la connexion reste fluide
  }

  // Glisser-déposer des fichiers n'importe où sur le chat : un voile l'indique, le dépôt les
  // joint (et lance aussitôt l'envoi des documents). Les onglets glissés (sessions.js) ne
  // portent pas de fichiers : ils passent sans réaction.
  dropFiles() {
    const veil = el("div", { class: "chat-drop", hidden: true }, el("span", {}, svgIcon("paperclip", { size: 18 }), "Dépose pour joindre"));
    this.node.append(veil);
    let depth = 0;
    const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
    const hide = () => { depth = 0; veil.hidden = true; };
    this.node.addEventListener("dragenter", (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth += 1;
      veil.hidden = false;
    });
    this.node.addEventListener("dragover", (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    });
    this.node.addEventListener("dragleave", (e) => { if (hasFiles(e) && --depth <= 0) hide(); });
    this.node.addEventListener("drop", (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      hide();
      const files = [...(e.dataTransfer.files || [])].filter((f) => f.size || f.type);   // un dossier n'est pas un fichier
      if (files.length) { this.addFiles(files); this.input.focus(); }
    });
  }

  // Une pièce jointe avant l'envoi : l'aperçu et un bouton × bien visible qui la retire.
  attachItem(preview, name, list, item, onRemove = null) {
    const x = el("button", { type: "button", class: "attach-x", "aria-label": `Retirer ${name}`, title: "Retirer" }, svgIcon("x", { size: 14 }));
    const wrap = el("span", { class: "attach" }, preview, x);
    x.addEventListener("click", () => { const i = list.indexOf(item); if (i >= 0) list.splice(i, 1); onRemove?.(); wrap.remove(); });
    this.thumbs.append(wrap);
    return wrap;
  }

  // Attend les documents déjà en route ; renvoie le texte qui les désigne. Un échec : erreur.
  async joinedDocs(docs) {
    if (!docs.length) return "";
    const waiting = docs.filter((d) => !d.path && !d.error);
    const note = waiting.length ? toast(`Envoi de ${waiting.length > 1 ? `${waiting.length} fichiers` : `« ${waiting[0].name} »`} en cours…`, { timeout: 600000 }) : null;
    try { await Promise.all(docs.map((d) => d.done)); } finally { note?.(); }
    const failed = docs.find((d) => d.error);
    if (failed) throw new Error(`${failed.name} : ${failed.error}`);
    const paths = docs.map((d) => d.path);
    return (paths.length > 1 ? "Fichiers joints :\n" : "Fichier joint : ") + paths.map((p) => `\`${p}\``).join("\n");
  }

  async addImages(files) {
    for (const f of files.slice(0, 5)) {
      if (f.size > 5 * 1024 * 1024) { this.notice(`${f.name} : image trop lourde (5 Mo au plus).`, "warning"); continue; }
      const img = await readImage(f);
      this.images.push(img);
      const thumb = el("img", { alt: f.name, class: "thumb", src: `data:${img.media_type};base64,${img.data}` });
      this.attachItem(thumb, f.name, this.images, img);
    }
  }

  // Texte préparé ailleurs (feuille de route, bouton « Compacter »…) : envoyé sans toucher à la saisie.
  sendText(text) {
    return this.deliver(text, [], () => this.sendText(text));
  }

  // Envoie au pont ; le texte et les images ne sont retirés de la saisie qu'après sa réponse.
  // `quote` ({ author, text }) : message cité, placé en tête du texte envoyé (chat-quote.js).
  async deliver(text, images = [], retry = null, quote = null) {
    let r = null;
    const asked = { text, images, quote };
    const nonce = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    const uuid = newUuid();                          // identifiant du message dans le journal (étiquettes)
    (this.ownSent ||= new Set()).add(nonce);        // l'écho du pont n'est pas affiché deux fois
    // `/clear`, `/compact`… : la CLI ne les reconnaît qu'en tête du message, seuls ; sorties `!`
    // et citation attendent le prochain message.
    const command = isSlashCommand(text) && !images.length;
    if (command) { text = text.trim(); quote = null; }
    const notes = command ? "" : this.shellNotes.join("");
    const shown = quote ? compose(quote.author, quote.text, text) : text;
    const sent = quote ? compose(quote.author, quote.text, notes + text) : notes + text;
    if (!command && this.api.online === false) {
      // hors ligne : la bulle s'affiche tout de suite « en attente d'envoi » ; l'appel attend dans
      // la file de l'Api et part au retour du réseau
      this.shellNotes = [];
      const node = this.userBubble(shown, images, uuid);
      const again = () => { node.remove(); this.deliver(asked.text, asked.images, null, asked.quote); };
      markSend(node, "wait");
      this.api.call("chat.send", { chat_id: this.chatId, text: sent, images, shown, nonce, uuid }).then((res) => {
        if (!res?.ok) { this.ownSent.delete(nonce); markSend(node, "fail", again); return; }
        markSend(node, null);
        if (res.uuid && res.uuid !== uuid) setMsgId(node, res.uuid);
        this.scheduleCopy();
      }, () => { this.ownSent.delete(nonce); markSend(node, "fail", again); });
      return true;
    }
    try { r = await this.api.call("chat.send", { chat_id: this.chatId, text: sent, images, shown, nonce, uuid }); } catch (e) {
      this.ownSent.delete(nonce);
      this.sendFailed(e.message, retry);
      return false;
    }
    if (!r || !r.ok) { this.sendFailed("Claude n'a pas pu démarrer.", retry); return false; }
    if (!command) this.shellNotes = [];
    this.userBubble(shown, images, r.uuid || "");      // ancien pont : pas d'identifiant
    return true;
  }

  sendFailed(message, retry) {
    toast(`Le message n'est pas parti : ${message}`, { kind: "error", action: retry ? { label: "Réessayer", run: retry } : null });
  }

  async send() {
    const text = this.input.value.trim();
    if ((!text && !this.images.length && !this.docs.length) || this.sending) return;
    if (text.startsWith("!") && text.length > 1 && !this.images.length && !this.docs.length) {      // commande du shell, pas pour Claude
      this.input.value = "";
      this.edited();
      this.runShell(text.slice(1).trim());
      return;
    }
    if (this.cacheExpired && !(isSlashCommand(text) && !this.images.length)) {
      // cache expiré : ce message relira tout le contexte au prix fort
      const choice = await choiceSheet({ title: "Cache expiré",
        body: `Ce message relira ${fmtTokens(this.cacheExpired.context)} tokens au prix fort.`,
        choices: [{ value: "compact", label: "Compacter d'abord", primary: true }, { value: "send", label: "Envoyer quand même" }] });
      if (choice === "compact") { this.sendText("/compact"); return; }   // le message reste dans la saisie
      if (choice !== "send") return;
      this.cacheExpired = null;
    }
    this.recallHist.reset();                      // l'envoi remet le parcours de l'historique à zéro
    this.dropDictation?.();                    // ce qui arriverait encore de la dictée n'écrase pas l'envoi
    if (autoRead()) unlockSpeech();              // geste de l'utilisateur : la réponse pourra être lue
    this.sending = true;
    try {
      const images = [...this.images];
      const docs = [...this.docs];
      const quote = this.quote;
      let joined = "";
      try { joined = await this.joinedDocs(docs); } catch (e) {
        this.sendFailed(`envoi du fichier impossible (${e.message}) ; retire-le puis joins-le de nouveau`, null);
        return;
      }
      const full = joined ? (text ? `${text}\n\n${joined}` : joined) : text;
      if (await this.deliver(full, images, () => this.send(), quote)) {
        this.images = [];
        this.docs = [];
        this.attachDir = null;                         // prochains fichiers : un dossier neuf
        clear(this.thumbs);
        if (this.quote === quote && !(isSlashCommand(text) && !images.length)) this.clearQuote();   // la citation attend
        if (this.input.value.trim() === text) {
          this.input.value = "";
          this.grow();
          this.saveDraft();
        }
      }
    } finally { this.sending = false; }
  }

  // ---- commande `!` --------------------------------------------------------------------

  async runShell(command) {
    if (!command) return;
    const out = el("pre", { class: "tool-result", hidden: true });
    const status = el("span", { class: "subtle" }, "en cours…");
    const stop = el("button", { type: "button", class: "small danger" }, "Arrêter");
    const card = el("details", { class: "tool shell", open: true },
      el("summary", {}, toolIcon("Bash"), el("strong", {}, "Commande"), " ", el("span", { class: "subtle path" }, `$ ${command}`), status), out,
      el("div", { class: "tool-actions" }, stop));
    Object.assign(card, { out, status, stop });
    this.append(card);
    let r;
    try { r = await this.api.call("shell.run", { chat_id: this.chatId, command }); } catch (e) {
      this.shellFinish({ card, command }, { code: 127, output: e.message, truncated: false });
      return;
    }
    const entry = { card, command };
    stop.addEventListener("click", () => this.api.call("shell.stop", { run_id: r.run_id }).catch(() => {}));
    this.shells.set(r.run_id, entry);
    const early = this.shellEarly.get(r.run_id);
    if (early) this.shellDone(early);
  }

  shellDone(d) {
    const entry = this.shells.get(d.run_id);
    if (!entry) { this.shellEarly.set(d.run_id, d); return; }
    this.shells.delete(d.run_id);
    this.shellEarly.delete(d.run_id);
    this.shellFinish(entry, d);
  }

  shellFinish({ card, command }, d) {
    card.stop.remove();
    card.out.hidden = false;
    card.out.textContent = d.output + (d.truncated ? "\n[sortie tronquée]" : "") || "(aucune sortie)";
    card.status.textContent = d.code === 0 ? "terminé" : `code ${d.code}`;
    card.classList.add(d.code === 0 ? "done" : "error");
    const shown = d.output + (d.truncated ? "\n[sortie tronquée]" : "");
    this.shellNotes.push(`J'ai lancé \`${command}\` dans le dossier du projet (code ${d.code}) :\n\`\`\`\n${shown}\n\`\`\`\n\n`);
  }

  async pollShells() {                       // après une coupure, une fin de commande a pu être manquée
    for (const run_id of [...this.shells.keys()]) {
      try { const r = await this.api.call("shell.poll", { run_id }); if (r.done) this.shellDone(r); } catch { /* sera retenté */ }
    }
  }

  // ---- commandes, fichiers, contexte -----------------------------------------------------

  workInfo() {
    if (!this.workP) {
      this.workP = this.api.call("work.commands", { chat_id: this.chatId }).then((r) => {
        if (!r.commands.length) this.workP = null;       // Hello pas encore reçu : on redemandera
        return r;
      }).catch(() => { this.workP = null; return { commands: [], context: { enabled: false, threshold_tokens: 0 } }; });
    }
    return this.workP;
  }

  fileIndex() {
    if (!this.filesP) {
      this.filesP = this.api.call("work.files", { chat_id: this.chatId }).then((r) => ({ list: r.files, set: new Set(r.files) }))
        .catch(() => { this.filesP = null; return { list: [], set: new Set() }; });
    }
    return this.filesP;
  }

  async checkContext(ev) {
    const { heavy, gain } = contextAlert(ev, (await this.workInfo()).context, this.heavy);
    if (gain !== null) {                 // franchissement du seuil vers le haut : une seule alerte
      this.notice(`Contexte lourd : ${fr(ev.total)} jetons. Compacter libérerait environ ${fr(gain)} jetons (estimation).`, "warning",
        { label: "Compacter", run: () => this.sendText("/compact") });
    }
    this.heavy = heavy;
  }

  // « Contexte N % » n'arrive qu'en réponse à chat.context : on le demande après chaque tour.
  requestContext() {
    clearTimeout(this.ctxTimer);
    this.ctxTimer = setTimeout(() => {
      if (!this.dead && !this.stoppedCard) this.api.call("chat.context", { chat_id: this.chatId }).catch(() => {});
    }, 400);
  }

  // ---- étiquettes ---------------------------------------------------------------------------

  // Conversation connue (ouverture, Init, rattachement) : une reprise peut en changer, ses
  // étiquettes sont alors relues.
  setSession(id) {
    this.sessionId = this.seenSession = id;
    if (id && this.opts) saveOptions(id, this.opts);
    if (id && id !== this.tagsSession) this.loadTags();
  }

  async loadTags() {
    const sid = this.sessionId;
    if (!sid || this.dead) return;
    this.tagsSession = sid;
    let r;
    try { r = await this.api.call("chat.tags", { session_id: sid }); } catch { return; }    // ancien pont : pas d'étiquettes
    if (this.sessionId !== sid || this.dead) return;
    this.tagMap = r.messages || {};
    this.knownTags = r.known || [];
    for (const n of this.thread.querySelectorAll(".msg")) this.paintTags(n);
    this.panels.get("tags")?.panel.refresh();
  }

  // Pastilles des étiquettes du message, entre son contenu et ses actions ; rend le nœud.
  paintTags(node) {
    node.tagsNode?.remove();
    node.tagsNode = tagChips(this.tagMap[node.msgId]?.tags, (tag) => this.showTag(tag));
    if (node.tagsNode) node.insertBefore(node.tagsNode, [...node.children].find((c) => c.classList.contains("msg-actions")) || null);
    return node;
  }

  applyTag(msgId, entry) {
    if (entry) {
      this.tagMap[msgId] = entry;
      const have = new Set(this.knownTags.map((t) => t.toLocaleLowerCase("fr")));
      this.knownTags.push(...entry.tags.filter((t) => !have.has(t.toLocaleLowerCase("fr"))));
    } else delete this.tagMap[msgId];
    for (const n of this.thread.querySelectorAll(".msg")) if (n.msgId === msgId) this.paintTags(n);
    this.panels.get("tags")?.panel.refresh();
  }

  async tagMessage(msg) {
    msg.classList.remove("picked");
    if (!this.sessionId || !msg.msgId) {
      toast("Ce message ne peut pas encore être étiqueté : attends que Claude ait commencé la conversation.", { kind: "error" });
      return;
    }
    const text = msg.author === ME ? sourceText(msg.raw) : msg.raw;
    const tags = await openTagSheet({ current: this.tagMap[msg.msgId]?.tags || [], known: this.knownTags, excerpt: oneLine(text, 160) });
    if (tags === null || this.dead) return;
    const sid = this.sessionId;
    try {
      const r = await this.api.call("chat.tag", { session_id: sid, msg_id: msg.msgId, tags, text,
        role: msg.author === ME ? "user" : "assistant" });
      if (this.sessionId === sid) this.applyTag(msg.msgId, r.entry);
    } catch (e) { toast(`Étiquettes non enregistrées : ${e.message}`, { kind: "error" }); }
  }

  showTag(tag) {
    if (this.drawer.hidden || this.drawer.dataset.kind !== "tags") { this.drawer.hidden = true; this.openDrawer("tags"); }
    this.panels.get("tags")?.panel.show(tag);
  }

  // Ramène au message étiqueté ; s'il n'est pas dans le fil (seuls les derniers messages y sont),
  // charge d'abord tout le journal.
  async jumpTo(msgId) {
    const find = () => [...this.thread.querySelectorAll(".msg")].find((n) => n.msgId === msgId);
    let node = find();
    if (!node) { await this.loadFullHistory(); node = find(); }
    if (!node) { toast("Ce message n'est plus dans le fil (conversation compactée ou reprise ailleurs).", { kind: "error" }); return; }
    if (window.matchMedia?.("(max-width: 719px)").matches) this.drawer.hidden = true;   // téléphone : le volet couvre le fil
    this.follow = false;
    node.scrollIntoView?.({ block: "center", behavior: "smooth" });
    node.classList.remove("flash");
    void node.offsetWidth;
    node.classList.add("flash");
    setTimeout(() => node.classList.remove("flash"), 1600);
  }

  // ---- volets ------------------------------------------------------------------------------

  // Un panneau par type, gardé d'une ouverture à l'autre : un fichier en cours d'édition ou un message de
  // commit tapé survivent à la fermeture du volet. Les données (Git, feuille de route, changements) sont relues.
  openDrawer(kind) {
    if (!this.drawer.hidden && this.drawer.dataset.kind === kind) { this.drawer.hidden = true; return null; }
    if (!this.drawerBody) {
      this.drawerTitle = el("strong", { class: "grow" }, "");
      this.drawerBody = el("div", { class: "drawer-body" });
      this.drawer.append(el("div", { class: "drawer-head" }, this.drawerTitle,
        el("button", { type: "button", class: "small flat", "aria-label": "Fermer", onclick: () => { this.drawer.hidden = true; } }, svgIcon("x", { size: 18 }))),
        this.drawerBody);
    }
    this.drawer.dataset.kind = kind;
    this.drawer.hidden = false;
    this.drawerTitle.textContent = DRAWER_TITLES[kind];
    for (const [k, p] of this.panels) p.holder.hidden = k !== kind;
    const known = this.panels.get(kind);
    if (known) {
      known.panel.refresh?.();
      if (kind === "roadmap" || kind === "changes") known.panel.load();
      return known.panel;
    }
    const holder = el("div", { class: `drawer-panel drawer-${kind}` });
    this.drawerBody.append(holder);
    let panel;
    if (kind === "files") panel = new FilesPanel(holder, this.api, this.cwd);
    else if (kind === "git") panel = new GitPanel(holder, this.api, this.cwd);
    else if (kind === "changes") panel = new ChangesPanel(holder, this.api, this.chatId, this.cwd, { openFile: (p) => this.openFile(p), changed: () => { this.filesP = null; } });
    else if (kind === "works") panel = new WorksPanel(holder, this.api, this.chatId, { open: (id) => this.showAgent(id),
      visible: () => holder.isConnected && !holder.hidden && !this.drawer.hidden && this.drawer.dataset.kind === "works" });
    else if (kind === "tags") panel = new TagsPanel(holder, { messages: () => this.tagMap, jump: (id) => this.jumpTo(id) });
    else panel = new RoadmapPanel(holder, this.api, this.cwd, { send: (text) => this.sendText(text) });
    this.panels.set(kind, { holder, panel });
    return panel;
  }

  // Fichier d'un projet cité dans le chat ou dans un diff : volet Fichiers, à la ligne `line`.
  async openFile(path, { line = null } = {}) {
    let known = this.panels.get("files");
    if (this.drawer.hidden || this.drawer.dataset.kind !== "files") { this.drawer.hidden = true; this.openDrawer("files"); known = this.panels.get("files"); }
    return known.panel.openFile(path, { line });
  }

  // Galerie : tous les médias et fichiers cités de la conversation, ouverts dans la visionneuse.
  openGallery() {
    return openGallery(this.thread, { cwd: this.cwd, api: this.api, openFile: (p, o) => this.openFile(p, o) });
  }

  // Fichier cité dans une réponse : la visionneuse, avec en galerie les autres fichiers de la même
  // réponse ; « Ouvrir dans Fichiers » mène au volet Fichiers, à la ligne citée.
  viewFile(path, { line = null } = {}, node = null) {
    const item = (p, l) => ({ name: p.split("/").pop(), path: resolveSrc(p, this.cwd)?.path || p, rel: p, line: l || null });
    const seen = new Map();
    for (const a of node ? node.querySelectorAll("a.file-link") : []) {
      const p = a.dataset.path;
      if (p && !seen.has(p)) seen.set(p, item(p, Number(a.dataset.line) || null));
    }
    seen.set(path, item(path, line));               // le lien cliqué garde sa ligne
    const items = [...seen.values()];
    openViewer(items, items.findIndex((i) => i.rel === path),
      { api: this.api, onOpenFile: (it) => this.openFile(it.rel, { line: it.line }) });
  }

  async call(method, params = {}) {
    try { return await this.api.call(method, { chat_id: this.chatId, ...params }); } catch (e) {
      this.notice(e.message, "error");
      return null;
    }
  }

  // Les rattachements se font l'un après l'autre (ouverture puis « reconnected » rapprochés).
  attach() {
    this.attachP = (this.attachP || Promise.resolve()).then(() => this.doAttach(), () => this.doAttach());
    return this.attachP;
  }

  async fetchAttach(since) {
    try { return await this.api.call("chat.attach", { chat_id: this.chatId, since }); } catch (e) {
      if (e.code === "introuvable") this.gone();
      else if (e.code !== "hors_ligne") this.notice(e.message, "error");
      return null;
    }
  }

  async doAttach() {
    if (this.dead) return;
    let r = await this.fetchAttach(this.seq);
    if (!r) return;
    if (r.path) this.journal = r.path;               // journal de la conversation (images jointes)
    // Le pont a redémarré (ou ce numéro ne lui dit rien) : on repart de zéro au lieu de jeter ses réponses.
    const behind = typeof r.seq === "number" && r.seq < this.seq;
    const other = Boolean(r.session_id && this.seenSession && r.session_id !== this.seenSession);   // vu par le pont, pas celui d'ouverture (une reprise peut en changer)
    if (behind || other) {
      this.resetThread(other);
      r = await this.fetchAttach(0);
      if (!r) return;
    }
    if (r.session_id) this.setSession(r.session_id);
    if ("fallback" in r) this.fallback = r.fallback ? { name: r.fallback, free: Boolean(r.fallback_free) } : null;
    if (r.options) this.applyOptions(r.options); else if (!this.optionsReady) this.markReady();   // ancien pont : comme avant
    this.stoppedCard?.remove();
    this.stoppedCard = null;
    this.restoreAgents(r.agents);                    // avant le rejeu : leurs étapes vont dans leur vue
    for (const item of r.events || []) this.receive(item);
    this.setState(r.state);
    this.startHistory(r.history_before);
    this.requestProgress(0);
  }

  // Avancement (`ccs chat avancement`, liste de tâches) sous le bandeau : relu après chaque
  // outil, et toutes les 20 s tant que le chat est visible (une autre session peut l'annoncer).
  requestProgress(delay = 1500) {
    clearTimeout(this.progressTimer);
    this.progressTimer = setTimeout(async () => {
      if (this.dead) return;
      if (!document.hidden && this.node.isConnected) {
        try {
          const r = await this.api.call("chat.progress", { chat_id: this.chatId });
          this.showProgress(r?.progress || null);
        } catch { /* ancien pont ou hors ligne : rien à montrer */ }
      }
      if (!this.dead) this.requestProgress(20000);
    }, delay);
    this.progressTimer?.unref?.(); // node (tests) : ne retient pas le processus
  }

  showProgress(p) {
    const view = progressView(p, "chat-progress-bars");
    clear(this.progressBox);
    if (view) this.progressBox.append(view);
    this.progressBox.hidden = !view;
  }

  // Journal de la conversation jusqu'à `before` (heure depuis laquelle le tampon du pont a tout), une
  // fois : ce qui suit est déjà arrivé par chat.attach. Sans `before` (chat perdu) : tout le journal.
  startHistory(before) {
    const h = this.history;
    if (!h || h.started) return;
    h.started = true;
    h.before = typeof before === "number" ? before : undefined;
    this.loadHistory().finally(() => h.done?.());
  }

  resetThread(newSession) {
    this.seq = 0;
    this.seenSession = null;
    for (const e of this.texts.values()) clearTimeout(e.timer);
    for (const m of [this.texts, this.tools, this.perms, this.shells, this.shellEarly]) m.clear();
    this.showAgent(null);
    for (const a of this.agents.values()) { a.view.remove(); a.pill.remove(); }
    this.agents.clear();
    this.agentBar.hidden = true;
    this.agentHistory.hidden = true;
    clear(this.agentHistory);
    clear(this.thread);
    this.setTodos([]);
    this.heavy = false;
    this.context.textContent = "";
    this.contextPct = undefined;
    this.cacheExpired = null;
    if (newSession) this.history = null;
    else if (this.history) this.history = newHistory(this.history.path);   // relu après chat.attach
  }

  // Le pont ne connaît plus ce chat (redémarrage après une mise à jour) : on le dit, et on propose de
  // reprendre la conversation si on connaît son identifiant.
  gone() {
    this.startHistory();                             // plus de tampon : tout le journal
    if (this.stoppedCard) return;
    this.setState("stopped");
    const resume = this.sessionId && this.host?.resume
      ? el("button", { type: "button", class: "primary", onclick: () => this.host.resume(this) }, "Reprendre la conversation") : null;
    this.stoppedCard = this.append(el("div", { class: "notice warning stopped-card", role: "alert" },
      el("strong", {}, "Ce chat s'est arrêté"),
      el("span", {}, resume ? "Le pont a redémarré : Claude n'est plus lancé pour cette conversation." : "Le pont a redémarré et on ne retrouve pas sa conversation : ferme cet onglet."),
      resume));
    this.host?.stopped?.(this);
  }

  // ---- fil ----------------------------------------------------------------------------

  toBottom() {
    this.follow = true;
    this.thread.scrollTop = this.thread.scrollHeight;
    this.lastTop = this.thread.scrollTop;
    this.downBtn.hidden = true;
  }

  // Seul un geste vers le haut détache du bas. « scroll » arrive aussi quand le fil grandit ou
  // que sa zone rétrécit (clavier du téléphone, liste des tâches) sans que personne ait bougé :
  // s'y fier décrochait le suivi en pleine réponse.
  scrolled() {
    const top = this.thread.scrollTop;
    if (this.stuck()) this.follow = true;
    else if (top < this.lastTop) this.follow = false;
    this.lastTop = top;
    this.offerDown();
  }

  offerDown() { this.downBtn.hidden = this.stuck(); }

  // Tout ce qui change la hauteur sans passer par append() (texte rendu après coup, résultat
  // d'un outil, image chargée, zone de saisie qui grandit) ramène en bas tant qu'on suit.
  restick() { if (this.follow && !this.touching) this.toBottom(); else this.offerDown(); }

  watchThread() {
    const t = this.thread;
    const again = () => this.restick();
    t.addEventListener("scroll", () => this.scrolled(), { passive: true });
    t.addEventListener("wheel", (e) => { if (e.deltaY < 0) this.follow = false; }, { passive: true });
    t.addEventListener("touchstart", () => { this.touching = true; }, { passive: true });
    for (const end of ["touchend", "touchcancel"]) t.addEventListener(end, () => { this.touching = false; }, { passive: true });
    t.addEventListener("load", again, true);
    if (typeof MutationObserver === "function") {
      const mo = new MutationObserver(again);
      mo.observe(t, { childList: true, subtree: true, characterData: true });
      this.offs.push(() => mo.disconnect());
    }
    if (typeof ResizeObserver === "function") {
      const ro = new ResizeObserver(again);
      ro.observe(t);
      this.offs.push(() => ro.disconnect());
    }
  }

  stuck() { return this.thread.scrollHeight - this.thread.scrollTop - this.thread.clientHeight < 80; }

  // `into` : la vue d'un sous-agent ; sans lui, le fil de la conversation.
  append(node, into = null) {
    const box = into || this.thread;
    const stick = into ? box.scrollHeight - box.scrollTop - box.clientHeight < 80 : this.follow || this.stuck();
    const last = box.lastElementChild;
    if (isToolNode(node) && last?.classList.contains("tool-group")) { last.body.append(node); refreshGroup(last); }
    else if (isToolNode(node) && isToolNode(last)) { const g = toolGroup(); last.replaceWith(g); g.body.append(last, node); refreshGroup(g); }
    else box.append(node);
    if (!into) this.scheduleCopy();
    if (!stick) return node;
    if (into) box.scrollTop = box.scrollHeight; else this.toBottom();
    return node;
  }

  // Actions qui se suivent (commandes, lectures, modifications) : une ligne repliable.
  regroup() {
    let run = [];
    const flush = () => {
      if (run.length >= 2) { const g = toolGroup(); run[0].before(g); g.body.append(...run); refreshGroup(g); }
      run = [];
    };
    for (const n of [...this.thread.children]) { if (isToolNode(n)) run.push(n); else flush(); }
    flush();
  }

  userBubble(text, images = 0, msgId = "", ts = null) {
    this.showAgent(null);                            // on écrit à Claude, pas au sous-agent
    this.follow = true;                              // nouveau message : on revient en bas
    return this.append(this.paintTags(userNode(text, images, this.msgActions, this.renderQuote, msgId,
      this.imageLoader(msgId, true), ts)));
  }

  // « Partager » : lien public en lecture seule vers le journal de la conversation affichée.
  share() {
    const path = this.journal || this.history?.path;
    if (!path) { toast("Rien à partager pour l'instant : envoie d'abord un message.", { kind: "error" }); return; }
    shareConversation(this.api, path, this.node.querySelector(".chat-title .title")?.textContent || "");
  }

  // Relit dans le journal les images du message `msgId` (envoyé d'un autre appareil, ou d'avant).
  // `fresh` : la ligne peut ne pas être écrite encore, on réessaie quelques fois.
  imageLoader(msgId, fresh = false) {
    if (!msgId) return null;
    return async () => {
      for (let i = 0; i < (fresh ? 4 : 1); i++) {
        if (i) await new Promise(ok => setTimeout(ok, 1500 * i));
        const path = this.journal || this.history?.path;
        if (!path) continue;
        const r = await this.api.call("conversations.images", { path, uuid: msgId });
        if (r?.images?.length) return r.images;
      }
      return [];
    };
  }

  // Après `/clear` : les messages d'avant restent lisibles (et citables) mais grisés, sous un
  // séparateur ; Claude ne les voit plus.
  // `auto` : effacée par Claude en fin de sujet (`ccs chat clear`).
  newConversation(auto = false) {
    for (const node of this.thread.children) node.classList.add("before-reset");
    this.append(el("div", { class: "reset-sep", role: "separator" },
      el("span", {}, auto ? "Sujet terminé : Claude a effacé la conversation — il ne voit plus les messages au-dessus"
        : "Nouvelle conversation — Claude ne voit plus les messages au-dessus")));
  }

  // `action` : { label, run } (ou une liste) ajoute des boutons à la note (« Compacter »…).
  notice(text, kind = "info", action = null) {
    const actions = Array.isArray(action) ? action : action ? [action] : [];
    return this.append(el("div", { class: `notice ${kind}` }, el("span", {}, text),
      ...actions.map((a) => el("button", { type: "button", class: "small", onclick: a.run }, a.label))));
  }

  // « Contexte N % · 120 k », coloré selon le seuil du contexte lourd (réglage du pont).
  async showContext(percentage, total) {
    if (percentage !== null && percentage !== undefined) this.contextPct = percentage;
    const tokens = total ? fmtTokens(total) : "";
    // Libellé et jetons s'effacent dans une colonne étroite : seul « 9 % » reste (titre complet).
    const pct = this.contextPct !== undefined ? `${this.contextPct} %` : "";
    const full = `Contexte ${[pct, tokens].filter(Boolean).join(" · ")}`;
    this.context.replaceChildren(el("span", { class: "ctx-label" }, "Contexte "),
      pct || tokens, pct && tokens ? el("span", { class: "ctx-tokens" }, ` · ${tokens}`) : "");
    this.context.title = full;
    const cfg = (await this.workInfo().catch(() => ({})))?.context || {};
    this.context.classList.remove("ctx-ok", "ctx-warn", "ctx-crit");
    if (total) this.context.classList.add(`ctx-${contextLevel(total, cfg.threshold_tokens)}`);
  }

  async render(node, markdown) {
    try {
      const r = await this.api.call("chat.render", { markdown });
      const follow = this.follow;
      setHtml(node, r.html);
      this.scheduleCopy();
      addCopyButtons(node);
      linkify(node, this.cwd, (await this.fileIndex()).set, (p, o) => this.viewFile(p, o, node));
      // images, lecteurs et blocs ```ccs ; le cache des fichiers locaux sert à tous les rendus
      this.richCache ||= new Map();
      enrich(node, { api: this.api, cwd: this.cwd, send: (t) => this.sendText(t), cache: this.richCache,
        openFile: (p, o) => this.openFile(p, o) });
      if (follow) this.toBottom();
    } catch { if (!node.firstChild) node.textContent = markdown; }
  }

  // Passage cité dans une bulle : rendu comme une réponse (Markdown), sans boutons ni liens de
  // fichiers ; si le pont ne répond pas, le texte tel quel reste affiché.
  async quoteHtml(node, markdown) {
    try {
      const r = await this.api.call("chat.render", { markdown });
      const follow = this.follow;
      setHtml(node, r.html);
      node.classList.add("rendered");
      if (follow) this.toBottom();
    } catch { /* texte brut gardé */ }
  }

  assistant(msgId, text, final) {
    let entry = this.texts.get(msgId);
    if (!entry) {
      entry = { node: this.append(this.paintTags(claudeNode(this.replyActions, msgId, this.evTs))), text: "", timer: null };
      this.texts.set(msgId, entry);
    }
    entry.text = entry.node.raw = text;
    if (this.wasBusy) this.lastReply = entry.node;
    clearTimeout(entry.timer);
    if (final) this.render(entry.node.content, text);
    else entry.timer = setTimeout(() => this.render(entry.node.content, entry.text), 250);
  }

  // `into` : la vue du sous-agent qui a lancé l'outil (ses cartes ne sont pas décalées).
  toolCard(ev, into = null) {
    if (!into && AGENT_TOOLS.includes(ev.name)) return this.agentCard(ev);
    const name = TOOL_LABELS[ev.name] || ev.name;
    const nested = Boolean(ev.parent_id) && !into;
    const diffs = editDiffs(ev.name, ev.input);
    let card;
    if (diffs) card = diffCard({ label: name, icon: toolIcon(ev.name), diffs, nested, onOpen: (p) => this.openFile(p) });
    else {
      const body = el("pre", { class: "tool-body" }, JSON.stringify(ev.input || {}, null, 2));
      const result = el("pre", { class: "tool-result", hidden: true });
      card = el("details", { class: `tool${nested ? " nested" : ""}` },
        el("summary", {}, toolIcon(ev.name), el("strong", {}, name), " ", el("span", { class: "subtle" }, target(ev.name, ev.input))),
        body, result);
      card.result = result;
    }
    this.tools.set(ev.tool_id, card);
    return this.append(card, into);
  }

  toolResult(ev) {
    const card = this.tools.get(ev.tool_id);
    if (!card) return;
    if (card.result) { card.result.hidden = false; card.result.textContent = ev.text; }
    card.classList.toggle("error", ev.is_error);
    card.classList.add("done");
  }

  // ---- sous-agents ------------------------------------------------------------------------
  // Comme sur le bureau : la carte du sous-agent reste dans le fil avec « Voir », son travail
  // (textes, outils) va dans sa vue en lecture seule, et sa pastille reste au-dessus du fil
  // tant qu'il travaille ou qu'on le regarde.

  agentCard(ev) {
    const known = this.agents.get(ev.tool_id);
    if (known) { this.tools.set(ev.tool_id, known.card); return this.append(known.card); }   // reconstruit à l'attache : la carte prend sa place
    this.makeAgent(ev.tool_id, ev.input || {});
    return this.append(this.agents.get(ev.tool_id).card);
  }

  // Sous-agent (carte, vue, pastille) ; la carte n'est pas encore dans le fil.
  makeAgent(id, input, { restored = false } = {}) {
    const name = String(input.description || input.subagent_type || "Sous-agent").slice(0, 60);
    const background = Boolean(input.run_in_background);
    const status = el("span", { class: "subtle agent-status" }, background ? "en arrière-plan…" : "au travail…");
    const result = el("pre", { class: "tool-result", hidden: true });
    // compte rendu donné par l'avis de fin (Markdown), rangé dans la carte et non dans le fil
    const report = el("div", { class: "md agent-report", hidden: true });
    const card = el("div", { class: "agent-card" },
      el("div", { class: "agent-card-head" },
        el("span", { class: "agent-card-title" }, toolIcon("Agent"), el("strong", {}, "Sous-agent"), " ", name), status,
        el("button", { type: "button", class: "small see-agent", onclick: () => this.showAgent(id) }, "Voir")),
      el("details", { class: "agent-detail" }, el("summary", { class: "subtle" }, "Consigne et résultat"),
        el("pre", { class: "tool-body" }, String(input.prompt || JSON.stringify(input, null, 2))), result, report));
    Object.assign(card, { result, status, report });
    const view = el("div", { class: "thread agent-view", role: "log", hidden: true });
    const mark = el("span", { class: "spinner" });
    const pill = el("button", { type: "button", class: "agent-pill", title: `Sous-agent : ${name}`,
      onclick: () => this.showAgent(id) }, mark, el("span", { class: "agent-name" }, name));
    // seen : étapes déjà affichées (elles peuvent arriver par le fil et par sa transcription)
    this.agents.set(id, { name, view, pill, mark, card, done: false, background, restored, seen: new Set() });
    this.thread.after(view);
    this.historyBtn.before(pill);               // « Terminés » reste au bout de la barre
    this.tools.set(id, card);
    this.tidyPills();
  }

  // Sous-agents connus du pont (`agents` de chat.attach, disque compris) : après un rechargement,
  // une reprise ou un compactage, ceux dont le lancement n'est plus dans le fil retrouvent leur
  // pastille et leur vue (remplie depuis leur transcription à l'ouverture) ; les autres, leur état.
  restoreAgents(list) {
    for (const a of Array.isArray(list) ? list : []) {
      if (!a?.tool_id) continue;
      if (!this.agents.has(a.tool_id)) {
        this.makeAgent(a.tool_id, { description: a.description, subagent_type: a.type, run_in_background: a.background }, { restored: true });
      }
      if (a.state && a.state !== "running") this.agentDone(a.tool_id, { notice: true, stopped: a.state === "stopped" });
    }
  }

  // Vue d'un sous-agent reconstruit : ses étapes relues dans sa transcription (une fois), à la place
  // de ce qui était déjà arrivé par le fil (la transcription contient tout).
  async loadAgentLog(id) {
    const a = this.agents.get(id);
    if (!a?.restored || a.logLoaded) return;
    a.logLoaded = true;
    let r;
    try { r = await this.api.call("chat.agent_log", { chat_id: this.chatId, tool_id: id }); } catch { a.logLoaded = false; return; }
    const evs = r?.events || [];
    if (!evs.length) return;
    clear(a.view);
    a.seen.clear();
    for (const ev of evs) this.agentEvent(a, ev);
    if (this.shownAgent === id) a.view.scrollTop = a.view.scrollHeight;
  }

  // Affiche la vue d'un sous-agent, ou la conversation (`null`).
  showAgent(id) {
    const next = id && this.agents.has(id) ? id : null;
    if (next === this.shownAgent) return;
    if (!this.shownAgent) this.mainTop = this.thread.scrollTop;     // un fil caché perd sa position
    this.shownAgent = next;
    this.thread.hidden = Boolean(next);
    if (next) this.downBtn.hidden = true;
    this.mainPill.classList.toggle("active", !next);
    for (const [tid, a] of this.agents) {
      a.view.hidden = tid !== next;
      a.pill.classList.toggle("active", tid === next);
    }
    if (next) { const v = this.agents.get(next).view; v.scrollTop = v.scrollHeight; this.loadAgentLog(next); }
    else if (this.follow) this.toBottom();
    else this.thread.scrollTop = this.mainTop || 0;
    this.tidyPills();
  }

  // Un sous-agent qui travaille a sa pastille ; fini, il quitte la barre (sauf si on le regarde)
  // et passe dans « Terminés (n) ». La barre reste tant qu'il y a eu un sous-agent.
  tidyPills() {
    let done = 0;
    for (const [id, a] of this.agents) {
      a.pill.hidden = a.done && id !== this.shownAgent;
      if (a.done) done += 1;
    }
    this.historyBtn.hidden = done === 0;
    this.historyBtn.textContent = `Terminés (${done})`;
    if (!done) this.agentHistory.hidden = true;
    this.historyBtn.setAttribute("aria-expanded", String(!this.agentHistory.hidden));
    this.agentBar.hidden = this.agents.size === 0;
  }

  // Historique des sous-agents finis : le plus récent en tête ; un clic ouvre sa vue.
  toggleAgentHistory(force) {
    const show = force ?? this.agentHistory.hidden;
    clear(this.agentHistory);
    if (show) {
      const done = [...this.agents].filter(([, a]) => a.done).reverse();
      for (const [id, a] of done) {
        this.agentHistory.append(el("button", { type: "button", class: "agent-history-item", role: "listitem",
          onclick: () => { this.toggleAgentHistory(false); this.showAgent(id); } },
          el("span", { class: "agent-mark" }, a.markIcon ? svgIcon(a.markIcon, { size: 14 }) : null), el("span", { class: "agent-name" }, a.name),
          el("span", { class: "subtle" }, a.card.status.textContent)));
      }
    }
    this.agentHistory.hidden = !show;
    this.tidyPills();
  }

  // Événement émis par un sous-agent : dans sa vue, pas dans le fil.
  agentEvent(agent, ev) {
    const key = ev.type === "ToolUse" ? `u${ev.tool_id}` : ev.type === "AssistantText" ? `t${ev.msg_id}\n${ev.text}` : null;
    if (key !== null) { if (agent.seen.has(key)) return; agent.seen.add(key); }
    if (ev.type === "ToolUse") { if (ev.name !== "TodoWrite") this.toolCard(ev, agent.view); }
    else if (ev.type === "ToolResult") this.toolResult(ev);
    else if (ev.type === "AssistantText" && ev.text) {
      const node = claudeNode([], ev.msg_id, this.evTs);
      node.raw = ev.text;
      node.content.textContent = ev.text;
      this.append(node, agent.view);
      this.render(node.content, ev.text);
    }
  }

  // Fin d'un sous-agent : son résultat (premier plan) ou son avis de fin (arrière-plan : il rend
  // la main tout de suite, son résultat immédiat ne compte pas).
  agentDone(id, { notice = false, stopped = false } = {}) {
    const a = this.agents.get(id);
    if (!a || a.done || (a.background && !notice && !stopped)) return;
    a.done = true;
    a.mark.className = "agent-mark";
    // Marque au trait (icons.js) : carré si arrêté, coche si terminé.
    a.markIcon = stopped ? "square" : "check";   // gardé pour redessiner la marque dans l'historique
    a.mark.replaceChildren(svgIcon(a.markIcon, { size: 14 }));
    a.card.status.textContent = stopped ? "arrêté" : "terminé";
    a.card.classList.add("done");
    this.tidyPills();
  }

  // Compte rendu d'une tâche de fond finie : les CLI récentes y mettent tout le résultat du
  // sous-agent, en Markdown. Il va dans la carte de l'agent (rendu, replié) ; sans carte (commande
  // de fond, agent d'avant l'attache), une seule ligne courte dans le fil.
  taskReport(id, summary) {
    const text = String(summary).trim();
    if (!text) return;
    const report = this.agents.get(id)?.card?.report;
    if (report) { report.hidden = false; this.render(report, text); return; }
    this.notice(oneLine(text, 160));
  }

  stopAgents() { for (const id of this.agents.keys()) this.agentDone(id, { stopped: true }); }

  setTodos(items) {
    clear(this.todos);
    this.todos.hidden = !items.length;
    for (const t of items) {
      // Marque au trait : cercle coché (fait), cercle « lecture » (en cours), cercle vide (à faire).
      const mark = t.status === "completed" ? "circle-check" : t.status === "in_progress" ? "circle-play" : "circle";
      this.todos.append(el("div", { class: `todo ${t.status}` }, svgIcon(mark, { size: 14, cls: "todo-mark" }),
        el("span", {}, t.activeForm && t.status === "in_progress" ? t.activeForm : t.content)));
    }
  }

  setState(state) {
    const labels = { busy: `${this.who()} travaille…`, starting: "Démarrage…", permission: "Attend ta réponse",
      idle: "", stopped: "", suspended: "En veille" };
    this.state.textContent = labels[state] ?? "";
    this.state.hidden = !this.state.textContent;
    this.state.dataset.state = state;
    this.stopBtn.hidden = !["busy", "permission", "starting"].includes(state);
    this.syncSend();
    this.node.classList.toggle("busy", state === "busy");
    this.working.hidden = !["busy", "starting"].includes(state);
    this.working.lastChild.textContent = state === "starting" ? "Démarrage…" : `${this.who()} travaille…`;
    if (state === "busy" || state === "starting") { if (!this.wasBusy) this.lastReply = null; this.wasBusy = true; }
    else if (state === "idle" || state === "stopped") {
      const reply = this.wasBusy ? this.lastReply : null;
      this.wasBusy = false;
      this.lastReply = null;
      // fin d'un tour suivi en direct : sa dernière réponse est lue si le réglage le demande
      // (pas pendant que Jarvis écoute : il s'entendrait)
      if (reply?.raw && autoRead() && !jarvisOuvert(this) && !document.hidden && this.node.isConnected && this.node.offsetParent) this.readAloud(reply);
    }
  }

  // ── Vocal ──────────────────────────────────────────────────────────────────────────────
  speaking() { const k = speakingKey(); return Boolean(k && k.chat === this); }

  readAloud(msg) {
    const was = speakingKey();
    if (was?.node === msg) { stopSpeaking(); return; }          // second appui : arrêter
    const btn = msg.querySelector('.msg-act[data-act="speak"]');
    const mark = (on) => { if (btn) { btn.classList.toggle("on", on); btn.title = btn.dataset.label = on ? "Arrêter" : "Lire"; } };
    if (!speak(msg.raw, { key: { chat: this, node: msg }, onEnd: () => mark(false) })) return;
    mark(true);
  }

  // Jarvis dans un panneau à droite, au courant de cette session. Il ne pilote que les sessions de ce
  // compte : en regardant celles d'un autre, il s'ouvre sans contexte.
  async toggleJarvis() {
    if (jarvisOuvert(this)) { fermerJarvis(this); return; }
    this.stopDictation?.();
    if (this.speaking()) stopSpeaking();
    const mark = (on) => { this.jarvisBtn.classList.toggle("on", on); this.jarvisBtn.setAttribute("aria-pressed", String(on)); };
    mark(true);
    const projet = String(this.cwd || "").replace(/\/+$/, "").split("/").pop();
    const session = this.chatId && !this.api.as
      ? { id: this.chatId, nom: this.node.querySelector(".chat-title .title")?.textContent || projet, projet, machine: this.api.machine || "" } : null;
    try { await ouvrirPanneau(this.api, { proprio: this, session, ancre: this.form, onClose: () => mark(false) }); }
    catch (e) { toast(e.message, { kind: "error" }); }
  }

  toggleDictation() {
    if (this.stopDictation) { this.stopDictation(); return; }
    const before = this.input.value.replace(/\s+$/, "");
    const sep = before ? (/\n$/.test(this.input.value) ? "" : " ") : "";
    this.micBtn.classList.add("on");
    this.micBtn.setAttribute("aria-pressed", "true");
    this.micBtn.title = "Arrêter la dictée";
    let live = true;
    const stop = dictate({
      onText: (t) => { if (!live) return; this.input.value = before + (t ? sep + t : ""); this.grow(); this.edited(); },
      onEnd: (err) => {
        if (this.stopDictation === stop) this.stopDictation = this.dropDictation = null;
        this.micBtn.classList.remove("on");
        this.micBtn.setAttribute("aria-pressed", "false");
        this.micBtn.title = "Dicter";
        this.saveDraft();
        if (err) toast(dictationError(err), { kind: "error" });
        else this.input.focus({ preventScroll: true });
      },
    });
    this.stopDictation = stop;
    this.dropDictation = () => { live = false; stop(); };
  }

  permissionCard(ev) {
    const known = this.perms.get(ev.request_id);
    if (known) { this.append(known); return known; }   // rappelée à la fin d'un tour : elle redescend
    this.showAgent(null);        // la demande est dans le fil : on y revient pour la voir
    if (ev.tool_name === "AskUserQuestion") return this.questionCard(ev);
    const reason = el("input", { placeholder: "Motif du refus (facultatif)", "aria-label": "Motif du refus", enterkeyhint: "done", autocapitalize: "sentences" });
    const answer = (decision) => this.call("chat.answer", { request_id: ev.request_id, decision, message: reason.value });
    const card = el("div", { class: `permission card${ev.agent_id ? " agent-ask" : ""}` },
      el("strong", {}, `${ev.agent_id ? "Un sous-agent" : "Claude"} demande : ${ev.display_name || ev.tool_name}`),
      el("pre", {}, target(ev.tool_name, ev.input) || JSON.stringify(ev.input, null, 2)),
      ev.description ? el("p", { class: "subtle" }, ev.description) : null,
      el("div", { class: "row" },
        el("button", { class: "primary", onclick: () => answer("allow") }, "Autoriser"),
        el("button", { onclick: () => answer("always") }, "Toujours"),
        el("button", { class: "danger", onclick: () => answer("deny") }, "Refuser")),
      reason);
    this.perms.set(ev.request_id, card);
    return this.append(card);
  }

  questionCard(ev) {
    const questions = (ev.input && ev.input.questions) || [];
    const fields = questions.map((q, qi) => {
      const multi = Boolean(q.multiSelect);
      const opts = (q.options || []).map((o) => {
        const input = el("input", { type: multi ? "checkbox" : "radio", name: `q${ev.request_id}-${qi}`, value: o.label });
        return el("label", { class: "check" }, input, el("span", {}, el("strong", {}, o.label),
          o.description ? el("span", { class: "subtle" }, ` — ${o.description}`) : null));
      });
      const other = el("input", { placeholder: "Autre réponse (facultatif)", "aria-label": "Autre réponse", enterkeyhint: "done", autocapitalize: "sentences" });
      return { q, multi, opts, other, node: el("fieldset", {}, el("legend", {}, q.question), ...opts, other) };
    });
    const submit = () => {
      const answers = {};
      for (const f of fields) {
        const picked = f.opts.map((l) => l.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
        const free = f.other.value.trim();
        answers[f.q.question] = free || (f.multi ? picked : picked[0] || "");
      }
      this.call("chat.questions", { request_id: ev.request_id, answers });
    };
    const card = el("div", { class: "permission card" }, el("strong", {}, "Claude te pose une question"),
      ...fields.map((f) => f.node), el("button", { class: "primary", onclick: submit }, "Répondre"));
    this.perms.set(ev.request_id, card);
    return this.append(card);
  }

  // ---- événements du pont --------------------------------------------------------------

  receive(item) {
    if (item.seq) {
      if (item.seq <= this.seq) return;
      this.seq = item.seq;
    }
    this.evTs = typeof item.ts === "number" ? item.ts : null;   // heure de l'événement (horodatage des messages)
    const ev = item.event;
    const agent = ev.parent_id ? this.agents.get(ev.parent_id) : null;
    if (agent) { this.agentEvent(agent, ev); return; }
    switch (ev.type) {
      case "Init": this.setSession(ev.session_id); break;
      case "Hello": {
        const keep = this.model.value;
        clear(this.model).append(el("option", { value: "" }, "Modèle par défaut"),
          ...(ev.models || []).map((m) => (Array.isArray(m) ? el("option", { value: m[0] }, m[1] || m[0]) : el("option", { value: m }, m))));
        if (keep && ![...this.model.options].some((o) => o.value === keep)) this.model.append(el("option", { value: keep }, keep));
        this.model.value = keep;
        this.workP = null;
        this.updateSummary();
        break;
      }
      case "Status":
        if (ev.permission_mode) { this.rights.value = ev.permission_mode === "default" ? "manual" : ev.permission_mode; this.updateSummary(); }
        break;
      case "LocalCommand":
        if (ev.text) this.notice(ev.text);
        this.requestContext();       // `/compact`, `/clear` : le contexte a changé
        break;
      case "TextDelta": {
        const e = this.texts.get(ev.msg_id);
        this.assistant(ev.msg_id, (e ? e.text : "") + ev.text, false);
        break;
      }
      case "AssistantText":
        this.assistant(ev.msg_id, ev.text, true);
        break;
      case "Thinking": this.state.textContent = "Claude réfléchit…"; break;
      case "ToolUse": this.toolCard(ev); break;
      case "ToolResult": this.toolResult(ev); this.agentDone(ev.tool_id); this.requestProgress(); break;
      case "TaskNotice": {
        const card = this.tools.get(ev.tool_id);
        if (card) card.classList.add("done");
        this.agentDone(ev.tool_id, { notice: true });
        this.taskReport(ev.tool_id, ev.summary || "");
        break;
      }
      case "Todos": this.setTodos(ev.items || []); this.requestProgress(); break;
      case "PermissionRequest": this.permissionCard(ev); break;
      case "UserSent": if (!this.ownSent?.delete(ev.nonce)) this.userBubble(ev.text, ev.images || 0, ev.uuid || "", this.evTs); break;
      case "TagsChanged": if (ev.session_id === this.sessionId) this.applyTag(ev.msg_id, ev.entry); break;
      case "PermissionSettled": { const c = this.perms.get(ev.request_id); if (c) { c.remove(); this.perms.delete(ev.request_id); } break; }
      case "ControlReply": break;
      case "TurnResult":
        this.cacheExpired = null;
        if (ev.ok && !ev.interrupted && usageSummary(ev.usage)) this.append(el("div", { class: "turn-usage subtle" }, usageSummary(ev.usage)));
        if (ev.usage?.context) this.showContext(null, ev.usage.context);
        if (ev.interrupted) { this.notice("Arrêté."); this.stopAgents(); }
        else if (ev.is_limit) this.notice(`Limite d'usage atteinte : ${ev.text || "attends la fin de la période ou change de compte."}`, "warning");
        else if (!ev.ok) this.notice(ev.text || "Claude n'a pas pu finir sa réponse.", "error");
        for (const [id, c] of this.perms) {             // un sous-agent de fond attend toujours sa réponse
          if (ev.interrupted || !c.classList.contains("agent-ask")) { c.remove(); this.perms.delete(id); }
        }
        this.filesP = null;          // Claude a pu créer ou supprimer des fichiers
        this.requestContext();
        break;
      case "Compacted": this.notice("Conversation compactée."); break;
      case "ConversationReset": this.newConversation(ev.trigger === "ccs_auto"); break;
      case "Compacting": break;      // lu par le moteur (état du compactage), jamais envoyé
      case "Notice": this.notice(ev.text, ["warning", "error"].includes(ev.kind) ? ev.kind : "info"); break;
      case "Retrying": this.notice(`Nouvel essai (${ev.attempt}) dans ${Math.round(ev.delay_s)} s…`, "warning"); break;
      case "Unknown": break;
      case "StateChanged": this.setState(ev.state); break;
      case "ContextUsage": this.showContext(ev.percentage, ev.total); this.checkContext(ev); break;
      case "CacheExpired":
        this.cacheExpired = ev;
        this.notice(ev.text, "warning", [{ label: "Compacter", run: () => this.sendText("/compact") },
          { label: "Nouvelle session", run: () => document.dispatchEvent(new CustomEvent("ccs:new-chat", { detail: { cwd: this.cwd, machine: this.api.machine || "" } })) }]);
        break;
      case "OptionRefused": this.notice(`Réglage refusé (${ev.what}) : ${ev.error}`, "warning"); break;
      case "UnhandledRequest": this.notice(`Demande non prise en charge : ${ev.subtype}`, "warning"); break;
      case "ProcessExited": this.stopAgents(); if (!ev.requested && ev.code) this.notice(`${this.who()} s'est arrêté (code ${ev.code}).`, "error"); break;
      default: break;
    }
  }

  // ---- historique d'une conversation reprise ----------------------------------------------

  historyNode(m) {
    if (m.role === "user") return this.paintTags(userNode(m.text, m.images || 0, this.msgActions, this.renderQuote, m.uuid || "", this.imageLoader(m.uuid), m.ts));
    if (m.role === "assistant") { const n = this.paintTags(claudeNode(this.replyActions, m.msg_id || "", m.ts)); n.raw = m.text; this.render(n.content, m.text); return n; }
    if (m.role === "tool" && m.tool) {
      return el("details", { class: `tool done${m.tool.is_error ? " error" : ""}` },
        el("summary", {}, toolIcon(m.tool.name), el("strong", {}, TOOL_LABELS[m.tool.name] || m.tool.name), " ", el("span", { class: "subtle" }, m.tool.target)),
        m.tool.result ? el("pre", { class: "tool-result" }, m.tool.result) : null);
    }
    return m.text ? el("div", { class: "notice info" }, el("span", {}, m.text)) : null;
  }

  historyParams(h, limit) {
    return { path: h.path, limit, ...(h.before !== undefined ? { before: h.before } : {}) };
  }

  // Au-dessus du fil : les événements du tampon sont peut-être déjà affichés.
  async loadHistory() {
    const h = this.history;
    let r;
    try { r = await this.api.call("conversations.messages", this.historyParams(h, HISTORY_LIMIT)); } catch { return; }
    if (this.history !== h) return;                  // fil remis à zéro entre-temps
    const msgs = r.messages || [];
    h.loaded = msgs.length;
    h.full = msgs.length < HISTORY_LIMIT;
    const first = this.thread.firstChild;
    for (const m of msgs) { const n = this.historyNode(m); if (n) this.thread.insertBefore(n, first); }
    this.regroup();
    this.toBottom();
  }

  // Pour la recherche : le fil ne montre que les derniers messages ; ajoute les plus anciens en haut.
  async loadFullHistory() {
    const h = this.history;
    // d'abord les derniers messages : sinon ils seraient ajoutés une seconde fois après tout le journal
    await h?.ready;
    if (!h || this.history !== h || h.full) return;
    h.full = true;
    let r;
    try { r = await this.api.call("conversations.messages", this.historyParams(h, 100000)); } catch { h.full = false; return; }
    const older = (r.messages || []).slice(0, Math.max(0, (r.messages || []).length - h.loaded));
    const first = this.thread.firstChild;
    for (const m of older) { const n = this.historyNode(m); if (n) this.thread.insertBefore(n, first); }
    this.regroup();
  }
}

// Historique d'une conversation reprise ; `ready` : ses derniers messages sont dans le fil.
function newHistory(path) {
  const h = { path, loaded: 0, full: false };
  h.ready = new Promise((resolve) => { h.done = resolve; });
  return h;
}

// uuid v4 du message envoyé ; crypto.randomUUID n'existe qu'en contexte sûr (https, localhost).
// Commande de Claude Code (`/clear`, `/compact`…) : un `/` suivi d'une lettre, en tête.
export function isSlashCommand(text) {
  return /^\s*\/[A-Za-z]/.test(text || "");
}

function newUuid() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID();
  const b = new Uint8Array(16);
  if (globalThis.crypto?.getRandomValues) crypto.getRandomValues(b); else for (let i = 0; i < 16; i++) b[i] = Math.floor(Math.random() * 256);
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

// État d'envoi d'un message écrit hors ligne : « wait » (en attente), « fail » (non envoyé), null (parti).
export function markSend(node, state, retry = null) {
  node.classList.toggle("pending", state === "wait");
  node.classList.toggle("send-failed", state === "fail");
  node.querySelector(":scope > .send-state")?.remove();
  if (!state) return;
  const row = el("div", { class: "send-state", role: "status" },
    svgIcon(state === "wait" ? "upload" : "triangle-alert", { size: 14 }),
    el("span", {}, state === "wait" ? "En attente d'envoi" : "Non envoyé"));
  if (state === "fail" && retry) row.append(el("button", { type: "button", class: "flat small send-retry", onclick: retry },
    svgIcon("refresh", { size: 14 }), "Réessayer"));
  node.append(row);
}

const AGENT_TOOLS = ["Task", "Agent"];   // outils qui lancent un sous-agent

function isToolNode(n) {
  return Boolean(n) && n.matches?.("details.tool") && !n.classList.contains("shell");
}

function toolGroup() {
  const count = el("strong", {});
  const last = el("span", { class: "subtle" });
  const body = el("div", { class: "tool-group-body" });
  const g = el("details", { class: "tool-group" }, el("summary", {}, count, " ", last), body);
  Object.assign(g, { body, count, last });
  return g;
}

function refreshGroup(g) {
  const tools = [...g.body.children];
  g.count.textContent = `${tools.length} actions`;
  const sum = tools[tools.length - 1]?.querySelector("summary");
  g.last.textContent = sum ? `· ${sum.textContent.trim()}` : "";
}

// Bloc de code d'une réponse : barre du haut avec la langue et un bouton « Copier », le code dessous
// (le bouton ne recouvre jamais une longue commande).
const COPY_ICON = [["rect", { x: 9, y: 9, width: 12, height: 12, rx: 2 }], ["path", { d: "M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1" }]];
const DONE_ICON = [["path", { d: "M20 6 9 17l-5-5" }]];

function addCopyButtons(node) {
  for (const pre of node.querySelectorAll("pre")) {
    const code = pre.querySelector("code");
    const lang = [...(code?.classList || [])].find((c) => c.startsWith("language-"))?.slice(9) || "code";
    const btn = el("button", { type: "button", class: "copy-code", "aria-label": "Copier le code" });
    const label = (shapes, text) => { clear(btn).append(icon(shapes), el("span", {}, text)); };
    label(COPY_ICON, "Copier");
    btn.addEventListener("click", async () => {
      const text = (code || pre).textContent;
      try { await navigator.clipboard.writeText(text); }
      catch {
        const ta = el("textarea", { style: "position:fixed;opacity:0" }); ta.value = text;
        document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove();
      }
      btn.classList.add("done"); label(DONE_ICON, "Copié");
      setTimeout(() => { btn.classList.remove("done"); label(COPY_ICON, "Copier"); }, 1500);
    });
    const wrap = el("div", { class: "code-wrap" }, el("div", { class: "code-head" }, el("span", { class: "code-lang" }, lang), btn));
    pre.replaceWith(wrap); wrap.append(pre);
  }
}
