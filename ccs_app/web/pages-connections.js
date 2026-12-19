// Tableau des connexions (phase 104) : machines × fournisseurs (Claude, Codex, clés), tel que la
// dernière synchronisation l'a vu (`connections.board`, toutes les 3 min), avec les alertes
// (connexion morte, expiration proche, machine injoignable). Réservé au super-administrateur.
import { ago, clear, el } from "./dom.js";

const STATES = {
  ok: ["ok", "connecté"], dead: ["error", "morte"], absent: ["off", "absent"], unreachable: ["off", "injoignable"],
};

function dot(state, detail) {
  const [kind, label] = STATES[state] || ["off", state || "?"];
  return el("span", { class: `conn-state ${kind}` }, el("span", { class: "conn-dot", "aria-hidden": "true" }),
    el("span", {}, label), detail ? el("span", { class: "subtle" }, detail) : null);
}

function days(ts) {
  if (!ts) return "";
  const d = Math.round((ts * 1000 - Date.now()) / 86400000);
  return d < 0 ? "expirée" : d === 0 ? "expire aujourd'hui" : `expire dans ${d} j`;
}

// onData(board) : appelé à chaque relevé (tuile de synthèse de l'accueil ; null = pas encore de relevé).
export function connectionsCard(api, allowed, onData) {
  const node = el("section", { class: "home-block conn-board", hidden: true, "aria-label": "Connexions des machines" });
  const heading = (extra) => el("div", { class: "home-head" },
    el("div", {}, el("h2", {}, "Machines et connexions"),
      el("p", { class: "subtle" }, "Comptes Claude, Codex et clés présents sur chaque machine.")), extra);

  async function reload() {
    if (!(await allowed)) return;
    let res;
    try { res = await api.call("connections.board"); } catch { return; }
    const b = res.board;
    node.hidden = false;
    onData?.(b || null);
    if (!b) {
      clear(node).append(heading(null), el("div", { class: "card" },
        el("p", { class: "subtle" }, "Pas encore de relevé : il arrive avec la prochaine synchronisation des machines (3 min au plus).")));
      return;
    }
    const keys = b.providers || [];
    const head = el("tr", {}, el("th", { scope: "col" }, "Machine"), el("th", { scope: "col" }, "Claude"),
      el("th", { scope: "col" }, "Codex"), ...keys.map((k) => el("th", { scope: "col" }, `Clé ${k}`)));
    const rows = (b.machines || []).map((m) => el("tr", {},
      el("th", { scope: "row" }, m.id),
      el("td", {}, dot(m.claude.state, [m.claude.account, days(m.claude.expires)].filter(Boolean).join(" · "))),
      el("td", {}, dot(m.codex.state, m.codex.state === "ok" && m.codex.refreshed ? `renouvelée ${ago(m.codex.refreshed)}` : "")),
      ...keys.map((k) => el("td", {}, dot(m.keys?.[k] ? "ok" : "absent")))));
    for (const u of b.unreachable || []) {
      rows.push(el("tr", { class: "conn-away" }, el("th", { scope: "row" }, u.id),
        el("td", { colspan: String(2 + keys.length) }, dot("unreachable", u.why))));
    }
    const alerts = (b.alerts || []).map((a) => el("li", { class: `conn-alert ${a.level}` }, a.text));
    clear(node).append(heading(el("span", { class: "subtle" }, `relevé ${ago(b.at)}`)), el("div", { class: "card stack" },
      alerts.length ? el("ul", { class: "conn-alerts", role: "status" }, ...alerts)
        : el("p", { class: "conn-fine" }, "Toutes les connexions sont en ordre."),
      el("div", { class: "conn-scroll" }, el("table", { class: "conn-table" }, el("thead", {}, head), el("tbody", {}, ...rows)))));
  }

  return { node, reload };
}
