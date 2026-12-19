"""Lecture hors ligne (offline-store.js, offline-view.js) : logique pure testée avec node, copie en
mémoire (repli sans IndexedDB) et contrôles statiques du câblage (service worker, déconnexion,
file d'envoi, serveur injoignable)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ccs_app.server import web

WEB = Path(web.WEB_DIR)
NODE = shutil.which("node")

_COPY = None

# localStorage minimal (node n'en a pas, ou un qui exige un fichier)
STORAGE = """
const _ls = new Map();
Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
  getItem: (k) => (_ls.has(k) ? _ls.get(k) : null), setItem: (k, v) => _ls.set(k, String(v)),
  removeItem: (k) => _ls.delete(k) } });
"""


def _copy():
    global _COPY
    if _COPY is None:
        _COPY = Path(tempfile.mkdtemp(prefix="ccs-webjs-"))
        for p in WEB.glob("*.js"):
            shutil.copy(p, _COPY / p.name)
        (_COPY / "package.json").write_text('{"type": "module"}')
    return _COPY


def tearDownModule():
    if _COPY is not None:
        shutil.rmtree(_COPY, ignore_errors=True)


def node(body):
    """Exécute `body` (corps async, `m` = offline-store.js) et renvoie le JSON de sa valeur."""
    uri = (_copy() / "offline-store.js").as_uri()
    script = (f"{STORAGE}\nimport * as m from {json.dumps(uri)};\n"
              f"const out = await (async () => {{ {body} }})();\nconsole.log(JSON.stringify(out));")
    r = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr[-600:])
    return json.loads(r.stdout)


@unittest.skipUnless(NODE, "node absent")
class PureTest(unittest.TestCase):
    def test_chat_key_depends_on_account_and_machine(self):
        self.assertEqual(node('return m.chatKey("ana", "", "c1");'), "ana||c1")
        self.assertNotEqual(node('return m.chatKey("ana", "pc", "c1");'), node('return m.chatKey("bob", "pc", "c1");'))

    def test_trim_keeps_last_messages(self):
        r = node('return m.trimMessages(Array.from({length: 250}, (_, i) => ({role: "user", text: "m" + i})));')
        self.assertEqual(len(r), 200)
        self.assertEqual(r[0]["text"], "m50")
        self.assertEqual(r[-1]["text"], "m249")

    def test_trim_limits_total_size_and_big_html(self):
        r = node('return m.trimMessages([{role: "claude", text: "a".repeat(80)}, {role: "claude", text: "b".repeat(80)}], 200, 100);')
        self.assertEqual([x["text"][0] for x in r], ["b"])
        r = node('return m.trimMessages([{role: "claude", text: "t", html: "x".repeat(m.MAX_HTML + 1)}]);')
        self.assertEqual(r[0]["html"], "")
        r = node('return m.trimMessages([{role: "autre", text: "t", pending: true}]);')
        self.assertEqual(r, [{"role": "claude", "text": "t", "html": "", "pending": True}])

    def test_prune_drops_oldest(self):
        r = node('return m.pruneChats(Array.from({length: 22}, (_, i) => ({key: "k" + i, updated: i})));')
        self.assertEqual(sorted(r), ["k0", "k1"])

    def test_banner_text(self):
        r = node('return m.bannerText(new Date(2026, 11, 12, 9, 5).getTime(), new Date(2026, 11, 12, 10).getTime());')
        self.assertEqual(r, "Hors ligne — copie du 12/12 à 09:05")
        r = node('return m.bannerText(new Date(2025, 0, 3, 18, 30).getTime(), new Date(2026, 0, 1).getTime());')
        self.assertEqual(r, "Hors ligne — copie du 03/01/2025 à 18:30")
        self.assertIn("aucune copie", node("return m.bannerText(null);"))


@unittest.skipUnless(NODE, "node absent")
class StoreTest(unittest.TestCase):
    def test_keeps_twenty_chats_per_account(self):
        r = node("""
          await m.setUser("ana");
          for (let i = 0; i < 23; i++) await m.saveChat({ id: "c" + i, title: "Chat " + i, messages: [{ role: "user", text: "x" }] });
          const list = await m.listChats();
          return { n: list.length, count: list[0].count, ids: list.map((e) => e.id) };""")
        self.assertEqual(r["n"], 20)
        self.assertEqual(r["count"], 1)
        self.assertNotIn("c0", r["ids"])
        self.assertIn("c22", r["ids"])

    def test_copy_bound_to_account(self):
        r = node("""
          await m.setUser("ana");
          const e = await m.saveChat({ id: "c1", chatId: "x", messages: [{ role: "claude", text: "salut", html: "<p>salut</p>" }] });
          const mine = await m.getChat(e.key);
          await m.setUser("bob");
          return { mine: mine.messages[0].html, other: await m.getChat(e.key), list: (await m.listChats()).length };""")
        self.assertEqual(r, {"mine": "<p>salut</p>", "other": None, "list": 0})

    def test_clear_all_on_logout(self):
        r = node("""
          await m.setUser("ana");
          await m.saveChat({ id: "c1", messages: [{ role: "user", text: "x" }] });
          await m.clearAll();
          return { user: m.lastUser(), list: (await m.listChats("ana")).length };""")
        self.assertEqual(r, {"user": "", "list": 0})

    def test_nothing_saved_without_account_or_messages(self):
        r = node("""
          const a = await m.saveChat({ id: "c1", messages: [{ role: "user", text: "x" }] });
          await m.setUser("ana");
          const b = await m.saveChat({ id: "c2", messages: [] });
          return [a, b];""")
        self.assertEqual(r, [None, None])


class WiringTest(unittest.TestCase):
    def read(self, name):
        return (WEB / name).read_text(encoding="utf-8")

    def test_service_worker_caches_offline_modules(self):
        sw = self.read("sw.js")
        self.assertIn('const CACHE = "ccs-dev";', sw)
        self.assertIn('"/offline-store.js"', sw)
        self.assertIn('"/offline-view.js"', sw)

    def test_logout_clears_copy(self):
        app = self.read("app.js")
        self.assertIn("clearAll", app)
        self.assertIn("setUser(", app)

    def test_pending_send_state(self):
        chat = self.read("chat.js")
        self.assertIn("export function markSend", chat)
        self.assertIn("saveChat(", chat)
        self.assertIn("en attente d'envoi", chat.lower())

    def test_unreachable_server_is_not_a_logout(self):
        self.assertIn("r.status >= 500", self.read("api.js"))

    def test_sessions_shows_offline_view(self):
        s = self.read("sessions.js")
        self.assertIn('from "./offline-view.js"', s)
        self.assertIn('api.on("offline"', s)

    def test_graphite_no_blue(self):
        s, c = self.read("sessions.css"), self.read("chat.css")
        css = s[s.index("Hors ligne :"):] + c[c.index("Message écrit hors ligne"):]
        self.assertNotRegex(css.lower(), r"#[0-9a-f]{3,6}\b|gradient")
