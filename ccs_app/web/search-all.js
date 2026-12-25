// Écran « Recherche » (#/recherche/<texte>) : une seule recherche dans les conversations, les
// fichiers des projets (noms puis contenu) et les résultats des tâches, sur toutes les machines
// (`machines.search`, une demande par machine, bornée côté serveur). Résultats groupés par type
// puis par machine ; un clic ouvre la conversation au bon message, le fichier à sa ligne ou le
// journal de la tâche (passage à Sessions et Fichiers par sessionStorage).
import { ago, clear, el, emptyState, errorState, loading } from "./dom.js";
import { fanOut, machineStrip } from "./fanout.js";
import { address } from "./files-browser.js";
import { shortPath } from "./pages-util.js";
import { svgIcon } from "./icons.js";

export const HANDOFF = "ccs-reprendre";
export const FILE_HANDOFF = "ccs-ouvrir-fichier";
const DEBOUNCE_MS = 500;
const MIN_QUERY = 2;
const TYPES = [["conversations", "Conversations", "messages"], ["files", "Fichiers", "file-text"],
  ["tasks", "Tâches", "list-checks"]];
const STATES = { queued: "En attente", running: "En cours", waiting: "En attente", scheduled: "Programmée",
  sending: "En cours", done: "Finie", failed: "Échouée", cancelled: "Annulée", stopped: "Arrêtée" };

// Extrait → nœuds : texte simple et <mark> aux places données par le serveur (jamais de HTML).
export function highlight(text, marks = []) {
  const out = [];
  let at = 0;
  for (const [s, e] of marks || []) {
    if (!(Number.isInteger(s) && Number.isInteger(e)) || s < at || e <= s || e > text.length) continue;
    if (s > at) out.push(text.slice(at, s));
    out.push(el("mark", {}, text.slice(s, e)));
    at = e;
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}

// Ce que Sessions relit pour ouvrir la conversation au bon message.
export function handoff(result, hit, query, machine = "") {
  return { session_id: result.session_id, cwd: result.cwd, title: result.title, path: result.path,
    msg_id: hit?.msg_id || "", query, machine };
}

export function openResult(result, hit, query, machine = "") {
  sessionStorage.setItem(HANDOFF, JSON.stringify(handoff(result, hit, query, machine)));
  location.hash = "#/sessions/reprendre";
}

export function openFile(hit, machine = "") {
  sessionStorage.setItem(FILE_HANDOFF, JSON.stringify({ root: hit.root, rel: hit.path, line: hit.line || null }));
  location.hash = address(hit.root, machine);
}

const excerpt = (h) => el("span", { class: "search-excerpt" }, highlight(h.excerpt || "", h.marks));
const hitButton = (label, onclick, ...children) => el("button", { type: "button", class: "flat search-hit", title: label, onclick }, ...children);

function conversationCard(r, query, machine) {
  return el("div", { class: "card search-result" },
    el("button", { type: "button", class: "flat search-title", onclick: () => openResult(r, r.hits?.[0], query, machine) },
      el("strong", {}, r.title || "Sans titre"),
      el("span", { class: "subtle" }, ` · ${shortPath(r.cwd)} · ${ago(r.updated_at)}`)),
    ...(r.hits || []).map((h) => hitButton("Ouvrir à ce message", () => openResult(r, h, query, machine),
      el("span", { class: "search-role subtle" }, h.role === "user" ? "Vous" : "Claude"), excerpt(h))));
}

// Un résultat par fichier : son nom, puis les lignes trouvées.
function fileCards(hits, machine) {
  const files = new Map();
  for (const h of hits) {
    const key = `${h.root}/${h.path}`;
    if (!files.has(key)) files.set(key, []);
    files.get(key).push(h);
  }
  return [...files.values()].map((list) => el("div", { class: "card search-result" },
    el("button", { type: "button", class: "flat search-title", title: "Ouvrir le fichier",
      onclick: () => openFile(list.find((h) => h.line) || list[0], machine) },
    el("strong", {}, list[0].name), el("span", { class: "subtle" }, ` · ${shortPath(`${list[0].root}/${list[0].path}`)}`)),
    ...list.filter((h) => h.line).map((h) => hitButton(`Ouvrir à la ligne ${h.line}`, () => openFile(h, machine),
      el("span", { class: "search-role subtle" }, `l. ${h.line}`), excerpt(h)))));
}

function taskCard(t, open) {
  return el("div", { class: "card search-result" },
    el("button", { type: "button", class: "flat search-title", title: "Voir le résultat", onclick: open },
      el("strong", {}, t.title || "Tâche"),
      el("span", { class: "subtle" }, ` · ${t.kind === "job" ? "travail" : "tâche"} ${t.id} · ${STATES[t.state] || t.state || ""}`
        + `${t.at ? ` · ${ago(t.at)}` : ""} · ${shortPath(t.cwd)}`)),
    t.excerpt ? hitButton("Voir le résultat", open, excerpt(t)) : null);
}

export function mountSearchAll(root, api, ctx = {}) {
  const input = el("input", { type: "search", placeholder: "Chercher partout : conversations, fichiers, tâches",
    "aria-label": "Chercher partout", enterkeyhint: "search", autocomplete: "off" });
  const kinds = el("div", { class: "seg search-kinds", role: "group", "aria-label": "Type de résultats" });
  const strip = machineStrip();
  const note = el("p", { class: "subtle search-note", "aria-live": "polite" });
  const body = el("div", { class: "search-body" });
  root.append(el("div", { class: "search-all" },
    el("div", { class: "list-head" }, el("h2", {}, "Recherche"),
      el("a", { class: "flat back-link", href: "#/sessions" }, svgIcon("arrow-left", { size: 18 }), "Sessions")),
    el("form", { class: "search-form", onsubmit: (e) => { e.preventDefault(); run(); } }, input), kinds, strip.root, note, body));

  let seq = 0;
  let timer;
  let only = "";                 // type affiché (« » : tous)
  let answers = new Map();       // machine → { m, r }
  let sections = null;           // type → { node, list, slots }
  let pending = 0;

  const count = (r, key) => (key === "conversations"
    ? (r.conversations || []).reduce((n, c) => n + (c.hits?.length || 0), 0) : (r[key] || []).length);
  const total = (key) => [...answers.values()].reduce((n, a) => n + count(a.r, key), 0);

  function drawKinds() {
    const all = TYPES.reduce((n, [k]) => n + total(k), 0);
    kinds.replaceChildren(...[["", "Tout", all], ...TYPES.map(([k, label]) => [k, label, total(k)])]
      .map(([key, label, n]) => el("button", { type: "button", class: "small", "aria-pressed": String(only === key),
        onclick: () => { only = key; drawKinds(); show(); } }, answers.size ? `${label} (${n})` : label)));
  }

  function show() {
    if (!sections) return;
    for (const [key, s] of sections) s.node.hidden = (only && only !== key) || !total(key);
    const found = TYPES.some(([k]) => (!only || only === k) && total(k));
    empty.hidden = found || pending > 0;
  }

  const empty = el("div", { class: "search-empty" });

  function fill(m, r, query) {
    for (const [key, , ] of TYPES) {
      const s = sections.get(key);
      const slot = s.slots.get(m.id);
      if (!slot) continue;
      const hits = r[key] || [];
      if (!hits.length) { slot.hidden = true; continue; }
      const cards = key === "conversations" ? hits.map((c) => conversationCard(c, query, m.id))
        : key === "files" ? fileCards(hits, m.id)
          : hits.map((t) => taskCard(t, () => taskSheet(m, t, query)));
      slot.hidden = false;
      slot.replaceChildren(el("h4", { class: "search-machine" }, svgIcon(m.id ? "monitor" : "cloud", { size: 16 }), m.name),
        el("div", { class: "search-results" }, ...cards));
    }
  }

  function slotsFor(m) {
    for (const s of sections.values()) {
      if (s.slots.has(m.id)) continue;
      const slot = el("div", { class: "search-slot", hidden: true });
      s.slots.set(m.id, slot);
      s.node.append(slot);
    }
  }

  async function taskSheet(m, t, query) {
    const dlg = el("dialog", { class: "sheet wide", "aria-label": "Résultat de la tâche" });
    const log = el("pre", { class: "log", tabindex: "0", "aria-label": "Journal de la tâche" }, "Chargement…");
    const actions = el("div", { class: "sheet-actions" }, el("button", { type: "button", onclick: () => dlg.close() }, "Fermer"));
    dlg.append(el("h2", {}, t.title || "Tâche"),
      el("p", { class: "subtle" }, `${m.name} · ${STATES[t.state] || t.state || ""} · ${shortPath(t.cwd)}`), log, actions);
    dlg.addEventListener("close", () => dlg.remove());
    document.body.append(dlg);
    dlg.showModal();
    try {
      const r = await api.call("machines.search_task", { machine: m.id, kind: t.kind, id: t.id });
      log.textContent = r.lines?.length ? r.lines.join("\n") : "Pas de journal pour cette tâche.";
      log.scrollTop = log.scrollHeight;
      if (r.session_id) actions.prepend(el("button", { type: "button", class: "primary", onclick: () => {
        dlg.close();
        openResult({ session_id: r.session_id, cwd: r.cwd, title: r.title }, null, query, m.id);
      } }, "Ouvrir la conversation"));
    } catch (e) { log.textContent = e.message; }
  }

  async function run() {
    clearTimeout(timer);
    const query = input.value.trim();
    const mine = ++seq;
    history.replaceState(history.state, "", `#/recherche/${encodeURIComponent(query)}`);
    clear(body);
    strip.clear();
    note.textContent = "";
    answers = new Map();
    sections = null;
    drawKinds();
    if (query.length < MIN_QUERY) { body.append(emptyState("Tapez au moins deux lettres.")); return; }
    sections = new Map(TYPES.map(([key, label, ico]) => [key, { slots: new Map(),
      node: el("section", { class: "search-section", hidden: true, "aria-label": label },
        el("h3", {}, svgIcon(ico, { size: 18 }), label)) }]));
    pending = 0;
    empty.hidden = true;
    const wait = loading("Recherche en cours…");
    body.append(wait, ...[...sections.values()].map((s) => s.node), empty);
    const waiting = new Set();
    const partial = new Set();
    const errors = new Map();
    const settle = () => {
      pending = waiting.size;
      wait.hidden = !pending || answers.size > 0;
      const notes = [];
      if (pending) notes.push("Recherche en cours…");
      if (partial.size) notes.push(`Résultats partiels (${[...partial].join(", ")}) : précisez les mots.`);
      note.textContent = notes.join(" ");
      clear(empty);
      if (!pending) {
        if (errors.has("") && !answers.size) empty.append(errorState(errors.get(""), run));
        else empty.append(emptyState(partial.size ? "Rien trouvé dans ce qui a pu être parcouru."
          : "Rien trouvé. Chaque mot doit être dans le même message ou la même ligne."));
      }
      drawKinds();
      show();
    };
    await fanOut(api, (id) => api.call("machines.search", { query, machine: id }), (m, state, value) => {
      if (mine !== seq) return;
      slotsFor(m);
      if (state === "attente") { waiting.add(m.id); strip.set(m, state, "recherche…"); }
      else {
        waiting.delete(m.id);
        if (state === "ok") {
          answers.set(m.id, { m, r: value });
          const n = TYPES.reduce((sum, [k]) => sum + count(value, k), 0);
          if (Object.values(value.partial || {}).some(Boolean) || value.errors?.length) partial.add(m.name);
          strip.set(m, state, `${n} résultat${n > 1 ? "s" : ""}${value.old ? " · conversations seules (CCS ancien)" : ""}`);
          fill(m, value, query);
        } else {
          errors.set(m.id, value);
          strip.set(m, state, value);
        }
      }
      settle();
    }, () => mine === seq);
    if (mine === seq) settle();
  }
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, DEBOUNCE_MS); });

  const intro = () => emptyState("Tapez des mots : ils sont cherchés dans les conversations, les noms et le contenu des fichiers des projets, et les résultats des tâches, sur toutes vos machines. Les fichiers sensibles (.env, clés, jetons) ne sont jamais lus.");
  const start = (sub) => {
    input.value = sub ? decodeURIComponent(sub) : "";
    if (input.value) run(); else { drawKinds(); body.append(intro()); }
  };
  start(ctx.sub);
  input.focus();
  return {
    cleanup: () => { clearTimeout(timer); seq++; },
    route: (sub) => {
      const q = sub ? decodeURIComponent(sub) : "";
      if (q !== input.value.trim()) { clear(body); strip.clear(); start(sub); }
    },
  };
}
