// Sous-onglet Temporaire de l'onglet Réseau : une machine Linux entre dans le réseau maillé par une
// commande, et n'y reste que tant que cette page est ouverte (mesh_temp.py, temporaire.sh).
// Changer de page retire l'accès tout de suite ; fermer l'onglet, au bout de 30 secondes. Un
// rechargement reprend l'accès en cours (identifiant dans sessionStorage, la clé n'y est jamais).
import { clear, confirmSheet, el, toast } from "./dom.js";
import { busy, copyText } from "./pages-util.js";
import { icon } from "./reseau.js";

const CLE = "ccs.reseau.temporaire";
const NOM = /^[a-z0-9][a-z0-9-]{0,62}$/;
const LECTURE_MS = 3000;

export function commande(origine, cle, nom) {
  return `curl -fsSL ${origine}/temporaire.sh | sudo sh -s -- ${cle} ${nom}`;
}

function lire() { try { return sessionStorage.getItem(CLE) || ""; } catch { return ""; } }
function garder(id) { try { if (id) sessionStorage.setItem(CLE, id); else sessionStorage.removeItem(CLE); } catch { /* navigation privée */ } }

export function mountTemporaire(root, api) {
  const page = el("section", { class: "card flat section temp-page", "aria-label": "Accès temporaire" });
  root.append(page);
  let vivant = true;
  let acces = null;              // { id, name, ligne }
  let vu = "";                   // état affiché, pour ne redessiner qu'au changement
  let minuterie = null;

  const titre = () => el("h2", { class: "net-h2" }, icon("plug", 20), "Accès temporaire");

  function accueil(message = "") {
    acces = null; vu = ""; garder(""); clearTimeout(minuterie);
    const nom = el("input", { type: "text", placeholder: "nom (facultatif) : pc-salon", maxlength: "63", autocapitalize: "off", spellcheck: "false", "aria-label": "Nom de la machine" });
    const go = el("button", { type: "button", class: "primary net-btn" }, icon("key", 16), el("span", {}, "Créer la commande"));
    const creer = () => busy(go, async () => {
      const n = nom.value.trim();
      if (n && !NOM.test(n)) { toast("Nom : lettres minuscules, chiffres et tirets.", { kind: "error" }); return; }
      try {
        const r = await api.call("network.temp_start", n ? { name: n } : {});
        if (!vivant) { api.call("network.temp_stop", { id: r.id }).catch(() => {}); return; }
        acces = { id: r.id, name: r.name, ligne: commande(location.origin, r.key, r.name) };
        garder(r.id);
        dessiner({ state: "waiting", name: r.name });
        suivre();
      } catch (e) { toast(e.message, { kind: "error" }); }
    });
    go.addEventListener("click", creer);
    nom.addEventListener("keydown", (e) => { if (e.key === "Enter") creer(); });
    clear(page).append(titre(),
      ...(message ? [el("p", { class: "temp-fin", role: "status" }, message)] : []),
      el("p", { class: "temp-intro" }, "Ajoute une machine Linux au réseau maillé le temps que cette page reste ouverte. Rien n'est installé dessus."),
      el("div", { class: "net-row" }, nom, go),
      el("p", { class: "subtle" }, "La machine pourra joindre tous tes appareils du réseau : fais-le seulement sur une machine de confiance. Elle ne reçoit pas tes comptes."));
  }

  function dessiner(e) {
    const cle = `${e.state}|${e.name || ""}|${e.ip || ""}`;
    if (cle === vu) return;
    vu = cle;
    const on = e.state === "online";
    const texte = on ? "Connectée" : e.state === "offline" ? "Ne répond plus" : "En attente";
    const quitter = el("button", { type: "button", class: "small flat net-btn danger" }, icon("trash", 16), el("span", {}, e.state === "waiting" ? "Annuler" : "Retirer maintenant"));
    quitter.addEventListener("click", async () => {
      if (e.state !== "waiting" && !await confirmSheet({ title: `Retirer ${e.name} du réseau ?`, danger: true, confirm: "Retirer",
        body: "La machine perd l'accès tout de suite." })) return;
      await busy(quitter, async () => {
        if (!acces) return;
        try { await api.call("network.temp_stop", { id: acces.id }); accueil(e.state === "waiting" ? "" : `${e.name} a quitté le réseau.`); }
        catch (err) { toast(err.message, { kind: "error" }); }
      });
    });
    const tete = el("div", { class: "temp-tete" }, el("strong", { class: "grow" }, e.name),
      el("span", { class: `net-state ${on ? "on" : e.state === "waiting" ? "attente" : "off"}`, role: "status" }, el("i", {}), texte));
    const corps = e.state === "waiting"
      ? acces.ligne
        ? [el("p", {}, "Colle cette ligne dans un terminal de la machine (valable 10 minutes, une seule machine) :"),
          el("div", { class: "net-code" }, el("code", {}, acces.ligne),
            el("button", { type: "button", class: "icon flat", title: "Copier", "aria-label": "Copier la commande", onclick: () => copyText(acces.ligne) }, icon("copy", 16)))]
        : [el("p", {}, "La page a été rechargée : la commande déjà copiée marche encore. Sinon, annule et crée-en une autre.")]
      : [el("div", { class: "net-ip" }, el("span", { class: "mono" }, e.ip || "—"),
        e.ip ? el("button", { type: "button", class: "icon flat", title: "Copier l'adresse", "aria-label": "Copier l'adresse", onclick: () => copyText(e.ip) }, icon("copy", 15)) : null)];
    clear(page).append(titre(), tete, ...corps,
      el("p", { class: "subtle" }, "Garde cette page ouverte : la quitter retire la machine du réseau."),
      el("div", { class: "net-row" }, quitter));
  }

  async function verifier() {
    if (!vivant || !acces) return;
    const { id } = acces;
    let e;
    try { e = await api.call("network.temp_state", { id }); } catch { return; }    // coupure : nouvel essai
    if (!vivant || acces?.id !== id) return;
    if (e.state === "expired") accueil("Commande expirée sans avoir servi : crée-en une autre.");
    else if (e.state === "ended") accueil("Accès terminé : la machine a quitté le réseau.");
    else dessiner(e);
  }

  function suivre() {
    clearTimeout(minuterie);
    minuterie = setTimeout(async () => { await verifier(); if (vivant && acces) suivre(); }, LECTURE_MS);
  }

  accueilOuReprise();
  function accueilOuReprise() {
    const id = lire();
    if (!id) { accueil(); return; }
    acces = { id, name: "", ligne: "" };
    page.append(titre(), el("p", { class: "subtle", role: "status" }, "Reprise de l'accès…"));
    verifier().then(() => { if (vivant && acces) suivre(); });
  }
  // La nouvelle connexion doit reprendre l'accès avant la fin du délai de grâce.
  const off = api.on?.("reconnected", verifier);

  return () => {
    vivant = false;
    clearTimeout(minuterie);
    off?.();
    if (acces) { api.call("network.temp_stop", { id: acces.id }).catch(() => {}); garder(""); }
    clear(page);
  };
}
