// Copie locale des derniers chats ouverts, pour les relire sans réseau.
// Gardée dans IndexedDB (repli en mémoire sans IndexedDB : navigation privée, tests) : environ
// MAX_CHATS chats, MAX_MESSAGES derniers messages chacun, taille bornée. Chaque copie est liée au
// compte connecté ; tout est effacé à la déconnexion.

export const MAX_CHATS = 20;
export const MAX_MESSAGES = 200;
export const MAX_HTML = 60_000;          // HTML rendu d'un message au-delà : seul le texte est gardé
export const MAX_CHAT_CHARS = 1_500_000; // un chat au-delà : les plus anciens messages tombent

const DB = "ccs-hors-ligne";
const STORE = "chats";
const USER_KEY = "ccs-hors-ligne-compte";

// ---- fonctions pures ---------------------------------------------------------------------------

export function chatKey(user, machine, id) {
  return `${user || ""}|${machine || ""}|${id || ""}`;
}

const size = (m) => (m.text || "").length + (m.html || "").length;

// Garde les `max` derniers messages, puis retire les plus anciens tant que le total dépasse `chars`.
export function trimMessages(list, max = MAX_MESSAGES, chars = MAX_CHAT_CHARS) {
  const out = (list || []).slice(-max).map((m) => ({
    role: m.role === "user" ? "user" : "claude",
    text: String(m.text || ""),
    html: m.html && m.html.length <= MAX_HTML ? String(m.html) : "",
    ...(m.pending ? { pending: true } : {}),
  }));
  let total = out.reduce((n, m) => n + size(m), 0);
  while (out.length > 1 && total > chars) total -= size(out.shift());
  return out;
}

// Clés à supprimer pour ne garder que les `max` copies les plus récentes.
export function pruneChats(entries, max = MAX_CHATS) {
  return [...entries].sort((a, b) => (b.updated || 0) - (a.updated || 0)).slice(max).map((e) => e.key);
}

const pad = (n) => String(n).padStart(2, "0");

// « Hors ligne — copie du 12/12 à 09:05 » (l'année si ce n'est pas celle en cours).
export function bannerText(ts, now = Date.now()) {
  if (!ts) return "Hors ligne — aucune copie sur cet appareil";
  const d = new Date(ts), n = new Date(now);
  const day = `${pad(d.getDate())}/${pad(d.getMonth() + 1)}` + (d.getFullYear() !== n.getFullYear() ? `/${d.getFullYear()}` : "");
  return `Hors ligne — copie du ${day} à ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

// Messages affichés dans un fil (`.msg.user`, `.msg.claude`) : texte brut et HTML déjà rendu.
export function snapshotMessages(thread) {
  if (!thread) return [];
  const out = [];
  for (const n of thread.querySelectorAll(".msg.user, .msg.claude")) {
    if (n.closest(".agent-view")) continue;                 // vues des sous-agents : pas copiées
    const user = n.classList.contains("user");
    const md = user ? null : n.querySelector(".md");
    const text = typeof n.raw === "string" ? n.raw : (n.content?.textContent ?? n.textContent ?? "");
    if (!text.trim() && !md?.innerHTML) continue;
    out.push({ role: user ? "user" : "claude", text, html: md ? md.innerHTML : "",
      ...(n.classList.contains("pending") ? { pending: true } : {}) });
  }
  return out;
}

// ---- stockage ------------------------------------------------------------------------------------

const memory = new Map();          // repli sans IndexedDB
let dbPromise = null;

function idb() {
  if (typeof indexedDB === "undefined") return null;
  dbPromise ||= new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "key" });
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
      req.onblocked = () => resolve(null);
    } catch { resolve(null); }
  });
  return dbPromise;
}

function tx(db, mode, run) {
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode);
    const out = run(t.objectStore(STORE));
    t.oncomplete = () => resolve(out?.result);
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error);
  });
}

async function all() {
  const db = await idb();
  if (!db) return [...memory.values()];
  try { return (await tx(db, "readonly", (s) => s.getAll())) || []; } catch { return []; }
}

async function put(entry) {
  const db = await idb();
  if (!db) { memory.set(entry.key, entry); return; }
  try { await tx(db, "readwrite", (s) => s.put(entry)); } catch { /* quota plein : la copie attendra */ }
}

export async function removeChat(key) {
  const db = await idb();
  if (!db) { memory.delete(key); return; }
  try { await tx(db, "readwrite", (s) => s.delete(key)); } catch { /* rien */ }
}

// Compte connecté : les copies d'un autre compte sont effacées.
export async function setUser(user) {
  let before = null;
  try { before = localStorage.getItem(USER_KEY); localStorage.setItem(USER_KEY, user || ""); } catch { /* privé */ }
  if (before && before !== user) await clearAll({ keepUser: true });
}

export function lastUser() {
  try { return localStorage.getItem(USER_KEY) || ""; } catch { return ""; }
}

// Horodatage strictement croissant : deux copies dans la même milliseconde restent ordonnées.
let stamp = 0;
const nextStamp = () => (stamp = Math.max(Date.now(), stamp + 1));

// Enregistre la copie d'un chat (messages élagués), puis ne garde que les MAX_CHATS plus récentes.
export async function saveChat({ user = lastUser(), machine = "", id, title = "", cwd = "", sessionId = "", chatId = "", messages = [] }) {
  if (!user || !id) return null;
  const msgs = trimMessages(messages);
  if (!msgs.length) return null;
  const entry = { key: chatKey(user, machine, id), user, machine, id, title, cwd, sessionId, chatId, messages: msgs, updated: nextStamp() };
  await put(entry);
  const mine = (await all()).filter((e) => e.user === user);
  for (const k of pruneChats(mine)) await removeChat(k);
  return entry;
}

// Copies du compte, de la plus récente à la plus ancienne (sans leurs messages : liste légère).
export async function listChats(user = lastUser()) {
  return (await all()).filter((e) => e.user === user)
    .sort((a, b) => (b.updated || 0) - (a.updated || 0))
    .map(({ messages, ...e }) => ({ ...e, count: messages?.length || 0 }));
}

export async function getChat(key) {
  const e = (await all()).find((x) => x.key === key);
  return e && e.user === lastUser() ? e : null;
}

// Déconnexion : plus aucune copie sur l'appareil.
export async function clearAll({ keepUser = false } = {}) {
  memory.clear();
  if (!keepUser) try { localStorage.removeItem(USER_KEY); } catch { /* privé */ }
  const db = await idb();
  if (!db) return;
  try { await tx(db, "readwrite", (s) => s.clear()); } catch { /* rien */ }
}
