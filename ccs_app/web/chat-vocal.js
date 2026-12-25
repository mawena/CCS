// Conversation vocale façon ChatGPT : un écran plein cadre où l'on parle, où CCS envoie le message
// quand on se tait, lit la réponse à voix haute au fil de son écriture puis se remet à écouter, sans toucher au clavier.
// Tout reste dans le navigateur (reconnaissance et synthèse du système, voir voice.js).

import { el, toast } from "./dom.js";
import { svgIcon } from "./icons.js";
import { PhrasesEnFlux } from "./phrases.js";
import { dictate, dictationError, speakStream, stopSpeaking, unlockSpeech } from "./voice.js";

const SILENCE_MS = 1600;       // silence qui clôt la phrase et déclenche l'envoi

const LABELS = {
  listen: "Je t'écoute…",
  think: "Je réfléchis…",
  speak: "Je réponds…",
  paused: "Micro coupé",
  permission: "Claude attend ton accord : réponds à l'écran",
};

export class ConversationVocale {
  // `chat` : le Chat web ; il appelle turnStart / turnEnd / permission selon l'état du tour, et
  // partial / complete pour le texte de la réponse qui arrive.
  constructor(chat, { onClose } = {}) {
    this.chat = chat;
    this.onClose = onClose;
    this.phase = "paused";
    this.stopListen = null;
    this.timer = null;
    this.text = "";
    this.dead = false;
    this.newTurn();

    this.status = el("p", { class: "vocal-status", role: "status", "aria-live": "polite" });
    this.heard = el("p", { class: "vocal-heard" });
    this.orb = el("button", { type: "button", class: "vocal-orb", "aria-label": "Interrompre et parler", onclick: () => this.tap() },
      el("span", { class: "vocal-ring" }), svgIcon("mic", { size: 40 }));
    this.muteBtn = el("button", { type: "button", class: "flat vocal-btn", "aria-pressed": "false", onclick: () => this.toggleMute() },
      svgIcon("mic", { size: 20 }), el("span", {}, "Couper le micro"));
    const end = el("button", { type: "button", class: "primary vocal-btn", onclick: () => this.close() },
      svgIcon("x", { size: 20 }), el("span", {}, "Terminer"));
    this.node = el("div", { class: "vocal", role: "dialog", "aria-modal": "true", "aria-label": "Conversation vocale" },
      el("div", { class: "vocal-body" }, this.orb, this.status, this.heard),
      el("div", { class: "vocal-actions" }, this.muteBtn, end));
    this.keys = (e) => { if (e.key === "Escape") this.close(); };
  }

  open() {
    document.body.append(this.node);
    document.addEventListener("keydown", this.keys);
    unlockSpeech();                        // ouvrir est un geste : la lecture sera permise (Safari)
    this.orb.focus({ preventScroll: true });
    this.listen();
  }

  close() {
    if (this.dead) return;
    this.dead = true;
    clearTimeout(this.timer);
    this.stopListen?.();
    this.stream = null;
    stopSpeaking();
    document.removeEventListener("keydown", this.keys);
    this.node.remove();
    this.onClose?.();
  }

  set(phase) {
    this.phase = phase;
    this.node.dataset.phase = phase;
    this.status.textContent = LABELS[phase] || "";
    const mute = phase === "paused";
    this.muteBtn.setAttribute("aria-pressed", String(mute));
    this.muteBtn.lastChild.textContent = mute ? "Réactiver le micro" : "Couper le micro";
  }

  listen() {
    if (this.dead) return;
    clearTimeout(this.timer);
    this.text = "";
    this.heard.textContent = "";
    this.set("listen");
    let live = true;
    const stop = dictate({
      onText: (t) => {
        if (!live) return;
        this.text = t;
        this.heard.textContent = t;
        clearTimeout(this.timer);
        if (t) this.timer = setTimeout(() => this.submit(), SILENCE_MS);
      },
      onEnd: (err) => {
        if (!live || this.dead) return;
        live = false;
        this.stopListen = null;
        clearTimeout(this.timer);
        if (err) { toast(dictationError(err), { kind: "error" }); this.set("paused"); return; }
        // Le navigateur coupe l'écoute après un long silence : reprendre, ou envoyer ce qui est dit.
        if (this.phase === "listen") { if (this.text.trim()) this.submit(); else this.listen(); }
      },
    });
    this.stopListen = () => { live = false; stop(); };
  }

  async submit() {
    const text = this.text.trim();
    clearTimeout(this.timer);
    this.stopListen?.();
    this.stopListen = null;
    if (!text) { this.listen(); return; }
    this.newTurn();
    this.set("think");
    let ok = false;
    try { ok = await this.chat.sendText(text); } catch { ok = false; }
    if (!ok && !this.dead && this.phase === "think") {
      toast("Message non envoyé : on reprend l'écoute.", { kind: "error" });
      this.listen();
    }
  }

  // Ce qui concerne le tour en cours : phrases déjà lues, file de lecture, coupure de parole.
  newTurn() {
    this.phrases = new PhrasesEnFlux();
    this.stream = null;          // file de lecture (voice.js)
    this.read = false;           // au moins une phrase de ce tour est partie à la lecture
    this.over = false;           // le tour est fini, la file se vide
    this.cut = false;            // parole coupée : le reste de ce tour n'est pas lu
    this.asking = false;         // Claude attend un accord
  }

  hearing() { return !this.dead && !this.cut && !this.over && ["think", "speak", "permission"].includes(this.phase); }

  say(list) {
    if (!list.length) return;
    this.read = true;
    if (!this.stream) {
      const mine = () => this.stream === stream;
      const stream = speakStream({
        onStart: () => { if (mine() && this.phase !== "paused") { this.heard.textContent = ""; this.set("speak"); } },
        onIdle: () => { if (mine() && this.phase === "speak") this.set(this.asking ? "permission" : "think"); },
        onEnd: () => { if (mine()) this.spoken(); },
      });
      if (!stream) return;
      this.stream = stream;
    }
    this.stream.add(list);
  }

  // La lecture est finie (ou coupée) : le micro ne se rouvre que si le tour l'est aussi.
  spoken() {
    this.stream = null;
    if (this.dead || this.phase === "paused" || this.phase === "listen") return;
    if (this.over) { this.listen(); return; }
    this.cut = true;
    this.set("think");
  }

  // Appelés par le chat -------------------------------------------------------------------
  partial(id, delta) { if (this.hearing()) this.say(this.phrases.morceau(id, delta)); }

  complete(id, text) { if (this.hearing()) this.say(this.phrases.complet(id, text)); }

  permission() {
    if (this.dead) return;
    this.asking = true;
    if (this.phase === "think") this.set("permission");
  }

  turnStart() {
    if (this.dead) return;
    this.asking = false;
    if (this.over && this.stream) {                  // un nouveau tour pendant la fin de la lecture
      this.over = false;
      this.cut = false;
      this.stream.resume();
      return;
    }
    if (this.phase === "listen") { this.stopListen?.(); this.newTurn(); this.set("think"); }
    else if (this.phase === "permission") this.set("think");
  }

  // Fin d'un tour : finir de lire puis réécouter ; sans réponse (outils seuls), réécouter.
  turnEnd(reply) {
    if (this.dead || this.phase === "paused" || this.phase === "listen" || this.over) return;
    if (this.cut) { this.listen(); return; }
    // rien reçu au fil de l'eau (rattachement…) : la réponse entière
    this.say(this.read ? this.phrases.reste() : this.phrases.complet("fin", reply?.raw || ""));
    this.over = true;
    if (this.stream) this.stream.finish();
    else this.listen();
  }

  // Appui sur la bulle : couper la parole de CCS et parler à sa place, ou reprendre l'écoute.
  tap() {
    if (this.phase === "speak") { stopSpeaking(); return; }       // onEnd : écoute, ou fin du tour
    if (this.phase === "paused") this.listen();
  }

  toggleMute() {
    if (this.phase === "paused") { this.listen(); return; }
    clearTimeout(this.timer);
    this.stopListen?.();
    this.stopListen = null;
    this.set("paused");
    this.stream = null;
    stopSpeaking();
  }
}
