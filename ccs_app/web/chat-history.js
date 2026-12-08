// Historique de saisie : Flèche haut / Flèche bas rappellent les messages déjà envoyés dans ce
// chat, comme le terminal Claude Code et l'extension VS Code. Logique pure, sans DOM : la vue
// fournit la liste des messages (du plus ancien au plus récent) et place le curseur.
// En fin de fichier : la feuille d'aide des raccourcis de la saisie.
import { el } from "./dom.js";

// Curseur sur la première ligne du texte (rien qu'un retour à la ligne avant lui).
export function onFirstLine(value, pos) { return !value.slice(0, pos).includes("\n"); }

// Curseur sur la dernière ligne du texte.
export function onLastLine(value, pos) { return !value.slice(pos).includes("\n"); }

// Liste du parcours : du plus récent au plus ancien, sans message vide ni doublon consécutif.
export function recallList(sent) {
  const out = [];
  for (let i = sent.length - 1; i >= 0; i--) {
    const t = String(sent[i] ?? "").trim();
    if (t && t !== out[out.length - 1]) out.push(t);
  }
  return out;
}

export class InputHistory {
  // `source` rend les messages envoyés, du plus ancien au plus récent ; relue au début de chaque
  // parcours, pour suivre l'historique chargé et les envois.
  constructor(source) {
    this.source = source;
    this.reset();
  }

  // Parcours remis à zéro (envoi, saisie à la main) : la prochaine flèche haut repart du plus récent.
  reset() { this.pos = -1; this.list = []; this.draft = ""; }

  get browsing() { return this.pos >= 0; }

  // Message précédent (plus ancien) ; `current` est le texte de la saisie, gardé comme brouillon
  // au premier pas. Rend null s'il n'y a rien de plus ancien.
  up(current) {
    if (this.pos < 0) {
      this.list = recallList(this.source());
      if (!this.list.length) return null;
      this.draft = current;
    }
    if (this.pos + 1 >= this.list.length) return null;
    this.pos += 1;
    return this.list[this.pos];
  }

  // Message suivant (plus récent) ; après le plus récent, le brouillon revient intact.
  // Rend null hors parcours.
  down() {
    if (this.pos < 0) return null;
    this.pos -= 1;
    if (this.pos < 0) { const d = this.draft; this.reset(); return d; }
    return this.list[this.pos];
  }
}

// Touche de commande affichée : Cmd sur Mac et iPad, Ctrl ailleurs.
export function modKey(ua = globalThis.navigator?.userAgent || "") { return /Mac|iPhone|iPad/.test(ua) ? "Cmd" : "Ctrl"; }

// Raccourcis de la saisie, dans l'ordre de l'aide : [touches, effet].
export function shortcuts(mod = modKey()) {
  return [
    ["Entrée", "Envoyer (sur téléphone : le bouton Envoyer)"],
    ["Maj+Entrée", "Aller à la ligne"],
    ["↑ / ↓", "Messages précédents / suivants"],
    ["@", "Citer un fichier du projet"],
    ["/", "Commandes (en début de message)"],
    ["!commande", "Lancer une commande du shell"],
    ["Maj+Tab", "Changer les droits"],
    ["Échap", "Retirer la citation, ou arrêter Claude (saisie vide)"],
    [`${mod}+Échap ou /`, "Aller à la saisie (hors champ de texte)"],
    [`${mod}+F`, "Chercher dans le fil"],
    [`${mod}+/`, "Cette aide"],
  ];
}

// Feuille d'aide des raccourcis : simple liste, fermée par Échap ou « Fermer ».
export function openShortcuts() {
  const dlg = el("dialog", { class: "sheet shortcuts-sheet", "aria-label": "Raccourcis clavier" });
  const close = () => { if (dlg.open) dlg.close(); dlg.remove(); };
  dlg.append(el("h2", {}, "Raccourcis clavier"),
    el("dl", { class: "shortcuts" }, ...shortcuts().flatMap(([k, what]) => [el("dt", {}, el("kbd", {}, k)), el("dd", {}, what)])),
    el("div", { class: "sheet-actions" }, el("button", { type: "button", class: "primary", onclick: close }, "Fermer")));
  dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(dlg);
  dlg.showModal();
  return dlg;
}
