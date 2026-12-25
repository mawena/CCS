"""Relier un PC au réseau maillé (`mesh_join`) : états, demande, renouvellement, accord, coupure.
Faux tailscale : aucun réseau, aucune commande réelle."""

import json
import os
import subprocess
import unittest
from unittest import mock

from ccs_app import mesh_join as m
from ccs_app import mesh_accounts, network, settings

from .helpers import HomeTestCase, gui_ready

GTK = gui_ready()
KEY, KEY2 = "hskey-authreq-abcDEF1234", "hskey-authreq-zyx98765432"


class Tailscale:
    """Client simulé : `run` répond aux commandes, `popen` à `tailscale up`."""

    def __init__(self, backend="NeedsLogin", url="", control="", operator="moi"):
        self.backend, self.url, self.control, self.operator = backend, url, control, operator
        self.calls, self.ups, self.code = [], [], None

    def run(self, argv, **_kw):
        self.calls.append(argv)
        out = ""
        if "status" in argv:
            out = json.dumps({"BackendState": self.backend, "AuthURL": self.url, "Self": {
                "DNSName": "pc.mesh.mawena.cloud.", "TailscaleIPs": ["100.64.0.9"]}})
        elif "prefs" in argv:
            out = json.dumps({"ControlURL": self.control, "OperatorUser": self.operator})
        elif "set" in argv:
            self.operator = "moi"
        elif "down" in argv:
            self.backend = "Stopped"
        return subprocess.CompletedProcess(argv, 0, out, "")

    def popen(self, argv, **_kw):
        self.ups.append(argv)
        p = mock.Mock(returncode=self.code)
        p.poll.return_value = self.code
        return p

    def ask(self, key):
        self.url, self.control = f"{network.SERVER_URL}/register/{key}", network.SERVER_URL


class JoinTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.ts, self.now = Tailscale(), 1000.0
        self.j = m.Joiner(self.ts.run, self.ts.popen, lambda: self.now, user="moi")

    def test_states(self):
        for backend, control, state in (("Running", network.SERVER_URL, m.ON), ("Stopped", network.SERVER_URL, m.OFF),
                                        ("Running", "https://controlplane.tailscale.com", m.FOREIGN),
                                        ("Stopped", "https://travail.example", m.FOREIGN), ("NeedsLogin", "", m.OFF)):
            self.assertEqual(m.read(Tailscale(backend, control=control).run)["state"], state, (backend, control))
        self.assertEqual(m.read(lambda argv, **_k: subprocess.CompletedProcess(argv, 1, "", "x"))["state"], m.STOPPED)
        with mock.patch.object(network.shutil, "which", return_value=None):
            self.assertEqual(m.read()["state"], m.ABSENT)

    def test_link_only_from_our_server(self):
        self.ts.url = "https://pirate.example/register/" + KEY
        self.assertEqual(m.read(self.ts.run)["key"], "")

    def test_request_then_renew_then_joined(self):
        self.j.step()
        self.assertEqual(len(self.ts.ups), 1)
        self.assertIn(f"--login-server={network.SERVER_URL}", self.ts.ups[0])
        self.ts.ask(KEY)
        st = self.j.step()
        self.assertEqual((st["state"], st["key"], len(self.ts.ups)), (m.PENDING, KEY, 1))
        self.now += m.RENEW_S + 1
        self.j.step()
        self.assertEqual(len(self.ts.ups), 2)
        self.assertIn("--force-reauth", self.ts.ups[1])
        self.ts.backend = "Running"
        self.assertEqual(self.j.step()["state"], m.ON)
        self.assertIsNone(self.j.proc)

    def test_foreign_network_untouched(self):
        self.ts.backend, self.ts.control = "Running", "https://controlplane.tailscale.com"
        self.assertEqual(self.j.step()["state"], m.FOREIGN)
        m.disconnect(self.ts.run)
        self.assertEqual(self.ts.ups, [])
        self.assertFalse([c for c in self.ts.calls if "down" in c or "set" in c])

    def test_operator_only_when_asked(self):
        self.ts.operator = ""
        with mock.patch.object(os, "geteuid", return_value=1000):
            with self.assertRaises(network.NetworkError):
                self.j.step(ask=False)
            self.assertFalse([c for c in self.ts.calls if "pkexec" in c])
            self.j.step()
        self.assertIn(["pkexec", "tailscale", "set", "--operator=moi"], self.ts.calls)

    def test_reconnect_keeps_registration(self):
        self.ts.backend, self.ts.control = "Stopped", network.SERVER_URL
        self.j.step()
        self.assertEqual(self.ts.ups, [["tailscale", "up"]])

    def test_immediate_failure_is_told(self):
        self.ts.code = 1
        self.j.step()
        with self.assertRaises(network.NetworkError):
            self.j.step()

    def test_setting(self):
        self.assertTrue(m.wanted())
        m.set_wanted(False)
        self.assertFalse(m.wanted())
        self.assertFalse(settings.load_settings()["network"]["mesh"])

    def test_code_and_link(self):
        self.assertEqual(m.short_code(KEY), "CDEF-1234")
        self.assertEqual(m.approve_url(KEY), "https://ccs.mawena.cloud/#/reseau/inscrire/" + KEY)

    def test_command_line_wait(self):
        self.ts.ask(KEY)
        lines = []

        def sleep(_s):
            self.ts.backend = "Running"
        self.assertTrue(m.join(out=lines.append, sleep=sleep, joiner=self.j, clock=lambda: 0))
        self.assertIn(m.approve_url(KEY), lines[0])
        self.assertIn("100.64.0.9", lines[-1])


@unittest.skipUnless(GTK, "affichage requis")
class GroupTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        from ccs_app.gui import mesh_group as g
        self.g, self.ts, self.timers = g, Tailscale(), []
        joiner = m.Joiner(self.ts.run, self.ts.popen, lambda: 0.0, user="moi")

        def runner(work, done):
            try:
                r, e = work(), None
            except Exception as exc:  # noqa: BLE001
                r, e = None, exc
            done(r, e)
        p = mock.patch.object(g.mesh_join, "read", lambda run=None, _r=m.read: _r(self.ts.run))
        p.start()
        self.addCleanup(p.stop)
        self.link = g.MeshLink(joiner, runner, disconnect=lambda: m.disconnect(self.ts.run),
                               timer=lambda s, _f: self.timers.append(s))

    def test_pending_then_on_then_off(self):
        self.ts.ask(KEY)
        self.link.tick()
        self.assertTrue(self.link.pending)
        self.assertEqual(self.timers[-1], self.g.POLL_WAITING_S)
        group = self.g.MeshSettingsGroup(self.link)
        self.assertTrue(group.switch.get_active())
        self.assertTrue(group.approve.get_visible())
        self.assertFalse(group.retry.get_visible())
        dialog = self.g.ApproveDialog(self.link)
        self.assertEqual(dialog.code.get_label(), m.short_code(KEY))
        self.ts.ask(KEY2)
        self.link.tick()
        self.assertEqual(dialog.code.get_label(), m.short_code(KEY2))       # demande renouvelée
        self.ts.backend = "Running"
        self.link.tick()
        self.assertTrue(dialog.done)
        group.update(self.link)
        self.assertIn("100.64.0.9", group.state.get_subtitle())
        group.accounts.set_active(False)
        self.assertFalse(mesh_accounts.wanted())
        self.assertIn("Coupé", group.accounts.get_subtitle())
        group.switch.set_active(False)
        self.assertEqual(self.ts.backend, "Stopped")
        self.assertFalse(m.wanted())
        self.assertFalse(self.link.pending)

    def test_password_asked_only_after_click(self):
        self.ts.operator = ""
        with mock.patch.object(os, "geteuid", return_value=1000):
            self.link.tick()
            group = self.g.MeshSettingsGroup(self.link)
            self.assertTrue(group.retry.get_visible())
            self.assertFalse([c for c in self.ts.calls if "pkexec" in c])
            self.link.retry()
        self.assertTrue([c for c in self.ts.calls if "pkexec" in c])

    def test_start_never_touches_network_in_tests(self):
        self.link.start()
        self.assertEqual(self.ts.calls, [])


if __name__ == "__main__":
    unittest.main()
