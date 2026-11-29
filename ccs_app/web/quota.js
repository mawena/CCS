// Tableau de bord du quota : jauges du compte actif (session 5 h, semaine), alerte avant la limite,
// usage par jour (graphique SVG) et par projet. Lecture seule : « quota.brief » et « analysis.report ».
import { choiceSheet, clear, el, emptyState, errorState, loading } from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";
export const THRESHOLDS = [60, 70, 80, 90];
const KEY = "ccs.quota.seuil";
const PERIODS = [[7, "7 jours"], [30, "30 jours"]];

export function threshold() {
  const v = Number(localStorage.getItem(KEY));
  return THRESHOLDS.includes(v) ? v : 80;
}

// Niveau d'un pourcentage : « danger » à la limite d'alerte choisie (ou 90 %), « warn » 10 points avant.
export function level(pct, limit = 80) {
  const p = Number(pct) || 0;
  if (p >= Math.min(limit, 90)) return "danger";
  if (p >= Math.min(limit, 90) - 10) return "warn";
  return "ok";
}

// Texte d'alerte quand la session ou la semaine atteint le seuil ; "" sinon.
export function alertText(brief, limit = 80) {
  const parts = [];
  if (brief?.session && brief.session.percent >= limit) parts.push(`session à ${Math.round(brief.session.percent)} %`);
  if (brief?.week && brief.week.percent >= limit) parts.push(`semaine (${brief.week.label}) à ${Math.round(brief.week.percent)} %`);
  return parts.length ? `Limite proche : ${parts.join(", ")}.` : "";
}

// Les `days` derniers jours (heure locale), du plus ancien au plus récent : [["AAAA-MM-JJ", valeur]…].
export function dailySeries(byDay = {}, days = 7, now = new Date()) {
  const out = [];
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    out.push([key, Number(byDay[key]) || 0]);
  }
  return out;
}

function fmt(n) {
  if (n >= 1e9) return `${(n / 1e9).toFixed(1)} G`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)} M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(0)} k`;
  return String(Math.round(n));
}

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  node.append(...children);
  return node;
}

// Graphique en barres, un jour par barre ; le jour le plus chargé en couleur vive.
export function dayChart(series) {
  const W = 300, H = 100, gap = 2;
  const peak = Math.max(1, ...series.map(([, v]) => v));
  const w = (W - gap * (series.length - 1)) / series.length;
  const bars = series.map(([day, v], i) => {
    const h = v ? Math.max(1, (H * v) / peak) : 0;
    return svg("rect", { x: (i * (w + gap)).toFixed(1), y: (H - h).toFixed(1), width: w.toFixed(1), height: h.toFixed(1),
      rx: 1.5, class: v === peak && v > 0 ? "qbar peak" : "qbar" }, svg("title", {}, `${day} : ${fmt(v)}`));
  });
  const first = series[0]?.[0] || "", last = series[series.length - 1]?.[0] || "";
  return el("figure", { class: "quota-chart" },
    svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img",
      "aria-label": `Usage par jour du ${first} au ${last}` }, ...bars),
    el("figcaption", { class: "subtle quota-axis" }, el("span", {}, first.slice(5)), el("span", {}, last.slice(5))));
}

function gauge(g, limit) {
  const pct = Math.max(0, Math.min(100, Math.round(g.percent)));
  const lv = level(pct, limit);
  const bar = el("div", { class: `gauge-fill ${lv === "ok" ? "" : lv}` });
  bar.style.width = `${pct}%`;
  return el("div", { class: "gauge" },
    el("div", { class: "gauge-head" }, el("span", {}, g.label), el("strong", {}, `${pct} %`)),
    el("div", { class: "gauge-track", role: "progressbar", "aria-label": g.label, "aria-valuemin": "0",
      "aria-valuemax": "100", "aria-valuenow": String(pct), "aria-valuetext": `${pct} %` }, bar),
    g.reset ? el("div", { class: "subtle" }, g.reset) : null);
}

function bars(title, data, total) {
  const rows = Object.entries(data || {}).sort((a, b) => b[1] - a[1]).slice(0, 10);
  return el("section", { class: "card flat" }, el("h2", {}, title),
    ...rows.map(([name, v]) => {
      const fill = el("div", { class: "bar-fill" });
      fill.style.width = `${total ? (100 * v) / total : 0}%`;
      return el("div", { class: "bar" }, el("span", { class: "bar-name", title: name }, name),
        el("div", { class: "bar-track" }, fill), el("span", { class: "bar-value" }, fmt(v)));
    }));
}

export function mountQuota(root, api) {
  let days = 7;
  const now = el("div", { class: "quota-now" });
  const tabs = el("div", { class: "seg", role: "group", "aria-label": "Période" });
  const body = el("div", { class: "analysis" });
  root.append(el("div", { class: "page-head" }, el("h2", {}, "Quota")), now, tabs, body);
  let token = 0;

  async function loadBrief() {
    clear(now).append(loading("Lecture du quota…"));
    let b;
    try { b = await api.call("quota.brief", {}); } catch (e) {
      clear(now).append(errorState(e.message, loadBrief));
      return;
    }
    const limit = threshold();
    const alert = alertText(b, limit);
    const gauges = [b.session, b.week].filter(Boolean).map((g) => gauge(g, limit));
    const change = el("button", { class: "small flat", onclick: async () => {
      const v = await choiceSheet({ title: "Alerter à partir de", choices: THRESHOLDS.map((t) => ({ value: String(t), label: `${t} %`, primary: t === limit })) });
      if (v) { localStorage.setItem(KEY, v); loadBrief(); }
    } }, `Alerte à ${limit} %`);
    clear(now).append(
      alert ? el("div", { class: "card quota-alert", role: "alert" }, alert) : "",
      el("section", { class: "card" },
        el("div", { class: "gauge-head" }, el("strong", {}, b.account ? `Compte actif : ${b.account}` : "Aucun compte actif"), change),
        ...(gauges.length ? gauges : [el("div", { class: "subtle" }, "Pas encore de mesure du quota (démon arrêté ?).")]),
        b.status ? el("p", { class: `account-status ${b.status.kind}` }, b.status.text) : ""));
  }

  function drawTabs() {
    clear(tabs).append(...PERIODS.map(([d, label]) => el("button", { class: "small", "aria-pressed": String(d === days),
      onclick: () => { days = d; loadUsage(); } }, label)));
  }

  async function loadUsage() {
    const mine = ++token;
    drawTabs();
    clear(body).append(loading("Lecture des journaux…"));
    let r;
    try { r = await api.call("analysis.report", { days }); } catch (e) {
      if (mine === token) clear(body).append(errorState(e.message, loadUsage));
      return;
    }
    if (mine !== token) return;
    if (!r.responses) {
      clear(body).append(el("div", { class: "card analysis-empty" }, emptyState("Aucune activité sur cette période.")));
      return;
    }
    clear(body).append(
      el("section", { class: "card flat" }, el("h2", {}, "Par jour"), dayChart(dailySeries(r.by_day, days)),
        el("div", { class: "subtle" }, `${fmt(r.total)} jetons pondérés · ${r.responses} réponses`)),
      bars("Par projet", r.by_project, r.total));
  }

  loadBrief();
  loadUsage();
}
