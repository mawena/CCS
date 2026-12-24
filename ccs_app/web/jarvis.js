// Page « Jarvis » (#/jarvis) : ouvre l'assistant vocal, qui a sa propre page (micro, « Hey Jarvis »,
// voix en direct). Son adresse vient des réglages du serveur CCS (`jarvis.page`).
import { el } from "./dom.js";
import { svgIcon } from "./icons.js";

const EXEMPLES = [
  ["Sessions", "« Qu'est-ce qui tourne en ce moment ? », « Que répond Claude sur GliGli ? »"],
  ["Travaux", "« Demande à Claude de vérifier les tests de CCS » : Jarvis annonce la fin du travail."],
  ["Rappels", "« Rappelle-moi de sortir les pâtes dans dix minutes », « Réveille-moi demain à 7 heures »"],
  ["Questions", "« Quel temps fait-il à Lomé ? », « Retiens que je préfère les réponses courtes »"],
];

export function mountJarvis(root, api) {
  const error = el("p", { class: "form-error", role: "alert" });
  const open = el("a", { class: "button primary jarvis-open", target: "_blank", rel: "noopener", "aria-disabled": "true" },
    svgIcon("mic", { size: 18 }), " Parler à Jarvis");
  root.append(el("div", { class: "settings-wrap jarvis-page stack" },
    el("section", { class: "card flat stack" },
      el("h2", {}, "Jarvis"),
      el("p", { class: "subtle" }, "L'assistant vocal répond de vive voix et connaît tes sessions. Coche « Écouter Hey Jarvis » "
        + "sur sa page pour l'appeler sans toucher l'écran."),
      el("div", { class: "row" }, open), error),
    el("div", { class: "jarvis-examples" }, EXEMPLES.map(([titre, texte]) =>
      el("section", { class: "card flat" }, el("h3", {}, titre), el("p", { class: "subtle" }, texte))))));
  api.call("jarvis.page").then(({ url }) => {
    if (!/^https:\/\//.test(url)) throw new Error("Adresse de Jarvis invalide (réglage jarvis.url).");
    open.href = url;
    open.removeAttribute("aria-disabled");
  }).catch((e) => { error.textContent = e.message; });
}
