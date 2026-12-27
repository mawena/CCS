// Première configuration guidée (#/configuration) : les étapes relues sur la machine
// (`setup.state`, premiers_pas.py). Une seule est ouverte, celle qui reste à faire ; dès qu'elle est
// réglée, la suivante s'ouvre. S'ouvre seule au premier lancement, puis depuis les Réglages.
import { clear, el, errorState, loading, toast } from "./dom.js";
import { svgIcon } from "./icons.js";
import { copyText } from "./pages-util.js";
import { TerminalView } from "./terminal.js";

const RELIRE_MS = 5000;
const NOM = /^[A-Za-z0-9_-]{1,32}$/;
const ETATS = {
  fait: { icon: "circle-check", label: "Prêt" }, a_faire: { icon: "circle", label: "À faire" },
  attente: { icon: "circle-dot", label: "En attente de ton accord" }, passee: { icon: "circle", label: "Passée" },
};

// Phrase de tête : où on en est.
export function avancement(d) {
  const faites = d.etapes.filter((e) => e.etat === "fait").length;
  if (!d.reste) return faites === d.etapes.length ? "Tout est prêt." : "Tout ce qui est nécessaire est prêt.";
  return `${faites} étape${faites > 1 ? "s" : ""} sur ${d.etapes.length} prête${faites > 1 ? "s" : ""}.`;
}

// Au lancement : ouvre l'assistant s'il reste quelque chose de nécessaire (ou s'il n'est pas fini).
export async function proposerPremiersPas(api) {
  const d = await api.call("setup.state").catch(() => null);   // machine plus ancienne, ou accès refusé
  const ici = location.hash.replace(/^#\/?/, "");
  if (d?.montrer && (!ici || ici === "accueil")) location.hash = "#/configuration";
}

export function mountPremiersPas(root, api) {
  const page = el("div", { class: "pas" });
  root.append(page);
  let vivant = true;
  let vu = "";                // dernier état affiché : rien n'est redessiné sans changement
  let ouverte = null;         // étape choisie à la main ; sinon, celle qui reste à faire
  let term = null;
  const termBox = el("div", { class: "pas-term" });   // hors du dessin : survit aux relectures

  const fermerTerm = () => { term?.destroy(true); term = null; clear(termBox); };

  function terminal(options) {
    fermerTerm();
    const boite = el("div", { class: "term-box" });
    termBox.append(boite);
    term = new TerminalView(boite, api, { cwd: "~", ...options });
    termBox.scrollIntoView?.({ block: "nearest" });
  }

  const commande = (c) => el("div", { class: "health-check" },
    c.nom ? el("strong", {}, c.nom) : null, c.detail ? el("div", { class: "subtle" }, c.detail) : null,
    c.commande ? el("div", { class: "health-check-cmd" }, el("code", {}, c.commande),
      el("button", { type: "button", class: "small", "aria-label": `Copier la commande : ${c.commande}`,
        onclick: () => copyText(c.commande) }, "Copier")) : null);

  const ouvrirTerminal = () => el("button", { type: "button", class: "small", onclick: () => terminal({}) },
    svgIcon("terminal", { size: 16 }), "Ouvrir un terminal ici");

  // Ce qu'on peut faire dans chaque étape ; le corps des étapes prêtes reste vide, sauf les comptes.
  function corps(e) {
    if (e.id === "outils" || e.id === "bureau") return e.commandes.length ? [...e.commandes.map(commande), el("div", { class: "row" }, ouvrirTerminal())] : [];
    if (e.id === "compte") {
      const erreur = el("p", { class: "form-error", role: "alert" });
      const nom = el("input", { placeholder: "perso", maxlength: 32, autocapitalize: "off", autocomplete: "off", spellcheck: "false", "aria-label": "Nom du compte Claude" });
      const claude = () => {
        const n = nom.value.trim() || "perso";
        erreur.textContent = NOM.test(n) ? "" : "Nom : lettres, chiffres, - et _ seulement.";
        if (!erreur.textContent) terminal({ command: "ccs add", name: n });
      };
      nom.addEventListener("keydown", (ev) => { if (ev.key === "Enter") claude(); });
      return [el("p", { class: "subtle" }, "Un terminal s'ouvre : suis le lien de connexion, puis colle le code affiché par le site."),
        el("div", { class: "pas-comptes" },
          el("div", { class: "pas-compte" }, el("strong", {}, "Claude"), el("span", { class: "subtle" }, "Abonnement Pro, Max ou Team. Donne-lui un nom court."),
            el("div", { class: "row" }, nom, el("button", { type: "button", class: "primary", onclick: claude }, "Se connecter")), erreur),
          el("div", { class: "pas-compte" }, el("strong", {}, "Codex"), el("span", { class: "subtle" }, "Abonnement ChatGPT. Le terminal affiche un lien et un code."),
            el("div", { class: "row" }, el("button", { type: "button", onclick: () => terminal({ command: "codex login", name: "Codex" }) }, "Se connecter")))),
        termBox];
    }
    if (e.id === "reseau") {
      return [e.code ? el("div", { class: "pas-code" }, el("span", { class: "subtle" }, "Code à comparer"), el("strong", {}, e.code)) : null,
        ...e.commandes.map(commande), el("div", { class: "row" }, e.commandes.length ? ouvrirTerminal() : null,
          e.etat === "fait" ? el("a", { class: "button small", href: "#/reseau" }, "Voir le réseau") : null)];
    }
    return [el("div", { class: "row" }, el("a", { class: "button primary", href: "#/sessions" }, "Ouvrir les sessions"))];
  }

  async function passer(e, oui) {
    try { ouverte = null; afficher(await api.call("setup.skip", { step: e.id, skipped: oui }), true); } catch (err) { toast(err.message, { kind: "error" }); }
  }

  async function terminer() {
    try { await api.call("setup.done"); } catch (err) { toast(err.message, { kind: "error" }); return; }
    location.hash = "#/accueil";
  }

  function ligne(e, n, active) {
    const st = ETATS[e.etat] || ETATS.a_faire;
    const contenu = active ? corps(e) : [];
    const choix = () => { ouverte = active ? "" : e.id; fermerTerm(); afficher(dernier, true); };
    return el("li", { class: `pas-etape pas-${e.etat}${active ? " ouverte" : ""}`, "aria-current": active ? "step" : null },
      el("button", { type: "button", class: "pas-tete", "aria-expanded": String(active), onclick: choix },
        el("span", { class: "pas-ico", "aria-hidden": "true" }, svgIcon(st.icon, { size: 20 })),
        el("span", { class: "grow" }, el("strong", {}, `${n}. ${e.titre}`), el("span", { class: "pas-detail" }, e.detail)),
        el("span", { class: "pas-etat" }, e.facultative && e.etat === "a_faire" ? "Facultatif" : st.label)),
      active ? el("div", { class: "pas-corps" }, ...contenu, e.id !== "compte" ? termBox : null,
        e.facultative && e.etat !== "fait" ? el("div", { class: "row" }, el("button", { type: "button", class: "small flat", onclick: () => passer(e, e.etat !== "passee") },
          e.etat === "passee" ? "Reprendre cette étape" : "Passer cette étape")) : null) : null);
  }

  let dernier = null;
  function afficher(d, force = false) {
    if (!vivant) return;
    const cle = JSON.stringify(d);
    if (cle === vu && !force) return;
    const avant = dernier?.courante;
    dernier = d;
    vu = cle;
    // étape réglée pendant qu'on la regardait : la suivante s'ouvre, le terminal n'a plus d'objet
    if (avant && avant !== d.courante && !force) { ouverte = null; fermerTerm(); }
    const active = ouverte ?? d.courante;
    clear(page).append(
      el("header", { class: "pas-intro" }, el("h1", {}, "Première configuration"),
        el("p", { class: "subtle", role: "status" }, avancement(d)),
        el("progress", { max: d.etapes.length, value: d.etapes.length - d.reste, "aria-label": "Avancement" })),
      el("ol", { class: "pas-liste" }, ...d.etapes.map((e, i) => ligne(e, i + 1, e.id === active))),
      el("div", { class: "pas-fin" }, el("button", { type: "button", class: d.reste ? "" : "primary", onclick: terminer }, d.reste ? "Finir plus tard" : "Terminer"),
        d.reste ? el("span", { class: "subtle" }, "Tu retrouveras l'assistant dans les Réglages.") : null));
    term?.fit?.fit();
  }

  async function relire(premier = false) {
    try { afficher(await api.call("setup.state", premier ? { opened: true } : {})); } catch (e) {
      if (vivant && premier) clear(page).append(errorState(e.message, () => relire(true)));
    }
  }
  page.append(loading("Vérification de la machine…"));
  relire(true);
  const minuteur = setInterval(() => { if (!document.hidden) relire(); }, RELIRE_MS);
  return () => { vivant = false; clearInterval(minuteur); fermerTerm(); };
}
