// Écran « Journal » (#/journal) : bascules de comptes, synchronisations, commandes root, accès au
// coffre et tâches déléguées, avec leur résultat (`machines.journal`, une demande par machine).
// Filtres par type, machine et date ; aucun secret (masqués à l'écriture par le serveur).
import { clear, el, emptyState, errorState, loading } from "./dom.js";
import { fanOut, machineStrip } from "./fanout.js";
import { svgIcon } from "./icons.js";

export const TYPES = { compte: ["Bascule de compte", "refresh"], synchro: ["Synchronisation", "arrow-right-left"],
  root: ["Commande root", "shield"], coffre: ["Coffre", "lock"], tache: ["Tâche déléguée", "list-checks"] };
const LIMIT = 300;

// Couleur réservée aux états : échec ou refus en rouge, attente en ambre, le reste neutre.
export function tone(result = "") {
  if (/^(échec|refusé)/.test(result)) return "bad";
  if (/^(en attente|arrêté|annulée)/.test(result)) return "wait";
  return "";
}

const dayName = (at) => new Date(at * 1000).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const hour = (at) => new Date(at * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });

// Jour « AAAA-MM-JJ » (heure de l'appareil) → secondes ; `next` : début du lendemain.
export function dayStart(value, next = false) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || "");
  if (!m) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]) + (next ? 1 : 0)).getTime() / 1000;
}

function row(e) {
  const [label, ico] = TYPES[e.type] || [e.type, "dot"];
  return el("li", { class: "journal-row" },
    el("time", { class: "journal-time", datetime: new Date(e.at * 1000).toISOString() }, hour(e.at)),
    el("span", { class: "journal-type" }, svgIcon(ico, { size: 16 }), label),
    el("span", { class: "journal-what" },
      el("span", {}, [e.action, e.name].filter(Boolean).join(" · ")),
      e.command ? el("code", {}, e.command) : null,
      e.detail ? el("span", { class: "subtle" }, e.detail) : null),
    el("span", { class: "journal-result" }, e.result ? el("span", { class: `journal-state ${tone(e.result)}` }, e.result) : null),
    el("span", { class: "journal-machine subtle" }, e.machine));
}

export function mountJournal(root, api) {
  const type = el("select", { "aria-label": "Type d'action", onchange: () => load() },
    el("option", { value: "" }, "Tous les types"),
    ...Object.entries(TYPES).map(([k, [label]]) => el("option", { value: k }, label)));
  const machine = el("select", { "aria-label": "Machine", onchange: () => draw() }, el("option", { value: "" }, "Toutes les machines"));
  const from = el("input", { type: "date", onchange: () => load() });
  const to = el("input", { type: "date", onchange: () => load() });
  const reset = el("button", { type: "button", class: "small flat", onclick: () => {
    type.value = machine.value = from.value = to.value = "";
    load();
  } }, "Effacer les filtres");
  const strip = machineStrip();
  const body = el("div", { class: "journal-body" });
  root.append(el("div", { class: "journal" },
    el("div", { class: "page-head" }, el("h2", {}, "Journal"),
      el("button", { type: "button", class: "small", onclick: () => load() }, svgIcon("refresh", { size: 16 }), "Actualiser")),
    el("div", { class: "journal-filters" }, el("label", {}, "Type", type), el("label", {}, "Machine", machine),
      el("label", {}, "Du", from), el("label", {}, "Au", to), reset),
    strip.root, body));

  let seq = 0;
  let entries = new Map();   // machine interrogée → entrées
  let pending = 0;
  let failure = "";

  function all() {
    return [...entries.values()].flat().sort((a, b) => b.at - a.at);
  }

  function drawMachines() {
    const chosen = machine.value;
    const names = [...new Set([...all().map((e) => e.machine), chosen].filter(Boolean))].sort();
    machine.replaceChildren(el("option", { value: "" }, "Toutes les machines"),
      ...names.map((n) => el("option", { value: n }, n)));
    machine.value = chosen;
  }

  function draw() {
    clear(body);
    drawMachines();
    const shown = all().filter((e) => !machine.value || e.machine === machine.value).slice(0, LIMIT);
    if (!shown.length) {
      if (pending) body.append(loading("Lecture du journal…"));
      else if (failure && !entries.size) body.append(errorState(failure, load));
      else body.append(emptyState(type.value || machine.value || from.value || to.value
        ? "Aucune action avec ces filtres."
        : "Rien au journal pour l'instant. Les bascules de compte, synchronisations, commandes root, accès au coffre et tâches déléguées apparaîtront ici."));
      return;
    }
    let day = "";
    let list;
    for (const e of shown) {
      const d = dayName(e.at);
      if (d !== day) {
        day = d;
        list = el("ul", { class: "journal-list" });
        body.append(el("h3", { class: "journal-day" }, d), list);
      }
      list.append(row(e));
    }
  }

  async function load() {
    const mine = ++seq;
    entries = new Map();
    failure = "";
    pending = 0;
    strip.clear();
    const params = { limit: LIMIT };
    if (type.value) params.type = type.value;
    if (dayStart(from.value) !== null) params.since = dayStart(from.value);
    if (dayStart(to.value, true) !== null) params.until = dayStart(to.value, true);
    draw();
    const waiting = new Set();
    await fanOut(api, (id) => api.call("machines.journal", { ...params, machine: id }), (m, state, value) => {
      if (mine !== seq) return;
      if (state === "attente") { waiting.add(m.id); strip.set(m, state, "lecture…"); }
      else {
        waiting.delete(m.id);
        if (state === "ok") {
          const found = (value.entries || []).filter((e) => Number.isFinite(e.at));
          entries.set(m.id, found);
          strip.set(m, state, `${found.length} action${found.length > 1 ? "s" : ""}`);
        } else {
          if (!m.id) failure = value;
          strip.set(m, state, value);
        }
      }
      pending = waiting.size;
      draw();
    }, () => mine === seq);
  }

  load();
  return () => { seq++; };
}
