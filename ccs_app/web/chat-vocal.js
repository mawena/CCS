// Conversation vocale façon ChatGPT : un écran plein cadre où l'on parle, où CCS envoie le message
// quand on se tait, lit la réponse à voix haute puis se remet à écouter, sans toucher au clavier.
// Tout reste dans le navigateur (reconnaissance et synthèse du système, voir voice.js).

import { el, toast } from "./dom.js";
import { svgIcon } from "./icons.js";
import { dictate, dictationError, speak, stopSpeaking, unlockSpeech } from "./voice.js";

const SILENCE_MS = 1600;       // silence qui clôt la phrase et déclenche l'envoi

const LABELS = {
  listen: "Je t'écoute…",
  think: "Je réfléchis…",
  speak: "Je réponds…",
  paused: "Micro coupé",
  permission: "Claude attend ton accord : réponds à l'écran",
};

export class ConversationVocale {
  // `chat` : le Chat web ; il appelle turnStart / turnEnd / permission selon l'état du tour.
  constructor(chat, { onClose } = {}) {
    this.chat = chat;
    this.onClose = onClose;
    this.phase = "paused";
    this.stopListen = null;
    this.timer = null;
    this.text = "";
    this.dead = false;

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
    this.set("think");
    let ok = false;
    try { ok = await this.chat.sendText(text); } catch { ok = false; }
    if (!ok && !this.dead && this.phase === "think") {
      toast("Message non envoyé : on reprend l'écoute.", { kind: "error" });
      this.listen();
    }
  }

  // Appelés par le chat -------------------------------------------------------------------
  permission() { if (!this.dead && this.phase === "think") this.set("permission"); }

  turnStart() { if (!this.dead && (this.phase === "permission" || this.phase === "listen")) { this.stopListen?.(); this.set("think"); } }

  // Fin d'un tour : lire la réponse puis réécouter ; sans réponse (outils seuls), réécouter.
  turnEnd(reply) {
    if (this.dead || this.phase === "paused" || this.phase === "listen") return;
    if (!reply?.raw) { this.listen(); return; }
    this.set("speak");
    this.heard.textContent = "";
    if (!speak(reply.raw, { onEnd: () => { if (!this.dead && this.phase === "speak") this.listen(); } })) this.listen();
  }

  // Appui sur la bulle : couper la parole de CCS et parler à sa place, ou reprendre l'écoute.
  tap() {
    if (this.phase === "speak") { stopSpeaking(); return; }       // onEnd relance l'écoute
    if (this.phase === "paused") this.listen();
  }

  toggleMute() {
    if (this.phase === "paused") { this.listen(); return; }
    clearTimeout(this.timer);
    this.stopListen?.();
    this.stopListen = null;
    this.set("paused");
    stopSpeaking();
  }
}
