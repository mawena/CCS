"""ccs-auth : mot de passe Ubuntu + groupe + code, inscription du code, sessions, tickets.
Aucun vrai PAM ni systemd : vérification, lancement des ponts et horloge sont injectés."""

import asyncio
import hashlib
import hmac
import logging
import os
import pwd
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pyotp

from ccs_app import mesh_server
from ccs_app.server import auth, paths, rpc, totp
from ccs_app.server.shares import ShareStore, ticket_message
from ccs_app.server.tokens import TokenStore, session_hash

PASSWORDS = {"alice": "mot-de-passe-alice", "bob": "mot-de-passe-bob", "root": "racine"}
ALLOWED = {"alice"}
NOW = 1_700_000_000.0
REFUSED = {"status": "refused", "message": "Identifiant, mot de passe ou code incorrect. Un code ne sert qu'une fois : essaie avec le suivant."}


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        return self.t


class AuthTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-auth-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"CCS_SERVER_ROOT": self.tmp})
        env.start()
        self.addCleanup(env.stop)
        self.clock = Clock()
        self.spawned = []
        self.chowned = []
        self.svc = auth.AuthService(
            TokenStore(paths.sessions_file(), clock=self.clock),
            pam_check=lambda u, p: PASSWORDS.get(u) == p,
            allowed=lambda u: u in ALLOWED,
            spawn_bridge=lambda u: self.spawned.append(u),
            clock=self.clock, refuse_delay=0,
            chown=lambda path, user: self.chowned.append((str(path), user)))

    def code(self, user="alice"):
        return pyotp.TOTP(totp.load(user)).at(self.clock.t)

    async def enrolled(self, user="alice"):
        r = await self.svc.login({"user": user, "password": PASSWORDS[user], "ip": "1.1.1.1"})
        self.assertEqual(r["status"], "enroll")
        code = pyotp.TOTP(r["secret"]).at(self.clock.t)
        r = await self.svc.enroll({"pending": r["pending"], "code": code, "ip": "1.1.1.1"})
        self.assertEqual(r["status"], "ok")
        self.clock.t += 30          # le code d'inscription ne peut pas resservir
        return r

    async def test_first_login_enrolls_and_saves_secret_only_after_code(self):
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "ip": "1.1.1.1"})
        self.assertEqual(r["status"], "enroll")
        self.assertIn("<svg", r["qr_svg"])
        self.assertIsNone(totp.load("alice"))
        bad = await self.svc.enroll({"pending": r["pending"], "code": "000000", "ip": "1.1.1.1"})
        self.assertEqual(bad, REFUSED)
        self.assertIsNone(totp.load("alice"))
        ok = await self.svc.enroll({"pending": r["pending"], "code": pyotp.TOTP(r["secret"]).at(NOW),
                                    "ip": "1.1.1.1"})
        self.assertEqual(ok["status"], "ok")
        self.assertEqual(totp.load("alice"), r["secret"])
        self.assertEqual(self.spawned, ["alice"])

    async def test_pending_expires(self):
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "ip": "1.1.1.1"})
        self.clock.t += 601
        code = pyotp.TOTP(r["secret"]).at(self.clock.t)
        self.assertEqual(await self.svc.enroll({"pending": r["pending"], "code": code, "ip": "1"}), REFUSED)

    async def test_login_needs_code_then_ok(self):
        await self.enrolled()
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "ip": "1.1.1.1"})
        self.assertEqual(r, {"status": "code"})
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "code": self.code(),
                                  "ip": "1.1.1.1"})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["user"], "alice")
        self.assertNotIn("device", r)
        self.assertEqual(self.svc.tokens.check_session(r["session"]), "alice")

    async def test_code_cannot_be_replayed(self):
        await self.enrolled()
        code = self.code()
        login = {"user": "alice", "password": PASSWORDS["alice"], "code": code, "ip": "1.1.1.1"}
        self.assertEqual((await self.svc.login(login))["status"], "ok")
        self.assertEqual(await self.svc.login(login), REFUSED)            # même code rejoué
        self.clock.t += 30
        older = pyotp.TOTP(totp.load("alice")).at(self.clock.t - 60)
        self.assertEqual(await self.svc.login(dict(login, code=older)), REFUSED)
        self.assertEqual((await self.svc.login(dict(login, code=self.code())))["status"], "ok")

    async def test_expired_pending_purged_on_write(self):
        await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "ip": "1.1.1.1"})
        self.assertEqual(len(self.svc._pending), 1)
        self.clock.t += 601
        await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "ip": "1.1.1.1"})
        self.assertEqual(len(self.svc._pending), 1)

    async def test_same_answer_for_every_refusal(self):
        await self.enrolled()
        cases = [
            {"user": "alice", "password": "faux", "code": self.code()},
            {"user": "personne", "password": "x", "code": "123456"},
            {"user": "bob", "password": PASSWORDS["bob"], "code": "123456"},       # hors groupe
            {"user": "root", "password": PASSWORDS["root"], "code": "123456"},
            {"user": "alice", "password": PASSWORDS["alice"], "code": "000000"},    # mauvais code
            {"user": "../etc", "password": "x"},
            {"user": "", "password": ""},
        ]
        for i, c in enumerate(cases):
            r = await self.svc.login({**c, "ip": f"10.0.0.{i}"})
            self.assertEqual(r, REFUSED, c["user"])

    async def test_blocked_after_five_failures(self):
        await self.enrolled()
        for i in range(5):
            await self.svc.login({"user": "alice", "password": "faux", "ip": f"10.0.0.{i}"})
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "code": self.code(),
                                  "ip": "10.9.9.9"})
        self.assertEqual(r["status"], "blocked")
        self.assertGreater(r["retry_after"], 0)
        self.clock.t += 901
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "code": self.code(),
                                  "ip": "10.9.9.9"})
        self.assertEqual(r["status"], "ok")

    async def test_ip_blocked_whatever_user(self):
        for i in range(5):
            await self.svc.login({"user": f"u{i}", "password": "x", "ip": "6.6.6.6"})
        await self.enrolled()
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "code": self.code(),
                                  "ip": "6.6.6.6"})
        self.assertEqual(r["status"], "blocked")

    async def test_device_skips_code_not_password(self):
        await self.enrolled()
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "code": self.code(),
                                  "remember": True, "ip": "1.1.1.1"})
        dev = r["device"]
        r = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"], "device": dev,
                                  "ip": "1.1.1.1"})
        self.assertEqual(r["status"], "ok")
        r = await self.svc.login({"user": "alice", "password": "faux", "device": dev, "ip": "1.1.1.1"})
        self.assertEqual(r, REFUSED)

    async def test_ticket_matches_bridge_key(self):
        r = await self.enrolled()
        key = paths.bridge_key("alice").read_bytes()
        self.assertEqual(len(key), 32)
        self.assertEqual(oct(paths.bridge_key("alice").stat().st_mode & 0o777), "0o600")
        self.assertIn((str(paths.bridge_key("alice")), "alice"), self.chowned)
        expected = hmac.new(key, session_hash(r["session"]).encode(), hashlib.sha256).hexdigest()
        self.assertEqual(r["ticket"], expected)
        chk = await self.svc.check({"session": r["session"]})
        self.assertEqual(chk, {"user": "alice", "ticket": expected})

    async def test_planted_symlink_never_followed(self):
        """Le dossier du pont appartient à l'utilisateur : un lien posé à la place de la clé ne
        doit jamais faire écrire, changer les droits ou le propriétaire de sa cible."""
        r = await self.enrolled()
        victim = Path(self.tmp) / "fichier-de-root"
        victim.write_text("secret de root")
        os.chmod(victim, 0o640)
        key = paths.bridge_key("alice")
        good = key.read_bytes()
        key.unlink()
        os.symlink(victim, key)
        self.chowned.clear()
        chk = await self.svc.check({"session": r["session"]})
        self.assertEqual(victim.read_text(), "secret de root")
        self.assertEqual(oct(victim.stat().st_mode & 0o777), "0o640")
        self.assertNotIn(str(victim), [c[0] for c in self.chowned])
        self.assertFalse(key.is_symlink())
        self.assertEqual(key.read_bytes(), good)                 # la clé de référence n'a pas changé
        expected = hmac.new(good, session_hash(r["session"]).encode(), hashlib.sha256).hexdigest()
        self.assertEqual(chk["ticket"], expected)

    async def test_pam_called_even_for_refused_accounts(self):
        seen = []
        self.svc.pam_check = lambda u, p: (seen.append(u), PASSWORDS.get(u) == p)[1]
        for user in ("personne", "bob", "root"):
            await self.svc.login({"user": user, "password": "x", "ip": "1"})
        self.assertEqual(seen, ["personne", "bob", "root"])     # même durée : pas d'indice

    async def test_check_restarts_missing_bridge(self):
        r = await self.enrolled()
        self.spawned.clear()
        await self.svc.check({"session": r["session"]})
        self.assertEqual(self.spawned, ["alice"])          # pas de socket : relancé
        paths.bridge_socket("alice").parent.mkdir(parents=True, exist_ok=True)
        paths.bridge_socket("alice").touch()                # socket resté d'un pont arrêté
        await self.svc.check({"session": r["session"]})
        self.assertEqual(self.spawned, ["alice", "alice"])  # il ne répond pas : relancé
        self.svc.bridge_alive = lambda u: True
        await self.svc.check({"session": r["session"]})
        self.assertEqual(self.spawned, ["alice", "alice"])  # pont vivant : rien à faire

    async def test_logout_ends_session(self):
        r = await self.enrolled()
        await self.svc.logout({"session": r["session"]})
        with self.assertRaises(rpc.RpcError) as cm:
            await self.svc.check({"session": r["session"]})
        self.assertEqual(cm.exception.code, "refuse")

    async def test_app_token_flow(self):
        r = await self.enrolled()
        app = (await self.svc.app_token({"session": r["session"], "name": "PC du bureau"}))["token"]
        chk = await self.svc.check_app({"token": app})
        self.assertEqual(chk["user"], "alice")
        items = (await self.svc.tokens_list({"session": r["session"]}))["tokens"]
        tid = next(t["id"] for t in items if t["kind"] == "app")
        self.assertEqual(await self.svc.revoke({"session": r["session"], "token_id": tid}), {"revoked": True})
        with self.assertRaises(rpc.RpcError):
            await self.svc.check_app({"token": app})

    async def test_pair_gives_app_token(self):
        await self.enrolled()
        r = await self.svc.pair({"user": "alice", "password": PASSWORDS["alice"], "code": self.code(),
                                 "name": "ccs tui", "ip": "1.1.1.1"})
        self.assertEqual(r["status"], "ok")
        self.assertEqual((await self.svc.check_app({"token": r["token"]}))["user"], "alice")
        self.assertNotIn("session", r)
        bad = await self.svc.pair({"user": "alice", "password": "faux", "code": self.code(), "name": "x",
                                   "ip": "1.1.1.2"})
        self.assertEqual(bad, REFUSED)

    async def test_pair_enroll_gives_app_token(self):
        r = await self.svc.pair({"user": "alice", "password": PASSWORDS["alice"], "name": "PC", "ip": "1"})
        self.assertEqual(r["status"], "enroll")
        ok = await self.svc.enroll({"pending": r["pending"], "code": pyotp.TOTP(r["secret"]).at(NOW),
                                    "ip": "1"})
        self.assertIn("token", ok)
        self.assertNotIn("session", ok)

    async def test_no_secret_in_logs(self):
        with self.assertLogs("ccs.auth", logging.DEBUG) as logs:
            r = await self.enrolled()
            await self.svc.login({"user": "alice", "password": "faux", "ip": "1.1.1.1"})
            ok = await self.svc.login({"user": "alice", "password": PASSWORDS["alice"],
                                       "code": self.code(), "remember": True, "ip": "1.1.1.1"})
        text = "\n".join(logs.output)
        for secret in (PASSWORDS["alice"], "faux", r["session"], ok["session"], ok["device"], ok["ticket"],
                       totp.load("alice"), self.code()):
            self.assertNotIn(secret, text)
        self.assertIn("alice", text)

    async def test_refuse_delay_applies(self):
        slept = []

        async def sleep(s):
            slept.append(s)
        self.svc.refuse_delay = 1.0
        self.svc.sleep = sleep
        await self.svc.login({"user": "alice", "password": "faux", "ip": "1"})
        self.assertTrue(slept and 0 < slept[0] <= 1.0)

    async def test_handlers_over_socket(self):
        server = rpc.RpcServer(self.svc.handlers())
        sock = Path(self.tmp) / "auth.sock"
        await server.start_unix(sock, 0o600)
        self.addAsyncCleanup(server.close)
        c = rpc.RpcClient()
        await c.connect_unix(sock)
        self.addAsyncCleanup(c.close)
        r = await c.call("login", user="alice", password=PASSWORDS["alice"], ip="1")
        self.assertEqual(r["status"], "enroll")


class ResetTest(unittest.TestCase):
    def test_cli_reset_requires_root(self):
        from ccs_app import cli
        with mock.patch("os.geteuid", return_value=1000):
            self.assertNotEqual(cli.main(["totp", "reinitialiser", "alice"]), 0)


class AdminTest(AuthTest):
    """Super-administrateurs (/etc/ccs/admins) : voir la session d'un autre compte."""
    for _name in [n for n in dir(AuthTest) if n.startswith("test")]:
        locals()[_name] = None  # ne pas rejouer les tests hérités
    del _name

    async def test_admin_lists_users_and_gets_other_ticket(self):
        self.admins = Path(self.tmp) / "admins"
        self.svc.admins_file = lambda: self.admins
        self.svc.list_users = lambda: ["alice", "bob", "carol"]
        ALLOWED.update({"bob", "carol"})
        self.addCleanup(ALLOWED.difference_update, {"bob", "carol"})
        session = (await self.enrolled())["session"]
        self.assertEqual(await self.svc.users({"session": session}), {"admin": False, "users": []})
        with self.assertRaises(rpc.RpcError):
            await self.svc.as_user({"session": session, "target": "bob"})
        self.admins.write_text("# super-admins\nalice  # Charles\n")
        r = await self.svc.users({"session": session})
        self.assertEqual(r, {"admin": True, "users": ["alice", "bob", "carol"]})
        r = await self.svc.as_user({"session": session, "target": "bob"})
        self.assertEqual(r["user"], "bob")
        self.assertTrue(r["token"].startswith("admin:alice:"))
        key = (Path(self.tmp) / "var/lib/ccs/keys/bob").read_bytes()
        want = hmac.new(key, session_hash(r["token"]).encode(), hashlib.sha256).hexdigest()
        self.assertEqual(r["ticket"], want)
        with self.assertRaises(rpc.RpcError):
            await self.svc.as_user({"session": session, "target": "root"})
        with self.assertRaises(rpc.RpcError):
            await self.svc.users({"session": "faux"})


    async def test_grants_machine_privee_partagee(self):
        self.admins = Path(self.tmp) / "admins"
        self.admins.write_text("alice\n")
        self.svc.admins_file = lambda: self.admins
        self.svc.list_users = lambda: ["alice", "bob"]
        ALLOWED.add("bob")
        self.addCleanup(ALLOWED.discard, "bob")
        session = (await self.enrolled())["session"]
        bob = self.svc.tokens.new_session("bob")
        with self.assertRaises(rpc.RpcError):          # un simple compte ne partage rien
            await self.svc.grant_add({"session": bob, "machine": "lp-work", "user": "bob"})
        with self.assertRaises(rpc.RpcError):          # pas de partage avec soi-même
            await self.svc.grant_add({"session": session, "machine": "lp-work", "user": "alice"})
        await self.svc.grant_add({"session": session, "machine": "lp-work", "name": "PC", "user": "bob"})
        r = await self.svc.grants_list({"session": session})
        self.assertEqual(r["users"], ["bob"])
        self.assertEqual([(g["machine"], g["user"]) for g in r["grants"]], [("lp-work", "bob")])
        self.assertEqual((await self.svc.grants_mine({"session": bob}))["machines"],
                         [{"id": "lp-work", "name": "PC", "owner": "alice"}])
        o = await self.svc.grant_open({"session": bob, "machine": "lp-work"})
        self.assertEqual(o["user"], "alice")
        self.assertTrue(o["token"].startswith("shared:bob:"))
        with self.assertRaises(rpc.RpcError):          # machine non partagée
            await self.svc.grant_open({"session": bob, "machine": "lp-home"})
        self.admins.write_text("")                     # plus super-admin : le partage tombe
        self.assertEqual((await self.svc.grants_mine({"session": bob}))["machines"], [])
        self.admins.write_text("alice\n")
        self.assertEqual((await self.svc.grant_remove(
            {"session": session, "machine": "lp-work", "user": "bob"}))["removed"], True)
        with self.assertRaises(rpc.RpcError):
            await self.svc.grant_open({"session": bob, "machine": "lp-work"})


class ShareTest(AuthTest):
    """Liens de partage en lecture seule (phase 78) : share_create, share_list, share_revoke,
    share_open."""
    for _name in [n for n in dir(AuthTest) if n.startswith("test")]:
        locals()[_name] = None  # ne pas rejouer les tests hérités
    del _name

    CONV = "/home/alice/.claude/projects/-p/abc.jsonl"

    def setUp(self):
        super().setUp()
        self.shares = ShareStore(Path(self.tmp) / "partages" / "shares.json", clock=self.clock)
        self.svc = auth.AuthService(
            self.svc.tokens, pam_check=self.svc.pam_check, allowed=self.svc.allowed,
            spawn_bridge=self.svc.spawn_bridge, clock=self.clock, refuse_delay=0,
            chown=lambda path, user: self.chowned.append((str(path), user)), shares=self.shares)

    async def session(self):
        r = await self.enrolled()
        self.clock.t = NOW          # dates des partages comparées à NOW
        return r["session"]

    async def test_create_list_revoke(self):
        s = await self.session()
        r = await self.svc.share_create({"session": s, "conversation": self.CONV, "hours": 24,
                                         "title": "Mon titre"})
        self.assertEqual(set(r), {"token", "expires"})
        self.assertEqual(r["expires"], int(NOW) + 24 * 3600)
        items = (await self.svc.share_list({"session": s}))["shares"]
        self.assertEqual(items, [{"token": r["token"], "conversation": self.CONV, "title": "Mon titre",
                                  "created": int(NOW), "expires": r["expires"]}])
        self.assertEqual(await self.svc.share_revoke({"session": s, "token": "faux"}), {"revoked": False})
        self.assertEqual(await self.svc.share_revoke({"session": s, "token": r["token"]}), {"revoked": True})
        self.assertEqual((await self.svc.share_list({"session": s}))["shares"], [])

    async def test_create_refuses_bad_input_and_no_session(self):
        s = await self.session()
        for hours in (0, 721, "24", True, None, 1.5):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.svc.share_create({"session": s, "conversation": self.CONV, "hours": hours})
            self.assertEqual(cm.exception.code, "invalide", hours)
        with self.assertRaises(rpc.RpcError):
            await self.svc.share_create({"session": s, "conversation": "", "hours": 1})
        for call in (self.svc.share_create, self.svc.share_list, self.svc.share_revoke):
            with self.assertRaises(rpc.RpcError):
                await call({"session": "faux", "conversation": self.CONV, "hours": 1, "token": "x"})
        self.assertEqual(self.shares.list("alice"), [])

    async def test_revoke_other_user_refused(self):
        s = await self.session()
        e = self.shares.create("bob", "/home/bob/c.jsonl", 2)
        self.assertEqual(await self.svc.share_revoke({"session": s, "token": e["token"]}), {"revoked": False})
        self.assertIsNotNone(self.shares.lookup(e["token"]))

    async def test_open_invalid_token(self):
        e = self.shares.create("alice", self.CONV, 1)
        revoked = self.shares.create("alice", self.CONV, 1)
        self.shares.revoke("alice", revoked["token"])
        for bad in ({}, {"token": ""}, {"token": "inconnu"}, {"token": e["token"] + "x"},
                    {"token": revoked["token"]}):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.svc.share_open(bad)
            self.assertEqual(cm.exception.code, "introuvable")
        self.clock.t += 3600
        with self.assertRaises(rpc.RpcError) as cm:
            await self.svc.share_open({"token": e["token"]})
        self.assertEqual(cm.exception.code, "introuvable")
        self.assertEqual(self.spawned, [])

    async def test_open_refused_when_user_no_longer_allowed(self):
        e = self.shares.create("bob", "/home/bob/c.jsonl", 1)       # bob : hors du groupe
        with self.assertRaises(rpc.RpcError) as cm:
            await self.svc.share_open({"token": e["token"]})
        self.assertEqual(cm.exception.code, "introuvable")

    async def test_open_valid_gives_restricted_ticket(self):
        e = self.shares.create("alice", self.CONV, 3)
        r = await self.svc.share_open({"token": e["token"]})
        h = session_hash(e["token"])
        self.assertEqual(r["user"], "alice")
        self.assertEqual(r["hash"], h)
        self.assertEqual(r["conversation"], self.CONV)
        self.assertEqual(r["expires"], int(NOW) + 3 * 3600)
        self.assertNotIn("token", r)
        key = paths.bridge_key("alice").read_bytes()
        want = hmac.new(key, ticket_message(h, self.CONV, r["expires"]), hashlib.sha256).hexdigest()
        self.assertEqual(r["ticket"], want)
        # ce ticket n'est pas un ticket de session valide pour le pont
        self.assertNotEqual(r["ticket"], hmac.new(key, h.encode(), hashlib.sha256).hexdigest())
        self.assertEqual(self.spawned, ["alice"])


class BridgeIsolationTest(unittest.TestCase):
    """Un compte non administrateur a un pont isolé : depuis le chat, il ne voit ni les
    processus, ni /tmp, ni les dossiers des autres comptes."""

    def test_admin_gets_normal_bridge(self):
        self.assertEqual(auth.bridge_unit("charles", {"charles"}), "ccs-bridge@charles.service")

    def test_other_accounts_get_isolated_bridge(self):
        self.assertEqual(auth.bridge_unit("brunot", {"charles"}), "ccs-bridge-isole@brunot.service")
        self.assertEqual(auth.bridge_unit("brunot", set()), "ccs-bridge-isole@brunot.service")

    def test_missing_admins_file_isolates_everyone(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(auth.read_admins(Path(d) / "absent"), set())
            f = Path(d) / "admins"
            f.write_text("# commentaire\ncharles  # moi\n\n", encoding="utf-8")
            self.assertEqual(auth.read_admins(f), {"charles"})

    def test_start_bridge_starts_the_chosen_unit(self):
        with mock.patch.object(auth, "read_admins", return_value=set()), \
             mock.patch.object(auth.subprocess, "run") as run, \
             mock.patch.object(auth.paths, "bridge_socket") as sock:
            sock.return_value.exists.return_value = True
            auth.start_bridge("brunot")
        self.assertEqual(run.call_args[0][0], ["systemctl", "start", "ccs-bridge-isole@brunot.service"])


class PcSocketTest(unittest.IsolatedAsyncioTestCase):
    """`/run/ccs/pc.sock` : le jeton d'un PC accepté, par la vraie socket et le vrai SO_PEERCRED."""

    setUp = AuthTest.setUp

    async def asyncSetUp(self):
        self.me = pwd.getpwuid(os.getuid()).pw_name
        self.admins = Path(self.tmp) / "admins"
        self.admins.write_text(self.me + "\n")
        self.svc.admins_file, self.svc.allowed = lambda: self.admins, lambda u: u == self.me
        server = rpc.RpcServer(self.svc.pc_handlers(), on_connect=self.svc.identify)
        await server.start_unix(paths.pc_socket(), 0o666)
        self.addAsyncCleanup(server.close)

    async def ask(self, method, **params):
        return await asyncio.to_thread(mesh_server.ask, method, **params)

    async def test_token_opens_ccs_replaces_the_old_one_and_can_be_revoked(self):
        first = await self.ask("pc_token", name="pc-salon")
        self.assertEqual((first["url"], first["user"]), ("https://ccs.mawena.cloud", self.me))
        self.assertEqual((await self.svc.check_app({"token": first["token"]}))["user"], self.me)
        second = await self.ask("pc_token", name="pc-salon", replace=mesh_server.token_id(first["token"]))
        self.assertIsNone(self.svc.tokens.check_app(first["token"]))
        self.assertEqual([t["name"] for t in self.svc.tokens.list_tokens(self.me)], ["Réseau maillé : pc-salon"])
        self.assertTrue((await self.ask("pc_revoke", token_id=mesh_server.token_id(second["token"])))["revoked"])
        self.assertIsNone(self.svc.tokens.check_app(second["token"]))

    async def test_never_touches_a_device_paired_by_hand(self):
        mine = self.svc.tokens.new_app(self.me, "iPhone")
        self.assertFalse((await self.ask("pc_revoke", token_id=mesh_server.token_id(mine)))["revoked"])
        self.assertEqual(self.svc.tokens.check_app(mine), self.me)

    async def test_only_the_server_owner(self):
        self.admins.write_text("")
        with self.assertRaises(mesh_server.ServerError):
            await self.ask("pc_token", name="pc", user=self.me)
        self.assertEqual(self.svc.tokens.list_tokens(self.me), [])
        for method in ("as_user", "check_app", "login"):                  # rien d'autre n'y répond
            with self.assertRaises(mesh_server.ServerError):
                await self.ask(method)


if __name__ == "__main__":
    unittest.main()
