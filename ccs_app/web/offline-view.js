// Lecture hors ligne : liste des chats copiés sur l'appareil et lecteur d'une copie (offline-store.js).
// Affichés quand le serveur ne répond pas ; un message écrit ici attend dans la file de l'Api et
// part au retour du réseau.
import { el, emptyState, setHtml } from "./dom.js";
import { svgIcon } from "./icons.js";
import { markSend } from "./chat.js";
import { bannerText, getChat, listChats } from "./offline-store.js";

const pad = (n) => String(n).padStart(2, "0");
function when(ts) {
  const d = new Date(ts), now = new Date();
  const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  return d.toDateString() === now.toDateString() ? time : `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${time}`;
}
const baseName = (p) => (p || "").replace(/\/+$/, "").split("/").pop() || p || "";

// Bandeau discret « Hors ligne — copie du … ».
export function offlineBanner(ts) {
  return el("div", { class: "offline-banner", role: "status" }, svgIcon("cloud", { size: 16 }), el("span", {}, bannerText(ts)));
}

// Liste des copies dans `box` ; open(key) ouvre l'une d'elles.
export async function renderOfflineList(box, open) {
  const items = await listChats().catch(() => []);
  box.replaceChildren(offlineBanner(items[0]?.updated));
  if (!items.length) {
    box.append(emptyState("Aucun chat copié sur cet appareil. Les chats ouverts avec le réseau y seront gardés pour être relus hors ligne."));
    return;
  }
  const list = el("ul", { class: "offline-list", "aria-label": "Chats lisibles hors ligne" });
  for (const it of items) {
    list.append(el("li", {}, el("button", { type: "button", class: "offline-item", onclick: () => open(it.key) },
      svgIcon("message", { size: 16 }),
      el("span", { class: "offline-item-main" },
        el("span", { class: "offline-item-title" }, it.title || baseName(it.cwd) || "Conversation"),
        el("span", { class: "offline-item-meta" }, [baseName(it.cwd), `${it.count} message${it.count > 1 ? "s" : ""}`].filter(Boolean).join(" · "))),
      el("time", { class: "offline-item-when", datetime: new Date(it.updated).toISOString() }, when(it.updated)))));
  }
  box.append(list);
}

function bubble(m) {
  const node = el("div", { class: `msg ${m.role}` });
  if (m.role === "user") node.append(el("div", { class: "bubble" }, m.text));
  else {
    const md = el("div", { class: "md" });
    if (m.html) setHtml(md, m.html); else md.textContent = m.text;
    node.append(el("div", { class: "bubble" }, md));
  }
  if (m.pending) markSend(node, "wait");
  return node;
}

// Lecteur d'une copie : bandeau, messages, saisie mise en file. api : l'Api de la page ;
// onBack : retour à la liste.
export async function openOfflineChat(host, key, { api, onBack }) {
  const copy = await getChat(key).catch(() => null);
  const backBtn = el("button", { type: "button", class: "flat offline-back", "aria-label": "Retour à la liste", onclick: onBack },
    svgIcon("arrow-left", { size: 18 }));
  const head = el("div", { class: "offline-head" }, backBtn,
    el("h2", { class: "offline-title" }, copy?.title || baseName(copy?.cwd) || "Conversation"));
  const view = el("section", { class: "chat offline-reader", "aria-label": "Chat hors ligne" }, head);
  host.replaceChildren(view);
  if (!copy) {
    view.append(offlineBanner(null), emptyState("Ce chat n'a pas de copie sur cet appareil. Il s'affichera au retour du réseau.",
      el("button", { type: "button", onclick: onBack }, "Voir les chats copiés")));
    return view;
  }
  const thread = el("div", { class: "thread", role: "log", "aria-live": "polite" }, ...copy.messages.map(bubble));
  view.append(offlineBanner(copy.updated), thread);
  if (copy.chatId) {
    const input = el("textarea", { rows: 1, placeholder: "Message (envoyé au retour du réseau)", "aria-label": "Message" });
    const send = () => {
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      const node = bubble({ role: "user", text });
      thread.append(node);
      node.scrollIntoView({ block: "end" });
      const go = () => {
        markSend(node, "wait");
        api.call("chat.send", { chat_id: copy.chatId, text, shown: text, images: [],
          nonce: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}` })
          .then((r) => markSend(node, r?.ok ? null : "fail", go), () => markSend(node, "fail", go));
      };
      go();
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
    view.append(el("div", { class: "offline-composer" }, input,
      el("button", { type: "button", class: "primary", "aria-label": "Envoyer", onclick: send }, svgIcon("send", { size: 18 }))));
  }
  requestAnimationFrame(() => { thread.scrollTop = thread.scrollHeight; });
  return view;
}
