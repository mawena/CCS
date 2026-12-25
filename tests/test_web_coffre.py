"""Version web : coffre-fort (coffre.js) — page « Coffre » et fenêtre de demande d'ouverture,
exécutées dans node avec le faux DOM de tests/web_dom.mjs et un faux WebSocket."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ccs_app.server import web

WEB = Path(web.WEB_DIR)
NODE = shutil.which("node")

PRELUDE = r"""
import { installDom, settle } from "./web_dom.mjs";
const win = installDom();
globalThis.location = { protocol: "https:", host: "ccs.exemple", hash: "" };
// tout ce qui passe par la console est relevé : le mot de passe ne doit jamais y être
const logs = [];
for (const k of ["log", "info", "warn", "error", "debug"]) console[k] = (...a) => logs.push(a.map(String).join(" "));
const print = process.stdout.write.bind(process.stdout);
const sockets = [];
class FakeWS {
  static OPEN = 1;
  constructor(url) { this.url = url; this.readyState = 0; this.sent = []; sockets.push(this); }
  send(m) { this.sent.push(JSON.parse(m)); }
  close() { this.readyState = 3; this.onclose?.({ code: 1000 }); }
  open() { this.readyState = 1; this.onopen?.(); }
  reply(id, result) { this.onmessage?.({ data: JSON.stringify({ id, result }) }); }
  fail(id, code, message) { this.onmessage?.({ data: JSON.stringify({ id, error: { code, message } }) }); }
  push(event, data) { this.onmessage?.({ data: JSON.stringify({ event, data }) }); }
  last(method) { return [...this.sent].reverse().find((m) => m.method === method); }
  calls(method) { return this.sent.filter((m) => m.method === method).length; }
}
globalThis.WebSocket = FakeWS;
globalThis.fetch = async () => ({ ok: true, json: async () => ({ user: "alice" }) });
const { Api } = await import("./api.js");
const coffre = await import("./coffre.js");
let clock = 1_000_000_000_000;
const now = () => clock;
const sec = (ms) => (clock + ms) / 1000;
const dlg = () => document.querySelector("dialog.coffre-sheet");
const toasts = () => document.querySelectorAll(".toast").map((t) => t.textContent);
const shell = document.createElement("div"); shell.id = "shell";
const view = document.createElement("section"); view.id = "view"; shell.append(view);
document.body.append(shell);
// minuteries de 10 s (valeur révélée) gardées pour être lancées à la main
const shows = [];
const realTimeout = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms, ...a) => { if (ms === coffre.SHOW_MS) { shows.push(fn); return -1; } return realTimeout(fn, ms, ...a); };
const leak = (s) => (JSON.stringify([...localStorage.map, ...sessionStorage.map]) + location.hash + logs.join("|")).includes(s);
const conn = () => { const api = new Api(); api.connect(); const ws = sockets[sockets.length - 1]; ws.open(); return [api, ws]; };
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-webcoffre-"))
    try:
        for p in WEB.glob("*.js"):
            shutil.copy(p, tmp / p.name)
        shutil.copy(Path(__file__).with_name("web_dom.mjs"), tmp / "web_dom.mjs")
        (tmp / "package.json").write_text('{"type": "module"}')
        script = tmp / "scenario.mjs"
        script.write_text(PRELUDE + body + "\nprint(JSON.stringify(out) + '\\n'); process.exit(0);\n", encoding="utf-8")
        r = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60, cwd=tmp)
        if r.returncode:
            raise AssertionError(r.stderr[-1500:])
        return json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(NODE, "node absent")
class CoffreWebTest(unittest.TestCase):
    def test_ask_wrong_then_right_master(self):
        out = run(r"""
const [api, ws] = conn();
const watch = new coffre.CoffreWatch(api, { now, tick: 1e9 }).start();
ws.reply(ws.last("coffre.status").id, { initialise: true, ouvert: false, nb: 2, demande: null });
await settle();
out = { before: Boolean(dlg()) };
ws.push("coffre.ask", { id: "c1", noms: ["root@srv"], commande: "ccs root", expires_at: sec(300000) });
const d = dlg(), input = d.querySelector("input");
out.open = d.open;
out.title = d.querySelector("h2").textContent;
out.input = { type: input.getAttribute("type"), auto: input.getAttribute("autocomplete") };
out.timer = d.querySelector(".root-info").textContent;
input.value = "mauvais-secret";
d.querySelector("button.primary").click();
out.cleared = input.value;
const a1 = ws.last("coffre.ouvrir");
out.sent1 = a1.params;
ws.reply(a1.id, { ok: false, error: "maitre" });
await settle();
out.error = d.querySelector(".root-error").textContent;
input.value = "bon-secret";
d.querySelector("form").dispatchEvent(new win.Event("submit"));
ws.reply(ws.last("coffre.ouvrir").id, { ok: true });
await settle();
out.closed = !dlg();
out.leak = leak("secret");
watch.stop();
""")
        self.assertFalse(out["before"])
        self.assertTrue(out["open"])
        self.assertEqual(out["title"], "ccs root demande : root@srv")
        self.assertEqual(out["input"], {"type": "password", "auto": "off"})
        self.assertEqual(out["timer"], "Expire dans 5:00")
        self.assertEqual(out["cleared"], "")
        self.assertEqual(out["sent1"], {"maitre": "mauvais-secret", "id": "c1"})
        self.assertEqual(out["error"], "Mot de passe maître incorrect.")
        self.assertTrue(out["closed"])
        self.assertFalse(out["leak"])

    def test_refuse_resolved_offline_and_expiry(self):
        out = run(r"""
const [api, ws] = conn();
const watch = new coffre.CoffreWatch(api, { now, tick: 1e9 }).start();
ws.reply(ws.last("coffre.status").id, { initialise: true, ouvert: false, demande: { id: "c0", noms: ["a", "b"], commande: "x", expire_a: sec(60000) } });
await settle();
out = { fromStatus: dlg()?.querySelector("h2").textContent };
[...dlg().querySelectorAll("button")].find((b) => b.textContent === "Refuser").click();
out.refuse = ws.last("coffre.refuser").params;
ws.reply(ws.last("coffre.refuser").id, { ok: true });
await settle();
out.closedAfterRefuse = !dlg();
ws.push("coffre.ask", { id: "c2", noms: ["n"], commande: "y", expires_at: sec(300000) });
ws.push("coffre.resolved", { id: "c2", ok: true });
out.closedResolved = !dlg();
ws.push("coffre.ask", { id: "c3", noms: ["n"], commande: "y", expires_at: sec(300000) });
ws.readyState = 3;      // hors ligne : rien n'est confié à la file de l'Api
const d = dlg(), input = d.querySelector("input");
input.value = "secret-hors-ligne";
d.querySelector("button.primary").click();
await settle();
out.offline = d.querySelector(".root-error").textContent;
out.queued = JSON.stringify(api.queue).includes("secret");
ws.readyState = 1;
clock += 301000; watch.tick();
out.expired = !dlg();
watch.stop();
""")
        self.assertEqual(out["fromStatus"], "x demande : a, b")
        self.assertEqual(out["refuse"], {"id": "c0"})
        self.assertTrue(out["closedAfterRefuse"])
        self.assertTrue(out["closedResolved"])
        self.assertEqual(out["offline"], "Connexion perdue : réessaie une fois reconnecté.")
        self.assertFalse(out["queued"])
        self.assertTrue(out["expired"])

    def test_valeur_demandee(self):
        out = run(r"""
const [api, ws] = conn();
const watch = new coffre.CoffreWatch(api, { now, tick: 1e9 }).start();
ws.reply(ws.last("coffre.status").id, { initialise: true, ouvert: true, demande: null });
await settle();
ws.push("coffre.ask", { id: "v1", type: "valeur", nom: "site", noms: ["site"], commande: "curl ex.org",
  source: "cli:lp-home", entree: "jeton", note: "", expires_at: sec(300000) });
const d = dlg();
const champ = () => dlg().querySelectorAll("input").find((i) => i.getAttribute("name") === "valeur");
out = { title: d.querySelector("h2").textContent, cmd: d.querySelector(".coffre-ask-cmd").textContent, detail: d.querySelector(".coffre-ask-detail").textContent,
  type: champ().getAttribute("type") };
champ().value = "secret-pour-site";
// une autre demande arrive : ce qui était tapé n'est pas repris
ws.push("coffre.ask", { id: "v2", type: "valeur", nom: "autre", noms: ["autre"], commande: "y", source: "cli",
  entree: "motdepasse", expires_at: sec(300000) });
out.vide = champ().value;
champ().value = "secret-autre";
dlg().querySelector("button.primary").click();
out.cleared = champ().value;
const f = ws.last("coffre.fournir");
out.sent = f.params;
ws.reply(f.id, { ok: true });
await settle();
out.closed = !dlg();
out.toasts = toasts();
out.leak = leak("secret");
watch.stop();
""")
        self.assertEqual(out["title"], "Valeur de « site » demandée")
        self.assertEqual(out["cmd"], "curl ex.org")
        self.assertIn("venue de lp-home", out["detail"])
        self.assertIn("(Jeton)", out["detail"])
        self.assertEqual(out["type"], "password")
        self.assertEqual(out["vide"], "")
        self.assertEqual(out["cleared"], "")
        self.assertEqual(out["sent"], {"id": "v2", "valeur": "secret-autre", "identifiant": ""})
        self.assertTrue(out["closed"])
        self.assertIn("Rangé dans le coffre.", out["toasts"][-1])
        self.assertFalse(out["leak"])

    def test_create_and_open_page(self):
        out = run(r"""
const [api, ws] = conn();
const cleanup = coffre.mountCoffre(view, api);
ws.reply(ws.last("coffre.status").id, { initialise: false, ouvert: false, nb: 0, demande: null });
await settle();
const ins = view.querySelectorAll("input");
out = { create: ins.map((i) => [i.getAttribute("type"), i.getAttribute("autocomplete")]) };
ins[0].value = "court"; ins[1].value = "court";
view.querySelector("button.primary").click();
out.short = view.querySelector(".form-error").textContent;
out.noCall = ws.calls("coffre.creer");
ins[0].value = "secret-maitre-1"; ins[1].value = "secret-maitre-1";
view.querySelector("button.primary").click();
out.cleared = [ins[0].value, ins[1].value];
out.creer = ws.last("coffre.creer").params;
ws.reply(ws.last("coffre.creer").id, { ok: true });
await settle();
ws.reply(ws.last("coffre.status").id, { initialise: true, ouvert: false, nb: 3, demande: null });
await settle();
out.closedText = view.querySelector(".coffre-state").textContent;
const m = view.querySelector("input");
m.value = "secret-faux";
view.querySelector("button.primary").click();
ws.reply(ws.last("coffre.ouvrir").id, { ok: false, error: "maitre" });
await settle();
out.wrong = view.querySelector(".form-error").textContent;
out.leak = leak("secret");
cleanup();
""")
        self.assertEqual(out["create"], [["password", "off"], ["password", "off"]])
        self.assertEqual(out["short"], "Au moins 8 caractères.")
        self.assertEqual(out["noCall"], 0)
        self.assertEqual(out["cleared"], ["", ""])
        self.assertEqual(out["creer"], {"maitre": "secret-maitre-1"})
        self.assertEqual(out["closedText"], "Coffre fermé · 3 entrées")
        self.assertEqual(out["wrong"], "Mot de passe maître incorrect.")
        self.assertFalse(out["leak"])

    def test_open_list_reveal_copy_delete_add_and_events(self):
        out = run(r"""
const [api, ws] = conn();
const cleanup = coffre.mountCoffre(view, api);
const openStatus = { initialise: true, ouvert: true, expire_a: Date.now() / 1000 + 3600, nb: 1, demande: null };
const entries = { entrees: [{ nom: "root@srv", type: "root", identifiant: "", note: "", cree: 1, modifie: 1, utilise: 0, usages: 0 }] };
ws.reply(ws.last("coffre.status").id, openStatus);
await settle();
ws.reply(ws.last("coffre.lister").id, entries);
await settle();
out = { names: view.querySelectorAll(".coffre-name").map((n) => n.textContent),
        meta: view.querySelector(".coffre-meta").textContent,
        left: view.querySelector(".coffre-left").textContent };
const btn = (label) => view.querySelectorAll("button").find((b) => b.textContent === label);
btn("Voir").click();
ws.reply(ws.last("coffre.reveler").id, { valeur: "secret-revele" });
await settle();
out.shown = view.querySelector(".coffre-value")?.textContent;
shows.forEach((f) => f()); shows.length = 0;
out.hidden = view.querySelector(".coffre-value") === null && !view.textContent.includes("secret-revele");
btn("Copier").click();
ws.reply(ws.last("coffre.reveler").id, { valeur: "secret-copie" });
await settle();
out.clip = navigator.clipboard.text;
out.copyShown = view.textContent.includes("secret-copie");
btn("Supprimer").click();
await settle();
const sheet = [...document.querySelectorAll("dialog")].find((d) => d.querySelector("button.danger"));
sheet.querySelector("button.danger").click();
await settle();
out.suppr = ws.last("coffre.supprimer").params;
ws.reply(ws.last("coffre.supprimer").id, { ok: true });
await settle();
ws.reply(ws.last("coffre.status").id, openStatus);
await settle();
ws.reply(ws.last("coffre.lister").id, entries);
await settle();
const f = view.querySelector("form.coffre-add");
f.querySelector("[name=nom]").value = "site";
f.querySelector("[name=type]").value = "identifiants";
f.querySelector("[name=identifiant]").value = "charles";
f.querySelector("[name=valeur]").value = "secret-ajoute";
f.querySelector("[name=note]").value = "n";
f.querySelector("button.primary").click();
out.addCleared = f.querySelector("[name=valeur]").value;
out.ajouter = ws.last("coffre.ajouter").params;
ws.reply(ws.last("coffre.ajouter").id, { ok: true });
await settle();
out.allCleared = ["nom", "identifiant", "valeur", "note"].map((n) => f.querySelector(`[name=${n}]`).value);
const before = ws.calls("coffre.status");
ws.push("coffre.changed", {});
ws.push("coffre.locked", { reason: "expired" });
ws.push("coffre.unlocked", { expires_at: sec(3600000) });
out.refreshes = ws.calls("coffre.status") - before;
ws.reply(ws.last("coffre.status").id, openStatus);
await settle();
ws.reply(ws.last("coffre.lister").id, entries);
await settle();
btn("Journal").click();
ws.reply(ws.last("coffre.status").id, openStatus);
await settle();
ws.reply(ws.last("coffre.journal").id, { journal: [{ at: Date.now() / 1000, nom: "root@srv", action: "utilise", commande: "apt update", source: "ccs root" }] });
await settle();
out.journal = view.querySelector(".coffre-log").textContent;
out.leak = leak("secret");
cleanup();
const after = ws.calls("coffre.status");
ws.push("coffre.changed", {});
out.afterCleanup = ws.calls("coffre.status") - after;
""")
        self.assertEqual(out["names"], ["root@srv"])
        self.assertEqual(out["meta"], "Root · jamais utilisé")
        self.assertTrue(out["left"].startswith("Ouvert, "))
        self.assertEqual(out["shown"], "secret-revele")
        self.assertTrue(out["hidden"])
        self.assertEqual(out["clip"], "secret-copie")
        self.assertFalse(out["copyShown"])
        self.assertEqual(out["suppr"], {"nom": "root@srv"})
        self.assertEqual(out["addCleared"], "")
        self.assertEqual(out["ajouter"], {"nom": "site", "type": "identifiants", "valeur": "secret-ajoute", "identifiant": "charles", "note": "n"})
        self.assertEqual(out["allCleared"], ["", "", "", ""])
        self.assertEqual(out["refreshes"], 3)
        self.assertIn("Utilisé", out["journal"])
        self.assertIn("apt update", out["journal"])
        self.assertFalse(out["leak"])
        self.assertEqual(out["afterCleanup"], 0)

    def test_texts(self):
        out = run(r"""
out = { t: coffre.typeText("jeton"), a: coffre.actionText("revele"), c: coffre.clock(65000),
        l: coffre.lockedText("expired"), e: coffre.errorText("ferme"), n: [coffre.NOM_RE.test("root@srv"), coffre.NOM_RE.test("a b")] };
""")
        self.assertEqual(out, {"t": "Jeton", "a": "Révélé", "c": "1:05", "l": "Coffre refermé (1 h passée).",
                               "e": "Coffre fermé.", "n": [True, False]})


if __name__ == "__main__":
    unittest.main()
