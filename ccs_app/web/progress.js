// Avancement d'une session (`ccs chat avancement` ou liste de tâches) : barres « Tâche » et
// « Global » et libellé. Partagé par la liste « En cours » et l'en-tête du chat.
import { el } from "./dom.js";

function progressBar(name, value) {
  const fill = el("span");
  fill.style.width = `${value}%`;                        // propriété CSSOM : permise par la CSP
  return el("span", { class: "run-progress-item", title: `${name} : ${value} %` },
    `${name} ${value} %`, el("span", { class: "run-bar", "aria-hidden": "true" }, fill));
}

export function progressView(p, cls = "") {
  if (!p || typeof p.task !== "number") return null;
  return el("span", { class: `run-progress${cls ? ` ${cls}` : ""}` },
    progressBar("Tâche", p.task),
    typeof p.overall === "number" ? progressBar("Global", p.overall) : null,
    p.label ? el("span", { class: "run-progress-label subtle" }, p.label) : null);
}
