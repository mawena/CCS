// Onglet « Jarvis » (#/jarvis) : la page de l'assistant vocal, en entier, dans un cadre. Une fois
// ouverte elle reste vivante quand on change d'onglet : la conversation et « Hey Jarvis » continuent.
// Son adresse vient des réglages (`jarvis.page`) ; la CSP du serveur n'admet que celle de `web.json`.
import { el } from "./dom.js";

const ATTENTE_MS = 12000;
let hote = null;                // { bloc, cadre, adresse, pret }

addEventListener("message", (e) => {
  if (!hote || e.source !== hote.cadre.contentWindow || e.origin !== new URL(hote.adresse).origin) return;
  if (e.data?.jarvis === "pret") { hote.pret = true; clearTimeout(hote.delai); hote.secours.hidden = true; }
});

function ouvrir(parent, adresse) {
  hote?.bloc.remove();
  const cadre = el("iframe", { class: "jarvis-cadre", title: "Jarvis",
    allow: "microphone; autoplay; screen-wake-lock; clipboard-write" });
  const secours = el("div", { class: "card flat stack jarvis-secours", role: "alert" },
    el("p", {}, "Jarvis ne s'affiche pas ici : la connexion à mawena.cloud a peut-être expiré."),
    el("div", { class: "row" },
      el("a", { class: "button primary", href: adresse, target: "_blank", rel: "noopener" }, "Ouvrir Jarvis et se connecter"),
      el("button", { type: "button", onclick: () => ouvrir(parent, adresse) }, "Réessayer")));
  secours.hidden = true;
  const bloc = el("section", { class: "jarvis-hote", "aria-label": "Jarvis" }, secours, cadre);
  hote = { bloc, cadre, adresse, secours, pret: false };
  hote.delai = setTimeout(() => { secours.hidden = false; }, ATTENTE_MS);
  cadre.src = adresse;
  parent.append(bloc);
}

export function mountJarvis(root, api) {
  const error = el("p", { class: "form-error", role: "alert" });
  root.append(error);
  let parti = false;
  const montrer = (oui) => {
    root.hidden = oui;
    if (hote) hote.bloc.hidden = !oui;
  };
  if (hote?.pret) montrer(true);
  api.call("jarvis.page").then(({ url }) => {
    if (parti) return;
    if (!/^https:\/\//.test(url)) throw new Error("Adresse de Jarvis invalide (réglage jarvis.url).");
    if (!hote || hote.adresse !== url || !hote.pret) ouvrir(root.parentElement, url);
    montrer(true);
  }).catch((e) => { if (!parti && !hote) error.textContent = e.message; });
  return () => { parti = true; montrer(false); };
}
