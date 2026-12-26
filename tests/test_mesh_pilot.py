"""Pilotage d'un PC du réseau maillé (`mesh_pilot`) : clé du VPS autorisée, machine déclarée."""

from pathlib import Path
from unittest import mock

from ccs_app import distant, mesh_pilot as p

from .helpers import HomeTestCase

RAW = "ssh-rsa " + "B" * 100
KEY = RAW + " charles@vps"
IP = "100.64.0.1"


class KeyTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.file = Path.home() / ".ssh/authorized_keys"

    def put(self, text):
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text(text)

    def test_added_once_and_removed_when_turned_off(self):
        self.put("ssh-ed25519 AUTRE moi")                     # sans fin de ligne
        self.assertTrue(p.authorize(KEY, IP))
        self.assertFalse(p.authorize(KEY, IP))
        self.assertEqual(self.file.read_text(), f'ssh-ed25519 AUTRE moi\nfrom="{IP}" {RAW} ccs-pilotage\n')
        p.set_wanted(False)
        self.assertEqual(self.file.read_text(), "ssh-ed25519 AUTRE moi\n")
        self.assertFalse(p.authorize(KEY, IP))
        self.assertIsNone(p.offer(sshd="/bin/sh"))

    def test_new_key_replaces_ours(self):
        p.authorize(KEY, IP)
        p.authorize("ssh-rsa " + "C" * 100, IP)
        self.assertEqual(self.file.read_text().count("ccs-pilotage"), 1)
        self.assertNotIn("BBBB", self.file.read_text())

    def test_key_set_by_hand_is_kept(self):
        self.put(KEY + "\n")
        self.assertFalse(p.authorize(KEY, IP))
        self.assertEqual(self.file.read_text(), KEY + "\n")

    def test_bad_key_or_address_refused(self):
        for bad in (None, "", 'command="x" ' + RAW, KEY + "\nssh-rsa " + "D" * 100, "ssh-rsa court"):
            self.assertFalse(p.authorize(bad, IP), bad)
        with self.assertRaises(ValueError):
            p.authorize(KEY, '1.2.3.4" x')
        self.assertFalse(self.file.exists())

    def test_nothing_offered_without_ssh_server(self):
        self.assertIsNone(p.offer(sshd="/absent"))


class KeyboardTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.calls = []
        patch = mock.patch.object(p.entree, "service", side_effect=lambda a: self.calls.append(a) or (True, ""))
        patch.start()
        self.addCleanup(patch.stop)

    def test_active_une_seule_fois(self):
        with mock.patch.object(p.os, "getuid", return_value=1000):
            self.assertFalse(p.enable_keyboard("/absent"))
            self.assertTrue(p.enable_keyboard("/dev/null"))
            self.assertFalse(p.enable_keyboard("/dev/null"))
            p.set_wanted(False)
            self.assertFalse(p.enable_keyboard("/dev/null"))
            p.set_wanted(True)
            self.assertTrue(p.enable_keyboard("/dev/null"))
        self.assertEqual(self.calls, ["on", "off", "on"])

    def test_refus_respecte(self):
        p.note_keyboard(False)
        self.assertFalse(p.enable_keyboard("/dev/null"))
        self.assertEqual(self.calls, [])


class DeclareTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(distant, "public_key", lambda: KEY)
        patch.start()
        self.addCleanup(patch.stop)

    def test_declared_updated_forgotten(self):
        self.assertEqual(p.receive("pc", {"user": "bob"}), KEY)
        self.assertEqual(distant.load_overrides()["pc"], {"user": "bob", "reseau": "pc", "auto": False, "pilot": True})
        p.receive("pc", {"user": "eve"})
        self.assertEqual(distant.load_overrides()["pc"]["user"], "eve")
        self.assertIsNone(p.receive("pc", None))
        self.assertNotIn("pc", distant.load_overrides())

    def test_machine_set_by_hand_untouched(self):
        text = '# à moi\n[machines.maison]\nuser = "bob"\nreseau = "lp-home"\n'
        distant._write_private(distant.overrides_path(), text)
        self.assertEqual(p.receive("LP-home", {"user": "eve"}), KEY)
        p.receive("lp-home", None)
        self.assertEqual(distant.overrides_path().read_text(), text)

    def test_bad_user_refused(self):
        for bad in ({"user": "root"}, {"user": "-oProxyCommand=x"}, {"user": 3}, {}, "x"):
            self.assertIsNone(p.receive("pc", bad), bad)
        self.assertEqual(distant.load_overrides(), {})
