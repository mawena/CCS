"""Comptes du VPS sur un PC relié (`mesh_accounts`) : accord, secret, fichiers permis, puis échange
réel en HTTP entre deux dossiers personnels séparés (127.0.0.1 joue le VPS, 127.0.0.2 le PC)."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

from ccs_app import account_sync, distant, mesh_accounts as m, mesh_join, mesh_load, mesh_pilot, mesh_server, network, settings

# jamais le vrai service du PC qui lance les tests
mesh_pilot.enable_keyboard.__defaults__ = ("/absent",)
mesh_pilot.enable_players.__defaults__ = ("/absent",)

from .helpers import HomeTestCase

ROOT = Path(__file__).resolve().parent.parent
SECRET = "s" * 43
KEY = "ssh-ed25519 " + "A" * 68 + " ccs@vps"

# Le PC : même code que le service, avec un faux `tailscale`.
PC = """
import json, sys
from ccs_app import mesh_accounts as m, mesh_pilot
mesh_pilot.offer.__defaults__ = (sys.executable,)
mesh_pilot.enable_keyboard.__defaults__ = ("/absent",)
mesh_pilot.enable_players.__defaults__ = ("/absent",)
c = m.Client(status=lambda: {"peers": [{"name": m.SERVER_NODE, "online": True, "ips": ["127.0.0.1"]}]},
             link=lambda: {"state": "relie", "ip": "127.0.0.2"}, port=int(sys.argv[1]))
out = [c.step() for _ in range(int(sys.argv[2]))]
print(json.dumps({"got": out, "last": m.last(), "text": m.text()}))
"""


def account(home, name, token, expires, active=False):
    acc = {"accountUuid": "u-" + name, "organizationUuid": "o", "emailAddress": name + "@exemple.test"}
    oauth = {"claudeAiOauth": {"accessToken": token, "refreshToken": "r-" + token, "expiresAt": expires}}
    d = Path(home) / ".claude-accounts" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "account.json").write_text(json.dumps(acc))
    (d / "oauth.json").write_text(json.dumps(oauth))
    if active:
        (Path(home) / ".claude").mkdir(exist_ok=True)
        (Path(home) / ".claude/.credentials.json").write_text(json.dumps(oauth))
        (Path(home) / ".claude.json").write_text(json.dumps({"oauthAccount": acc}))


class AdmitTest(HomeTestCase):
    def test_unknown_device_waits_and_is_told_once(self):
        self.assertEqual(m.admit("k", "pc", SECRET), (m.PENDING, True))
        self.assertEqual(m.admit("k", "pc", SECRET), (m.PENDING, False))
        m.set_state("k", "pc", m.APPROVED)
        self.assertEqual(m.admit("k", "pc", SECRET), (m.APPROVED, False))

    def test_other_secret_never_gets_in(self):
        m.set_state("k", "pc", m.APPROVED)
        self.assertEqual(m.admit("k", "pc", SECRET)[0], m.APPROVED)
        self.assertEqual(m.admit("k", "pc", "x" * 43), (m.PENDING, True))
        self.assertEqual(m.admit("k", "pc", SECRET)[0], m.APPROVED)        # le vrai continue
        self.assertEqual(m.states([{"name": "pc", "mkey": "k"}])["pc"]["state"], m.PENDING)
        m.set_state("k", "pc", m.APPROVED)                                 # nouvel accord : secret reposé
        self.assertEqual(m.admit("k", "pc", "x" * 43)[0], m.APPROVED)
        self.assertEqual(m.admit("k", "pc", SECRET)[0], m.PENDING)

    def test_other_secret_gone_is_forgotten(self):
        m.set_state("k", "pc", m.APPROVED)
        m.admit("k", "pc", SECRET)
        m.admit("k", "pc", "x" * 43, now=lambda: 1000)
        nodes = [{"name": "pc", "mkey": "k"}]
        self.assertEqual(m.states(nodes, now=lambda: 1030)["pc"]["state"], m.PENDING)
        self.assertEqual(m.states(nodes, now=lambda: 1000 + m.AGAIN_S)["pc"]["state"], m.APPROVED)

    def test_first_secret_is_shared_by_simultaneous_processes(self):
        code = "from ccs_app import mesh_accounts as m; input(); print(m._secret())"
        ps = [subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE) for _ in range(6)]
        for p in ps:
            p.stdin.write("\n")
            p.stdin.flush()
        self.assertEqual(len({p.communicate()[0].strip() for p in ps}), 1)

    def test_secret_required_and_registry_private(self):
        for bad in (None, "", "court", 5):
            with self.assertRaises(m.AccountsError):
                m.admit("k", "pc", bad)
        m.admit("k", "pc", SECRET)
        self.assertEqual(m.registry_path().stat().st_mode & 0o777, 0o600)
        self.assertNotIn(SECRET, m.registry_path().read_text())

    def test_refused_and_pending_receive_nothing(self):
        for state in (m.PENDING, m.REFUSED):
            m.set_state("k", "pc", state)
            self.assertEqual(m.answer({"secret": SECRET, "view": {}}, ("k", "pc")), {"state": state})

    def test_registered_from_ccs_is_approved_then_forgotten(self):
        def run(argv, **_kw):
            out = {"register": {"given_name": "pc", "machine_key": "mkey:1"}}.get(argv[2], [])
            if argv[1:3] == ["nodes", "list"]:
                out = [{"id": 3, "name": "pc", "given_name": "pc", "machine_key": "mkey:1"}]
            return subprocess.CompletedProcess(argv, 0, json.dumps(out), "")
        network.register("hskey-authreq-abcdef123", run=run)
        self.assertEqual(m.states(network.server_nodes(run)), {})          # un téléphone ne demande rien
        self.assertEqual(m.admit("mkey:1", "pc", SECRET), (m.APPROVED, False))
        network.set_accounts("pc", False, run=run)
        self.assertEqual(m.admit("mkey:1", "pc", SECRET)[0], m.REFUSED)
        network.remove("pc", run=run)
        self.assertEqual(m.admit("mkey:1", "pc", SECRET)[0], m.PENDING)

    def test_only_connection_files_travel(self):
        files = [account_sync.CODEX_AUTH]
        items = {account_sync.CODEX_AUTH: 1, ".config/deepseek/cle": 2, ".ssh/authorized_keys": 3,
                 "../x/cle": 4, ".config/../.ssh/cle": 5, ".config/a/b/cle": 6, ".bashrc": 7}
        self.assertEqual(set(m._only(items, files)), {account_sync.CODEX_AUTH, ".config/deepseek/cle"})


class LoadTest(HomeTestCase):
    def test_false_measures_are_dropped(self):
        ok = {"cores": 4, "load": 0.5, "mem_used": 1, "mem_total": 4}
        for bad in (None, [], {}, {**ok, "cores": 0}, {**ok, "load": "x"}, {**ok, "load": float("nan")},
                    {**ok, "mem_used": 5}, {**ok, "cores": True}, {**ok, "load": -1}):
            mesh_load.record("pc", bad)
        self.assertEqual(mesh_load.recent(), {})
        mesh_load.record("pc", {**ok, "autre": "x" * 9999})
        self.assertEqual({k: v for k, v in mesh_load.recent()["pc"].items() if k != "at"}, ok)
        self.assertIsNotNone(mesh_load.clean(mesh_load.read()))


class ServiceTest(HomeTestCase):
    def test_only_the_network_owner_serves(self):
        made = []
        link = {"state": mesh_join.ON, "ip": "100.64.0.1", "operator": "autre"}
        s = m.Service(link=lambda: link, is_server=lambda: True, installed=lambda: True, client=mock.Mock(),
                      server=lambda ip, on_ask: made.append(ip) or mock.Mock())
        with mock.patch.dict(os.environ):
            os.environ.pop("CCS_NO_ACCOUNT_SYNC", None)
            s.step()
            self.assertEqual(made, [])
            import getpass
            link["operator"] = getpass.getuser()
            s.step()
            s.step()
        self.assertEqual(made, ["100.64.0.1"])

    def test_pc_not_linked_sends_nothing(self):
        for st in (mesh_join.OFF, mesh_join.FOREIGN, mesh_join.PENDING):
            c = m.Client(status=mock.Mock(side_effect=AssertionError), link=lambda st=st: {"state": st, "ip": "1"})
            self.assertIsNone(c.step())
        m.set_wanted(False)
        mesh_pilot.set_wanted(False)
        self.assertIsNone(m.Client(link=mock.Mock(side_effect=AssertionError)).step())


class ExchangeTest(HomeTestCase):
    """Deux vraies machines simulées ; seuls `tailscale whois` et l'état du réseau sont faux."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pc = Path(tmp.name)
        self.asked = []
        self.peer = ("mkey:pc", "srv-home")
        self.httpd = m.Server("127.0.0.1", 0, on_ask=self.asked.append, who=lambda ip, _p: self.peer)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        account(self.home, "mawena3", "vps", 2000, active=True)
        self.auth = []                                 # jamais le vrai ccs-auth de cette machine
        ask = mock.patch.object(mesh_server, "ask", self.fake_ask)
        ask.start()
        self.addCleanup(ask.stop)

    def fake_ask(self, method, **params):
        self.auth.append((method, params))
        return {"url": "https://ccs.exemple.test", "user": "alice", "token": f"jeton{len(self.auth)}"}

    def servers(self):
        try:
            return json.loads((self.pc / ".claude-accounts/servers.json").read_text())
        except FileNotFoundError:
            return []

    def test_approved_pc_gets_the_server_once_and_loses_it_when_refused(self):
        self.step()
        self.assertEqual((self.auth, self.servers()), ([], []))              # pas encore accepté
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        self.step(times=2)
        self.assertEqual(self.auth, [("pc_token", {"name": "srv-home", "replace": ""})])
        self.assertEqual([(s["name"], s["user"], s["token"]) for s in self.servers()],
                         [("ccs.exemple.test", "alice", "jeton1")])
        self.assertEqual((self.pc / ".claude-accounts/servers.json").stat().st_mode & 0o777, 0o600)
        m.set_state("mkey:pc", "srv-home", m.REFUSED)
        self.assertEqual(self.auth[-1], ("pc_revoke", {"token_id": mesh_server.token_id("jeton1")}))
        m.set_state("mkey:pc", "srv-home", m.APPROVED)                        # accepté de nouveau
        self.step()
        self.assertEqual([s["token"] for s in self.servers()], ["jeton3"])
        m.forget("mkey:pc")
        self.assertEqual(self.auth[-1], ("pc_revoke", {"token_id": mesh_server.token_id("jeton3")}))

    def test_server_chosen_or_removed_by_hand_is_left_alone(self):
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        self.step()
        path = self.pc / ".claude-accounts/servers.json"
        path.write_text("[]")
        self.step()
        self.assertEqual((len(self.auth), self.servers()), (1, []))
        mine = [{"name": "a", "url": "https://a", "user": "u", "token": "t"}]
        path.write_text(json.dumps(mine))
        (self.pc / ".claude-accounts/settings.json").unlink(missing_ok=True)
        self.step()
        self.assertEqual((len(self.auth), self.servers()), (1, mine))

    def test_root_request_rings_only_for_an_approved_pc(self):
        from ccs_app import root_keeper
        body = {"secret": SECRET, "root": True}
        with mock.patch.object(root_keeper, "request") as req:
            self.assertEqual(m.answer(body, ("k2", "pc2")), {"state": m.PENDING})
            req.assert_not_called()
            m.set_state("k2", "pc2", m.APPROVED)
            self.assertEqual(m.answer(dict(body, machine="srv-mawena-cloud"), ("k2", "pc2")), {"state": m.APPROVED})
            req.assert_called_once_with("ring", machine="pc2")          # nom du réseau maillé, pas le sien
            req.side_effect = OSError()
            self.assertEqual(m.answer(body, ("k2", "pc2")), {"state": m.APPROVED})

    def test_ring_leaves_only_from_a_linked_pc(self):
        client = mock.Mock(**{"_peer.return_value": ("v", "p"), "_post.return_value": {"state": m.APPROVED}})
        yes, no = (lambda: True), (lambda: False)
        with mock.patch.dict(os.environ, {"CCS_NO_ACCOUNT_SYNC": ""}):
            self.assertFalse(m.ring(client, yes, yes))                  # le VPS lui-même
            self.assertFalse(m.ring(client, no, no))
            client._post.assert_not_called()
            self.assertTrue(m.ring(client, yes, no))
            self.assertIs(client._post.call_args[0][1]["root"], True)

    def test_accounts_still_arrive_when_ccs_auth_is_down(self):
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        with mock.patch.object(mesh_server, "ask", side_effect=mesh_server.ServerError("arrêté")):
            self.step()
        self.assertEqual((self.token(self.pc), self.servers()), ("vps", []))
        self.step()
        self.assertEqual(len(self.servers()), 1)

    def step(self, times=1):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "CLAUDE", "CCS_"))}
        env.update(HOME=str(self.pc), PYTHONPATH=str(ROOT))
        r = subprocess.run([sys.executable, "-c", PC, str(self.httpd.server_address[1]), str(times)],
                           env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def token(self, home, name="mawena3"):
        d = json.loads((Path(home) / ".claude-accounts" / name / "oauth.json").read_text())
        return d["claudeAiOauth"]["accessToken"]

    def test_new_pc_waits_then_receives_the_account_and_is_logged_in(self):
        r = self.step()
        self.assertEqual((r["got"], r["last"]["state"], self.asked), ([None], m.PENDING, ["srv-home"]))
        self.assertFalse((self.pc / ".claude-accounts/mawena3").exists())
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        r = self.step(times=2)                        # second passage : rien à refaire
        self.assertLessEqual({"+mawena3", "mawena3"}, set(r["got"][0]))
        self.assertIsNone(r["got"][1])
        self.assertIn("mawena3", r["text"])
        self.assertEqual(self.token(self.pc), "vps")
        live = self.pc / ".claude/.credentials.json"   # Claude Code n'y avait jamais servi
        self.assertEqual(json.loads(live.read_text())["claudeAiOauth"]["accessToken"], "vps")
        self.assertEqual(live.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads((self.pc / ".claude.json").read_text())["oauthAccount"]["accountUuid"], "u-mawena3")
        self.assertTrue(m.states([{"name": "srv-home", "mkey": "mkey:pc"}])["srv-home"]["synced_at"])

    def test_load_travels_only_from_an_approved_pc(self):
        self.step()
        self.assertEqual(mesh_load.recent(), {})
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        self.step()
        self.assertEqual(set(mesh_load.recent()["srv-home"]), {*mesh_load.KEYS, "at"})
        self.assertEqual(mesh_load.recent(now=lambda: time.time() + mesh_load.FRESH_S), {})     # PC parti

    def test_approved_pc_can_be_driven_without_setup(self):
        with mock.patch.object(distant, "public_key", lambda: KEY):
            keys = self.pc / ".ssh/authorized_keys"
            self.step()
            self.assertFalse(keys.exists())                                  # pas encore accepté
            self.assertEqual(distant.load_overrides(), {})
            m.set_state("mkey:pc", "srv-home", m.APPROVED)
            self.step(times=2)
        self.assertEqual(keys.read_text(), f'from="127.0.0.1" {" ".join(KEY.split()[:2])} ccs-pilotage\n')
        self.assertEqual(keys.stat().st_mode & 0o777, 0o600)
        conf = distant.load_overrides()["srv-home"]
        self.assertEqual((conf["reseau"], conf["auto"], conf["pilot"]), ("srv-home", False, True))
        self.assertTrue(conf["user"])

    def test_renamed_pc_keeps_its_settings(self):
        distant.declare_mesh("srv-home", "mawena")
        ssh = Path(os.environ["HOME"]) / ".ssh"
        ssh.mkdir(exist_ok=True)
        (ssh / "known_hosts").write_text("ricochet-srv-home " + " ".join(KEY.split()[:2]) + "\n")
        distant.declare_mesh("mawena-srv-home-1", "mawena")                 # le PC s'est annoncé avant
        self.assertTrue(distant.rename_mesh("srv-home", "mawena-srv-home-1"))
        o = distant.load_overrides()
        self.assertEqual(list(dict.keys(o)), ["mawena-srv-home-1"])
        self.assertEqual((o["mawena-srv-home-1"]["was"], o["mawena-srv-home-1"]["reseau"]),
                         (["srv-home"], "mawena-srv-home-1"))
        self.assertEqual(distant.renamed("srv-home"), "mawena-srv-home-1")
        self.assertEqual(distant.renamed("autre"), "autre")
        self.assertIn("ricochet-mawena-srv-home-1 " + KEY.split()[0], (ssh / "known_hosts").read_text())
        self.assertFalse(distant.declare_mesh("mawena-srv-home-1", "mawena"))   # pas de doublon
        self.assertFalse(distant.rename_mesh("inconnu", "x"))

    def test_rights_of_new_chats_follow_the_server_once(self):
        self.assertFalse(m.follow_rights("manual"))
        self.assertTrue(m.follow_rights("bypassPermissions"))
        s = settings.load_settings()
        self.assertEqual(s["chat"]["rights"], "bypassPermissions")
        s["chat"]["rights"] = "plan"                                         # choix fait sur ce PC
        settings.save_settings(s)
        self.assertFalse(m.follow_rights("bypassPermissions"))
        self.assertEqual(settings.load_settings()["chat"]["rights"], "plan")
        self.assertFalse(m.follow_rights("n'importe quoi"))

    def test_server_found_under_its_next_name(self):
        c = m.Client(status=lambda: {"peers": [{"name": "mawena-srv-cloud-1", "online": True, "ips": ["127.0.0.1"]}]},
                     link=lambda: {"state": "relie", "ip": "127.0.0.2"})
        self.assertEqual(c._peer(), ("127.0.0.1", "127.0.0.2"))

    def test_newest_token_wins_both_ways_and_deletion_follows(self):
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        self.step()
        account(self.pc, "mawena3", "pc", 3000, active=True)          # jeton renouvelé sur le PC
        account(self.home, "autre", "a1", 1000)                       # compte ajouté sur le VPS
        self.step()
        self.assertEqual(self.token(self.home), "pc")
        self.assertEqual(self.token(self.pc, "autre"), "a1")
        account_sync.bury("autre", now=time.time() + 1)
        for f in (Path(self.home) / ".claude-accounts/autre").iterdir():
            f.unlink()
        (Path(self.home) / ".claude-accounts/autre").rmdir()
        self.step()
        self.assertFalse((self.pc / ".claude-accounts/autre").exists())

    def test_compromised_pc_cannot_write_elsewhere(self):
        m.set_state("mkey:pc", "srv-home", m.APPROVED)
        view = {"p": {}, "s": {}, "l": {}, "f": {".ssh/authorized_keys": {"m": 9e9, "d": "eA=="}}}
        m.answer({"secret": SECRET, "view": view}, self.peer)
        self.assertFalse((Path(self.home) / ".ssh/authorized_keys").exists())
        for bad in ([], {"p": [1]}, "x"):
            with self.assertRaises(m.AccountsError):
                m.answer({"secret": SECRET, "view": bad}, self.peer)

    def test_unknown_or_local_caller_refused(self):
        self.peer = None
        r = self.step_error()
        self.assertIn("appareil inconnu", r)

    def step_error(self):
        c = m.Client(status=lambda: {"peers": [{"name": m.SERVER_NODE, "online": True, "ips": ["127.0.0.1"]}]},
                     link=lambda: {"state": "relie", "ip": "127.0.0.2"}, port=self.httpd.server_address[1])
        with self.assertRaises(m.AccountsError) as e:
            c.step()
        return str(e.exception)

    def test_same_machine_refused(self):
        c = m.Client(status=lambda: {"peers": [{"name": m.SERVER_NODE, "online": True, "ips": ["127.0.0.1"]}]},
                     link=lambda: {"state": "relie", "ip": "127.0.0.1"}, port=self.httpd.server_address[1])
        with self.assertRaises(m.AccountsError):
            c.step()
