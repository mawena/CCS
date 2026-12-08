// Analyse : dépenses par projet et par jour (méthode du pont `costs.by_project_day`).
// Barres empilées en SVG fait main, une couleur par projet, bascule abonnement / API.
import { el } from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";
const COLORS = ["#6366f1", "#f59e0b", "#10b981", "#ec4899", "#06b6d4", "#ef4444"];
const OTHER = "#9a9996";           // « Autres » : au-delà des six projets les plus chers
const SIDES = [["subscription", "Abonnement (équiv. API)"], ["api", "API"]];

export function dollars(v) {
  const n = Number(v) || 0;
  const digits = n > 0 && n < 0.01 ? 4 : 2;
  return `${n.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits })} $`;
}

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  node.append(...children);
  return node;
}

function shortDate(iso) {
  const [, m, d] = iso.split("-");
  return `${Number(d)}/${Number(m)}`;
}

// Projets de la part choisie, du plus cher au moins cher ; au-delà de six : « Autres ».
export function series(report, side) {
  const part = report[side] || {};
  const spent = part.by_project || {};
  const names = (report.projects || []).filter((p) => spent[p] > 0);
  const shown = names.length > COLORS.length ? names.slice(0, COLORS.length - 1) : names;
  const color = new Map(shown.map((p, i) => [p, COLORS[i]]));
  const rest = names.filter((p) => !color.has(p));
  const keys = [...shown, ...(rest.length ? ["Autres"] : [])];
  if (rest.length) color.set("Autres", OTHER);
  const days = (report.dates || []).map((date) => {
    const per = (part.by_day || {})[date] || {};
    const values = new Map(keys.map((k) => [k, 0]));
    for (const [p, v] of Object.entries(per)) {
      const k = color.has(p) ? p : "Autres";
      if (values.has(k)) values.set(k, values.get(k) + v);
    }
    return { date, values, total: [...values.values()].reduce((a, b) => a + b, 0) };
  });
  return { keys, color, days };
}

function chart({ keys, color, days }) {
  const W = 640, H = 220, top = 18, bottom = 22, left = 4;
  const peak = Math.max(...days.map((d) => d.total), 0);
  const slot = (W - left) / Math.max(days.length, 1);
  const bar = Math.max(1, Math.min(36, slot * 0.72));
  const scale = peak > 0 ? (H - top - bottom) / peak : 0;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "costs-svg", role: "img",
    "aria-label": `Dépenses par jour, maximum ${dollars(peak)}` });
  root.append(svg("line", { x1: 0, x2: W, y1: H - bottom, y2: H - bottom, class: "costs-axis" }));
  if (peak > 0) {
    root.append(svg("line", { x1: 0, x2: W, y1: top, y2: top, class: "costs-grid" }),
      svg("text", { x: W - 2, y: top - 5, "text-anchor": "end", class: "costs-label" }, dollars(peak)));
  }
  const step = Math.ceil(days.length / 8);       // au plus huit dates sous l'axe
  days.forEach((d, i) => {
    const x = left + i * slot + (slot - bar) / 2;
    let y = H - bottom;
    const g = svg("g", {}, svg("title", {}, [`${d.date} : ${dollars(d.total)}`,
      ...keys.filter((k) => d.values.get(k) > 0).map((k) => `${k} : ${dollars(d.values.get(k))}`)].join("\n")));
    for (const k of keys) {
      const h = d.values.get(k) * scale;
      if (h <= 0) continue;
      y -= h;
      g.append(svg("rect", { x: x.toFixed(1), y: y.toFixed(1), width: bar.toFixed(1), height: Math.max(h, 0.5).toFixed(1),
        fill: color.get(k) }));
    }
    // zone transparente : l'infobulle répond sur toute la hauteur de la colonne
    g.append(svg("rect", { x: (left + i * slot).toFixed(1), y: 0, width: slot.toFixed(1), height: H - bottom, fill: "transparent" }));
    root.append(g);
    if (i % step === 0 || i === days.length - 1) {
      root.append(svg("text", { x: (x + bar / 2).toFixed(1), y: H - 6, "text-anchor": "middle", class: "costs-label" },
        shortDate(d.date)));
    }
  });
  return root;
}

// Carte complète ; `pending` : promesse de la réponse du pont (lancée avec analysis.report).
export function costsCard(pending) {
  let side = "subscription";
  let report = null;
  const seg = el("div", { class: "seg", role: "group", "aria-label": "Type de dépense" });
  const body = el("div", { class: "costs-body" }, el("div", { class: "subtle" }, "Calcul des coûts…"));
  const card = el("section", { class: "card flat costs-card" },
    el("div", { class: "costs-head" }, el("h2", {}, "Dépenses par projet et par jour"), seg), body);

  function draw() {
    seg.replaceChildren(...SIDES.map(([key, label]) => el("button", { class: "small", "aria-pressed": String(key === side),
      onclick: () => { side = key; draw(); } }, label)));
    if (!report) return;
    const part = report[side] || {};
    const s = series(report, side);
    const note = side === "subscription"
      ? "ce que l'abonnement aurait coûté au tarif de l'API"
      : "dépenses réelles des fournisseurs passés par le proxy";
    body.replaceChildren(
      el("div", { class: "costs-total" }, el("span", { class: "big-number" }, dollars(part.total)),
        el("span", { class: "subtle" }, ` ${note} · ${part.responses || 0} réponses`
          + (part.unknown ? " · certains tarifs inconnus (comptés 0 $)" : ""))),
      part.total > 0 ? chart(s) : el("div", { class: "subtle costs-empty" }, "Aucune dépense sur cette période."),
      el("div", { class: "costs-legend" }, ...s.keys.map((k) => {
        const sw = el("span", { class: "costs-swatch" });
        sw.style.background = s.color.get(k);
        const v = k === "Autres"
          ? Object.entries(part.by_project || {}).filter(([p]) => !s.color.has(p) || p === "Autres").reduce((a, [, x]) => a + x, 0)
          : (part.by_project || {})[k];
        return el("span", { class: "costs-key", title: k }, sw, el("span", { class: "costs-name" }, k),
          el("span", { class: "subtle" }, dollars(v)));
      })));
  }

  draw();
  pending.then((r) => { report = r; draw(); }, (e) => {
    body.replaceChildren(el("div", { class: "subtle" }, `Coûts indisponibles : ${e.message || e}`));
  });
  return card;
}
