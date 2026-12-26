// Vocal : dictée (Web Speech API, reconnaissance du navigateur) et lecture à voix haute des
// réponses de Claude (synthèse du système). Rien ne passe par CCS : le navigateur s'en charge.
// Navigateur sans reconnaissance (Firefox) : pas de bouton micro ; sans synthèse : pas de « Lire ».

const READ_KEY = "ccs-voice-read";
const LANG = "fr-FR";

const Recognition = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition || null;
const synth = globalThis.speechSynthesis || null;

export const canDictate = () => Boolean(Recognition);
export const canSpeak = () => Boolean(synth && globalThis.SpeechSynthesisUtterance);

// Réglage « Lire les réponses à voix haute » : gardé dans ce navigateur, désactivé par défaut.
export function autoRead() {
  try { return localStorage.getItem(READ_KEY) === "1"; } catch { return false; }
}
export function setAutoRead(on) {
  try { if (on) localStorage.setItem(READ_KEY, "1"); else localStorage.removeItem(READ_KEY); } catch { /* sans stockage */ }
}

// Texte à lire d'une réponse en Markdown : sans le code, les marques ni les adresses des liens.
export function speechText(markdown) {
  return String(markdown || "")
    .replace(/```[\s\S]*?(```|$)/g, " bloc de code. ")
    .replace(/`([^`\n]*)`/g, "$1")
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "lien")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/^\s{0,3}>\s?/gm, "")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/^\s*\|?[\s:|-]+\|[\s:|-]*$/gm, "")
    .replace(/\|/g, ", ")
    .replace(/(\*\*|__|\*|_|~~)(?=\S)([\s\S]*?\S)\1/g, "$2")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{2,}/g, "\n")
    .trim();
}

// ── Lecture ────────────────────────────────────────────────────────────────────────────────
// Deux voix : la voix neuronale du pont (`voice.speak`, naturelle) quand elle répond, sinon la
// synthèse du système. La lecture se fait phrase par phrase : la suivante se prépare pendant
// que la précédente joue, et un échec de la voix neuronale bascule sur la synthèse du système.
let reading = null;              // { key, onEnd, stopped } de la lecture en cours
let bridge = null;               // l'Api de la page, pour `voice.speak`
let neuralOk = null;             // null : pas encore su ; true/false ensuite
const player = typeof Audio === "function" ? new Audio() : null;
const SILENCE = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAABErAAABAAgAZGF0YQAAAAA=";

export function useNeuralVoice(api) { bridge = api; }

function frenchVoice() {
  const voices = synth?.getVoices?.() || [];
  return voices.find((v) => v.lang === LANG && v.localService) || voices.find((v) => v.lang?.startsWith("fr")) || null;
}

export function stopSpeaking() {
  const r = reading;
  reading = null;
  if (r) { r.stopped = true; r.cancel?.(); }
  try { player?.pause(); } catch { /* rien */ }
  if (synth) synth.cancel();
  r?.onEnd?.();
}

export const speakingKey = () => reading?.key ?? null;

// Phrases regroupées en morceaux : un premier court pour démarrer vite, puis des morceaux plus longs.
export const sentences = (text) => text.match(/[^.!?\n]+[.!?]*|\n/g)?.map((p) => p.trim()).filter(Boolean) || [text];

export function chunks(text) {
  const parts = sentences(text);
  const out = [];
  let cur = "";
  for (const p of parts) {
    const limit = out.length ? 300 : 80;
    if (cur && (cur + " " + p).length > limit) { out.push(cur); cur = p; } else cur = cur ? `${cur} ${p}` : p;
  }
  if (cur) out.push(cur);
  return out;
}

async function fetchAudio(text) {
  let offset = 0;
  const bufs = [];
  for (;;) {
    const r = await bridge.call("voice.speak", { text, offset });
    const bin = atob(r.data);
    const buf = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
    bufs.push(buf);
    offset += buf.length;
    if (r.done || !buf.length) break;
  }
  return URL.createObjectURL(new Blob(bufs, { type: "audio/mpeg" }));
}

function playUrl(url, me) {
  return new Promise((resolve, reject) => {
    player.onended = () => resolve();
    player.onerror = () => reject(new Error("lecture"));
    player.src = url;
    player.play().catch(reject);
    me.cancel = resolve;
  });
}

async function speakNeural(parts, me) {
  let next = fetchAudio(parts[0]);
  for (let i = 0; i < parts.length; i++) {
    const url = await next;
    if (me.stopped) { URL.revokeObjectURL(url); return true; }
    next = i + 1 < parts.length ? fetchAudio(parts[i + 1]) : null;
    next?.catch(() => {});
    try { await playUrl(url, me); } finally { URL.revokeObjectURL(url); }
    if (me.stopped) return true;
  }
  return true;
}

function speakSystem(parts, me) {
  const voice = frenchVoice();
  parts.forEach((p, i) => {
    const u = new SpeechSynthesisUtterance(p);
    u.lang = LANG;
    if (voice) u.voice = voice;
    if (i === parts.length - 1) u.onend = u.onerror = () => finish(me);
    synth.speak(u);
  });
}

function finish(me) {
  if (reading === me) { reading = null; me.onEnd?.(); }
}

// Lit `markdown` ; `key` repère ce qui est lu (le même bouton arrête), `onEnd` à la fin ou à l'arrêt.
export function speak(markdown, { key = null, onEnd = null } = {}) {
  const neural = Boolean(bridge && player && neuralOk !== false);
  if (!neural && !canSpeak()) return false;
  stopSpeaking();
  const text = speechText(markdown);
  if (!text) return false;
  const me = { key, onEnd, stopped: false };
  reading = me;
  const parts = chunks(text);
  if (!neural) { speakSystem(sentences(text), me); return true; }
  speakNeural(parts, me).then(() => { neuralOk = true; finish(me); }).catch(() => {
    if (me.stopped || reading !== me) return;
    // voix neuronale indisponible : on retombe sur celle du système (et on n'y revient plus)
    if (neuralOk === null) neuralOk = false;
    if (canSpeak()) speakSystem(sentences(text), me); else finish(me);
  });
  return true;
}

// Safari (iPhone) ne lit qu'après un geste de l'utilisateur : une phrase vide au moment d'envoyer
// débloque la lecture automatique de la réponse qui viendra plus tard (synthèse et lecteur audio).
export function unlockSpeech() {
  if (reading) return;
  if (player && !player.src) { try { player.src = SILENCE; player.play().catch(() => {}); } catch { /* rien */ } }
  if (!canSpeak()) return;
  try { const u = new SpeechSynthesisUtterance(""); u.volume = 0; synth.speak(u); } catch { /* rien */ }
}

// ── Dictée ─────────────────────────────────────────────────────────────────────────────────
// `onText(texte)` : ce qui est reconnu jusqu'ici (partiel puis final) ; `onEnd(erreur|null)`.
// Rend une fonction qui arrête la dictée.
export function dictate({ onText, onEnd }) {
  if (!Recognition) { onEnd?.("unsupported"); return () => {}; }
  const rec = new Recognition();
  rec.lang = LANG;
  rec.interimResults = true;
  rec.continuous = true;
  let failure = null;
  rec.onresult = (e) => {
    let text = "";
    for (const r of e.results) text += r[0].transcript;
    onText?.(text.trim());
  };
  rec.onerror = (e) => { if (e.error !== "no-speech" && e.error !== "aborted") failure = e.error || "error"; };
  rec.onend = () => onEnd?.(failure);
  stopSpeaking();                // le micro n'entend pas la synthèse
  try { rec.start(); } catch { onEnd?.("busy"); return () => {}; }
  return () => { try { rec.stop(); } catch { /* déjà arrêtée */ } };
}

export function dictationError(code) {
  if (code === "not-allowed" || code === "service-not-allowed") return "Micro refusé : autorise-le pour ce site dans le navigateur.";
  if (code === "audio-capture") return "Aucun micro trouvé.";
  if (code === "network") return "La reconnaissance vocale du navigateur n'est pas joignable.";
  if (code === "unsupported") return "Ce navigateur ne sait pas dicter (essaie Chrome, Edge ou Safari).";
  return "La dictée s'est arrêtée.";
}
