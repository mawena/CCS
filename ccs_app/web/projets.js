// Page « Projets » : les dépôts git de ~/Work/{perso,pro,Mawena} d'un coup d'œil, et la release
// en un clic (`ccs release`). Super-admin seulement (« projets.* » est refusé aux autres).
// Une release tourne dans un processus détaché côté serveur : fermer le panneau ou la page ne
// l'arrête pas ; on la retrouve à la réouverture grâce à l'identifiant gardé dans localStorage.
import { clear, el, emptyState, errorState, loading, toast } from "./dom.js";
import { svgIcon } from "./icons.js";

const SUIVI = "ccs-release-en-cours";
const FILTRES = [
  ["tous", "Tous"],
  ["publier", "À publier"],
  ["modifies", "Non commités"],
  ["retard", "En retard"],
];
const DEPLOIEMENT = {
  deploye: ["Déployé", "done"],
  en_retard: ["En retard", "waiting"],
  sans_paquet: ["Sans paquet", ""],
};

// Les projets qui passent le filtre (pur, testable).
export function filtrer(projets, filtre, texte = "") {
  const t = texte.trim().toLowerCase();
  return projets.filter((p) => {
    if (t && !`${p.nom} ${p.phase} ${p.branche}`.toLowerCase().includes(t)) return false;
    if (filtre === "publier") return p.a_publier;
    if (filtre === "modifies") return p.modifies > 0 || p.non_pousses > 0;
    if (filtre === "retard") return p.deploiement === "en_retard";
    return true;
  });
}

const pill = (texte, kind = "", titre = "") =>
  el("span", { class: `pill ${kind}`, title: titre || null }, texte);

function badges(p) {
  const [texte, kind] = DEPLOIEMENT[p.deploiement] || DEPLOIEMENT.sans_paquet;
  return el("div", { class: "projets-badges" },
    p.a_publier ? pill("À publier", "waiting", "La section « Non publié » du CHANGELOG n'est pas vide.") : null,
    pill(texte, kind, p.version_installee ? `Paquet installé : ${p.version_installee}` : "Aucun paquet installé sur ce serveur"),
    p.modifies ? pill(`${p.modifies} modifié${p.modifies > 1 ? "s" : ""}`, "failed", "Fichiers modifiés non commités") : null,
    p.non_pousses ? pill(`${p.non_pousses} à pousser`, "waiting", "Commits non poussés") : null,
    p.recette || !p.a_publier ? null : pill("Sans recette", "", "Pas de .ccs/release.toml : git flow, CHANGELOG et release GitHub seulement"));
}

function ligne(p, publier) {
  const bouton = el("button", { type: "button", class: p.a_publier ? "small primary" : "small flat",
    onclick: () => publier(p), "aria-label": `Publier ${p.nom}` }, svgIcon("tag", { size: 14 }), " Publier");
  return el("tr", { class: "projets-ligne" },
    el("td", { class: "projets-nom", "data-label": "Projet" },
      el("strong", {}, p.nom), p.phase ? el("div", { class: "subtle projets-phase" }, p.phase) : null),
    el("td", { "data-label": "Branche" }, el("code", {}, p.branche || "?")),
    el("td", { "data-label": "Dernier tag" }, p.tag ? el("span", {}, p.tag, el("span", { class: "subtle" }, ` · ${p.date_tag}`)) : el("span", { class: "subtle" }, "aucun")),
    el("td", { class: "projets-etat", "data-label": "État" }, badges(p)),
    el("td", { class: "projets-action" }, bouton));
}

// -- panneau de publication ---------------------------------------------------------------------

function panneau(api, p, { onFini, reprise = null }) {
  const dlg = el("dialog", { class: "sheet projets-panneau", "aria-label": `Publier ${p.nom}` });
  const version = el("input", { type: "text", inputmode: "decimal", "aria-label": "Version", spellcheck: "false", class: "projets-version" });
  const etapes = el("ol", { class: "projets-etapes" });
  const infos = el("div", { class: "projets-infos", role: "status" });
  const journal = el("pre", { class: "projets-journal", tabindex: "0", "aria-label": "Journal de la release", hidden: true });
  const lancer = el("button", { type: "button", class: "primary" }, "Lancer la release");
  const fermer = el("button", { type: "button" }, "Fermer");
  let plan = null;
  let mort = false;
  let jeton = 0;

  const fin = () => { mort = true; if (dlg.open) dlg.close(); dlg.remove(); };
  fermer.addEventListener("click", fin);
  dlg.addEventListener("cancel", (e) => { e.preventDefault(); fin(); });

  function dessinerEtapes(liste, actif = -1, echec = false, tout = false) {
    clear(etapes).append(...liste.map((e, i) => {
      const etat = tout || i < actif ? "ok" : i === actif ? (echec ? "echec" : "cours") : "attente";
      const ico = { ok: "circle-check", echec: "circle-x", cours: "circle-play", attente: "circle-dot" }[etat];
      return el("li", { class: `projets-etape ${etat}` }, svgIcon(ico, { size: 16 }), el("span", {}, e.titre));
    }));
  }

  async function charger() {
    const mien = ++jeton;
    lancer.disabled = true;
    clear(infos).append(loading("Plan à blanc…"));
    try {
      const r = await api.call("projets.release", { chemin: p.chemin, sec: true, version: version.value.trim() });
      if (mort || mien !== jeton) return;
      plan = r;
      if (!version.value.trim() || r.version) version.value = r.version || version.value;
      dessinerEtapes(r.etapes || []);
      const alertes = (r.journal || []).filter((l) => l.startsWith("Attention")).map((l) => l.replace(/^Attention : /, ""));
      clear(infos).append(...[
        r.erreur ? el("p", { class: "message", role: "alert" }, r.erreur) : null,
        ...alertes.map((a) => el("p", { class: "projets-alerte" }, svgIcon("triangle-alert", { size: 15 }), ` ${a}`)),
        !r.erreur && !alertes.length ? el("p", { class: "subtle" }, "Rien ne bloque : arbre propre, sur develop.") : null,
      ].filter(Boolean));
      lancer.disabled = !!r.erreur || !!alertes.length;
    } catch (e) {
      if (mort || mien !== jeton) return;
      clear(infos).append(errorState(e?.message || "Plan impossible.", charger));
    }
  }

  function suivre(id, depart = 0) {
    let offset = depart;
    let actif = -1;
    journal.hidden = false;
    lancer.hidden = true;
    version.disabled = true;
    localStorage.setItem(SUIVI, JSON.stringify({ id, chemin: p.chemin }));
    const liste = plan?.etapes || [];
    const tour = async () => {
      if (mort) return;
      let r;
      try { r = await api.call("projets.release", { id, offset }); } catch (e) {
        clear(infos).append(el("p", { class: "message", role: "alert" }, e?.message || "Suivi impossible."));
        return;
      }
      offset = r.offset;
      for (const l of r.lignes) {
        journal.append(document.createTextNode(l + "\n"));
        if (l.startsWith("== ")) actif += 1;
      }
      if (r.lignes.length) journal.scrollTop = journal.scrollHeight;
      if (liste.length) dessinerEtapes(liste, Math.min(actif, liste.length - 1), r.etat === "echec", r.etat === "fini");
      if (r.etat === "en cours") { setTimeout(tour, 1200); return; }
      localStorage.removeItem(SUIVI);
      clear(infos).append(r.etat === "fini"
        ? el("p", { class: "projets-ok", role: "status" }, svgIcon("circle-check", { size: 16 }), ` Release ${r.version} publiée.`)
        : el("p", { class: "message", role: "alert" }, r.erreur || "La release s'est arrêtée : voir le journal."));
      toast(r.etat === "fini" ? `${p.nom} ${r.version} publié.` : `Release de ${p.nom} arrêtée.`, { kind: r.etat === "fini" ? "success" : "error" });
      onFini();
    };
    tour();
  }

  lancer.addEventListener("click", async () => {
    lancer.disabled = true;
    try {
      const { id } = await api.call("projets.release", { chemin: p.chemin, version: version.value.trim() });
      suivre(id);
    } catch (e) {
      lancer.disabled = false;
      clear(infos).append(el("p", { class: "message", role: "alert" }, e?.message || "Lancement impossible."));
    }
  });
  version.addEventListener("change", charger);

  dlg.append(
    el("h2", {}, `Publier ${p.nom}`),
    el("p", { class: "subtle" }, `Dernier tag : ${p.tag || "aucun"}. Version proposée d'après le CHANGELOG, modifiable.`),
    el("label", { class: "projets-champ" }, el("span", {}, "Version"), version),
    infos, etapes, journal,
    el("div", { class: "sheet-actions" }, fermer, lancer));
  document.body.append(dlg);
  dlg.showModal();
  if (reprise) { plan = { etapes: [] }; version.value = ""; suivre(reprise, 0); } else charger();
  return dlg;
}

// -- page -----------------------------------------------------------------------------------------

export function mountProjets(root, api) {
  let donnees = [];
  let filtre = "tous";
  let texte = "";
  let mort = false;
  const corps = el("div", { class: "projets-corps" });
  const compte = el("span", { class: "subtle", role: "status" });
  const recherche = el("input", { type: "search", placeholder: "Chercher un projet", "aria-label": "Chercher un projet", class: "projets-recherche",
    oninput: (e) => { texte = e.target.value; dessiner(); } });
  const actualiser = el("button", { type: "button", class: "small", onclick: () => charger(true) }, "Actualiser");
  const onglets = el("div", { class: "projets-filtres", role: "group", "aria-label": "Filtres" });

  function dessinerFiltres() {
    clear(onglets).append(...FILTRES.map(([cle, nom]) => {
      const n = cle === "tous" ? donnees.length : filtrer(donnees, cle).length;
      return el("button", { type: "button", class: `small flat${filtre === cle ? " actif" : ""}`, "aria-pressed": String(filtre === cle),
        onclick: () => { filtre = cle; dessinerFiltres(); dessiner(); } }, `${nom} `, el("span", { class: "projets-n" }, String(n)));
    }));
  }

  function publier(p) { panneau(api, p, { onFini: () => charger(true) }); }

  function dessiner() {
    const vus = filtrer(donnees, filtre, texte);
    compte.textContent = `${vus.length} projet${vus.length > 1 ? "s" : ""}`;
    if (!vus.length) {
      clear(corps).append(emptyState(donnees.length ? "Aucun projet ne correspond à ce filtre."
        : "Aucun dépôt git trouvé dans ~/Work/perso, ~/Work/pro ni ~/Work/Mawena.",
      donnees.length ? el("button", { type: "button", class: "small", onclick: () => { filtre = "tous"; texte = ""; recherche.value = ""; dessinerFiltres(); dessiner(); } }, "Tout afficher") : null));
      return;
    }
    clear(corps).append(el("table", { class: "projets-table" },
      el("thead", {}, el("tr", {}, ...["Projet", "Branche", "Dernier tag", "État", ""].map((t) => el("th", { scope: "col" }, t)))),
      el("tbody", {}, ...vus.map((p) => ligne(p, publier)))));
  }

  async function charger(force = false) {
    actualiser.disabled = true;
    if (!donnees.length) clear(corps).append(loading("Lecture des dépôts…"));
    try {
      const r = await api.call("projets.list", { refresh: force });
      if (mort) return;
      donnees = r.projets || [];
      dessinerFiltres();
      dessiner();
    } catch (e) {
      if (mort) return;
      const refus = /refus/i.test(e?.message || "") || e?.code === "refuse";
      clear(corps).append(refus ? emptyState("Cette page est réservée au super-admin.")
        : errorState(e?.message || "Lecture impossible.", () => charger(true)));
    } finally {
      actualiser.disabled = false;
    }
  }

  root.append(el("div", { class: "projets" },
    el("div", { class: "page-head" }, el("h2", {}, "Projets"), compte, actualiser),
    el("div", { class: "projets-barre" }, onglets, recherche),
    corps));
  charger();

  // Une release lancée plus tôt tourne peut-être encore : on reprend son journal.
  try {
    const suivi = JSON.parse(localStorage.getItem(SUIVI) || "null");
    if (suivi?.id) panneau(api, { nom: suivi.chemin.split("/").pop(), chemin: suivi.chemin, tag: "" }, { onFini: () => charger(true), reprise: suivi.id });
  } catch { localStorage.removeItem(SUIVI); }

  return () => { mort = true; document.querySelectorAll("dialog.projets-panneau").forEach((d) => d.remove()); };
}
