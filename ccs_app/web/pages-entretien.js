// Entretien de l'accueil : santé de la machine par Vigie et sauvegardes de CCS.
// Réservé au super-admin : si le pont refuse, les cartes se cachent.
import { ago, clear, confirmSheet, el, errorState, loading, toast } from "./dom.js";
import { busy } from "./pages-util.js";
import { svgIcon } from "./icons.js";

const GLYPH = { critique: "circle-x", attention: "triangle-alert", ok: "circle-check" };
const CLASS = { critique: "err-text", attention: "warn-text", ok: "ok-text" };
const LEVEL = { critique: "error", attention: "warn", ok: "ok" };

function sonde(s) {
  return el("li", { class: "vigie-row" },
    el("span", { class: CLASS[s.niveau] || "", "aria-hidden": "true" }, svgIcon(GLYPH[s.niveau] || "dot", { size: 16 })),
    el("span", { class: "vigie-name" }, el("strong", {}, s.nom), el("span", { class: "subtle" }, ` · ${s.categorie}`),
      el("span", { class: "visually-hidden" }, ` : ${s.niveau}`)),
    el("span", { class: "vigie-val" }, s.valeur),
    s.detail ? el("span", { class: "vigie-detail subtle" }, s.detail) : null);
}

// onState({niveau, titre, texte}) : pour la tuile de synthèse.
export function vigieCard(api, superAdmin, onState = () => {}) {
  const body = el("div", { class: "stack" }, loading("Lecture de Vigie…"));
  const refresh = el("button", { class: "small" }, "Actualiser");
  const card = el("section", { class: "card flat section" },
    el("div", { class: "page-head" }, el("h2", {}, "Santé du serveur"), refresh),
    el("p", { class: "subtle" }, "Disque, mémoire, charge, services et certificats, relevés par Vigie."), body);

  async function load(force = false) {
    let r;
    try { r = await api.call("entretien.vigie", { refresh: force }); } catch (e) {
      if (e.code === "refuse") { card.hidden = true; return; }
      clear(body).append(errorState(e.message, () => load(true)));
      return;
    }
    card.hidden = false;
    if (!r.installe) {
      clear(body).append(el("p", {}, "Vigie n'est pas installé sur cette machine. Installe le paquet « vigie » pour suivre le disque, la mémoire, les services et les certificats ici."));
      onState(null);
      return;
    }
    if (r.erreur) { clear(body).append(errorState(r.erreur, () => load(true))); onState(null); return; }
    const c = r.compte || {};
    const bad = r.sondes.filter((s) => s.niveau !== "ok");
    const good = r.sondes.filter((s) => s.niveau === "ok");
    const titre = c.critique ? `${c.critique} critique${c.critique > 1 ? "s" : ""}`
      : c.attention ? `${c.attention} à surveiller` : "Tout va bien";
    clear(body).append(
      el("p", { class: CLASS[r.niveau] || "" }, el("strong", {}, titre),
        el("span", { class: "subtle" }, ` · ${r.sondes.length} sondes · ${ago(r.at)}`)),
      bad.length ? el("ul", { class: "vigie-list" }, ...bad.map(sonde)) : null,
      good.length ? el("details", { class: "details" }, el("summary", {}, `${good.length} sonde(s) en ordre`),
        el("ul", { class: "vigie-list" }, ...good.map(sonde))) : null);
    const disque = r.sondes.find((s) => s.cle === "disque:/");
    onState({ niveau: LEVEL[r.niveau] || "", titre, texte: disque ? `disque ${disque.valeur} · ${disque.detail}` : `${r.sondes.length} sondes` });
  }
  refresh.addEventListener("click", () => busy(refresh, () => load(true)));
  card.hidden = true;
  superAdmin.then((ok) => { if (ok) load(); });
  return { node: card, load };
}

function taille(n) {
  return n < 1024 ? `${n} o` : n < 1048576 ? `${(n / 1024).toFixed(1)} Ko` : `${(n / 1048576).toFixed(1)} Mo`;
}

function phraseInput(label, autocomplete) {
  return el("input", { type: "password", minlength: "8", autocomplete, placeholder: label, "aria-label": label });
}

export function backupCard(api, superAdmin) {
  const list = el("div", { class: "stack" });
  const p1 = phraseInput("Phrase de passe (8 car. min.)", "new-password");
  const p2 = phraseInput("Confirmation", "new-password");
  const error = el("p", { class: "form-error", role: "alert" });
  const make = el("button", { class: "small" }, "Sauvegarder maintenant");
  const where = el("p", { class: "subtle" });
  const card = el("section", { class: "card flat section" },
    el("div", { class: "page-head" }, el("h2", {}, "Sauvegarde de CCS")),
    el("p", { class: "subtle" }, "Comptes Claude et réglages, chiffrés par une phrase de passe. Sans elle, la sauvegarde ne se relit pas : garde-la en lieu sûr."),
    el("div", { class: "backup-form" }, p1, p2, make), error, list, where);

  function render(r) {
    where.textContent = r.dossier ? `Dossier : ${r.dossier} (les 20 plus récentes sont gardées).` : "";
    const items = r.sauvegardes || [];
    if (!items.length) {
      clear(list).append(el("p", { class: "subtle" }, "Aucune sauvegarde pour l'instant. Choisis une phrase de passe et lance la première."));
      return;
    }
    clear(list).append(el("ul", { class: "backup-list" }, ...items.map((s) => {
      const restore = el("button", { class: "small" }, "Restaurer");
      const del = el("button", { class: "small flat danger", "aria-label": `Supprimer ${s.nom}` }, "Supprimer");
      restore.addEventListener("click", () => restoreFlow(s, restore));
      del.addEventListener("click", async () => {
        if (!await confirmSheet({ title: "Supprimer cette sauvegarde ?", body: s.nom, confirm: "Supprimer", danger: true })) return;
        await busy(del, async () => {
          try { render(await api.call("entretien.supprimer", { nom: s.nom })); toast("Sauvegarde supprimée."); } catch (e) { toast(e.message, { kind: "error" }); }
        });
      });
      return el("li", { class: "backup-row" },
        el("span", { class: "backup-name" }, el("strong", {}, new Date(s.at * 1000).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" })),
          el("span", { class: "subtle" }, ` · ${taille(s.taille)} · ${ago(s.at)}`)),
        el("span", { class: "backup-actions" }, restore, del));
    })));
  }

  async function restoreFlow(s, button) {
    const row = button.closest(".backup-row");
    if (row.querySelector(".backup-open")) { row.querySelector(".backup-open input").focus(); return; }
    const input = phraseInput("Phrase de passe de cette sauvegarde", "current-password");
    const go = el("button", { class: "small" }, "Ouvrir");
    const cancel = el("button", { class: "small flat" }, "Annuler");
    const msg = el("p", { class: "form-error", role: "alert" });
    const form = el("div", { class: "backup-open" }, el("div", { class: "backup-form" }, input, go, cancel), msg);
    row.append(form);
    input.focus();
    cancel.addEventListener("click", () => form.remove());
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") go.click(); });
    go.addEventListener("click", () => busy(go, async () => {
      msg.textContent = "";
      let r;
      try { r = await api.call("entretien.restaurer", { nom: s.nom, phrase: input.value }); } catch (e) { msg.textContent = e.message; return; }
      const body = [`Comptes : ${r.profils.join(", ") || "aucun"}.`, `Réglages : ${r.fichiers.join(", ") || "aucun"}.`,
        r.ecrase.length ? `Seront remplacés : ${r.ecrase.join(", ")}.` : "Rien d'existant ne sera remplacé."].join(" ");
      if (!await confirmSheet({ title: "Restaurer cette sauvegarde ?", body, confirm: "Restaurer", danger: r.ecrase.length > 0 })) return;
      try {
        await api.call("entretien.restaurer", { nom: s.nom, phrase: input.value, confirmer: true });
        form.remove();
        toast("Sauvegarde restaurée.", { kind: "success" });
      } catch (e) { msg.textContent = e.message; }
    }));
  }

  make.addEventListener("click", () => {
    error.textContent = "";
    if (p1.value.length < 8) { error.textContent = "La phrase de passe doit faire 8 caractères au moins."; p1.focus(); return; }
    if (p1.value !== p2.value) { error.textContent = "Les deux phrases de passe sont différentes."; p2.focus(); return; }
    busy(make, async () => {
      try {
        const r = await api.call("entretien.sauvegarder", { phrase: p1.value });
        p1.value = p2.value = "";
        render(r);
        toast(`Sauvegarde faite : ${r.profils.length} compte(s), ${r.fichiers.length} fichier(s) de réglages.`, { kind: "success" });
      } catch (e) { error.textContent = e.message; }
    });
  });

  async function load() {
    try { render(await api.call("entretien.sauvegardes")); card.hidden = false; } catch (e) {
      if (e.code === "refuse") { card.hidden = true; return; }
      clear(list).append(errorState(e.message, load));
    }
  }
  card.hidden = true;
  superAdmin.then((ok) => { if (ok) load(); });
  return { node: card, load };
}
