// Écran « Recherche » (#/recherche/<texte>) : cherche dans le texte de toutes les conversations
// (méthode `conversations.search_all`, bornée en temps et en nombre côté serveur). Un résultat par
// conversation, avec jusqu'à trois extraits surlignés ; un clic ouvre la conversation dans
// Sessions et ramène au message trouvé (passage par sessionStorage « ccs-reprendre »).
import { ago, clear, el, emptyState, errorState, loading } from "./dom.js";
import { shortPath } from "./pages-util.js";
import { svgIcon } from "./icons.js";

export const HANDOFF = "ccs-reprendre";
const DEBOUNCE_MS = 400;
const MIN_QUERY = 2;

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
export function handoff(result, hit, query) {
  return { session_id: result.session_id, cwd: result.cwd, title: result.title, path: result.path,
    msg_id: hit?.msg_id || "", query };
}

export function openResult(result, hit, query) {
  sessionStorage.setItem(HANDOFF, JSON.stringify(handoff(result, hit, query)));
  location.hash = "#/sessions/reprendre";
}

function resultCard(r, query) {
  return el("div", { class: "card search-result" },
    el("button", { type: "button", class: "flat search-title", onclick: () => openResult(r, r.hits[0], query) },
      el("strong", {}, r.title || "Sans titre"),
      el("span", { class: "subtle" }, ` · ${shortPath(r.cwd)} · ${ago(r.updated_at)}`)),
    ...r.hits.map((h) => el("button", { type: "button", class: "flat search-hit", title: "Ouvrir à ce message",
      onclick: () => openResult(r, h, query) },
      el("span", { class: "search-role subtle" }, h.role === "user" ? "Vous" : "Claude"),
      el("span", { class: "search-excerpt" }, highlight(h.excerpt || "", h.marks)))));
}

export function mountSearchAll(root, api, ctx = {}) {
  const input = el("input", { type: "search", placeholder: "Chercher dans le texte de toutes les conversations",
    "aria-label": "Chercher dans toutes les conversations", enterkeyhint: "search", autocomplete: "off" });
  const note = el("p", { class: "subtle search-note", "aria-live": "polite" });
  const body = el("div", { class: "search-results" });
  root.append(el("div", { class: "view search-all" },
    el("div", { class: "list-head" }, el("h2", {}, "Recherche"),
      el("a", { class: "flat back-link", href: "#/sessions" }, svgIcon("arrow-left", { size: 18 }), "Sessions")),
    el("form", { class: "search-form", onsubmit: (e) => { e.preventDefault(); run(); } }, input), note, body));

  let seq = 0;
  let timer;
  async function run() {
    clearTimeout(timer);
    const query = input.value.trim();
    const mine = ++seq;
    history.replaceState(history.state, "", `#/recherche/${encodeURIComponent(query)}`);
    clear(body);
    note.textContent = "";
    if (query.length < MIN_QUERY) { body.append(emptyState("Tapez au moins deux lettres.")); return; }
    body.append(loading("Recherche dans les conversations…"));
    let r;
    try { r = await api.call("conversations.search_all", { query }); } catch (e) {
      if (mine !== seq) return;
      clear(body);
      body.append(errorState(e.message, run));
      return;
    }
    if (mine !== seq) return;
    clear(body);
    if (!r.results?.length) {
      body.append(emptyState(r.partial ? "Rien trouvé dans les conversations les plus récentes." : "Rien trouvé."));
    } else body.append(...r.results.map((x) => resultCard(x, query)));
    note.textContent = `${r.count} message${r.count > 1 ? "s" : ""} trouvé${r.count > 1 ? "s" : ""} dans ${r.scanned} conversation${r.scanned > 1 ? "s" : ""}`
      + (r.partial ? " · recherche arrêtée avant la fin (précisez les mots)" : "");
  }
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, DEBOUNCE_MS); });

  const start = (sub) => { input.value = sub ? decodeURIComponent(sub) : ""; if (input.value) run(); else body.append(emptyState("Tapez des mots : chacun doit être dans le même message.")); };
  start(ctx.sub);
  input.focus();
  return {
    cleanup: () => { clearTimeout(timer); seq++; },
    route: (sub) => { const q = sub ? decodeURIComponent(sub) : ""; if (q !== input.value.trim()) { clear(body); start(sub); } },
  };
}
