"""Registre `input.*` du pont : annonce, oubli, validation et relais des événements."""

import unittest

from ccs_app.server import bridge_input, rpc


class FakeBridge:
    def __init__(self):
        self.handlers = {}
        self.tick_hooks = []
        self.events = []

    def add_handlers(self, h):
        self.handlers.update(h)

    async def broadcast(self, event, data):
        self.events.append((event, data))


class InputApiTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000.0
        self.b = FakeBridge()
        self.api = bridge_input.InputApi(self.b, clock=lambda: self.now)

    async def call(self, method, **params):
        return await self.b.handlers[method](None, params)

    async def test_annonce_liste_oubli(self):
        r = await self.call("input.announce", device="lp-work", label="PC du bureau",
                            system="linux", keyboard=True, mouse=True)
        self.assertEqual((r["ok"], r["every"], r["forget_after"]), (True, 30, 90))
        await self.call("input.announce", device="lp-home", label="Atelier", system="bizarre")
        self.now += 10
        devs = (await self.call("input.list"))["devices"]
        self.assertEqual([d["device"] for d in devs], ["lp-home", "lp-work"])
        self.assertEqual(devs[0]["system"], "autre")
        self.assertEqual(devs[1]["age"], 10.0)
        self.assertEqual(set(devs[1]), {"device", "label", "system", "keyboard", "mouse", "raw", "age"})
        self.assertEqual([d["raw"] for d in devs], [False, False])
        await self.call("input.forget", device="lp-home")
        self.assertEqual(len((await self.call("input.list"))["devices"]), 1)
        self.assertEqual(self.b.tick_hooks, [self.api.sweep])

    async def test_label_coupe(self):
        await self.call("input.announce", device="pc", label="x" * 100)
        devs = (await self.call("input.list"))["devices"]
        self.assertEqual(len(devs[0]["label"]), 60)

    async def test_oubli_apres_90_s(self):
        await self.call("input.announce", device="lp-work")
        self.now += 90
        await self.api.sweep()
        self.assertIn("lp-work", self.api.devices)
        self.now += 1
        await self.api.sweep()
        self.assertEqual(self.api.devices, {})

    async def test_annonce_invalide(self):
        for params in ({"device": "../x"}, {"device": ""}, {}, {"device": "x", "label": 3}):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.b.handlers["input.announce"](None, params)
            self.assertEqual(cm.exception.code, "invalide")

    async def test_trop_d_appareils(self):
        for i in range(bridge_input.MAX_DEVICES):
            await self.call("input.announce", device=f"pc{i}")
        with self.assertRaises(rpc.RpcError):
            await self.call("input.announce", device="encore-un")
        await self.call("input.announce", device="pc0")      # une réannonce passe toujours

    async def test_envoi(self):
        await self.call("input.announce", device="lp-work")
        r = await self.call("input.send", target="lp-work", events=[
            {"t": "text", "text": "été"}, {"t": "key", "key": "c", "mods": ["shift", "ctrl"]},
            {"t": "move", "dx": 5}, {"t": "click"}, {"t": "button", "down": True, "button": "right"},
            {"t": "scroll", "dy": -2, "extra": "ignoré"}])
        self.assertEqual(r, {"ok": True})
        event, data = self.b.events[0]
        self.assertEqual(event, "input")
        self.assertEqual(data["target"], "lp-work")
        self.assertEqual(data["events"], [
            {"t": "text", "text": "été"}, {"t": "key", "key": "c", "mods": ["ctrl", "shift"]},
            {"t": "move", "dx": 5, "dy": 0}, {"t": "click", "button": "left", "count": 1},
            {"t": "button", "button": "right", "down": True}, {"t": "scroll", "dx": 0, "dy": -2}])

    async def test_touches_physiques(self):
        await self.call("input.announce", device="pc", raw=True)
        self.assertIs((await self.call("input.list"))["devices"][0]["raw"], True)
        evs = [{"t": "code", "code": "MetaLeft", "down": True}, {"t": "alive"}]
        await self.call("input.send", target="pc", events=evs)
        self.assertEqual(self.b.events[0][1]["events"], evs)
        for bad in ({"t": "code", "code": "Power", "down": True}, {"t": "code", "code": ["KeyA"], "down": True},
                    {"t": "code", "code": "KeyA"}):
            with self.assertRaises(rpc.RpcError):
                await self.call("input.send", target="pc", events=[bad])
        codes = bridge_input.CODES
        self.assertEqual(len(set(codes.values())), len(codes))
        self.assertEqual([codes[c] for c in ("KeyQ", "KeyA", "KeyZ", "Digit0", "F1", "F13")], [16, 30, 44, 11, 59, 183])

    async def test_200_evenements_au_plus(self):
        await self.call("input.announce", device="lp-work")
        await self.call("input.send", target="lp-work", events=[{"t": "click"}] * 200)
        with self.assertRaises(rpc.RpcError):
            await self.call("input.send", target="lp-work", events=[{"t": "click"}] * 201)

    async def test_cible_inconnue(self):
        with self.assertRaises(rpc.RpcError) as cm:
            await self.call("input.send", target="lp-work", events=[{"t": "click"}])
        self.assertEqual(cm.exception.code, "introuvable")
        await self.call("input.announce", device="lp-work")
        self.now += 91
        with self.assertRaises(rpc.RpcError) as cm:
            await self.call("input.send", target="lp-work", events=[{"t": "click"}])
        self.assertEqual(cm.exception.code, "introuvable")
        self.assertEqual(self.b.events, [])

    async def test_envoi_invalide(self):
        await self.call("input.announce", device="lp-work")
        bad = [[], "x", None, [{"t": "nope"}], [{"t": "text", "text": ""}],
               [{"t": "text", "text": "x" * 2001}], [{"t": "key", "key": "Lancer"}],
               [{"t": "key", "key": "ab"}], [{"t": "key", "key": "a", "mods": ["hyper"]}],
               [{"t": "key", "key": "a", "mods": "ctrl"}],
               [{"t": "move", "dx": 2001}], [{"t": "move", "dx": 1.5}], [{"t": "move", "dy": True}],
               [{"t": "click", "count": 3}], [{"t": "click", "count": True}],
               [{"t": "click", "button": "back"}], [{"t": "button"}],
               [{"t": "button", "down": 1}], [{"t": "scroll", "dy": 51}], ["texte"],
               [{"t": "click"}, {"t": "move", "dx": "1"}]]
        for events in bad:
            with self.assertRaises(rpc.RpcError, msg=repr(events)[:60]) as cm:
                await self.call("input.send", target="lp-work", events=events)
            self.assertEqual(cm.exception.code, "invalide")
        with self.assertRaises(rpc.RpcError):
            await self.call("input.send", target="../x", events=[{"t": "click"}])
        self.assertEqual(self.b.events, [])

    def test_touches(self):
        for key in ("Enter", "F12", " ", "a", "7", "AudioVolumeMute", "ArrowLeft"):
            self.assertTrue(bridge_input.valid_key(key), key)
        for key in ("", "F13", "Ctrl", "!", None, 4):
            self.assertFalse(bridge_input.valid_key(key), key)


class RoutingTest(unittest.TestCase):
    def test_input_traite_sur_le_serveur(self):
        from ccs_app.server import bridge
        with open(bridge.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn('"input."', src)
        self.assertIn('bridge_input.InputApi(b)', src)


if __name__ == "__main__":
    unittest.main()
