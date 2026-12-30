// Volet « Travaux » du chat : arbre en direct de la conversation et de ses sous-agents (ceux
// qu'ils lancent eux-mêmes en dessous), avec état, durée, nombre d'étapes et dernière étape.
// Données : `chat.works` (pont), relu toutes les REFRESH_MS tant que le volet est visible.
// Un clic sur un sous-agent ouvre sa vue (comme sa pastille).
import { clear, el, emptyState } from "./dom.js";
import { svgIcon } from "./icons.js";

export const REFRESH_MS = 2000;
const STATES = { running: "en cours", done: "terminé", failed: "échoué", stopped: "arrêté" };
const MARKS = { running: null, done: "check", failed: "x", stopped: "square" };
const CHAT_STATES = { busy: "travaille", idle: "au repos", starting: "démarre", stopped: "arrêtée", suspended: "en veille", permission: "attend ton accord" };

export function duration(s) {
  if (s == null || !Number.isFinite(s)) return "";
  if (s < 60) return `${Math.max(0, Math.round(s))} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${String(Math.round(s % 60)).padStart(2, "0")}`;
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`;
}

// Nombre de sous-agents de l'arbre, et combien sont en cours.
export function count(nodes) {
  let all = 0, running = 0;
  const walk = (list) => { for (const n of list || []) { all += 1; if (n.state === "running") running += 1; walk(n.children); } };
  walk(nodes);
  return { all, running };
}

export class WorksPanel {
  constructor(holder, api, chatId, { open, visible }) {
    this.api = api;
    this.chatId = chatId;
    this.open = open;
    this.visible = visible;
    this.body = el("div", { class: "works-panel", role: "tree", "aria-label": "Travaux de la conversation" });
    holder.append(this.body);
    this.timer = null;
    this.refresh();
  }

  // Relit l'arbre ; se reprogramme tant que le volet reste visible.
  async refresh() {
    clearTimeout(this.timer);
    let data;
    try { data = await this.api.call("chat.works", { chat_id: this.chatId }); }
    catch (e) { this.render(null, e?.message || "Travaux indisponibles."); return; }
    this.render(data);
    if (this.visible()) this.timer = setTimeout(() => this.refresh(), REFRESH_MS);
  }

  render(data, error) {
    clear(this.body);
    if (!data) { this.body.append(emptyState(error)); return; }
    const { all, running } = count(data.agents);
    const engine = { codex: "Codex", direct: "IA locale" }[data.engine] || "Claude";
    const facts = [CHAT_STATES[data.state] || data.state, data.model || engine];
    if (data.cost_usd) facts.push(`${data.cost_usd.toFixed(2)} $ depuis l'ouverture`);
    facts.push(all ? `${all} sous-agent${all > 1 ? "s" : ""}${running ? `, ${running} en cours` : ""}` : "aucun sous-agent");
    this.body.append(el("div", { class: "works-root", role: "treeitem", "aria-expanded": "true" },
      el("span", { class: `works-mark ${data.state === "busy" ? "run" : ""}` }, data.state === "busy" ? el("span", { class: "spinner" }) : svgIcon("message", { size: 14 })),
      el("div", { class: "works-main" }, el("strong", {}, `Conversation · ${engine}`), el("span", { class: "subtle" }, facts.join(" · ")))));
    if (!all) {
      this.body.append(emptyState("Les sous-agents lancés par la conversation apparaîtront ici, en arbre, avec leur état, leur durée et leurs étapes."));
      return;
    }
    const list = el("div", { class: "works-children", role: "group" });
    for (const n of data.agents) list.append(this.node(n, 1));
    this.body.append(list);
  }

  node(n, depth) {
    const state = STATES[n.state] || n.state;
    const facts = [state, duration(n.duration), n.steps ? `${n.steps} étape${n.steps > 1 ? "s" : ""}` : "", n.background ? "de fond" : ""].filter(Boolean);
    const mark = MARKS[n.state] ? svgIcon(MARKS[n.state], { size: 14 }) : el("span", { class: "spinner" });
    const row = el("button", { type: "button", class: `works-node ${n.state}`, role: "treeitem", "aria-level": String(depth),
      title: n.summary || n.name, onclick: () => this.open(n.id) },
      el("span", { class: "works-mark" }, mark),
      el("div", { class: "works-main" },
        el("span", { class: "works-name" }, n.name, n.type && n.type !== "general-purpose" ? el("span", { class: "subtle works-type" }, ` ${n.type}`) : null),
        el("span", { class: "subtle" }, facts.join(" · ")),
        n.state === "running" && n.last ? el("span", { class: "works-last" }, n.last) : null));
    if (!n.children?.length) return row;
    const kids = el("div", { class: "works-children", role: "group" });
    for (const c of n.children) kids.append(this.node(c, depth + 1));
    return el("div", { class: "works-branch" }, row, kids);
  }

  stop() { clearTimeout(this.timer); }
}
