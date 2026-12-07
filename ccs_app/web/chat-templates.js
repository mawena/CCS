// Modèles de chat (phase 75) : choix enregistrés à la création d'un chat (nom, message de départ,
// dossier, machine, compte, options) pour relancer ce chat d'un geste.
// Pont : templates.list / templates.save {template} / templates.delete {id} / templates.start {id}.
// Toutes ces méthodes sont traitées par le serveur, quelle que soit la machine pilotée.
import { clear, confirmSheet, el, promptSheet, toast } from "./dom.js";
import { sheet } from "./sessions-conv.js";
import { busy, shortPath } from "./pages-util.js";

// Résumé d'un modèle sur une ligne : dossier, machine, compte, modèle.
function summary(t) {
  const parts = [shortPath(t.cwd)];
  if (t.machine) parts.push(t.machine);
  if (t.account) parts.push(t.account);
  if (t.options?.model) parts.push(t.options.model);
  return parts.join(" · ");
}

// Liste « Depuis un modèle » de la feuille de création : un clic lance le chat (templates.start)
// puis appelle onStart(réponse). Reste cachée tant qu'aucun modèle n'est enregistré.
export function templatePicker(api, onStart) {
  const list = el("div", { class: "template-list" });
  const box = el("div", { class: "template-picker", hidden: true }, el("p", { class: "subtle" }, "Depuis un modèle"), list);
  api.call("templates.list").then(({ templates }) => {
    if (!templates.length) return;
    clear(list).append(...templates.map((t) => el("button", {
      type: "button", class: "item pick", title: t.message || "",
      onclick: (e) => busy(e.currentTarget, async () => {
        try {
          const r = await api.call("templates.start", { id: t.id });
          onStart(r, t);
          toast(r.sent ? `« ${t.name} » lancé, message envoyé.` : `« ${t.name} » lancé.`, { kind: "success" });
        } catch (err) { toast(err.message, { kind: "error" }); }
      }),
    }, el("strong", {}, t.name), el("span", { class: "subtle grow pick-path" }, ` ${summary(t)}`))));
    box.hidden = false;
  }, () => {});
  return box;
}

// Feuille « Enregistrer comme modèle » : demande le nom et le message de départ, puis
// templates.save avec les choix du formulaire (draft : { cwd, machine, account, options }).
export function saveTemplate(api, draft) {
  const name = el("input", { type: "text", maxlength: 80, placeholder: "Point du matin", "aria-label": "Nom du modèle" });
  const message = el("textarea", { rows: 4, maxlength: 20000, placeholder: "Facultatif : envoyé à Claude dès l'ouverture",
    "aria-label": "Message de départ" });
  const msg = el("p", { class: "message", role: "alert" });
  const save = async () => {
    msg.textContent = "";
    if (!name.value.trim()) { msg.textContent = "Donne un nom au modèle."; name.focus(); return; }
    try {
      const { template } = await api.call("templates.save", { template: { ...draft, name: name.value.trim(), message: message.value } });
      toast(`Modèle « ${template.name} » enregistré.`, { kind: "success" });
      close();
    } catch (e) { msg.textContent = e.message; }
  };
  const form = el("form", { class: "new-sheet", onsubmit: (e) => { e.preventDefault(); save(); } },
    el("p", { class: "subtle" }, summary(draft)),
    el("label", {}, "Nom", name), el("label", {}, "Message de départ", message), msg);
  const { close } = sheet("Enregistrer comme modèle", form, [
    el("button", { type: "button", class: "flat", onclick: () => close() }, "Annuler"),
    el("button", { type: "button", class: "primary", onclick: (e) => busy(e.currentTarget, save) }, "Enregistrer")]);
  name.focus();
}

// Réglages > Modèles de chat : renommer et supprimer (la création se fait depuis « Nouvelle session »).
export function templatesGroup(api) {
  const list = el("div", { class: "template-list" });
  const result = el("p", { class: "form-error", role: "status" });
  const box = el("section", { class: "card flat settings-group" }, el("h2", {}, "Modèles de chat"),
    el("p", { class: "subtle" }, "Enregistrés depuis « Nouvelle session » : un clic sur un modèle ouvre le chat "
      + "et envoie son message de départ."), list, result);

  function render(templates) {
    if (!templates.length) {
      clear(list).append(el("p", { class: "subtle" }, "Aucun modèle pour l'instant."));
      return;
    }
    clear(list).append(...templates.map((t) => el("div", { class: "row" },
      el("span", { class: "grow" }, el("strong", {}, t.name), el("span", { class: "subtle" }, ` · ${summary(t)}`)),
      el("button", { class: "small", "aria-label": `Renommer ${t.name}`, onclick: () => rename(t) }, "Renommer"),
      el("button", { class: "small danger", "aria-label": `Supprimer ${t.name}`, onclick: () => remove(t) }, "Supprimer"))));
  }

  async function call(method, params, done) {
    result.textContent = "";
    try {
      render((await api.call(method, params)).templates);
      if (done) toast(done, { kind: "success" });
    } catch (e) { result.textContent = e.message; }
  }

  async function rename(t) {
    const name = await promptSheet({ title: "Renommer le modèle", value: t.name, maxlength: 80, confirm: "Renommer" });
    if (name && name.trim() && name.trim() !== t.name) await call("templates.save", { template: { ...t, name: name.trim() } }, "Modèle renommé.");
  }

  async function remove(t) {
    const ok = await confirmSheet({ title: `Supprimer « ${t.name} » ?`, body: "Les chats déjà ouverts ne sont pas touchés.",
      confirm: "Supprimer", danger: true });
    if (ok) await call("templates.delete", { id: t.id }, "Modèle supprimé.");
  }

  call("templates.list", {});
  return box;
}
