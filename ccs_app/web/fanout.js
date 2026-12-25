// Interroger toutes les machines (recherche, journal) : ce serveur tout de suite, les autres dès
// que leur liste est connue, chacune à part. Les méthodes `machines.*` restent traitées par ce
// serveur, qui borne le délai de chaque machine : une machine éteinte ou lente ne bloque rien.
import { el } from "./dom.js";
import { otherMachines } from "./machines.js";

export const SERVER = { id: "", name: "Ce serveur", online: true };

// `ask(id)` → promesse ; `update(machine, état, valeur)` avec « attente », « ok », « erreur »
// ou « absente » (hors ligne ou sans SSH). `alive()` faux : les réponses tardives sont ignorées.
export async function fanOut(api, ask, update, alive = () => true) {
  const one = async (m) => {
    update(m, "attente");
    try {
      const r = await ask(m.id);
      if (alive()) update(m, "ok", r);
    } catch (e) {
      if (alive()) update(m, "erreur", e.message);
    }
  };
  const first = one(SERVER);
  const { machines } = await otherMachines(api);
  if (!alive()) return;
  await Promise.all([first, ...machines.filter((m) => !m.shared_by).map((m) => {
    const target = { id: m.id, name: m.name || m.id };
    if (!m.online) { update(target, "absente", "hors ligne"); return null; }
    if (!m.tunnel && !m.mesh_ip) { update(target, "absente", "sans SSH"); return null; }
    return one(target);
  })]);
}

// Bandeau des machines : une pastille par machine, avec ce qu'elle a répondu.
export function machineStrip() {
  const root = el("ul", { class: "fan-strip", "aria-label": "Machines interrogées", "aria-live": "polite" });
  const chips = new Map();
  return {
    root,
    clear() { chips.clear(); root.replaceChildren(); },
    set(m, state, text) {
      let chip = chips.get(m.id);
      if (!chip) {
        chip = el("li", { class: "fan-chip" });
        chips.set(m.id, chip);
        root.append(chip);
      }
      chip.className = `fan-chip ${state}`;
      chip.replaceChildren(el("strong", {}, m.name), el("span", {}, text));
    },
  };
}
