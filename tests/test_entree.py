"""Clavier et souris à distance côté PC : disposition, traduction en trames evdev, injection."""

import asyncio
import struct
import subprocess
import types
import unittest
import unittest.mock

from ccs_app import entree as e

NO_XKB = lambda *a: None  # noqa: E731 — force les tables intégrées

SHIFT, ALTGR, CTRL = e.KEY_LEFTSHIFT, e.KEY_RIGHTALT, e.KEY_LEFTCTRL


def keys(frames):
    """Trames → [(code, valeur)] des touches, pour comparer plus lisiblement."""
    return [(code, v) for frame in frames for typ, code, v in frame if typ == e.EV_KEY]


class KeymapTest(unittest.TestCase):
    def setUp(self):
        self.fr = e.Keymap.load("fr", xkb=NO_XKB)
        self.us = e.Keymap.load("us", xkb=NO_XKB)

    def test_chargement(self):
        self.assertEqual((self.fr.layout, self.fr.source), ("fr", "intégrée"))
        inconnue = e.Keymap.load("xx", xkb=NO_XKB)
        self.assertEqual(inconnue.layout, "us")
        km = e.Keymap.load("fr", "oss", xkb=lambda *a: ({"a": (16, ())}, {}))
        self.assertEqual((km.layout, km.source), ("fr(oss)", "libxkbcommon"))

    def test_fr(self):
        self.assertEqual(self.fr.strokes("a"), [(16, ())])
        self.assertEqual(self.fr.strokes("A"), [(16, ("shift",))])
        self.assertEqual(self.fr.strokes("é"), [(3, ())])
        self.assertEqual(self.fr.strokes("1"), [(2, ("shift",))])
        self.assertEqual(self.fr.strokes("@"), [(11, ("altgr",))])
        self.assertEqual(self.fr.strokes("€"), [(18, ("altgr",))])
        self.assertEqual(self.fr.strokes("m"), [(39, ())])

    def test_touche_morte(self):
        self.assertEqual(self.fr.strokes("ê"), [(26, ()), (18, ())])
        self.assertEqual(self.fr.strokes("ë"), [(26, ("shift",)), (18, ())])
        self.assertEqual(self.us.strokes("ê"), [])      # pas de touche morte en us intégrée

    def test_us_et_controles(self):
        self.assertEqual(self.us.strokes("@"), [(3, ("shift",))])
        self.assertEqual(self.us.strokes("\n"), [(e.KEY_ENTER, ())])
        self.assertEqual(self.us.strokes("\t"), [(e.KEY_TAB, ())])
        self.assertEqual(self.us.strokes("日"), [])


class TranslatorTest(unittest.TestCase):
    def setUp(self):
        self.t = e.Translator(e.Keymap.load("fr", xkb=NO_XKB))

    def test_texte(self):
        frames = self.t.frames({"t": "text", "text": "A@"})
        self.assertEqual(keys(frames), [
            (SHIFT, 1), (16, 1), (16, 0), (SHIFT, 0),
            (ALTGR, 1), (11, 1), (11, 0), (ALTGR, 0)])

    def test_texte_introuvable_ignore(self):
        with self.assertLogs("ccs.entree", "WARNING"):
            frames = self.t.frames({"t": "text", "text": "a日"})
        self.assertEqual(keys(frames), [(16, 1), (16, 0)])

    def test_touche_avec_mods(self):
        frames = self.t.frames({"t": "key", "key": "c", "mods": ["ctrl", "shift"]})
        self.assertEqual(keys(frames), [(CTRL, 1), (SHIFT, 1), (46, 1), (46, 0), (SHIFT, 0), (CTRL, 0)])
        self.assertEqual(frames[0], [(e.EV_KEY, CTRL, 1), (e.EV_KEY, SHIFT, 1)])
        self.assertEqual(keys(self.t.frames({"t": "key", "key": "Enter", "mods": []})),
                         [(e.KEY_ENTER, 1), (e.KEY_ENTER, 0)])
        # « 1 » en AZERTY : Maj ajoutée par la disposition
        self.assertEqual(keys(self.t.frames({"t": "key", "key": "1", "mods": ["ctrl"]})),
                         [(CTRL, 1), (SHIFT, 1), (2, 1), (2, 0), (SHIFT, 0), (CTRL, 0)])

    def test_souris(self):
        self.assertEqual(self.t.frames({"t": "move", "dx": 5, "dy": 0}), [[(e.EV_REL, e.REL_X, 5)]])
        self.assertEqual(self.t.frames({"t": "move", "dx": 0, "dy": 0}), [])
        self.assertEqual(self.t.frames({"t": "scroll", "dx": 1, "dy": 2}),
                         [[(e.EV_REL, e.REL_WHEEL, -2), (e.EV_REL, e.REL_HWHEEL, 1)]])
        double = self.t.frames({"t": "click", "button": "right", "count": 2})
        self.assertEqual(len(double), 4)
        self.assertEqual(keys(double), [(e.BTN["right"], 1), (e.BTN["right"], 0)] * 2)

    def test_bouton_tenu(self):
        self.t.frames({"t": "button", "button": "left", "down": True})
        self.assertEqual(self.t.held, {e.BTN["left"]})
        self.assertEqual(self.t.release_all(), [[(e.EV_KEY, e.BTN["left"], 0)]])
        self.assertEqual(self.t.release_all(), [])


    def test_touche_physique_tenue(self):
        self.assertEqual(keys(self.t.frames({"t": "code", "code": "MetaLeft", "down": True})), [(125, 1)])
        self.assertTrue(self.t.watched)
        self.t.frames({"t": "code", "code": "KeyA", "down": True})
        self.assertEqual(keys(self.t.frames({"t": "code", "code": "KeyA", "down": False})), [(30, 0)])
        self.assertEqual(keys(self.t.release_all()), [(125, 0)])
        self.assertFalse(self.t.watched)


class InjectorTest(unittest.TestCase):
    def test_ecriture_trame_par_trame(self):
        written, pauses = [], []
        inj = e.Injector(e.Translator(e.Keymap.load("us", xkb=NO_XKB)), written.append,
                         sleep=pauses.append, gap=0.001)
        with self.assertLogs("ccs.entree", "WARNING"):
            inj.apply([{"t": "text", "text": "a"}, {"t": "nope"}, {"t": "move", "dx": 3},
                       {"t": "button", "down": True}])
        self.assertEqual(len(written), 4)
        self.assertTrue(all(len(w) == 1 for w in written))
        self.assertEqual(len(pauses), 4)
        written.clear()
        inj.release_all()
        self.assertEqual(written, [[[(e.EV_KEY, e.BTN["left"], 0)]]])

    def test_pack(self):
        data = e.pack_frames([[(e.EV_KEY, 30, 1)], [(e.EV_KEY, 30, 0)]])
        size = struct.calcsize(e.EVENT_FMT)
        self.assertEqual(len(data), 4 * size)
        self.assertEqual(struct.unpack(e.EVENT_FMT, data[size:2 * size])[2:], (e.EV_SYN, e.SYN_REPORT, 0))
        self.assertEqual(struct.unpack(e.EVENT_FMT, data[:size])[2:], (e.EV_KEY, 30, 1))

    def test_ioctl(self):
        self.assertEqual(e.UI_SET_EVBIT, 0x40045564)
        self.assertEqual(e.UI_DEV_CREATE, 0x5501)


class SystemeTest(unittest.TestCase):
    def test_disposition_localectl(self):
        out = "   System Locale: LANG=fr_FR.UTF-8\n       X11 Layout: fr,us\n      X11 Variant: oss,\n"
        run = lambda *a, **k: types.SimpleNamespace(stdout=out, returncode=0)  # noqa: E731
        self.assertEqual(e.system_layout(run, path="/nexistepas"), ("fr", "oss"))

    def test_disposition_fichier(self):
        import tempfile
        def run(*a, **k):
            raise subprocess.SubprocessError("pas de localectl")
        with tempfile.NamedTemporaryFile("w", suffix=".kbd", delete=False) as f:
            f.write('XKBMODEL="pc105"\nXKBLAYOUT="be"\nXKBVARIANT=""\n')
        self.assertEqual(e.system_layout(run, path=f.name), ("be", ""))
        self.assertEqual(e.system_layout(run, path="/nexistepas"), ("us", ""))

    def test_acces_uinput(self):
        ok, why = e.uinput_access("/nexistepas", exists=lambda p: False)
        self.assertFalse(ok)
        self.assertIn("modprobe", why)
        ok, why = e.uinput_access("/dev/x", access=lambda p, m: False, exists=lambda p: True)
        self.assertFalse(ok)
        self.assertIn("input", why)
        self.assertEqual(e.uinput_access("/dev/x", access=lambda p, m: True, exists=lambda p: True),
                         (True, "accessible"))

    def test_agent_attend_le_droit_puis_le_serveur(self):
        """Au démarrage du PC, le droit sur uinput n'arrive qu'avec la session : attendre, pas s'arrêter."""
        from unittest import mock
        from ccs_app import audio
        waits = []
        with mock.patch.object(e, "uinput_access", side_effect=[(False, "non"), (False, "non"), (True, ""), (True, "")]), \
                mock.patch.object(audio, "server_transport", side_effect=[audio.AudioError("Aucun serveur"), "liaison"]), \
                self.assertLogs("ccs.entree", "WARNING") as logs:
            self.assertEqual(e.wait_ready(waits.append), "liaison")
        self.assertEqual(waits, [e.WAIT_S] * 3)
        self.assertEqual(len(logs.output), 2)          # chaque raison une seule fois

    def test_service(self):
        calls = []
        run = lambda argv, **k: calls.append(argv) or types.SimpleNamespace(returncode=0, stderr="")  # noqa: E731
        self.assertEqual(e.service("on", run), (True, ""))
        self.assertEqual(calls[0], ["systemctl", "--user", "enable", "--now", e.SERVICE])
        e.service("off", run)
        self.assertEqual(calls[1][2:4], ["disable", "--now"])

    def test_describe(self):
        self.assertIn("Aucun", e.describe({"devices": []})[0])
        line = e.describe({"devices": [{"device": "lp-work", "label": "Bureau", "system": "linux",
                                        "keyboard": True, "mouse": True, "age": 4.2}]}, me="lp-work")[0]
        self.assertIn("(ce PC)", line)
        self.assertIn("clavier + souris", line)


class AgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_filtre_la_cible(self):
        agent = e.Agent(None, "lp-work", "Bureau", injector=None)
        agent.on_event("input", {"target": "lp-home", "events": [{"t": "click"}]})
        agent.on_event("audio", {"target": "lp-work"})
        self.assertTrue(agent.queue.empty())
        agent.on_event("input", {"target": "lp-work", "events": [{"t": "click"}]})
        self.assertEqual(agent.queue.get_nowait(), [{"t": "click"}])

    async def test_file_pleine(self):
        agent = e.Agent(None, "pc", "pc", injector=None)
        with self.assertLogs("ccs.entree", "WARNING"):
            for _ in range(e.MAX_PENDING + 1):
                agent.on_event("input", {"target": "pc", "events": []})
        self.assertEqual(agent.queue.qsize(), e.MAX_PENDING)

    async def test_pilotage_muet_tout_relache(self):
        written = []
        inj = e.Injector(e.Translator(e.Keymap.load("us", xkb=NO_XKB)), written.extend, gap=0)
        a = e.Agent(None, "pc", "PC", inj)
        with unittest.mock.patch.object(e, "IDLE_RELEASE_S", 0.05):
            worker = asyncio.ensure_future(a.work())
            a.on_event("input", {"target": "pc", "events": [{"t": "code", "code": "MetaLeft", "down": True}]})
            for _ in range(100):
                await asyncio.sleep(0.02)
                if len(written) == 2:
                    break
            worker.cancel()
        self.assertEqual(keys(written), [(125, 1), (125, 0)])

    async def test_travail_applique(self):
        applied = []
        inj = types.SimpleNamespace(apply=applied.append, watched=False)
        agent = e.Agent(None, "pc", "pc", injector=inj)
        worker = asyncio.ensure_future(agent.work())
        agent.on_event("input", {"target": "pc", "events": [{"t": "click"}]})
        for _ in range(50):
            if applied:
                break
            await asyncio.sleep(0.01)
        worker.cancel()
        self.assertEqual(applied, [[{"t": "click"}]])


class XkbReelTest(unittest.TestCase):
    """Avec la vraie libxkbcommon, si elle est là (paquet libxkbcommon0)."""

    def setUp(self):
        self.table = e.xkb_table("fr")
        if not self.table:
            self.skipTest("libxkbcommon absente")

    def test_fr(self):
        km = e.Keymap(*self.table)
        self.assertEqual(km.strokes("é"), [(3, ())])
        self.assertEqual(km.strokes("@"), [(11, ("altgr",))])
        self.assertEqual(km.strokes("€"), [(18, ("altgr",))])
        self.assertEqual(km.strokes("ê"), [(26, ()), (18, ())])


if __name__ == "__main__":
    unittest.main()
