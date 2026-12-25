// Page « Market » (#/market) : comparer les annonces de Facebook et des sites de Lomé côte à côte
// (photo, prix, état, lien ; doublons entre sites regroupés) et gérer les alertes bonnes affaires.
// Les alertes sont relancées par le pont à rythme très bas (market_watch.py), page ouverte ou non.
import { ago, clear, confirmSheet, el, emptyState, errorState, loading, toast } from "./dom.js";
import { svgIcon } from "./icons.js";
import { busy } from "./pages-util.js";

const SITES = { facebook: "Facebook", coinafrique: "CoinAfrique", assigame: "Assigamé", togogoo: "Togo Goo",
  assivito: "Assivito", achetia: "Achetia", nicelia: "Nicelia", lkm: "LKM Boutique", blokode: "Shop Blokode" };
const TRIS = [["prix", "Moins cher"], ["prix-desc", "Plus cher"], ["site", "Par site"]];

export function prix(n) {
  return n === null || n === undefined ? "Prix à demander" : `${n.toLocaleString("fr-FR").replace(/[\u202f\u00a0]/g, " ")} F`;
}

export function lienSur(url) { return /^https:\/\//.test(String(url || "")) ? url : null; }

export function trier(items, tri) {
  const cher = (o) => (o.price === null ? Infinity : o.price);
  const l = [...items];
  if (tri === "site") return l.sort((a, b) => a.site.localeCompare(b.site, "fr") || cher(a) - cher(b));
  if (tri === "prix-desc") return l.sort((a, b) => (b.price ?? -1) - (a.price ?? -1));
  return l.sort((a, b) => cher(a) - cher(b));
}

const pill = (texte, kind = "") => el("span", { class: `pill ${kind}` }, texte);

function photo(o) {
  const vide = () => el("div", { class: "market-photo vide", "aria-hidden": "true" }, svgIcon("image", { size: 28 }));
  if (!lienSur(o.image)) return vide();
  const img = el("img", { class: "market-photo", src: o.image, alt: "", loading: "lazy", referrerpolicy: "no-referrer" });
  img.addEventListener("error", () => img.replaceWith(vide()));      // photo expirée ou refusée
  return img;
}

// Fiche d'une annonce ; `voir` charge ses détails (une page lue : seulement sur demande).
export function fiche(o, voir) {
  const url = lienSur(o.url);
  const details = el("div", { class: "market-details" });
  const autres = o.others || [];
  return el("article", { class: "card market-fiche" },
    photo(o),
    el("div", { class: "market-corps" },
      el("div", { class: "market-prix" }, prix(o.price), o.old ? el("s", { class: "subtle" }, prix(o.old)) : null),
      el("h3", {}, o.title || "Sans titre"),
      el("div", { class: "market-badges" }, pill(o.site),
        o.kind === "nouveau" ? pill("Nouveau", "done") : o.kind === "baisse" ? pill("Prix en baisse", "done") : null,
        o.condition ? pill(o.condition[0].toUpperCase() + o.condition.slice(1), o.condition === "cassé" ? "failed" : "") : null,
        o.suspect ? pill("Prix à vérifier", "waiting") : null),
      el("p", { class: "subtle" }, [o.city, o.kind && o.at ? ago(o.at) : ""].filter(Boolean).join(" · ")),
      autres.length ? el("details", { class: "market-autres" },
        el("summary", {}, `${autres.length} annonce${autres.length > 1 ? "s" : ""} semblable${autres.length > 1 ? "s" : ""}`),
        ...autres.map((a) => el("a", { href: lienSur(a.url), target: "_blank", rel: "noopener noreferrer" }, `${prix(a.price)} · ${a.site}`))) : null,
      details,
      el("div", { class: "market-actions" },
        url ? el("a", { class: "button primary small", href: url, target: "_blank", rel: "noopener noreferrer" }, "Voir l'annonce") : null,
        voir && url ? el("button", { type: "button", class: "small flat", onclick: (e) => busy(e.currentTarget, async () => {
          const bouton = e.target.closest("button");
          try {
            const d = await voir(url);
            clear(details).append(...[["État", d.condition], ["Lieu", d.place], ["Vendeur", d.seller]].filter(([, v]) => v)
              .map(([k, v]) => el("p", {}, el("strong", {}, `${k} : `), v)),
              el("p", { class: "market-texte" }, d.description || "Pas de description."));
            bouton?.remove();
          } catch (err) { toast(err.message, { kind: "error" }); }
        }) }, "Détails") : null)));
}

export function mountMarket(root, api, ctx = {}) {
  let vivant = true;
  let resultats = null;
  let tri = "prix";
  const champ = (attrs) => el("input", { autocomplete: "off", ...attrs });
  const mots = champ({ type: "search", placeholder: "macbook m1", "aria-label": "Article cherché", enterkeyhint: "search", required: true });
  const max = champ({ type: "number", min: "1", inputmode: "numeric", placeholder: "Prix maximum (F)", "aria-label": "Prix maximum en francs CFA" });
  const chercher = el("button", { type: "submit", class: "primary" }, svgIcon("search", { size: 16 }), " Comparer");
  const zone = el("div", { "aria-live": "polite" });
  const alertes = el("div", { class: "market-alertes" }, loading());
  const nouvelle = el("button", { type: "button", class: "small" }, svgIcon("plus", { size: 16 }), " Nouvelle alerte");

  const bloc = (id, titre, ...reste) => el("section", { class: "section", "aria-labelledby": id }, el("div", { class: "market-tete" }, el("h2", { id }, titre), reste[0]), ...reste.slice(1));
  root.append(el("div", { class: "market" },
    bloc("market-alertes", "Alertes", nouvelle, alertes),
    bloc("market-comparer", "Comparer les annonces", null,
      el("form", { class: "market-form", onsubmit: (e) => { e.preventDefault(); lancer(); } }, mots, max, chercher), zone)));

  // ---- alertes -----------------------------------------------------------------------------

  async function charger() {
    let d;
    try { d = await api.call("market.alerts"); } catch (e) {
      if (vivant) clear(alertes).append(errorState(e.message, charger));
      return;
    }
    if (!vivant) return;
    const ouvertes = new Set([...alertes.querySelectorAll("details[open][data-id]")].map((n) => n.dataset.id));
    clear(alertes);
    if (d.facebook_paused) {
      alertes.append(el("p", { class: "market-note" }, svgIcon("triangle-alert", { size: 16 }),
        " Facebook est en pause : rouvre ta session sur navi.mawena.cloud, puis demande « ccs market login » dans une session Market. Les autres sites continuent."));
    }
    if (!d.alerts.length) {
      alertes.append(emptyState("Aucune alerte. Enregistre une recherche : CCS la relance chaque jour et te prévient d'une nouvelle annonce ou d'une baisse de prix."));
      return;
    }
    alertes.append(...d.alerts.map((a) => ligne(a, ouvertes.has(a.id))));
  }

  function ligne(a, ouverte) {
    const signales = a.hits.filter((h) => h.kind).length;
    const criteres = [a.any.length ? `au moins : ${a.any.join(", ")}` : "", a.none.length ? `sans : ${a.none.join(", ")}` : "",
      a.min ? `dès ${prix(a.min)}` : "", a.max ? `jusqu'à ${prix(a.max)}` : ""].filter(Boolean).join(" · ");
    const vu = Math.max(0, ...Object.values(a.last));
    const erreurs = Object.values(a.errors);
    const agir = (methode, params, ok) => async (e) => busy(e.currentTarget, async () => {
      try { await api.call(methode, { id: a.id, ...params }); toast(ok, { kind: "success" }); await charger(); }
      catch (err) { toast(err.message, { kind: "error" }); }
    });
    return el("details", { class: "card flat market-alerte", dataset: { id: a.id }, open: ouverte },
      el("summary", {}, el("span", { class: "grow" }, el("strong", {}, a.query), criteres ? el("span", { class: "subtle" }, ` ${criteres}`) : null),
        a.active ? null : pill("En pause", "waiting"),
        signales ? pill(`${signales} signalée${signales > 1 ? "s" : ""}`, "done") : null,
        pill(`${a.hits.length} annonce${a.hits.length > 1 ? "s" : ""}`)),
      el("p", { class: "subtle" }, `${a.sites.map((s) => SITES[s] || s).join(", ")}. ${vu ? `Dernier passage ${ago(vu)}.` : "Pas encore relancée."}`
        + (a.sites.includes("facebook") && !a.last.facebook ? " Facebook sera lu au prochain passage du jour." : "")),
      erreurs.length ? el("p", { class: "market-note" }, erreurs.join(" ; ")) : null,
      a.hits.length ? el("div", { class: "market-grille" }, ...a.hits.map((h) => fiche(h, voir))) : el("p", { class: "subtle" }, "Rien pour l'instant."),
      el("div", { class: "market-actions" },
        el("button", { type: "button", class: "small flat", onclick: agir("market.alert_set", { active: !a.active }, a.active ? "Alerte en pause." : "Alerte reprise.") }, a.active ? "Mettre en pause" : "Reprendre"),
        el("button", { type: "button", class: "small flat danger", onclick: async (e) => {
          const bouton = { currentTarget: e.currentTarget };
          if (await confirmSheet({ title: `Supprimer l'alerte « ${a.query} » ?`, confirm: "Supprimer", danger: true })) await agir("market.alert_remove", {}, "Alerte supprimée.")(bouton);
        } }, "Supprimer")));
  }

  // Formulaire en ligne : pré-rempli avec la recherche en cours.
  nouvelle.addEventListener("click", () => {
    if (alertes.querySelector("form")) { alertes.querySelector("form input").focus(); return; }
    const q = champ({ type: "text", value: mots.value, placeholder: "macbook", required: true });
    const any = champ({ type: "text", placeholder: "m1, m2, m3" });
    const none = champ({ type: "text", placeholder: "coque, chargeur" });
    const plafond = champ({ type: "number", min: "1", inputmode: "numeric", value: max.value, placeholder: "200000" });
    const fb = el("input", { type: "checkbox", checked: true });
    const ok = el("button", { type: "submit", class: "primary" }, "Créer l'alerte");
    const ligneChamp = (label, input, aide) => el("label", { class: "market-champ" }, el("span", {}, label), input, el("small", { class: "subtle" }, aide));
    const liste = (v) => v.split(",").map((t) => t.trim()).filter(Boolean);
    const form = el("form", { class: "card flat market-nouvelle", onsubmit: (e) => {
      e.preventDefault();
      busy(ok, async () => {
        const sites = Object.keys(SITES).filter((s) => s !== "coinafrique" && (s !== "facebook" || fb.checked));
        try {
          const a = await api.call("market.alert_add", { query: q.value, any: liste(any.value), none: liste(none.value), max: plafond.value || null, sites });
          toast(a.hits.length ? `Alerte créée : ${a.hits.length} annonce${a.hits.length > 1 ? "s" : ""} déjà en ligne.` : "Alerte créée.", { kind: "success" });
          form.remove();
          await charger();
        } catch (err) { toast(err.message, { kind: "error" }); }
      });
    } },
      ligneChamp("Mots obligatoires", q, "Tous présents dans le titre."),
      ligneChamp("Au moins un de", any, "Séparés par des virgules."),
      ligneChamp("Sans", none, "Écarte les accessoires."),
      ligneChamp("Prix maximum (F)", plafond, "Facultatif."),
      el("label", { class: "check" }, fb, el("span", {}, "Chercher aussi sur Facebook, une fois par jour")),
      el("div", { class: "market-actions" }, ok, el("button", { type: "button", class: "flat", onclick: () => form.remove() }, "Annuler")));
    alertes.prepend(form);
    q.focus();
  });

  // ---- comparateur -------------------------------------------------------------------------

  const voir = (url) => api.call("market.item", { url });

  function dessiner() {
    clear(zone);
    if (!resultats) return;
    for (const e of resultats.errors) zone.append(el("p", { class: "market-note" }, e));
    if (!resultats.items.length) { zone.append(emptyState("Aucune annonce. Essaie des mots plus courts, ou crée une alerte.")); return; }
    zone.append(
      el("div", { class: "market-tete" }, el("p", { class: "subtle" }, `${resultats.items.length} article${resultats.items.length > 1 ? "s" : ""}`),
        el("div", { class: "projets-filtres", role: "group", "aria-label": "Trier" }, ...TRIS.map(([k, t]) =>
          el("button", { type: "button", class: `small flat${k === tri ? " actif" : ""}`, "aria-pressed": String(k === tri), onclick: () => { tri = k; dessiner(); } }, t)))),
      el("div", { class: "market-grille" }, ...trier(resultats.items, tri).map((o) => fiche(o, voir))));
  }

  function lancer() {
    if (!mots.value.trim() || chercher.disabled) return;
    busy(chercher, async () => {
      clear(zone).append(loading("Recherche sur Facebook et les sites de Lomé, environ 20 secondes…"));
      try { resultats = await api.call("market.search", { query: mots.value, max: max.value || null }); }
      catch (e) { if (vivant) clear(zone).append(errorState(e.message, lancer)); return; }
      if (vivant) dessiner();
    });
  }

  charger();
  if (ctx.sub) { mots.value = decodeURIComponent(ctx.sub); }
  return () => { vivant = false; };
}
