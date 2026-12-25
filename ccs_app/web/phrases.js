// Phrases d'une réponse qui s'écrit, pour les lire dès qu'elles sont complètes (conversation
// vocale). Pur, sans navigateur. Même découpage que `PhrasesEnFlux` des applis iOS et Android.
//
// Une phrase finit à la fin d'une ligne, ou à un « . ! ? … » suivi d'un blanc : ni « 2.31 », ni
// les adresses, ni « M. Dupont » ne sont coupés. Les blocs de code (```ccs compris) sont sautés.

const ABREVIATIONS = new Set(["m", "mm", "mme", "mlle", "dr", "pr", "me", "st", "ste", "p", "cf", "ex",
  "env", "n", "vol", "fig", "art", "chap", "bd", "av", "vs"]);

// Une phrase débarrassée du Markdown ; "" s'il n'y reste rien à dire.
function nette(phrase) {
  const t = phrase
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/<?https?:\/\/[^\s)\]>]*[^\s)\]>.,;:!?»"']>?/g, "lien")
    .replace(/`/g, "")
    .replace(/\*|~~/g, "")
    .replace(/(^|[^\p{L}\p{N}])_{1,2}([^_]+?)_{1,2}(?![\p{L}\p{N}])/gu, "$1$2")
    .replace(/\s+/g, " ")
    .trim();
  return /[\p{L}\p{N}]/u.test(t) ? t : "";
}

// Coupe une ligne en phrases ; `ouverte` : la ligne s'écrit encore, sa fin n'est pas rendue.
function couperLigne(ligne, ouverte) {
  const out = [];
  let debut = 0, code = false, crochets = 0;
  for (let i = 0; i < ligne.length; i++) {
    const c = ligne[i];
    if (c === "`") code = !code;
    else if (!code && c === "[") crochets++;
    else if (!code && c === "]" && crochets) crochets--;
    if (code || crochets || !".!?…".includes(c)) continue;
    let j = i + 1;
    while (j < ligne.length && ".!?…".includes(ligne[j])) j++;
    const seul = c === "." && j === i + 1;
    const fermants = /^[)\]"'”*_]*(?:\s?»)?/.exec(ligne.slice(j))[0];
    j += fermants.length;
    if (j >= ligne.length || !/\s/.test(ligne[j])) { i = j - 1; continue; }
    let k = j;
    while (k < ligne.length && /\s/.test(ligne[k])) k++;
    i = j - 1;
    if (k >= ligne.length) continue;                       // la suite dira si la phrase est finie
    if (c === "." && /\p{Ll}/u.test(ligne[k])) continue;   // « etc. et », « env. trois »
    if (seul) {
      const mot = /\p{L}*$/u.exec(ligne.slice(0, j - fermants.length - 1))[0];
      if (ABREVIATIONS.has(mot.toLowerCase()) || /^\p{Lu}$/u.test(mot)) continue;
    }
    out.push(ligne.slice(debut, j));
    debut = k;
  }
  if (!ouverte) out.push(ligne.slice(debut));
  return out;
}

// Les phrases complètes d'un texte en Markdown ; `fini` : plus rien ne viendra après.
export function phrases(markdown, fini = true) {
  const lignes = String(markdown || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let cloture = "";
  lignes.forEach((brute, n) => {
    const ouverte = !fini && n === lignes.length - 1;
    let t = brute.trim();
    if (cloture) { if (t.startsWith(cloture)) cloture = ""; return; }
    const bloc = /^(`{3,}|~{3,})/.exec(t);
    if (bloc) { cloture = bloc[1]; return; }
    if (/^([-*_])(\s*\1){2,}$/.test(t) || /^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$/.test(t)) return;
    if (t.startsWith("|")) {                                // ligne de tableau : entière ou rien
      if (!ouverte) out.push(t.split("|").map((c) => c.trim()).filter(Boolean).join(", "));
      return;
    }
    t = t.replace(/^#{1,6}\s+/, "").replace(/^(>\s?)+/, "").replace(/^([-*+]|\d{1,3}[.)])\s+(\[[ xX]\]\s+)?/, "");
    // le blanc final compte : « Oui. » suivi d'un début de mot n'est pas encore là
    out.push(...couperLigne(ouverte ? t : t.trimEnd(), ouverte));
  });
  return out.map(nette).filter(Boolean);
}

// Suit les messages d'un tour et ne rend chaque phrase qu'une fois, dans l'ordre : ni le message
// entier qui remplace le flux partiel, ni un rejeu ne la font relire.
export class PhrasesEnFlux {
  constructor() {
    this.textes = new Map();   // message -> texte partiel en cours
    this.dites = new Map();    // message -> phrases déjà rendues
  }

  morceau(id, delta) {
    const texte = (this.textes.get(id) || "") + delta;
    this.textes.set(id, texte);
    return this.neuves(id, phrases(texte, false));
  }

  // Le texte entier d'un bloc du message : il remplace ce qui s'écrivait.
  complet(id, texte) {
    this.textes.delete(id);
    return this.neuves(id, phrases(texte, true));
  }

  // Fin du tour : ce qui restait sans message entier.
  reste() {
    const out = [];
    for (const [id, texte] of [...this.textes]) out.push(...this.complet(id, texte));
    return out;
  }

  neuves(id, liste) {
    let dites = this.dites.get(id);
    if (!dites) this.dites.set(id, (dites = []));
    const out = [];
    let j = 0;
    for (const p of liste) {
      const k = dites.indexOf(p, j);
      if (k >= 0) { j = k + 1; continue; }
      dites.push(p);
      out.push(p);
      j = dites.length;
    }
    return out;
  }
}
