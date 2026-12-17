// Connexion au pont par le WebSocket de ccs-web : appels (promesses), événements poussés,
// reconnexion automatique (1 s, 2 s, 4 s… jusqu'à 30000 ms) et signal « reconnected » pour que
// chaque écran se rattache (les chats rejouent ce qu'ils ont manqué).
// `machine` : la connexion passe par le pont du serveur jusqu'au pont CCS d'une autre machine
// (tunnel Ricochet) ; vide, c'est ce serveur. Le choix est gardé dans le navigateur.

const MACHINE_KEY = "ccs.machine";
// super-administrateur : compte dont on regarde les sessions (`?as=` sur /api/ws), vide = le sien
const AS_KEY = "ccs.as";
// version du protocole du pont (`hello` côté pont, `?protocol=` sur /api/ws)
export const PROTOCOL = 1;
export const MACHINE_DOWN = 4010;

// Machines, arbre et nom de la machine pilotée sont gardés dans le navigateur : propres à un compte
// (et à « voir en tant que »). Un autre compte ne doit jamais hériter de la liste du précédent.
export function forgetMachines() {
  try {
    for (const k of [MACHINE_KEY, "ccs.machines", "ccs.machine.name", "ccs.sessions.tree"]) localStorage.removeItem(k);
  } catch { /* navigation privée */ }
}

export function bindMachinesTo(owner) {
  try {
    if (localStorage.getItem("ccs.machines.owner") === owner) return;
    forgetMachines();
    localStorage.setItem("ccs.machines.owner", owner);
  } catch { /* navigation privée */ }
}

// Machine privée d'un autre compte ouverte pour celui-ci : la connexion passe par le pont du propriétaire.
function isShared(id) {
  try { return JSON.parse(localStorage.getItem("ccs.machines") || "[]").some((m) => m.id === id && m.shared_by); } catch { return false; }
}

export async function post(path, body = {}) {
  const r = await fetch(path, {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (r.status === 503) return { status: "error", message: "Service de connexion indisponible." };
  try { return await r.json(); } catch { return { status: "error", message: `Erreur ${r.status}` }; }
}

export async function session() {
  const r = await fetch("/api/session", { credentials: "same-origin" });
  // 502, 504… : serveur injoignable derrière le proxy, ce n'est pas une déconnexion
  if (r.status >= 500) throw new Error(`Serveur injoignable (${r.status}).`);
  return r.ok ? r.json() : null;
}

export class Api {
  // `machine` donné : connexion fixée sur cette machine (onglet Fichiers d'un autre appareil),
  // sans toucher à la machine pilotée gardée dans le navigateur.
  constructor({ machine } = {}) {
    this.ws = null;
    this.nextId = 1;
    this.pending = new Map();
    this.handlers = new Map();
    this.queue = [];
    this.delay = 1000;
    this.stopped = false;
    this.everOpen = false;
    if (machine !== undefined) this.machine = machine;
    else try { this.machine = localStorage.getItem(MACHINE_KEY) || ""; } catch { this.machine = ""; }
    try { this.as = localStorage.getItem(AS_KEY) || ""; } catch { this.as = ""; }
  }

  on(event, fn) {
    if (!this.handlers.has(event)) this.handlers.set(event, new Set());
    this.handlers.get(event).add(fn);
    return () => this.handlers.get(event)?.delete(fn);
  }

  emit(event, data) {
    for (const fn of [...(this.handlers.get(event) || [])]) {
      try { fn(data); } catch (e) { console.error(event, e); }
    }
  }

  get online() { return this.ws?.readyState === WebSocket.OPEN; }

  connect() {
    this.stopped = false;
    // `protocol` : version du protocole du pont que cette page connaît
    const query = `?protocol=${PROTOCOL}` + (this.machine ? `&machine=${encodeURIComponent(this.machine)}` + (isShared(this.machine) ? "&shared=1" : "") : "")
      + (this.as ? `&as=${encodeURIComponent(this.as)}` : "");
    const url = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/ws${query}`;
    const ws = new WebSocket(url);
    this.ws = ws;
    ws.onopen = () => {
      this.delay = 1000;
      const again = this.everOpen;
      this.everOpen = true;
      this.emit("online");
      if (again) this.emit("reconnected");
      for (const { id, msg } of this.queue.splice(0)) {
        const p = this.pending.get(id);
        if (p) p.sent = true;
        ws.send(msg);
      }
    };
    ws.onmessage = (e) => {
      let msg;
      try { msg = JSON.parse(e.data); } catch { return; }
      if (msg.event) { this.emit(msg.event, msg.data || {}); return; }
      const p = this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      if (msg.error) p.reject(Object.assign(new Error(msg.error.message), { code: msg.error.code }));
      else p.resolve(msg.result || {});
    };
    ws.onclose = (e) => {
      // Seuls les appels vraiment envoyés sont rejetés (leur sort est inconnu) ; ceux qui attendent
      // encore dans la file partiront à la reconnexion : les rejeter ferait un doublon au « Réessayer ».
      for (const [id, p] of [...this.pending]) {
        if (!p.sent) continue;
        this.pending.delete(id);
        p.reject(Object.assign(new Error("Connexion perdue."), { code: "hors_ligne" }));
      }
      if (this.stopped) return;
      if (e?.code === MACHINE_DOWN) this.emit("machine-down", { machine: this.machine, reason: e.reason || "" });
      else this.emit("offline");
      this.reconnect();
    };
  }

  async reconnect() {
    const wait = this.delay, ws = this.ws;
    this.delay = Math.min(this.delay * 2, 30000);
    await new Promise((r) => setTimeout(r, wait));
    if (this.stopped || this.ws !== ws) return;     // arrêté, ou machine changée entre-temps
    const ok = await session().catch(() => ({ offline: true }));
    if (this.stopped || this.ws !== ws) return;     // idem pendant l'attente de la session
    if (!ok) { this.emit("logged-out"); return; }
    this.connect();
  }

  call(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      const msg = JSON.stringify({ id, method, params });
      const online = this.online;
      this.pending.set(id, { resolve, reject, sent: online });
      if (online) this.ws.send(msg);
      else if (this.queue.length < 100) this.queue.push({ id, msg });
      else { this.pending.delete(id); reject(new Error("Trop de demandes en attente.")); }
    });
  }

  // Change de machine : les appels en cours appartiennent à l'ancienne, ils sont rejetés.
  setMachine(id) {
    this.machine = id || "";
    try {
      if (this.machine) localStorage.setItem(MACHINE_KEY, this.machine);
      else localStorage.removeItem(MACHINE_KEY);
    } catch { /* navigation privée */ }
    this.restart();
  }

  // Super-administrateur : regarder les sessions d'un autre compte ("" = le sien). On repart
  // toujours sur ce serveur : les machines de l'autre compte ne sont pas les siennes.
  setAs(user, { reconnect = true } = {}) {
    if ((user || "") !== this.as) forgetMachines();
    this.as = user || "";
    try {
      if (this.as) localStorage.setItem(AS_KEY, this.as);
      else localStorage.removeItem(AS_KEY);
    } catch { /* navigation privée */ }
    if (!reconnect) return;
    if (this.machine) this.setMachine("");
    else this.restart();
  }

  restart() {
    const old = this.ws;
    if (old) { old.onclose = null; old.onmessage = null; old.close(); }
    this.queue = [];
    for (const p of this.pending.values()) {
      p.reject(Object.assign(new Error("Machine changée."), { code: "hors_ligne" }));
    }
    this.pending.clear();
    this.everOpen = false;
    this.delay = 1000;
    this.emit("machine", this.machine);
    this.connect();
  }

  close() {
    this.stopped = true;
    this.ws?.close();
    // les appels en attente (envoyés ou encore en file) n'auront jamais de réponse
    const err = () => Object.assign(new Error("Connexion fermée."), { code: "hors_ligne" });
    for (const p of this.pending.values()) p.reject(err());
    this.pending.clear();
    this.queue = [];
  }
}
