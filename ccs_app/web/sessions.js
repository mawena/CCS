// Sessions : « En cours » (chats et terminaux ouverts, avec leur état), projets et conversations
// à gauche, onglets de chat ou écran Projet à droite. Au téléphone, une colonne : la liste, puis
// le chat (ou le projet) en plein écran avec un bouton de retour. Quand d'autres machines sont
// connues, la liste devient un arbre (machines à la racine, dépliées : leurs projets et
// conversations) et les onglets de plusieurs machines restent ouverts côte à côte, chacun sur sa
// propre connexion, sans changer la machine pilotée.
import { Api } from "./api.js";
import { ChatView, savedOptions } from "./chat.js";
import { clear, confirmSheet, contextMenu, el, emptyState, errorState, loading, promptSheet, resizable, toast } from "./dom.js";
import { addProject, openTrash, removeProject, renameProject, trashConversation } from "./sessions-manage.js";
import { baseName as base, ProjectScreen } from "./project.js";
import { convRow, copy, renameConversation } from "./sessions-conv.js";
import { rememberProject } from "./calcul.js";
import { describe, knownMachines, machineInitials, machineName, otherMachines } from "./machines.js";
import { RootWatch } from "./root.js";
import { progressView } from "./progress.js";
import { newSession } from "./sessions-new.js";
import { getMode, isArchived, MODES, move, setArchived, setMode, sortEntries } from "./sessions-order.js";
import { HANDOFF } from "./search-all.js";
import { COLORS, markItems, markSigns, sessionMarkItems, sortPinned } from "./project-marks.js";
import { canonMachine, isOpen, loadTree, parseProject, projectSub, roots, saveTree, splitKey, tabKey } from "./sessions-tree.js";
import { TerminalView } from "./terminal.js";
import { svgIcon } from "./icons.js";
import { openOfflineChat, renderOfflineList } from "./offline-view.js";

const STATES = {
  busy: ["Claude travaille", "busy"], permission: ["attend ta réponse", "permission"], idle: ["prêt", "idle"],
  starting: ["démarre", "busy"], suspended: ["en veille", "stopped"], stopped: ["arrêté", "stopped"],
};
const DRAG_TYPE = "application/x-ccs-session";
const PROJECTS_STEP = 40;
const CONVS_STEP = 60;
const PROJECT_PREFIX = "projet/";   // « projet~<machine>/<chemin> » sur une autre machine (sessions-tree.js)
const REMOTE_MS = 20_000;           // une autre machine qui ne répond pas : erreur plutôt qu'attente sans fin
const ACTIVE = new Set(["busy", "permission"]);   // états qui comptent comme activité (tri « Activité récente »)

export function mountSessions(root, api, ctx = {}) {
  // clé (voir tabKey) → { tab, view, holder, term, cwd, title, state, sessionId, m, rid, conn }
  const tabs = new Map();
  let current = null;
  let pair = null;                // vue partagée : [gauche, droite], deux clés d'onglets ; l'onglet courant est l'un des deux
  let project = null;             // { m, cwd, screen } : écran Projet ouvert (gardé pour le retrouver tel quel)
  const P = api.machine || "";    // machine pilotée (fixe pendant la vie de la page : la changer la remonte)
  const tree = loadTree();
  const conns = new Map();        // machine → { id, api, own, data, shownProjects, shownConvs, status, body, offs, root }
  let machines = roots(P, knownMachines(), machineName(api));
  const search = el("input", { type: "search", placeholder: "Rechercher une conversation", "aria-label": "Rechercher" });
  // recherche globale : conversations, fichiers, tâches, toutes machines (search-all.js)
  const deepSearch = el("button", { type: "button", class: "flat small deep-search", title: "Chercher partout : texte des conversations, fichiers, tâches",
    onclick: () => { location.hash = `#/recherche/${encodeURIComponent(search.value.trim())}`; } },
    svgIcon("search", { size: 16 }), "Chercher partout");
  const running = el("div", { class: "running", hidden: true });
  const list = el("div", { class: "session-list" });
  const tree_ = () => machines.length > 1;   // arbre seulement s'il y a d'autres machines
  const tabBar = el("div", { class: "tabs", role: "tablist" });
  const stage = el("div", { class: "stage" });
  // « Sessions » (flèche retour) : comme le bouton Retour du téléphone quand on vient de la liste
  const back = el("button", { class: "flat back", onclick: () => (history.state?.fromList ? history.back() : show(null)) },
    svgIcon("arrow-left", { size: 18 }), "Sessions");
  const newBtn = el("button", { class: "primary new-session-btn", onclick: () => askNewSession() }, "Nouvelle session");
  // Le cadre ne défile pas : la poignée de redimensionnement reste visible pendant le défilement.
  const side = el("aside", { class: "side" }, el("div", { class: "side-body" }, newBtn, running, search, deepSearch, list));
  resizable(side, "sessions-side", { min: 220, max: 600 });
  // Grand écran : masquer / réafficher la liste des sessions (choix gardé).
  const sideToggle = el("button", { class: "flat side-toggle", "aria-label": "Masquer ou afficher la liste des sessions",
    title: "Masquer / afficher la liste", onclick: () => toggleSide() }, svgIcon("panel-left", { size: 18 }));
  // Vue partagée : deux onglets côte à côte (en colonne sur téléphone), séparés par une poignée.
  const splitBtn = el("button", { class: "flat split-toggle", "aria-label": "Vue partagée : deux onglets côte à côte",
    title: "Vue partagée (deux onglets côte à côte)", onclick: () => toggleSplit() }, svgIcon("columns", { size: 18 }));
  // Plein écran demandé par la page (pas F11) : les touches vont à la page avant le navigateur
  // (`keyboardLock: "browser"` pour Firefox, navigator.keyboard.lock pour Chrome).
  const fsBtn = el("button", { class: "flat split-toggle fs-toggle", type: "button", onclick: () => toggleFullscreen() });
  const fsSync = () => {
    const on = !!document.fullscreenElement;
    fsBtn.replaceChildren(svgIcon(on ? "minimize" : "maximize", { size: 18 }));
    fsBtn.classList.toggle("active", on);
    fsBtn.setAttribute("aria-pressed", String(on));
    const label = on ? "Quitter le plein écran (Échap)" : "Plein écran";
    fsBtn.title = label;
    fsBtn.setAttribute("aria-label", label);
    if (!on) navigator.keyboard?.unlock?.();
  };
  const toggleFullscreen = async () => {
    if (document.fullscreenElement) return document.exitFullscreen().catch(() => {});
    try {
      await document.documentElement.requestFullscreen({ navigationUI: "hide", keyboardLock: "browser" });
      await navigator.keyboard?.lock?.().catch(() => {});
    } catch { toast("Le navigateur a refusé le plein écran.", { kind: "error" }); }
  };
  fsBtn.hidden = !document.fullscreenEnabled;   // Safari sur iPhone : pas de plein écran pour une page
  fsSync();
  document.addEventListener("fullscreenchange", fsSync);
  const divider = el("div", { class: "split-handle", role: "separator", title: "Glisser pour régler le partage (double-clic : moitié-moitié)" });
  const main = el("div", { class: "main" }, el("div", { class: "tabs-row" }, sideToggle, back, tabBar, splitBtn, fsBtn), stage);
  const projectHost = el("div", { class: "project", hidden: true });
  const offlineHost = el("div", { class: "offline-host", hidden: true });   // lecteur d'une copie hors ligne
  main.append(offlineHost);
  const layout = el("div", { class: "sessions" }, side, main, projectHost);
  const toggleSide = (hide = !layout.classList.contains("side-hidden")) => {
    layout.classList.toggle("side-hidden", hide);
    localStorage.setItem("ccs-side-hidden", hide ? "1" : "");
  };
  toggleSide(localStorage.getItem("ccs-side-hidden") === "1");
  root.append(layout);

  // ---- navigation ------------------------------------------------------------------------------

  function hideProject() {
    projectHost.hidden = true;
    layout.classList.remove("project-open");
    markActiveProject();
  }

  // ligne de la barre latérale du projet affiché : classe « active »
  function isActiveProject(m, cwd) {
    return !!project && !projectHost.hidden && project.m === m && project.cwd === cwd;
  }
  function markActiveProject() {
    for (const c of conns.values()) for (const row of c.body.querySelectorAll(".project-item"))
      row.classList.toggle("active", isActiveProject(c.id, row.dataset.cwd));
  }

  // push : nouvelle entrée d'historique (ouverture depuis la liste), sinon l'adresse est remplacée
  function show(chatId, { push = false } = {}) {
    hideProject();
    const want = chatId ? `#/sessions/${encodeURIComponent(chatId)}` : "#/sessions";
    if (location.hash !== want) history[push && !current ? "pushState" : "replaceState"]({ fromList: push && !current }, "", want);
    document.body.classList.toggle("chat-mode", Boolean(chatId));
    // un onglet hors de la vue partagée prend la place du volet courant
    if (pair && chatId && !pair.includes(chatId)) pair[Math.max(0, pair.indexOf(current))] = chatId;
    if (pair && (!tabs.has(pair[0]) || !tabs.has(pair[1]) || pair[0] === pair[1])) pair = null;
    const shown = tabs.get(chatId);
    if (shown?.archived) { shown.archived = false; setArchived(chatId, shown, false); shown.tab.classList.remove("archived"); }
    current = chatId;
    if (shown) shown.shownAt = Date.now();
    const both = Boolean(pair && chatId);
    for (const [id, t] of tabs) {
      const side = both ? pair.indexOf(id) : -1;
      t.holder.hidden = side < 0 && id !== chatId;
      t.holder.style.order = side < 0 ? "" : String(side * 2);
      t.holder.classList.toggle("focused", both && id === chatId);
      t.holder.classList.toggle("split-right", side === 1);
      t.tab.classList.toggle("active", id === chatId);
      t.tab.classList.toggle("split-tab", both && side >= 0 && id !== chatId);
      t.tab.setAttribute("aria-selected", String(id === chatId));
    }
    stage.classList.toggle("split", both);
    if (both) { if (divider.parentNode !== stage) stage.append(divider); } else divider.remove();
    splitBtn.classList.toggle("active", Boolean(pair));
    splitBtn.disabled = !pair && tabs.size < 2;
    if (both) requestAnimationFrame(() => { for (const id of pair) { const t = tabs.get(id); if (t?.term) t.view.resize(); } });
    layout.classList.toggle("chat-open", Boolean(chatId));
    // téléphone : un chat (pas un terminal) n'a qu'une barre, la sienne, avec son bouton retour
    layout.classList.toggle("chat-tab", Boolean(chatId && tabs.has(chatId) && !tabs.get(chatId).term));
    if (chatId) sessionStorage.setItem("ccs-chat", chatId); else sessionStorage.removeItem("ccs-chat");
    renderRunning();
    if (!tabs.size) clear(stage).append(emptyState("Aucun chat ouvert. Choisis un projet ou une conversation.",
      el("button", { class: "primary", onclick: () => askNewSession() }, "Nouvelle session")));
  }

  function showProject(m, cwd, { push = false } = {}) {
    const c = ensureConn(m);
    document.body.classList.remove("chat-mode");
    current = null;
    for (const t of tabs.values()) t.holder.hidden = true;
    layout.classList.remove("chat-open", "chat-tab");
    sessionStorage.removeItem("ccs-chat");
    const want = `#/sessions/${encodeURIComponent(projectSub(P, m, cwd))}`;
    if (location.hash !== want) history[push ? "pushState" : "replaceState"]({ fromList: push }, "", want);
    rememberProject(c.api, cwd);        // dossier proposé pour lancer une commande (onglet Réseau)
    if (!project || project.cwd !== cwd || project.m !== m) {
      project?.screen.destroy();
      clear(projectHost);
      project = { m, cwd, screen: new ProjectScreen(projectHost, c.api, cwd, {
        onBack: () => (history.state?.fromList ? history.back() : show(null)),
        resume: (conv) => open(c, conv.cwd, conv),
        newChat: (dir, text) => askNewSession(m, dir, text),
        openTerm: (dir) => openTerm(c, dir),
        opened: () => openedIds(c),
      }) };
    }
    projectHost.hidden = false;
    layout.classList.add("project-open");
    markActiveProject();
  }

  // ---- vue partagée --------------------------------------------------------------------------

  // id ouvert à côté de l'onglet courant ; sans id : le dernier onglet actif autre que le courant
  function openBeside(id) {
    if (!current || !tabs.has(current)) return;
    if (!id) {
      const others = [...tabs].filter(([k]) => k !== current).sort(([, a], [, b]) => (b.shownAt || 0) - (a.shownAt || 0));
      id = others[0]?.[0];
    }
    if (!id || id === current || !tabs.has(id)) return;
    pair = [current, id];
    show(current);
  }

  function closeSplit() {
    pair = null;
    show(current);
    const t = tabs.get(current);
    if (t?.term) t.view.resize();
  }

  const toggleSplit = () => (pair ? closeSplit() : openBeside());

  // Glisser un onglet (ou une ligne de « En cours ») sur la zone de chat, comme dans VS Code :
  // bord gauche ou droit (haut ou bas sur téléphone) → vue partagée de ce côté ; milieu → l'onglet
  // s'ouvre à la place ; en vue partagée, il prend la place du volet visé.
  const dropHint = el("div", { class: "drop-hint" });
  const dropZone = el("div", { class: "drop-zone" }, dropHint);
  const narrow = () => window.matchMedia?.("(max-width: 719px)").matches;
  // zone visée : "a" (gauche / haut), "b" (droite / bas) ou "c" (milieu, sans vue partagée)
  function dropTarget(e) {
    const r = stage.getBoundingClientRect();
    const col = narrow();
    const f = col ? (e.clientY - r.top) / (r.height || 1) : (e.clientX - r.left) / (r.width || 1);
    if (pair && current) {
      const cut = (parseFloat(stage.style.getPropertyValue("--split")) || 50) / 100;
      return f < cut ? "a" : "b";
    }
    return f < 1 / 3 ? "a" : f > 2 / 3 ? "b" : "c";
  }
  function dropOn(id, zone) {
    if (!tabs.has(id)) return;
    if (pair && current) {
      const at = zone === "a" ? 0 : 1;
      const other = pair[1 - at];
      pair = other === id ? [pair[1], pair[0]] : (at ? [pair[0], id] : [id, pair[1]]);
    } else if (zone !== "c" && current && tabs.has(current)) {
      let mate = id === current ? null : current;
      if (!mate) mate = [...tabs].filter(([k]) => k !== id).sort(([, a], [, b]) => (b.shownAt || 0) - (a.shownAt || 0))[0]?.[0];
      if (mate) pair = zone === "a" ? [id, mate] : [mate, id];
    }
    show(id);
    for (const k of pair || [id]) { const t = tabs.get(k); if (t?.term) t.view.resize(); }
  }
  function showDropZone() {
    if (!current || !tabs.has(current)) return;
    dropZone.classList.toggle("col", Boolean(narrow()));
    dropZone.classList.toggle("paired", Boolean(pair));
    dropHint.className = "drop-hint";
    stage.append(dropZone);
  }
  const hideDropZone = () => dropZone.remove();
  dropZone.addEventListener("dragover", (e) => {
    if (!dragId) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    dropHint.className = `drop-hint on-${dropTarget(e)}`;
  });
  dropZone.addEventListener("dragleave", (e) => { if (e.target === dropZone) dropHint.className = "drop-hint"; });
  dropZone.addEventListener("drop", (e) => {
    if (!dragId) return;
    e.preventDefault();
    const id = dragId;
    const where = dropTarget(e);
    endDrag();
    dropOn(id, where);
  });

  // Proportion du volet gauche (ou du haut), gardée.
  const setRatio = (r) => { stage.style.setProperty("--split", `${Math.min(Math.max(r, 20), 80)}%`); };
  setRatio(Number(localStorage.getItem("ccs-split-ratio")) || 50);
  divider.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    divider.setPointerCapture(e.pointerId);
    const box = stage.getBoundingClientRect();
    const col = getComputedStyle(stage).flexDirection === "column";
    let ratio = 50;
    const move = (ev) => {
      ratio = col ? ((ev.clientY - box.top) / box.height) * 100 : ((ev.clientX - box.left) / box.width) * 100;
      setRatio(ratio);
    };
    const up = () => {
      divider.removeEventListener("pointermove", move);
      divider.removeEventListener("pointerup", up);
      document.body.classList.remove("resizing");
      localStorage.setItem("ccs-split-ratio", String(Math.round(Math.min(Math.max(ratio, 20), 80))));
      for (const id of pair || []) { const t = tabs.get(id); if (t?.term) t.view.resize(); }
    };
    document.body.classList.add("resizing");
    divider.addEventListener("pointermove", move);
    divider.addEventListener("pointerup", up);
  });
  divider.addEventListener("dblclick", () => { setRatio(50); localStorage.removeItem("ccs-split-ratio"); });

  const openedIds = (c) => new Set([...tabs.values()].filter((t) => t.conn === c).map((t) => t.sessionId).filter(Boolean));
  const machineLabel = (m) => machines.find((x) => x.id === m)?.name || m || "Ce serveur";
  // Badge court d'une autre machine (« lp-work » → « LW ») : le nom complet reste au survol.
  const machineBadge = (m, cls) => el("span", { class: `${cls} machine-chip`, title: machineLabel(m), "aria-label": machineLabel(m) },
    machineInitials(machineLabel(m)));

  // ---- onglets ---------------------------------------------------------------------------------

  async function closeTab(id, { ask = true } = {}) {
    const t = tabs.get(id);
    if (!t) return;
    const name = t.title || base(t.cwd);
    const ok = !ask || (t.term
      ? await confirmSheet({ title: `Fermer le terminal « ${name} » ?`, body: "Ce qui y tourne est arrêté.", confirm: "Fermer", danger: true })
      : await confirmSheet({ title: `Fermer le chat « ${name} » ?`, body: "Claude s'arrête. La conversation reste dans l'historique : tu pourras la rouvrir.", confirm: "Fermer le chat", danger: true, icon: "x" }));
    if (!ok || !tabs.has(id)) return;
    if (t.term) t.view.destroy(true);
    else {
      try { await t.conn.api.call("chat.close", { chat_id: t.rid }); } catch { /* déjà fermé */ }
      t.view.destroy();
    }
    t.holder.remove();
    t.tab.remove();
    tabs.delete(id);
    detach(t.m);
    renderRunning();
    // dans la vue partagée : l'autre volet reste seul et devient l'onglet courant
    const mate = pair?.includes(id) ? pair.find((k) => k !== id) : null;
    if (mate) pair = null;
    if (mate && current === id) show(mate);
    else if (current === id || !current || mate) show(current === id ? (visibleKeys().pop() || null) : current);
  }

  const visibleKeys = () => [...tabs].filter(([, t]) => !t.archived).map(([k]) => k);

  // Archiver : l'onglet disparaît de la barre et de « En cours », mais le chat reste ouvert (Claude
  // continue) ; il est dans « Archivées ». L'ouvrir, ou « Désarchiver », le remet en place.
  function archiveTab(id, on = true) {
    const t = tabs.get(id);
    if (!t || Boolean(t.archived) === on) return;
    t.archived = on;
    setArchived(id, t, on);
    t.tab.classList.toggle("archived", on);
    if (on) {
      const mate = pair?.includes(id) ? pair.find((k) => k !== id) : null;
      if (mate) pair = null;
      if (current === id) show(mate || visibleKeys().pop() || null);
      else renderRunning();
      toast("Session archivée : elle reste ouverte, dans « Archivées ».", { action: { label: "Annuler", run: () => archiveTab(id, false) } });
    } else renderRunning();
  }

  async function closeOthers(id) {
    const others = [...tabs.keys()].filter((k) => k !== id);
    if (!others.length) return;
    const ok = await confirmSheet({ title: `Fermer les ${others.length} autre(s) onglet(s) ?`,
      body: "Claude s'arrête dans ces chats (leurs conversations restent dans l'historique) ; ce qui tourne dans ces terminaux est arrêté.", confirm: "Fermer", danger: true });
    if (!ok) return;
    show(id);
    for (const k of others) await closeTab(k, { ask: false });
  }

  // Titre d'un onglet (et de son chat, de « En cours »).
  function setTitle(id, title) {
    const t = tabs.get(id);
    if (!t || !title || t.title === title) return;
    t.title = title;
    t.label.textContent = (t.term ? "▸ " : "") + title;
    t.closeBtn.setAttribute("aria-label", `Fermer ${title}`);
    t.view.setTitle?.(title);
    renderRunning();
  }

  // Renommer : la conversation elle-même pour un chat (comme `/rename`), le seul onglet pour un terminal.
  async function renameTab(id) {
    let t = tabs.get(id);
    if (!t) return;
    if (t.term) {
      const v = await promptSheet({ title: "Renommer le terminal", value: t.title, confirm: "Renommer", maxlength: 80 });
      if (v && v.trim()) setTitle(id, v.trim());
      return;
    }
    if (!t.sessionId || !t.path) { await sync(t.conn); t = tabs.get(id); }
    if (!t) return;
    if (!t.sessionId || !t.path) { toast("Cette conversation n'a pas encore commencé : envoie d'abord un message.", { kind: "error" }); return; }
    await renameConversation(t.conn.api, { session_id: t.sessionId, path: t.path, title: t.title });
  }

  // Clic droit sur un onglet ou une ligne de « En cours ».
  function tabMenu(e, id) {
    const t = tabs.get(id);
    if (!t) return;
    const ok = Boolean(t.cwd);
    const order = ordered();
    const at = order.findIndex(([k]) => k === id);
    contextMenu(e, [
      { label: "Renommer…", run: () => renameTab(id) },
      null,
      ...(t.term ? [] : [...sessionMarkItems(t.conn.api, t.sessionId, t), null]),
      { label: "Ouvrir à côté", disabled: !current || id === current || Boolean(pair?.includes(id) && pair.includes(current)), run: () => openBeside(id) },
      { label: "Fermer la vue partagée", disabled: !pair, run: () => closeSplit() },
      null,
      { label: "Monter", disabled: at <= 0, run: () => { move(order, id, { delta: -1 }); renderRunning(); } },
      { label: "Descendre", disabled: at < 0 || at >= order.length - 1, run: () => { move(order, id, { delta: 1 }); renderRunning(); } },
      { label: t.archived ? "Désarchiver" : "Archiver l'onglet", run: () => archiveTab(id, !t.archived) },
      null,
      { label: "Nouveau chat dans ce projet", disabled: !ok, run: () => askNewSession(t.m, t.cwd) },
      { label: "Terminal dans ce projet", disabled: !ok, run: () => openTerm(t.conn, t.cwd) },
      { label: "Ouvrir le projet", disabled: !ok, run: () => showProject(t.m, t.cwd, { push: true }) },
      { label: "Copier le chemin", disabled: !ok, run: () => copy(t.cwd) },
      null,
      { label: t.term ? "Fermer le terminal" : "Fermer le chat", danger: true, run: () => closeTab(id) },
      { label: "Fermer les autres onglets", danger: true, disabled: tabs.size < 2, run: () => closeOthers(id) },
    ]);
  }

  // meta : { state, session_id, options, silent } ; silent : ne change ni l'onglet courant ni l'historique
  // (restauration au chargement et à la reconnexion : Retour ne doit pas se presser deux fois).
  function addTab(c, rid, cwd, title, history, termOptions, meta = {}) {
    const chatId = tabKey(P, c.id, rid);
    if (tabs.has(chatId)) { if (!meta.silent) show(chatId); return tabs.get(chatId); }
    if (!tabs.size) clear(stage);
    const holder = el("div", { class: "holder" });
    // caché tant que show() ne le montre pas : un onglet rattrapé en silence (chats d'une autre
    // machine qui arrivent) ne doit pas se ranger à côté du chat affiché
    holder.hidden = !(chatId === current || (pair && current && pair.includes(chatId)));
    // vue partagée : un clic dans un volet en fait l'onglet courant
    holder.addEventListener("pointerdown", () => { if (pair?.includes(chatId) && current !== chatId) show(chatId); }, true);
    stage.append(holder);
    const isTerm = Boolean(termOptions);
    const view = isTerm ? new TerminalView(holder, c.api, termOptions) : new ChatView(holder, c.api, { chatId: rid, cwd, title, history, sessionId: meta.session_id || null, options: meta.options || null,
      host: { back: () => back.click(), resume: (v) => resumeStopped(chatId, v), stopped: () => { const t = tabs.get(chatId); if (t) { t.state = "stopped"; renderRunning(); } } } });
    const closeBtn = el("button", { class: "flat tab-close", "aria-label": `Fermer ${title || base(cwd)}`, title: "Fermer l'onglet",
      onclick: (e) => { e.stopPropagation(); closeTab(chatId); } }, svgIcon("x", { size: 16 }));
    const label = el("span", {}, (isTerm ? "▸ " : "") + (title || base(cwd)));
    const signs = el("span", { class: "tab-signs", hidden: true });      // épingle, étoile (takeMarks)
    // badge de la machine quand ce n'est pas la machine pilotée
    const badge = c.id !== P ? machineBadge(c.id, "tab-machine") : null;
    const tab = el("div", { class: `tab${isTerm ? " term-tab" : ""}`, role: "tab", tabindex: "0", onclick: () => { show(chatId); if (isTerm) view.resize(); },
      oncontextmenu: (e) => tabMenu(e, chatId), ...dragProps(chatId, "x") }, badge, signs, label, closeBtn);
    tabBar.append(tab);
    const rec = { tab, label, signs, closeBtn, view, holder, term: isTerm, cwd, title: title || base(cwd), state: isTerm ? "term" : (meta.state || "starting"), activeAt: Date.now(),
      sessionId: meta.session_id || null, path: typeof history === "string" ? history : null, m: c.id, rid, conn: c };
    if (isArchived(chatId, rec)) { rec.archived = true; tab.classList.add("archived"); }
    tabs.set(chatId, rec);
    splitBtn.disabled = !pair && tabs.size < 2;
    attach(c.id);
    renderRunning();
    if (!meta.silent) show(chatId, { push: true });
    return rec;
  }

  // chat.open ; options : { model, rights } ; text : premier message à envoyer. Lève en cas d'échec.
  async function openChat(c, cwd, conv, options, text) {
    options = options || savedOptions(conv?.session_id);   // conversation reprise : ses derniers paramètres
    const r = await c.api.call("chat.open", { cwd, session_id: conv?.session_id || null, ...(options ? { options } : {}) });
    const real = r.cwd || cwd;                  // chemin réel (~ développé par le pont)
    const rec = addTab(c, r.chat_id, real, conv?.title || base(real), conv?.path || r.path, null,
      { session_id: conv?.session_id || r.session_id, options: r.options, state: r.seq ? "idle" : "starting" });
    if (text && rec?.view?.sendText) rec.view.sendText(text);
    return true;
  }

  async function open(c, cwd, conv, options, text) {
    try { return await openChat(c, cwd, conv, options, text); } catch (e) {
      toast(e.message, { kind: "error", action: { label: "Réessayer", run: () => open(c, cwd, conv, options, text) } });
      return false;
    }
  }

  let termSeq = 0;
  function openTerm(c, cwd, extra = {}) {
    const key = `term-${++termSeq}`;
    addTab(c, key, cwd, extra.title || base(cwd), null, { cwd, ...extra });
  }

  // Tout nouveau chat passe par cette feuille (modèle, droits, compte) ; initial : dossier déjà choisi,
  // text : premier message à envoyer une fois le chat ouvert.
  // m : machine où ouvrir (la machine pilotée par défaut).
  function askNewSession(m = P, initial = "", text) {
    const c = ensureConn(m);
    if (!c.data) loadList(c, { quiet: true });              // dossiers connus de cette machine
    const known = ((c.data && c.data.entries) || []).filter((p) => p.cwd && p.exists).map((p) => ({ path: p.cwd, name: p.name }));
    newSession(c.api, {
      known, initial,
      onOpen: (cwd, options) => openChat(c, cwd, null, options, text),
      onTerm: (cwd) => openTerm(c, cwd),
      machine: m,
      // modèle lancé par le serveur (templates.start) : machine "" = le serveur
      onTemplate: (r) => addTab(ensureConn(r.machine), r.chat_id, r.cwd, base(r.cwd), null, null, { state: "starting" }),
    });
  }

  // ---- « En cours » ----------------------------------------------------------------------------

  // Marques d'une session (`chat.list`, ou réponse de « conversations.mark ») : gardées sur son
  // onglet, qui les montre ; la ligne « En cours » les relit à son prochain dessin.
  function takeMarks(t, x) {
    if (Boolean(t.pinned) === Boolean(x.pinned) && Boolean(t.important) === Boolean(x.important)) return;
    t.pinned = x.pinned || 0;
    t.important = Boolean(x.important);
    clear(t.signs).append(...markSigns({ pinned: t.pinned, important: t.important }));
    t.signs.hidden = !(t.pinned || t.important);
  }

  function setState(chatId, state) {
    const t = tabs.get(chatId);
    if (!t || t.term || t.state === state) return;
    t.state = state;
    if (ACTIVE.has(state)) t.activeAt = Date.now();
    renderRunning();
  }

  // Sessions ouvertes dans l'ordre choisi (tri ou ordre manuel, voir sessions-order.js).
  const ordered = () => sortEntries([...tabs]);

  // Glisser-déposer d'un onglet (axe "x") ou d'une ligne de « En cours » (axe "y") sur un autre.
  let dragId = null;
  let redraw = false;                  // liste à redessiner une fois le geste fini
  const dropMarks = () => document.querySelectorAll(".drop-before, .drop-after")
    .forEach((n) => n.classList.remove("drop-before", "drop-after"));
  const afterHalf = (e, axis) => {
    const r = e.currentTarget.getBoundingClientRect();
    return axis === "x" ? e.clientX > r.left + r.width / 2 : e.clientY > r.top + r.height / 2;
  };
  function endDrag() {
    if (!dragId) return;
    dragId = null;
    document.querySelectorAll(".dragging").forEach((n) => n.classList.remove("dragging"));
    dropMarks();
    hideDropZone();
    if (redraw) renderRunning();
  }
  // Élément retiré pendant le geste (session fermée ailleurs) : « dragend » n'arrive jamais. La
  // souris ne bouge librement qu'une fois le geste fini.
  const onFreeMouse = (e) => { if (dragId && !e.buttons) endDrag(); };
  document.addEventListener("mousemove", onFreeMouse);
  function dragProps(id, axis) {
    return {
      draggable: "true",
      ondragstart: (e) => {
        dragId = id;
        e.dataTransfer.effectAllowed = "move";
        // pas « text/plain » : lâché à côté, Firefox quitterait la page pour chercher ce texte
        e.dataTransfer.setData(DRAG_TYPE, id);
        e.currentTarget.classList.add("dragging");
        setTimeout(() => { if (dragId) showDropZone(); }, 0);
      },
      ondragend: endDrag,
      ondragover: (e) => {
        if (!dragId || dragId === id) return;
        e.preventDefault();
        dropMarks();
        e.currentTarget.classList.add(afterHalf(e, axis) ? "drop-after" : "drop-before");
      },
      ondrop: (e) => {
        if (!dragId || dragId === id) return;
        e.preventDefault();
        move(ordered(), dragId, { target: id, after: afterHalf(e, axis) });
        redraw = true;
        endDrag();
      },
    };
  }

  // Dépenses API (Venice…) : total du jour, coût de chaque session.
  let apiToday = null;
  let apiBalances = null;   // crédit restant par service ({Venice: 6.61, OpenRouter: 0})
  const usd = (v) => `${v < 0.01 ? v.toFixed(3) : v.toFixed(2)} $`;

  // Avancement annoncé par Claude (`ccs chat avancement`) ou tiré de sa liste de tâches.
  let archivedOpen = false;
  function renderRunning() {
    // une ligne détruite pendant qu'on la glisse : le navigateur abandonne le geste (Firefox)
    redraw = Boolean(dragId);
    if (redraw) return;
    clear(running);
    running.hidden = !tabs.size;
    if (!tabs.size) return;
    const mode = getMode();
    const sort = el("select", { class: "run-sort", "aria-label": "Trier les sessions", title: "Trier les sessions",
      onchange: (e) => { setMode(e.target.value); renderRunning(); } },
      ...MODES.map(([k, label]) => el("option", { value: k, selected: k === mode }, label)));
    running.append(el("div", { class: "list-head" }, el("h3", {}, "En cours"),
      apiToday ? el("span", { class: "subtle", title: "Dépenses API du jour (Venice…)" }, `${usd(apiToday)} auj.`) : null,
      apiBalances && Object.keys(apiBalances).length ? el("span", { class: "subtle api-balances", title: "Crédit restant des clés API (relu toutes les 10 min)" },
        Object.entries(apiBalances).map(([k, v]) => `${k} ${v.toFixed(2)} $`).join(" · ")) : null, sort));
    const order = ordered();
    // la barre d'onglets suit le même ordre (et Alt+← / Alt+→ aussi)
    if (order.some(([, t], i) => tabBar.children[i] !== t.tab)) for (const [, t] of order) tabBar.append(t.tab);
    const row = ([id, t]) => {
      const [label, tone] = t.term ? ["terminal", "term"] : STATES[t.state] || ["", "stopped"];
      return el("div", { class: `item run${id === current ? " active" : ""}`, oncontextmenu: (e) => tabMenu(e, id), ...dragProps(id, "y") },
        el("button", { class: "run-main", onclick: () => { show(id, { push: true }); if (t.term) t.view.resize(); } },
          el("span", { class: `dot ${tone}`, "aria-hidden": "true" }),
          el("span", { class: "grow run-text" }, el("span", { class: "run-title" }, ...markSigns({ pinned: t.pinned, important: t.important }), el("strong", {}, (t.term ? "▸ " : "") + t.title)),
            el("span", { class: "subtle" }, t.m !== P ? machineBadge(t.m, "run-machine") : null,
              `${label} · ${base(t.cwd) || ""}${t.cost ? ` · ${usd(t.cost)}` : ""}`),
            progressView(t.progress))),
        el("button", { class: "flat run-close run-archive", "aria-label": `${t.archived ? "Désarchiver" : "Archiver"} ${t.title}`,
          title: t.archived ? "Désarchiver" : "Archiver (le chat reste ouvert)", onclick: () => archiveTab(id, !t.archived) }, svgIcon("archive", { size: 16 })),
        el("button", { class: "flat run-close", "aria-label": `Fermer ${t.title}`, title: "Fermer",
          onclick: () => closeTab(id) }, svgIcon("x", { size: 16 })));
    };
    for (const e of order) if (!e[1].archived) running.append(row(e));
    const kept = order.filter(([, t]) => t.archived);
    if (kept.length) {
      const box = el("details", { class: "archived-list", open: archivedOpen },
        el("summary", {}, `Archivées (${kept.length})`), ...kept.map(row));
      box.addEventListener("toggle", () => { archivedOpen = box.open; });
      running.append(box);
    }
  }

  // ---- connexions par machine ------------------------------------------------------------------

  // Connexion d'une machine : celle de la page pour la machine pilotée, une connexion à part sinon
  // (ouverte au premier besoin, fermée avec la page).
  function ensureConn(m) {
    m = canonMachine(m);
    if (conns.has(m)) return conns.get(m);
    const own = m !== P;
    const capi = own ? new Api({ machine: m }) : api;
    const c = { id: m, api: capi, own, data: null, shownProjects: PROJECTS_STEP, shownConvs: CONVS_STEP,
      status: own ? "connecting" : "online", body: el("div", { class: "machine-body" }), offs: [], root: null, titleTimer: null };
    conns.set(m, c);
    const status = (st) => { if (c.status !== st) { c.status = st; renderTree(); } };
    c.offs.push(
      capi.on("reconnected", () => {
        // un premier chargement raté est refait seul : sinon « Connexion perdue » resterait affiché
        if (c.data || c.failed) loadList(c, { quiet: true });
        sync(c);
      }),
      capi.on("chat.event", (d) => {
        if (d.event?.type !== "StateChanged") return;
        setState(tabKey(P, m, d.chat_id), d.event.state);
        if (d.event.state === "idle") refreshTitles(c);
      }),
    );
    if (own) {
      c.offs.push(capi.on("online", () => status("online")), capi.on("offline", () => status("offline")),
        capi.on("machine-down", (d) => {
          if (c.failed && d.reason) clear(c.body).append(errorState(d.reason, () => loadList(c)));
          status("down");
        }));
      c.root = new RootWatch(capi).start();          // mot de passe administrateur demandé par cette machine
      capi.connect();
    }
    return c;
  }

  // Appel avec délai pour une autre machine (un appel mis en file n'échoue jamais tout seul).
  function call(c, method, params) {
    const p = c.api.call(method, params);
    if (!c.own) return p;
    return Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error(`${machineLabel(c.id)} ne répond pas.`)), REMOTE_MS))]);
  }

  // Machines dont des onglets sont ouverts : reconnectées au prochain chargement.
  function attach(m) {
    if (tree.attached.includes(m)) return;
    tree.attached.push(m);
    saveTree(tree);
    renderTree();
  }
  function detach(m) {
    if ([...tabs.values()].some((t) => t.m === m) || !tree.attached.includes(m)) { renderTree(); return; }
    tree.attached = tree.attached.filter((x) => x !== m);
    saveTree(tree);
    renderTree();
  }

  // ---- arbre des machines ----------------------------------------------------------------------

  function toggleNode(m) {
    tree.open[m] = !isOpen(tree, m, P);
    saveTree(tree);
    if (tree.open[m]) {
      const c = ensureConn(m);
      if (!c.data) loadList(c);
      sync(c);
    }
    renderTree();
  }

  function renderTree() {
    clear(list);
    if (!tree_()) { list.append(ensureConn(P).body); return; }
    for (const m of machines) {
      const c = conns.get(m.id);
      const openN = isOpen(tree, m.id, P);
      const count = [...tabs.values()].filter((t) => t.m === m.id).length;
      const live = m.id === P || (m.online !== false && m.tunnel !== false && (!c || c.status === "online" || c.status === "connecting"));
      const state = c?.own && c.status === "offline" ? "connexion coupée" : c?.own && c.status === "down" ? "injoignable"
        : m.server ? (m.id === P ? "machine pilotée" : "le serveur") : m.id === P ? "machine pilotée" : describe(m);
      const node = el("div", { class: `machine-node${live ? "" : " offline"}` },
        el("div", { class: "machine-head" },
          el("button", { class: "machine-toggle", "aria-expanded": openN ? "true" : "false", onclick: () => toggleNode(m.id) },
            el("span", { class: "caret", "aria-hidden": "true" }, svgIcon(openN ? "chevron-down" : "chevron-right", { size: 16 })),
            el("span", { class: "machine-ico", "aria-hidden": "true" }, svgIcon(m.server ? "cloud" : "monitor", { size: 18 })),
            el("span", { class: "grow machine-label" }, el("strong", {}, m.name || m.id),
              el("span", { class: "subtle machine-status" }, `${state}${count ? ` · ${count} ouvert${count > 1 ? "s" : ""}` : ""}`))),
          el("button", { class: "small flat machine-add", disabled: !live, "aria-label": `Nouvelle session sur ${m.name || m.id}`,
            title: `Nouvelle session sur ${m.name || m.id}`, onclick: () => askNewSession(m.id) }, svgIcon("plus", { size: 18 }))));
      if (openN) node.append(ensureConn(m.id).body);
      list.append(node);
    }
  }

  async function refreshMachines() {
    const r = await otherMachines(api);
    const next = roots(P, r.machines, machineName(api));
    if (JSON.stringify(next) === JSON.stringify(machines)) return;
    machines = next;
    renderTree();
  }

  // ---- liste des projets et des conversations --------------------------------------------------

  async function loadList(c = ensureConn(P), { quiet = false } = {}) {
    if (!quiet || (!c.data && !c.failed)) clear(c.body).append(loading());
    let r;
    try { r = await call(c, "projects.list", { query: search.value }); } catch (e) {
      c.failed = true;
      clear(c.body).append(errorState(e.message, () => loadList(c)));
      return;
    }
    c.failed = false;
    c.data = r;
    renderList(c);
  }

  // sections « Projets » et « Conversations récentes » repliables ; l'état est gardé dans le navigateur
  // et vaut pour toutes les machines
  function folded(key) { return localStorage.getItem(`ccs-fold-${key}`) === "1"; }
  function foldHead(key, title, isFolded) {
    return el("button", { class: "fold-toggle", "aria-expanded": isFolded ? "false" : "true",
      onclick: () => { localStorage.setItem(`ccs-fold-${key}`, isFolded ? "" : "1");
        for (const x of conns.values()) if (x.data) renderList(x); } },
      el("span", { class: "caret", "aria-hidden": "true" }, svgIcon(isFolded ? "chevron-right" : "chevron-down", { size: 16 })),
      el("h3", {}, title));
  }

  // pastille d'un projet : initiales sur une teinte tirée du nom, ou la couleur de marque ; maison pour « ~ »
  function projectAvatar(p, mark) {
    const name = String(p.name || base(p.cwd) || "?");
    const home = name === "~";
    let h = 0;
    for (const ch of name) h = (h * 31 + ch.codePointAt(0)) >>> 0;
    const color = COLORS[mark?.color] || `hsl(${h % 360} 55% 42%)`;
    const words = name.replace(/[^\p{L}\p{N}]+/gu, " ").trim().split(" ").filter(Boolean);
    const initials = (words.length > 1 ? words[0][0] + words[1][0]
      : (words[0] || "?").replace(/^(.)(.*?)(\p{Lu}).*$/u, "$1$3").slice(0, 2)).toUpperCase();
    return el("span", { class: `project-avatar${home ? " home" : ""}`, style: home ? "" : `background:${color}`, "aria-hidden": "true" },
      home ? svgIcon("house", { size: 18 }) : initials.slice(0, 2));
  }

  function projectMeta(p) {
    const n = p.total || 0;
    const out = [el("span", { class: "project-count", title: `${n} conversation${n > 1 ? "s" : ""}` },
      ...(n ? [svgIcon("message", { size: 12 }), String(n)] : ["Aucune conversation"]))];
    if (p.open) out.push(el("span", { class: "project-live" }, el("span", { class: "project-live-dot", "aria-hidden": "true" }),
      `${p.open} ouverte${p.open > 1 ? "s" : ""}`));
    return el("span", { class: "project-meta", "aria-label": `${n ? `${n} conversation${n > 1 ? "s" : ""}` : "Aucune conversation"}${p.open ? `, ${p.open} ouverte${p.open > 1 ? "s" : ""}` : ""}` }, ...out);
  }

  let onlyImportant = false;               // filtre « Importants », le même pour toutes les machines
  function renderList(c) {
    const body = c.body;
    clear(body);
    const query = search.value.trim();
    const capi = c.api;
    const m = c.id;
    const marks = c.data.marks || {};
    let projects = sortPinned((c.data.entries || []).filter((p) => p.cwd), marks);
    let convs = c.data.conversations || [];
    // « Importants » : proposé dès qu'un projet ou une session l'est, ou pour quitter le filtre
    const starred = projects.some((p) => marks[p.cwd]?.important) || convs.some((x) => x.important);
    if (starred || onlyImportant) {
      body.append(el("div", { class: "list-filter" }, el("button", { class: "small flat star-filter", "aria-pressed": String(onlyImportant),
        onclick: () => { onlyImportant = !onlyImportant; for (const x of conns.values()) if (x.data) renderList(x); } },
        svgIcon("star", { size: 14 }), "Importants")));
    }
    if (onlyImportant) {
      projects = projects.filter((p) => marks[p.cwd]?.important);
      convs = convs.filter((x) => x.important);
      if (!projects.length && !convs.length) { body.append(emptyState(query ? `Rien d'important pour « ${query} ».` : "Rien n'est marqué important ici.")); return; }
    }
    const reload = () => loadList(c, { quiet: true });
    if (!projects.length && !convs.length) {
      body.append(query ? emptyState(`Rien trouvé pour « ${query} ».`, el("button", { onclick: () => { search.value = ""; reloadAll(); } }, "Effacer la recherche"))
        : emptyState("Aucun projet ni conversation pour l'instant.", el("div", { class: "row" }, el("button", { class: "primary", onclick: () => askNewSession(m) }, "Nouvelle session"),
          el("button", { onclick: () => addProject(capi, { folders: [], onDone: reload }) }, "Ajouter un projet"))));
      return;
    }
    const foldP = folded("projets"), foldC = folded("conversations");
    const headP = foldHead("projets", "Projets", foldP);
    headP.append(el("span", { class: "list-count", "aria-label": `${projects.length} projet${projects.length > 1 ? "s" : ""}` }, String(projects.length)));
    body.append(el("div", { class: "list-head" }, headP,
      el("button", { class: "small flat list-add", "aria-label": "Ajouter un projet", title: "Ajouter un projet",
        onclick: () => addProject(capi, { folders: projects.map((p) => p.cwd), onDone: reload }) }, svgIcon("plus", { size: 14 }), "Ajouter")));
    if (!foldP && !projects.length) body.append(el("p", { class: "subtle" }, "Aucun projet ne correspond."));
    for (const p of foldP ? [] : projects.slice(0, c.shownProjects)) {
      const menu = (e) => contextMenu(e, [
        { label: "Ouvrir le projet", run: () => showProject(m, p.cwd, { push: true }) },
        { label: "Nouveau chat", disabled: !p.exists, run: () => askNewSession(m, p.cwd) },
        { label: "Terminal", disabled: !p.exists, run: () => openTerm(c, p.cwd) },
        { label: "Copier le chemin", run: () => copy(p.cwd) },
        null,
        ...markItems(capi, p, marks[p.cwd], reload),
        null,
        { label: "Renommer…", disabled: !p.exists, run: () => renameProject(capi, p, { onDone: reload }) },
        { label: "Retirer de la liste…", danger: true, run: () => removeProject(capi, p, { onDone: reload }) },
      ]);
      body.append(el("div", { class: `item project-item${marks[p.cwd]?.pinned ? " pinned" : ""}${isActiveProject(m, p.cwd) ? " active" : ""}`, "data-cwd": p.cwd, oncontextmenu: menu },
        el("button", { class: "project-open-btn grow", "aria-label": `Ouvrir le projet ${p.name}`, onclick: () => showProject(m, p.cwd, { push: true }) },
          el("span", { class: "project-row" }, projectAvatar(p, marks[p.cwd]),
            el("span", { class: "project-text" }, el("span", { class: "project-name" }, ...markSigns(marks[p.cwd]), el("strong", {}, p.name)), projectMeta(p)))),
        p.exists ? el("button", { class: "small flat icon-btn", title: "Nouveau chat", "aria-label": `Nouveau chat dans ${p.name}`, onclick: () => askNewSession(m, p.cwd) }, svgIcon("plus", { size: 18 })) : null,
        p.exists ? el("button", { class: "small flat icon-btn", title: "Terminal dans ce projet", "aria-label": `Terminal dans ${p.name}`, onclick: () => openTerm(c, p.cwd) }, svgIcon("terminal", { size: 18 })) : null,
        el("button", { class: "small flat icon-btn", title: "Actions : épingler, important, renommer, retirer…", "aria-label": `Actions pour ${p.name}`,
          "aria-haspopup": "menu", onclick: menu }, svgIcon("ellipsis", { size: 18 }))));
    }
    if (!foldP && projects.length > c.shownProjects) body.append(el("button", { class: "flat more", onclick: () => { c.shownProjects += PROJECTS_STEP; renderList(c); } },
      `Voir plus de projets (${projects.length - c.shownProjects})`));
    const headC = foldHead("conversations", "Conversations récentes", foldC);
    if (convs.length) headC.append(el("span", { class: "list-count", "aria-label": `${convs.length} conversation${convs.length > 1 ? "s" : ""}` }, String(convs.length)));
    body.append(el("div", { class: "list-head" }, headC));
    if (!foldC && !convs.length) body.append(el("p", { class: "subtle" }, query ? "Aucune conversation ne correspond." : "Aucune conversation."));
    const cctx = { api: capi, opened: openedIds(c), resume: (conv) => open(c, conv.cwd, conv), trash: (conv) => trashOf(c, conv) };
    for (const conv of foldC ? [] : convs.slice(0, c.shownConvs)) body.append(convRow(conv, cctx));
    if (!foldC && convs.length > c.shownConvs) body.append(el("button", { class: "flat more", onclick: () => { c.shownConvs += CONVS_STEP; renderList(c); } },
      `Voir plus de conversations (${convs.length - c.shownConvs})`));
    body.append(el("button", { class: "flat more trash-open", onclick: () => openTrash(capi, { onDone: reload }) },
      svgIcon("trash", { size: 16 }), "Corbeille"));
  }

  function trashOf(c, conv) {
    trashConversation(c.api, conv, { onDone: () => loadList(c, { quiet: true }) });
  }

  // listes affichées (machine pilotée, nœuds dépliés) relues, par exemple après une recherche
  function reloadAll() {
    for (const c of conns.values()) {
      c.shownProjects = PROJECTS_STEP; c.shownConvs = CONVS_STEP;
      if (c.id === P && !tree_() || isOpen(tree, c.id, P)) loadList(c, { quiet: true });
    }
  }

  // Recale les onglets d'une machine sur ce qui tourne vraiment dans son pont : ajoute ce qui manque,
  // marque « arrêté » ce qui n'y est plus (le pont a pu redémarrer après une mise à jour), remplace un
  // onglet dont le dossier ne correspond plus. Une liste qui n'arrive pas ne retire rien.
  async function sync(c = ensureConn(P)) {
    let r = null;
    try { r = await call(c, "chat.list"); } catch { /* on garde les onglets tels quels */ }
    if (r) {
      const alive = new Map((r.chats || []).map((x) => [x.chat_id, x]));
      for (const [id, t] of [...tabs]) {
        if (t.term || t.conn !== c) continue;
        const x = alive.get(t.rid);
        if (x && x.cwd === t.cwd) continue;
        if (x) dropTab(id);                                  // même identifiant, autre dossier : ce n'est plus ce chat
        else { t.state = "stopped"; t.view.gone?.(); }
      }
      for (const x of r.chats || []) {
        const key = tabKey(P, c.id, x.chat_id);
        const t = tabs.get(key);
        if (t) { if (ACTIVE.has(x.state) && x.state !== t.state) t.activeAt = Date.now(); t.state = x.state || t.state; t.sessionId = x.session_id || t.sessionId; t.path = x.path || t.path; t.progress = x.progress || null; t.cost = x.cost || null; takeMarks(t, x); setTitle(key, x.title); continue; }
        addTab(c, x.chat_id, x.cwd, x.title || base(x.cwd), x.path || null, null, { state: x.state, session_id: x.session_id, options: x.options, silent: true });
        const added = tabs.get(key);
        if (added) { added.progress = x.progress || null; added.cost = x.cost || null; takeMarks(added, x); }
      }
      apiToday = r.api_today || null; apiBalances = r.api_balances || null;
    }
    try {
      const terms = (await call(c, "term.list")).terms || [];
      const live = new Set(terms.map((t) => t.term_id));
      const mine = [...tabs.values()].filter((t) => t.term && t.conn === c);
      const known = new Set(mine.map((t) => t.view.termId).filter(Boolean));
      for (const t of terms) {
        if (!known.has(t.term_id)) addTab(c, `term-${t.term_id}`, t.cwd || "", t.name || "Terminal", null, { termId: t.term_id }, { silent: true });
      }
      for (const t of mine) if (t.view.termId && !live.has(t.view.termId)) t.view.gone?.();
    } catch { /* pas de terminal */ }
    renderRunning();
    if (c.data) renderList(c);                              // les conversations ouvertes reçoivent leur marque
  }

  // Retire un onglet sans rien demander au pont (il n'existe plus ou n'est plus le même).
  function dropTab(id) {
    const t = tabs.get(id);
    if (!t) return;
    t.view.destroy();
    t.holder.remove();
    t.tab.remove();
    tabs.delete(id);
    detach(t.m);
    const mate = pair?.includes(id) ? pair.find((k) => k !== id) : null;
    if (mate) pair = null;
    if (current === id) show(mate);
    else if (mate) show(current);
  }

  // « Reprendre la conversation » d'un chat que le pont a perdu : nouveau chat sur la même conversation,
  // à la place de l'ancien onglet.
  async function resumeStopped(oldId, view) {
    const t = tabs.get(oldId);
    if (!t || !view.sessionId) return;
    const c = t.conn;
    const conv = { session_id: view.sessionId, title: t.title, path: view.history?.path || null };
    let r;
    const options = view.opts || savedOptions(view.sessionId);   // mêmes paramètres qu'avant l'arrêt
    try { r = await call(c, "chat.open", { cwd: t.cwd, session_id: view.sessionId, ...(options ? { options } : {}) }); } catch (e) {
      toast(e.message, { kind: "error", action: { label: "Réessayer", run: () => resumeStopped(oldId, view) } });
      return;
    }
    const rec = addTab(c, r.chat_id, r.cwd || t.cwd, conv.title, conv.path || r.path, null,
      { session_id: conv.session_id, options: r.options, state: r.seq ? "idle" : "starting" });
    if (tabs.get(oldId) !== rec) dropTab(oldId);           // le nouvel onglet est déjà devant : l'ancien disparaît
    renderRunning();
  }

  // Ouvre l'adresse demandée : écran Projet (« projet/… », « projet~<machine>/… ») ou onglet.
  async function goTo(id) {
    const proj = parseProject(P, id);
    if (proj) { showProject(proj.machine, proj.cwd); return true; }
    if (id && !tabs.has(id)) {                             // chat ouvert ailleurs ou d'une autre machine : on le rattrape
      const { machine } = splitKey(P, id);
      await sync(ensureConn(machine));
    }
    return false;
  }

  // Écran Recherche → « #/sessions/reprendre » : la conversation choisie (sessionStorage) est ouverte,
  // ou retrouvée si elle l'est déjà, puis le fil va au message trouvé.
  async function reprendre() {
    let want;
    try { want = JSON.parse(sessionStorage.getItem(HANDOFF) || "null"); } catch { want = null; }
    sessionStorage.removeItem(HANDOFF);
    if (!want?.session_id) { show(null); return; }
    const c = ensureConn(want.machine ?? P);   // résultat d'une autre machine : sa connexion
    const found = () => [...tabs].find(([, t]) => !t.term && t.m === c.id && t.sessionId === want.session_id);
    if (!found()) await sync(c);
    let hit = found();
    if (hit) show(hit[0]);
    else {
      if (!(await open(c, want.cwd, { session_id: want.session_id, cwd: want.cwd, title: want.title, path: want.path }))) return;
      hit = found();
    }
    const view = hit?.[1].view;
    if (!view) return;
    if (want.msg_id && view.jumpTo) view.jumpTo(want.msg_id);
    else if (want.query && view.findbar) { view.findbar.input.value = want.query; view.findbar.show(); view.findbar.run(); }
  }

  async function restore() {
    if (ctx.sub === "reprendre") { await sync(); await reprendre(); return; }
    await sync();
    // machines dont des onglets étaient ouverts, ou dépliées : rattachées sans les attendre
    const asked = ctx.sub ? decodeURIComponent(ctx.sub) : null;
    const want = asked ? (parseProject(P, asked)?.machine ?? splitKey(P, asked).machine) : P;
    for (const m of new Set([...tree.attached, ...Object.keys(tree.open).filter((k) => tree.open[k])])) {
      if (m === P || m === want) continue;
      const c = ensureConn(m);
      sync(c);
      if (tree_() && isOpen(tree, m, P)) loadList(c);
    }
    if (await goTo(asked)) return;
    const keep = tabs.has(asked) ? asked : sessionStorage.getItem("ccs-chat");
    show(tabs.has(keep) ? keep : (matchMedia("(max-width: 719px)").matches ? null : visibleKeys()[0] || null));
  }

  let timer;
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(reloadAll, 300); });
  const onNewChat = (e) => { if (e.detail?.cwd) askNewSession(e.detail.machine ?? P, e.detail.cwd, e.detail.text); };
  document.addEventListener("ccs:new-chat", onNewChat);
  // conversation renommée (onglet, liste, écran Projet) : ses onglets et la liste suivent
  const onRenamed = (e) => {
    const { session_id: sid, title } = e.detail || {};
    for (const [id, t] of tabs) if (!t.term && sid && t.sessionId === sid) setTitle(id, title);
    for (const c of conns.values()) if (c.data) loadList(c, { quiet: true });
  };
  document.addEventListener("ccs:conv-renamed", onRenamed);
  // session épinglée ou marquée importante (onglet, liste, écran Projet)
  const onMarked = (e) => {
    const { session_id: sid, mark } = e.detail || {};
    for (const t of tabs.values()) if (!t.term && sid && t.sessionId === sid) takeMarks(t, mark || {});
    renderRunning();
    for (const c of conns.values()) if (c.data) loadList(c, { quiet: true });
  };
  document.addEventListener("ccs:conv-marked", onMarked);
  // Alt+← / Alt+→ : onglet précédent / suivant, dans l'ordre de la barre, en boucle. Capturé avant
  // le chat et le terminal, et toujours retenu ici : sinon le navigateur changerait de page.
  const onTabKey = (e) => {
    if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
    e.preventDefault();
    e.stopPropagation();
    if (document.querySelector("dialog[open], .ctx-menu")) return;
    const order = [...tabBar.children].map((n) => [...tabs].find(([, t]) => t.tab === n)?.[0]).filter((k) => k && (!tabs.get(k).archived || k === current));
    if (order.length < 2) return;
    const i = order.indexOf(current);
    const next = order[(i < 0 ? 0 : i + (e.key === "ArrowRight" ? 1 : -1) + order.length) % order.length];
    show(next);
    const t = tabs.get(next);
    t.tab.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (t.term) t.view.resize();
  };
  window.addEventListener("keydown", onTabKey, true);
  // titre automatique de Claude Code (après la première réponse) : relu quand un chat redevient prêt
  const refreshTitles = (c) => { clearTimeout(c.titleTimer); c.titleTimer = setTimeout(async () => {
    let r;
    try { r = await call(c, "chat.list"); } catch { return; }
    for (const x of r.chats || []) {
      const key = tabKey(P, c.id, x.chat_id);
      const t = tabs.get(key);
      if (!t || t.term) continue;
      t.sessionId = x.session_id || t.sessionId;
      t.path = x.path || t.path;
      t.progress = x.progress || null;
      t.cost = x.cost || null;
      takeMarks(t, x);
      setTitle(key, x.title);
    }
    apiToday = r.api_today || null; apiBalances = r.api_balances || null;
    renderRunning();
  }, 1500); };
  // avancement de toutes les sessions, quel que soit leur état (au repos, arrêtée, en attente) :
  // relu toutes les 20 s, page visible (le pont garde la lecture en cache tant que le journal ne bouge pas)
  const progressTimer = setInterval(() => {
    if (document.hidden) return;
    for (const c of conns.values()) {
      if ([...tabs.values()].some((t) => !t.term && t.conn === c)) refreshTitles(c);
    }
  }, 20000);
  // ---- hors ligne : chats copiés sur l'appareil (offline-view.js) -------------------------------

  function closeOffline() {
    if (offlineHost.hidden) return;
    offlineHost.hidden = true;
    offlineHost.replaceChildren();
    layout.classList.remove("offline-open");
    show(current);
  }
  function openOffline(key) {
    hideProject();
    offlineHost.hidden = false;
    layout.classList.add("offline-open", "chat-open");
    document.body.classList.add("chat-mode");
    openOfflineChat(offlineHost, key, { api, onBack: closeOffline });
  }
  // serveur injoignable avant la première liste : les copies prennent sa place (la demande reste
  // en file et remplace cette liste dès le retour du réseau)
  function offlineList() {
    const c = ensureConn(P);
    if (c.data || api.online) return;
    renderOfflineList(c.body, openOffline).catch(() => {});
  }

  const pc = ensureConn(P);
  pc.offs.push(api.on("offline", offlineList), api.on("online", closeOffline));
  const offlineTimer = setTimeout(offlineList, 4000);
  const first = ctx.sub ? decodeURIComponent(ctx.sub) : "";
  if (!parseProject(P, first)) show(null);
  renderTree();
  loadList();
  refreshMachines();
  restore();
  return {
    cleanup: () => {
      for (const c of conns.values()) {
        for (const off of c.offs) off();
        clearTimeout(c.titleTimer);
        clearInterval(progressTimer);
        clearTimeout(offlineTimer);
        c.root?.stop();
        if (c.own) c.api.close();
      }
      document.removeEventListener("ccs:new-chat", onNewChat);
      document.removeEventListener("ccs:conv-renamed", onRenamed);
      document.removeEventListener("ccs:conv-marked", onMarked);
      document.removeEventListener("mousemove", onFreeMouse);
      window.removeEventListener("keydown", onTabKey, true);
      document.removeEventListener("fullscreenchange", fsSync);
      document.body.classList.remove("chat-mode");
      project?.screen.destroy();
      for (const t of tabs.values()) t.view.destroy();
    },
    // bouton Retour du téléphone, lien direct : la sous-adresse est un chat, « projet/<chemin> »
    // ou « projet~<machine>/<chemin> »
    route: (sub) => {
      const id = sub ? decodeURIComponent(sub) : null;
      if (id === "reprendre") { reprendre(); return; }
      if (id && (parseProject(P, id) || !tabs.has(id))) {
        goTo(id).then((done) => { if (!done) show(tabs.has(id) ? id : null); });
        return;
      }
      show(tabs.has(id) ? id : null);
    },
  };
}
