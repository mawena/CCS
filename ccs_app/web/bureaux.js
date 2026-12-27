// Sous-onglet Bureaux de l'onglet Réseau : le bureau GNOME d'une machine, dans CCS, par GNOME-WEB.
// La page affichée dans le cadre vient de CCS (/bureau/<machine>/, server/bureaux.py) ; la machine
// ne fournit que l'image, le son et les données.
// Adresses : #/reseau/bureaux (choix de la machine), #/reseau/bureaux/<machine> (bureau ouvert).
import { clear, copyText, el } from "./dom.js";
import { icon } from "./reseau.js";

export const INSTALLER = "curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- gnome-web-desktop";
export const NOM = /^[a-z0-9][a-z0-9-]{0,62}$/;

// Machines Linux du réseau : celles qui ont un bureau, celles à équiper, celles éteintes.
export function classer(etat, bureaux) {
  const out = { prets: [], sans: [], eteints: [] };
  for (const d of [etat.self, ...(etat.peers || [])]) {
    if (!d || d.os !== "linux" || !NOM.test(d.name)) continue;
    if (!d.online) out.eteints.push(d);
    else if (bureaux[d.name]) out.prets.push({ ...d, bureau: bureaux[d.name] });
    else out.sans.push(d);
  }
  return out;
}

export function nomDansAdresse(sub) {
  const nom = String(sub || "").split("/")[1] || "";
  return NOM.test(nom) ? nom : "";
}

export function mountBureaux(root, api, ctx = {}) {
  const page = el("div", { class: "bureaux" });
  root.append(page);
  let vivant = true;
  let ouvert = null;

  const aller = (nom) => { location.replace(`#/reseau/bureaux${nom ? `/${nom}` : ""}`); afficher(nom); };

  function afficher(nom) {
    if (nom === ouvert) return;
    ouvert = nom;
    clear(page);
    page.classList.toggle("ouvert", Boolean(nom));
    if (nom) bureau(nom); else liste();
  }

  function bureau(nom) {
    const cadre = el("iframe", { class: "bureau-cadre", title: `Bureau de ${nom}`, src: `/bureau/${nom}/`,
      allow: "fullscreen; autoplay; clipboard-read; clipboard-write; keyboard-map" });
    // Le clavier part vers le bureau dès que la page est prête, sans clic de plus.
    cadre.addEventListener("load", () => cadre.contentWindow?.focus());
    page.append(
      el("div", { class: "bureau-tete" },
        el("button", { type: "button", class: "small flat net-btn", onclick: () => aller("") }, icon("desktop", 16), el("span", {}, "Machines")),
        el("strong", { class: "grow" }, nom),
        el("a", { class: "button small flat net-btn", href: `/bureau/${nom}/`, target: "_blank", rel: "noopener" }, "Nouvel onglet")),
      cadre);
    // toute la hauteur sous les onglets, sans faire défiler CCS
    page.style.setProperty("--bureau-haut", `${Math.round(page.getBoundingClientRect().top + window.scrollY) + 8}px`);
  }

  async function liste() {
    page.append(el("p", { class: "subtle", role: "status" }, "Recherche des bureaux…"));
    let etat;
    let bureaux;
    try {
      const [e, r] = await Promise.all([
        api.call("network.status"),
        fetch("/api/bureaux", { credentials: "same-origin" }).then(async (x) => {
          if (x.ok) return x.json();
          throw new Error((await x.json().catch(() => ({}))).erreur || `Erreur ${x.status}`);
        }),
      ]);
      etat = e;
      bureaux = r.bureaux || {};
    } catch (err) {
      if (!vivant || ouvert) return;
      clear(page).append(el("section", { class: "card flat section", role: "alert" },
        el("p", {}, err.message), el("button", { type: "button", onclick: relire }, "Réessayer")));
      return;
    }
    if (!vivant || ouvert) return;
    const { prets, sans, eteints } = classer(etat, bureaux);
    clear(page);
    page.append(el("section", { class: "section", "aria-label": "Bureaux" },
      el("div", { class: "bureaux-titre" }, el("h2", { class: "net-h2 grow" }, icon("desktop", 20), "Bureaux des machines"),
        el("button", { type: "button", class: "small flat", onclick: relire }, "Actualiser")),
      prets.length
        ? el("div", { class: "bureaux-grille" }, ...prets.map((d) => el("button", { type: "button", class: "bureau-carte", onclick: () => aller(d.name) },
          icon("desktop", 24),
          el("span", { class: "grow" }, el("strong", {}, d.name), el("small", { class: "subtle" }, d.bureau.systeme),
            el("small", { class: "subtle" }, d.bureau.ecran_reel ? "Bureau séparé ou écran de la machine" : "Bureau séparé")),
          el("span", { class: "bureau-ouvrir" }, "Ouvrir"))))
        : el("p", { class: "subtle" }, "Aucune machine allumée n'a encore GNOME-WEB.")));
    if (sans.length) {
      page.append(el("section", { class: "card flat section", "aria-label": "Machines à équiper" },
        el("h3", {}, "À équiper"),
        el("p", { class: "subtle" }, `Sans bureau web : ${sans.map((d) => d.name).join(", ")}. À lancer dans un terminal de la machine :`),
        el("div", { class: "net-code" }, el("code", {}, INSTALLER),
          el("button", { type: "button", class: "icon flat", title: "Copier", "aria-label": "Copier la commande",
            onclick: () => copyText(INSTALLER, "Commande copiée.") }, icon("copy", 16)))));
    }
    if (eteints.length) page.append(el("p", { class: "subtle" }, `Hors ligne : ${eteints.map((d) => d.name).join(", ")}.`));
  }
  function relire() { clear(page); liste(); }

  afficher(nomDansAdresse(ctx.sub));
  return { cleanup() { vivant = false; clear(page); }, route: (sub) => afficher(nomDansAdresse(sub)) };
}
