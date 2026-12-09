// Indicateur du quota dans la barre du haut, à droite de « Déconnexion » : % de la session 5 h et
// de la semaine du compte actif, chacun avec un anneau de progression coloré selon son niveau (comme
// l'indicateur de la version bureau), et le nombre de travaux distants en cours.
// Un seul appel léger (« quota.brief » lit l'état du démon) par minute, seulement page visible.
// Un toucher ouvre le tableau de bord du quota.
import { clear, el } from "./dom.js";
import { level, threshold } from "./quota.js";
import { svgIcon } from "./icons.js";

export const PERIOD = 60000;

// Ce que montre l'indicateur : texte large, texte réduit (téléphone), niveau, info-bulle.
export function badgeParts(brief, limit = 80) {
  const s = brief?.session ? Math.round(brief.session.percent) : null;
  const w = brief?.week ? Math.round(brief.week.percent) : null;
  const jobs = Number(brief?.jobs) || 0;
  const known = [s, w].filter((v) => v !== null);
  if (!known.length && !jobs) return null;
  const top = known.length ? Math.max(...known) : null;
  const full = [s !== null ? `5 h ${s} %` : "", w !== null ? `sem. ${w} %` : ""].filter(Boolean).join(" · ");
  // « réinitialisation dans 2 h 14 » → « dans 2 h 14 » : la reprise, en court, sous chaque jauge.
  const when = (g) => String(g?.reset || "").replace(/^réinitialisation\s*/, "").replace(/^réinitialisé$/, "maintenant");
  const tip = [s !== null ? `Session 5 h : ${s} %${brief.session.reset ? ` · ${brief.session.reset}` : ""}` : "",
    w !== null ? `Semaine (${brief.week.label}) : ${w} %${brief.week.reset ? ` · ${brief.week.reset}` : ""}` : "",
    jobs ? `${jobs} travail(s) distant(s) en cours` : "", brief?.account ? `Compte : ${brief.account}` : ""].filter(Boolean).join("\n");
  const rings = [s !== null ? { label: "5 h", name: "Session 5 h", percent: s, reset: when(brief.session) } : null,
    w !== null ? { label: "Sem.", name: "Semaine", percent: w, reset: when(brief.week) } : null]
    .filter(Boolean).map((r) => ({ ...r, level: level(r.percent, limit), top: r.percent === top }));
  // Sur téléphone, un seul anneau (le plus haut) reste visible.
  const first = rings.find((r) => r.top);
  rings.forEach((r) => { r.top = r === first; });
  return { full, short: top !== null ? `${top} %` : "", jobs, level: top !== null ? level(top, limit) : "ok", tip, rings };
}

export class QuotaBadge {
  constructor(api) {
    this.api = api;
    this.timer = null;
    this.onVisible = () => { if (!document.hidden) this.refresh(); };
  }

  node() {
    let a = document.getElementById("quota-badge");
    if (!a) {
      a = el("a", { id: "quota-badge", class: "quota-badge", href: "#/quota", hidden: true });
      document.getElementById("logout")?.after(a);
    }
    return a;
  }

  start() {
    this.on = true;
    this.refresh();
    this.timer = setInterval(() => { if (!document.hidden) this.refresh(); }, PERIOD);
    document.addEventListener("visibilitychange", this.onVisible);
    return this;
  }

  stop() {
    this.on = false;
    clearInterval(this.timer);
    this.timer = null;
    document.removeEventListener("visibilitychange", this.onVisible);
    const a = document.getElementById("quota-badge");
    if (a) a.hidden = true;
  }

  async refresh() {
    if (this.busy) return;
    this.busy = true;
    let b = null;
    try { b = await this.api.call("quota.brief", {}); } catch { b = null; } finally { this.busy = false; }
    if (!this.on) return;                     // arrêté pendant l'appel
    this.show(b);
  }

  show(brief) {
    const a = this.node();
    const p = badgeParts(brief, threshold());
    a.hidden = !p;
    if (!p) return;
    a.className = `quota-badge ${p.level}`;
    a.title = p.tip;
    a.setAttribute("aria-label", `Quota : ${p.tip.replaceAll("\n", ", ")}. Ouvrir le tableau de bord.`);
    clear(a).append(
      ...p.rings.map((r) => {
        const v = Math.max(0, Math.min(100, r.percent));
        return el("span", { class: `qb-item ${r.level}${r.top ? " top" : ""}`, role: "meter", "aria-valuemin": "0",
          "aria-valuemax": "100", "aria-valuenow": String(v), "aria-label": `${r.name} : ${r.percent} %` },
          el("span", { class: "qb-ring", style: `--p:${v}`, "aria-hidden": "true" }),
          el("span", { class: "qb-text" }, el("span", { class: "qb-label" }, `${r.label} `),
            r.reset ? el("span", { class: "qb-reset" }, r.reset) : ""),
          el("span", { class: "qb-val" }, `${r.percent} %`));
      }),
      p.jobs ? el("span", { class: "qb-jobs", title: `${p.jobs} travail(s) distant(s) en cours` },
        svgIcon("arrow-up-down", { size: 14 }), ` ${p.jobs}`) : "");
  }
}
