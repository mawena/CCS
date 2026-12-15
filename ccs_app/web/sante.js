// Santé du parc (`ccs sante`) : disque, RAM, réseau maillé, machines de calcul, Modal, gh.
// Lecture seule : « sante.run » ; la commande qui corrige est montrée, jamais lancée d'ici.
import { clear, el, errorState, loading } from "./dom.js";
import { icon } from "./reseau.js";

export const STATUTS = {
  ok: { label: "Bon", icon: "ok" },
  avertissement: { label: "À regarder", icon: "warning" },
  erreur: { label: "Problème", icon: "error" },
};

// Phrase de bilan : « Tout va bien. » ou « 2 points à regarder. »
export function bilan(checks) {
  const n = checks.filter((c) => c.statut !== "ok").length;
  if (!n) return "Tout va bien.";
  return `${n} point${n > 1 ? "s" : ""} à regarder.`;
}

export function row(c) {
  const st = STATUTS[c.statut] || STATUTS.avertissement;
  return el("li", { class: `sante-row sante-${c.statut}` },
    el("span", { class: "sante-ico", "aria-hidden": "true" }, icon(st.icon, 18)),
    el("div", { class: "sante-body" },
      el("div", { class: "sante-nom" }, c.nom, el("span", { class: "visually-hidden" }, ` : ${st.label}`)),
      el("div", { class: "subtle" }, c.detail),
      c.commande ? el("code", { class: "sante-cmd" }, c.commande) : null));
}

export function mountSante(root, api) {
  const body = el("div", { class: "sante" });
  const refresh = el("button", { type: "button", class: "small", onclick: () => load() }, "Actualiser");
  root.append(el("div", { class: "page-head" }, el("h2", {}, "Santé du parc"), refresh), body);
  let token = 0;
  let gone = false;

  async function load() {
    const mine = ++token;
    refresh.disabled = true;
    clear(body).append(loading("Vérification du parc…"));
    let res;
    try { res = await api.call("sante.run", {}); } catch (e) {
      if (gone || mine !== token) return;
      refresh.disabled = false;
      clear(body).append(errorState(e?.message || "Vérification impossible.", () => load()));
      return;
    }
    if (gone || mine !== token) return;
    refresh.disabled = false;
    const checks = res?.checks || [];
    const bad = checks.some((c) => c.statut !== "ok");
    clear(body).append(
      el("p", { class: `sante-bilan ${bad ? "bad" : "good"}`, role: "status" }, bilan(checks)),
      el("ul", { class: "card sante-list" }, ...checks.map(row)));
  }

  load();
  return () => { gone = true; token++; };
}
