"""Version web, lot « sessions » : modules JS sains (CSP, pas d'alert ni de confirm), méthodes du
pont appelées qui existent, logique pure du terminal et de la liste (exécutée par node)."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ccs_app.server import web

WEB = Path(web.WEB_DIR)
SERVER = WEB.parent / "server"
MINE = ["sessions.js", "files.js", "files-manage.js", "roadmap.js", "terminal.js", "project.js", "sessions-conv.js", "sessions-new.js", "sessions-order.js", "sessions-tree.js", "progress.js"]
NODE = shutil.which("node")


def source(name):
    return (WEB / name).read_text(encoding="utf-8")


def bridge_methods():
    names = set()
    for p in SERVER.glob("bridge*.py"):
        names |= set(re.findall(r'"([a-z_]+\.[a-z_]+)":', p.read_text(encoding="utf-8")))
    # liens de partage : traités par le serveur web (ccs-auth), pas par le pont
    web_py = (SERVER / "web.py").read_text(encoding="utf-8")
    names |= set(re.findall(r'"(share\.[a-z_]+)"', web_py.split("SHARE_METHODS = ")[1].split("\n")[0]))
    return names


@unittest.skipUnless(NODE, "node absent")
class SessionsWebTest(unittest.TestCase):
    def test_empty_stage_centered_without_stretched_button(self):
        """Aucun chat ouvert : le message occupe la zone et reste centré ; la rangée de boutons ne
        s'étire pas sur toute la hauteur (bouton « Nouvelle session » géant)."""
        css = (WEB / "style.css").read_text()
        self.assertTrue(re.search(r"\.stage > \.state \{[^}]*flex: 1;", css), "état vide pas étendu")
        state = re.search(r"\n\.state \{([^}]*)\}", css).group(1)
        self.assertIn("align-content: center", state)

    def test_sections_fold(self):
        """« Projets » et « Conversations récentes » se replient d'un clic, état gardé."""
        js = (WEB / "sessions.js").read_text()
        for s in ('foldHead("projets", "Projets", foldP)', 'foldHead("conversations", "Conversations récentes", foldC)',
                  "ccs-fold-${key}", "foldP ? [] : projects", "foldC ? [] : convs", 'aria-expanded'):
            self.assertIn(s, js)
        self.assertIn(".fold-toggle", (WEB / "sessions.css").read_text())

    def test_split_view_and_side_handle(self):
        """Vue partagée (menu de l'onglet, bouton, poignée entre les volets) ; poignée du panneau
        latéral hors de la zone qui défile ; boutons des lignes de projet en icônes."""
        js = (WEB / "sessions.js").read_text()
        css = (WEB / "style.css").read_text()
        for s in ("Ouvrir à côté", "Fermer la vue partagée", "split-handle", "ccs-split-ratio",
                  "drop-zone", "if (dragId) showDropZone(); }, 0)", "hideDropZone();", "dropOn(id, where)"):
            self.assertIn(s, js)
        self.assertIn('el("aside", { class: "side" }, el("div", { class: "side-body" }', js)
        self.assertIn(".stage.split > .holder", css)
        self.assertIn(".drop-zone.paired .drop-hint.on-b", css)
        self.assertIn(".side-body", css)
        self.assertIn(".project-item .icon-btn", (WEB / "sessions.css").read_text())

    def test_short_titles_aligned_left(self):
        """Ligne de projet ou de conversation (bouton en grille) : le `justify-content: center` des
        boutons ne centre pas un titre court ; une colonne pleine largeur, texte à gauche."""
        css = (WEB / "sessions.css").read_text()
        for sel in (".project-open-btn", ".conv-main"):
            rule = re.search(r"\n" + re.escape(sel) + r" \{([^}]*)\}", css).group(1)
            self.assertIn("grid-template-columns: minmax(0, 1fr)", rule, sel)

    def test_modules_parse(self):
        for name in MINE:
            r = subprocess.run([NODE, "--input-type=module", "--check"], input=source(name),
                               text=True, capture_output=True, timeout=30)
            self.assertEqual(r.returncode, 0, f"{name}: {r.stderr}")

    def test_no_alert_confirm_or_raw_html(self):
        for name in MINE:
            text = source(name)
            self.assertIsNone(re.search(r"(?<![\w.])(alert|confirm|prompt)\(", text), name)
            self.assertNotIn("innerHTML", text, name)
            self.assertNotIn("eval(", text, name)
            self.assertIsNone(re.search(r"""setAttribute\(\s*["']on""", text), name)
            self.assertIsNone(re.search(r"""\bstyle\s*:\s*["'`]""", text), name)

    def test_rpc_methods_exist(self):
        known = bridge_methods()
        used = set()
        for name in MINE:
            used |= set(re.findall(r'''call\(\s*["']([a-z_]+\.[a-z_]+)["']''', source(name)))
        self.assertTrue({"projects.folders", "projects.account", "files.image", "files.search",
                         "conversations.rename", "conversations.cost", "roadmap.prompt"} <= used)
        self.assertEqual(sorted(used - known), [])

    def test_conversation_export(self):
        """Phase 72 : « Exporter en Markdown / PDF » dans le menu « ⋯ » et le clic droit ; boucle sur
        les morceaux de `conversations.export`, puis Blob typé remis au navigateur."""
        text = source("sessions-conv.js")
        self.assertEqual(text.count('exportConversation(ctx.api, c, "md")'), 2)
        self.assertEqual(text.count('exportConversation(ctx.api, c, "pdf")'), 2)
        body = text.split("export async function exportConversation")[1].split("// ---- renommer")[0]
        for token in ('"conversations.export", { path: c.path, format, offset: got }', "r.done",
                      "new Blob(parts, { type: r.mime })", "saveBlob(", 'kind: "error"', "note()"):
            self.assertIn(token, body)

    def test_new_session_options_and_project_route(self):
        text = source("sessions-new.js")
        for token in ("projects.folders", "accounts.switch", "localStorage", "chat.providers",
                      "form.default_rights", "form.dangerous", '"aria-label": "Effort"', "Terminal"):
            self.assertIn(token, text)
        # listes communes au bureau (chat_options.new_session_form), plus de copie en dur
        self.assertNotIn('"bypassPermissions"', text)
        self.assertNotIn('["opus", "Opus"]', text)
        self.assertIn('PROJECT_PREFIX = "projet/"', source("sessions.js"))

    def test_terminal_key_bar_has_required_keys(self):
        text = source("terminal.js")
        for key in ('"Échap"', '"Tab"', '"ctrl"', '"←"', '"|"', '"~"', '"/"', '"-"', "Coller", "Copier"):
            self.assertIn(key, text)
        self.assertNotIn(".catch(() => {})", text.split("send(data)")[1].split("type(data)")[0])

    def run_js(self, code):
        """Exécute `code` (module) à côté d'une copie des modules, déclarée « module » pour node."""
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("terminal.js", "dom.js", "icons.js", "sessions-order.js", "sessions-tree.js"):
                shutil.copy(WEB / name, Path(tmp) / name)
            (Path(tmp) / "package.json").write_text('{"type": "module"}')
            r = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True,
                               timeout=30, cwd=tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_control_char(self):
        out = self.run_js('import { controlChar as c } from "./terminal.js";'
                          'console.log(JSON.stringify([c("c"), c("C"), c("["), c("?"), c("1"), c("ab"), c("\\x1b[A")]));')
        self.assertEqual(out, '["\\u0003","\\u0003","\\u001b","\x7f","1","ab","\\u001b[A"]')

    ORDER_JS = ('const store = {}; globalThis.localStorage = { getItem: (k) => store[k] ?? null,'
                ' setItem: (k, v) => { store[k] = String(v); } };'
                'const o = await import("./sessions-order.js");'
                'const e = [["c1", { title: "Zeta", cwd: "/a/proj-b", state: "idle", sessionId: "s1", activeAt: 1 }],'
                ' ["c2", { title: "alpha", cwd: "/a/proj-a", state: "permission", sessionId: "s2", activeAt: 3 }],'
                ' ["term-1", { title: "Terminal", cwd: "/a/proj-a", term: true, activeAt: 2 }]];'
                'const ids = (l) => l.map(([k]) => k).join(",");')

    def test_session_sort_modes(self):
        out = self.run_js(self.ORDER_JS + 'console.log([o.getMode(), ...["manuel", "recent", "nom", "projet", "etat"]'
                          '.map((m) => ids(o.sortEntries(e, m)))].join(" "));')
        self.assertEqual(out, "manuel c1,c2,term-1 c2,term-1,c1 c2,term-1,c1 c2,term-1,c1 c2,c1,term-1")

    def test_session_manual_order_kept_and_switches_mode(self):
        """Déplacer une session passe en ordre manuel et garde l'ordre ; une session rouverte
        (nouvel identifiant de chat, même conversation) retrouve sa place ; une nouvelle va à la fin."""
        out = self.run_js(self.ORDER_JS + 'o.setMode("nom");'
                          'const a = o.move(e, "term-1", { target: "c1" });'
                          'const b = o.move(a, "c1", { delta: 1 });'
                          'const reopened = [["c9", { ...e[1][1] }], ["c8", { title: "new" }], ...e.filter(([k]) => k !== "c2")];'
                          'console.log(ids(a), ids(b), o.getMode(), ids(o.sortEntries(reopened)));')
        self.assertEqual(out, "term-1,c1,c2 term-1,c2,c1 manuel term-1,c9,c1,c8")

    def test_manual_order_survives_session_id_arrival(self):
        """Une session neuve n'a que son identifiant de chat ; sa conversation arrive après le premier
        échange : la place choisie à la main doit rester la même."""
        out = self.run_js(self.ORDER_JS + 'const n = [["a", { title: "A" }], ["b", { title: "B" }], ["c", { title: "C" }]];'
                          'const m = o.move(n, "c", { target: "a" });'
                          'const later = [["a", { title: "A", sessionId: "sa" }], ["b", { title: "B" }], ["c", { title: "C", sessionId: "sc" }]];'
                          'console.log(ids(m), ids(o.sortEntries(later)));')
        self.assertEqual(out, "c,a,b c,a,b")

    def test_archive_store_by_session_keys(self):
        """Archiver garde le choix par les clés de la session (chat et conversation) ; désarchiver l'efface."""
        out = self.run_js(self.ORDER_JS + 'const t = { sessionId: "s1" };'
                          'const a = o.isArchived("c1", t);'
                          'o.setArchived("c1", t, true);'
                          'const b = o.isArchived("c1", t), c = o.isArchived("c9", t), d = o.isArchived("c2", {});'
                          'o.setArchived("c1", t, false);'
                          'console.log(a, b, c, d, o.isArchived("c1", t));')
        self.assertEqual(out, "false true true false false")

    def test_sessions_page_uses_archive(self):
        text = source("sessions.js")
        for needle in ("archiveTab(id, !t.archived)", "visibleKeys()", "Archivées (", "isArchived(chatId, rec)"):
            self.assertIn(needle, text)
        self.assertIn(".tab.archived", source("sessions.css"))

    def test_sessions_page_uses_order(self):
        text = source("sessions.js")
        self.assertIn("sortEntries([...tabs])", text)
        # `t.label` est un élément de l'onglet : passé à markSigns, il quitterait l'onglet
        self.assertNotIn("markSigns(t)", text)
        self.assertIn('dragProps(chatId, "x")', text)
        self.assertIn('dragProps(id, "y")', text)
        self.assertIn('"/sessions-order.js"', source("sw.js"))

    TREE_JS = ('const store = {}; globalThis.localStorage = { getItem: (k) => store[k] ?? null,'
               ' setItem: (k, v) => { store[k] = String(v); } };'
               'const t = await import("./sessions-tree.js");')

    def test_drag_survives_redraw_and_never_leaves_page(self):
        """Firefox : une ligne détruite pendant le geste l'annule ; du « text/plain » lâché à côté est cherché en ligne."""
        js = (WEB / "sessions.js").read_text()
        self.assertNotIn('setData("text/plain"', js)
        draw = js[js.index("function renderRunning()"):]
        self.assertLess(draw.index("if (redraw) return;"), draw.index("clear(running)"))
        end = js[js.index("function endDrag()"):js.index("function dragProps(")]
        self.assertLess(end.index("dragId = null"), end.index("renderRunning()"))
        self.assertIn('removeEventListener("mousemove", onFreeMouse)', js)

    def test_tree_tab_keys(self):
        """Clé d'onglet : brute sur la machine pilotée, « m~machine~id » ailleurs, même si l'id contient « ~ »."""
        out = self.run_js(self.TREE_JS + 'console.log(JSON.stringify([t.tabKey("pc", "pc", "c1"), t.tabKey("pc", "vps", "c1"),'
                          ' t.tabKey("pc", "vps", "a~b"), t.splitKey("pc", "c1"), t.splitKey("pc", "m~vps~c1"),'
                          ' t.splitKey("pc", t.tabKey("pc", "vps", "a~b")), t.splitKey("pc", "m~~x")]));')
        self.assertEqual(json.loads(out), ["c1", "m~vps~c1", "m~vps~a~b", {"machine": "pc", "rid": "c1"},
                                           {"machine": "vps", "rid": "c1"}, {"machine": "vps", "rid": "a~b"},
                                           {"machine": "", "rid": "x"}])

    def test_tree_project_sub(self):
        out = self.run_js(self.TREE_JS + 'console.log(JSON.stringify([t.projectSub("pc", "pc", "/a/b"), t.projectSub("pc", "vps", "/a/b"),'
                          ' t.parseProject("pc", "projet//a/b"), t.parseProject("pc", "projet~vps//a/b"),'
                          ' t.parseProject("pc", "fichiers"), t.parseProject("pc", null)]));')
        self.assertEqual(json.loads(out), ["projet//a/b", "projet~vps//a/b", {"machine": "pc", "cwd": "/a/b"},
                                           {"machine": "vps", "cwd": "/a/b"}, None, None])

    def test_tree_roots(self):
        """« Ce serveur » toujours là, la machine pilotée d'abord, ajoutée si elle manque."""
        out = self.run_js(self.TREE_JS + 'const ms = [{ id: "pc", name: "PC" }, { id: "vps", name: "VPS" }, null, { name: "sans id" }];'
                          'const ids = (l) => l.map((m) => m.id || "-").join(",");'
                          'const miss = t.roots("laptop", ms, "Laptop");'
                          'console.log(ids(t.roots("vps", ms)), ids(t.roots("", ms)), ids(miss), miss[0].name,'
                          ' t.roots("", [])[0].name);')
        self.assertEqual(out, "vps,-,pc -,pc,vps laptop,-,pc,vps Laptop Ce serveur")

    def test_tree_is_open(self):
        out = self.run_js(self.TREE_JS + 'const tr = { open: {} };'
                          'const a = [t.isOpen(tr, "pc", "pc"), t.isOpen(tr, "vps", "pc")];'
                          'tr.open.pc = false; tr.open.vps = true;'
                          'console.log(JSON.stringify([...a, t.isOpen(tr, "pc", "pc"), t.isOpen(tr, "vps", "pc")]));')
        self.assertEqual(json.loads(out), [True, False, False, True])

    def test_tree_load_save(self):
        out = self.run_js(self.TREE_JS + 'const empty = t.loadTree();'
                          't.saveTree({ open: { vps: true }, attached: ["vps", 3] });'
                          'const back = t.loadTree();'
                          'store["ccs.sessions.tree"] = "{pas du json";'
                          'const bad = t.loadTree();'
                          'store["ccs.sessions.tree"] = "null";'
                          'console.log(JSON.stringify([empty, back, bad, t.loadTree()]));')
        self.assertEqual(json.loads(out), [{"open": {}, "attached": []}, {"open": {"vps": True}, "attached": ["vps"]},
                                           {"open": {}, "attached": []}, {"open": {}, "attached": []}])


if __name__ == "__main__":
    unittest.main()


class ManageProjectsAndTrashTest(unittest.TestCase):
    def test_web_add_remove_project_and_trash(self):
        """Web (phase 15) : ajouter un projet (dossier existant ou nouveau, git init), le retirer
        de la liste, supprimer une conversation (corbeille 30 jours) et la restaurer."""
        js = (WEB / "sessions-manage.js").read_text(encoding="utf-8")
        for rpc_name in ("projects.add", "projects.remove", "projects.rename", "conversations.trash",
                         "trash.list", "trash.restore"):
            self.assertIn(f'"{rpc_name}"', js)
        sessions = (WEB / "sessions.js").read_text(encoding="utf-8")
        self.assertIn("./sessions-manage.js", sessions)
        self.assertIn("Ajouter un projet", sessions)
        self.assertIn("Corbeille", sessions)
        conv = (WEB / "sessions-conv.js").read_text(encoding="utf-8")
        self.assertIn("ctx.trash", conv)
        self.assertIn("/sessions-manage.js", (WEB / "sw.js").read_text(encoding="utf-8"))


def run_dom(body):
    """Exécute `body` dans node avec le faux DOM (tests/web_dom.mjs) ; `out` est renvoyé en JSON."""
    tmp = Path(tempfile.mkdtemp(prefix="ccs-websessions-"))
    try:
        for p in WEB.glob("*.js"):
            shutil.copy(p, tmp / p.name)
        shutil.copy(Path(__file__).with_name("web_dom.mjs"), tmp / "web_dom.mjs")
        (tmp / "package.json").write_text('{"type": "module"}')
        script = tmp / "scenario.mjs"
        script.write_text('import { installDom, settle } from "./web_dom.mjs";\ninstallDom();\n'
                          "let out = null;\n" + body
                          + "\nprocess.stdout.write(JSON.stringify(out) + '\\n'); process.exit(0);\n",
                          encoding="utf-8")
        r = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60, cwd=tmp)
        if r.returncode:
            raise AssertionError(r.stderr[-1500:])
        return json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(NODE, "node absent")
class RenameProjectWebTest(unittest.TestCase):
    def test_rename_project_calls_bridge_and_shows_errors(self):
        """« Renommer… » : nom vide refusé sur place, erreur du pont affichée dans la fenêtre,
        puis projects.rename avec le chemin et le nouveau nom ; onDone reçoit le nouveau chemin."""
        out = run_dom("""
const calls = [];
let fail = true;
const api = { call: async (m, p) => { calls.push([m, p]);
  if (fail) { fail = false; throw new Error("Ce projet est en cours d'utilisation : 1 chat(s) ouvert(s)."); }
  return { cwd: "/w/neuf", old: p.path }; } };
const { renameProject } = await import("./sessions-manage.js");
let done = null;
const promise = renameProject(api, { cwd: "/w/vieux", name: "vieux" }, { onDone: (c) => { done = c; } });
await settle();
const input = document.querySelector("dialog.sheet form.rename input");
const form = document.querySelector("dialog.sheet form.rename");
const msg = () => document.querySelector("dialog.sheet p.message").textContent;
const first = input.value;
input.value = "   ";
form.dispatchEvent(new Event("submit"));
await settle();
const empty = msg();
input.value = " neuf ";
form.dispatchEvent(new Event("submit"));
await settle();
const busy = msg();
form.dispatchEvent(new Event("submit"));
const cwd = await promise;
out = { first, empty, busy, cwd, done, calls, open: !!document.querySelector("dialog.sheet") };
""")
        self.assertEqual(out["first"], "vieux")
        self.assertEqual(out["empty"], "Donne un nom au dossier.")
        self.assertIn("en cours d'utilisation", out["busy"])
        self.assertEqual(out["cwd"], "/w/neuf")
        self.assertEqual(out["done"], "/w/neuf")
        self.assertEqual(out["calls"], [["projects.rename", {"path": "/w/vieux", "name": "neuf"}]] * 2)
        self.assertFalse(out["open"])

    def test_same_name_does_nothing(self):
        """Nom inchangé : la fenêtre se ferme sans appeler le pont."""
        out = run_dom("""
const calls = [];
const api = { call: async (m) => { calls.push(m); return {}; } };
const { renameProject } = await import("./sessions-manage.js");
const promise = renameProject(api, { cwd: "/w/vieux", name: "vieux" });
await settle();
document.querySelector("dialog.sheet form.rename").dispatchEvent(new Event("submit"));
out = { cwd: await promise, calls };
""")
        self.assertEqual(out, {"cwd": None, "calls": []})


@unittest.skipUnless(NODE, "node absent")
class MarketOptionWebTest(unittest.TestCase):
    def test_market_option_opens_in_market_workspace(self):
        """L'option « Market » de la nouvelle session ouvre le chat dans le dossier du marché."""
        out = run_dom("""
const calls = [];
const api = { call: async (m) => { calls.push(m);
  if (m === "market.workspace") return { cwd: "/ws/market" };
  if (m === "projects.folders") return { folders: [] };
  return {}; } };
const { newSession } = await import("./sessions-new.js");
let opened = null;
newSession(api, { onOpen: async (cwd) => { opened = cwd; return true; }, onTerm: () => {} });
await settle();
const box = [...document.querySelectorAll("input")].find((i) => i.type === "checkbox"
  && i.parentNode.textContent.includes("Market"));
box.checked = true;
box.dispatchEvent(new Event("change"));
const go = [...document.querySelectorAll("button")].find((b) => b.textContent === "Ouvrir un chat");
go.click();
await settle(20);
out = { opened, asked: calls.includes("market.workspace") };
""")
        self.assertEqual(out, {"opened": "/ws/market", "asked": True})


@unittest.skipUnless(NODE, "node absent")
class ShareConversationWebTest(unittest.TestCase):
    def test_share_sheet_creates_link_and_copies(self):
        """« Partager » : durée choisie (7 jours = 168 h), share.create sur le journal, erreur du pont
        affichée dans la feuille, puis lien affiché, copié, et date d'expiration lisible."""
        out = run_dom("""
const calls = [];
let fail = true;
const api = { call: async (m, p) => { calls.push([m, p]);
  if (fail) { fail = false; throw new Error("Partage refusé depuis une autre machine."); }
  return { token: "abc", url: "https://ccs.exemple/p/abc", expires: 1800000000 }; } };
const { shareConversation } = await import("./sessions-conv.js");
shareConversation(api, "/j/conv.jsonl", "Ma conversation");
await settle();
const btn = (t) => [...document.querySelectorAll("dialog.sheet button")].find((b) => b.textContent === t);
const durations = [...document.querySelectorAll("dialog.sheet .theme-choice button")].map((b) => b.textContent);
btn("7 jours").click();
btn("Créer le lien").click();
await settle();
const error = document.querySelector("dialog.sheet .form-error")?.textContent;
btn("Créer le lien").click();
await settle();
const url = document.querySelector("dialog.sheet input.share-url")?.getAttribute("value");
const expiry = [...document.querySelectorAll("dialog.sheet p")].map((p) => p.textContent).find((t) => t.startsWith("Expire le"));
btn("Copier").click();
await settle();
out = { durations, error, url, expiry: !!expiry, copied: navigator.clipboard.text, calls };
""")
        self.assertEqual(out["durations"], ["1 h", "24 h", "7 jours", "30 jours"])
        self.assertIn("autre machine", out["error"])
        self.assertEqual(out["url"], "https://ccs.exemple/p/abc")
        self.assertTrue(out["expiry"])
        self.assertEqual(out["copied"], "https://ccs.exemple/p/abc")
        self.assertEqual(out["calls"], [["share.create", {"conversation": "/j/conv.jsonl", "hours": 168}]] * 2)
