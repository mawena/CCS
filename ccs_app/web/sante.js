// Santé du parc (`ccs sante`) : disque, RAM, réseau maillé, machines de calcul, Modal, gh.
// Lecture seule : « sante.run » ; la commande qui corrige est montrée, jamais lancée d'ici.
import { clear, el, errorState, loading, toast } from "./dom.js";
import { icon } from "./reseau.js";
import { moteurLocalSection } from "./moteur-local.js";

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

// Mémoire en lecture humaine (ko -> « 420 Mo », « 1,2 Go »).
export function memoire(ko) {
  const mo = ko / 1024;
  return mo < 1024 ? `${Math.round(mo)} Mo` : `${(mo / 1024).toFixed(1).replace(".", ",")} Go`;
}

export function age(s) {
  if (s >= 86400) return `${Math.floor(s / 86400)} j ${Math.floor((s % 86400) / 3600)} h`;
  if (s >= 3600) return `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;
  return `${Math.max(Math.floor(s / 60), 1)} min`;
}

// Ménage de la mémoire (`ccs menage`) : processus oubliés (serveurs de dev, Gradle, navigateurs de
// test…) avec « Arrêter » par ligne et « Tout arrêter ». Section cachée si le serveur ne connaît pas
// `menage.list` ou refuse (réservé au super-administrateur).
export function menageSection(api) {
  const body = el("div", { class: "menage-body" });
  const section = el("section", { class: "card section menage", hidden: true },
    el("div", { class: "page-head" }, el("h3", {}, "Ménage de la mémoire")), body);
  let gone = false;

  function render(res) {
    const items = res?.items || [];
    clear(body);
    if (!items.length) {
      body.append(el("p", { class: "menage-vide", role: "status" },
        `Rien ne traîne : ${memoire(res?.libre_ko || 0)} libres.`));
      return;
    }
    const all = el("button", { type: "button", class: "small danger", onclick: (e) => stop(null, e.currentTarget) },
      "Tout arrêter");
    body.append(
      el("div", { class: "menage-tete" },
        el("p", { class: "menage-bilan", role: "status" },
          `${items.length} processus oublié${items.length > 1 ? "s" : ""} : ${memoire(res.total_ko)} à rendre.`), all),
      el("ul", { class: "menage-list" }, ...items.map((p) => el("li", { class: "menage-row" },
        el("div", { class: "menage-info" },
          el("div", { class: "menage-nom" }, p.nom, el("span", { class: "subtle" }, ` · PID ${p.pid}`)),
          el("div", { class: "subtle" }, `${memoire(p.mem_ko)} · ${age(p.age_s)} · ${p.raison}`),
          el("code", { class: "sante-cmd" }, p.commande || "")),
        el("button", { type: "button", class: "small", "aria-label": `Arrêter ${p.nom} (PID ${p.pid})`,
          onclick: (e) => stop([p.pid], e.currentTarget) }, "Arrêter")))));
  }

  async function stop(pids, btn) {
    btn.disabled = true;
    try {
      const res = await api.call("menage.stop", pids ? { pids } : {});
      if (gone) return;
      const rendu = (res.arretes || []).reduce((n, r) => n + (r.mem_ko || 0), 0);
      toast(rendu ? `${memoire(rendu)} rendus.` : "Rien à arrêter.", { kind: "success" });
      render(res);
    } catch (e) {
      btn.disabled = false;
      toast(e?.message || "Arrêt impossible.", { kind: "error" });
    }
  }

  (async () => {
    try {
      const res = await api.call("menage.list", {});
      if (gone) return;
      render(res);
      section.hidden = false;
    } catch { /* serveur ancien ou droits insuffisants : section cachée */ }
  })();
  section.dispose = () => { gone = true; };
  return section;
}

export function mountSante(root, api) {
  const body = el("div", { class: "sante" });
  const refresh = el("button", { type: "button", class: "small", onclick: () => load() }, "Actualiser");
  root.append(el("div", { class: "page-head" }, el("h2", {}, "Santé du parc"), refresh), body);
  const menage = menageSection(api);
  root.append(menage);
  const local = moteurLocalSection(api);
  root.append(local);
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
  return () => { gone = true; token++; menage.dispose(); local.dispose(); };
}
