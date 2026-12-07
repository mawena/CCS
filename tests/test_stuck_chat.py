"""Relance d'un chat bloqué : réglage, détection, exclusions, pas de relance en double, et la passe
du pont (moteur simulé : aucun processus, aucun vrai avis ni message)."""

import types
import unittest
from unittest import mock

from ccs_app import chat_options, limit_events, stuck_chat
from ccs_app.server import bridge_chat

CFG = {"enabled": True, "minutes": 15, "action": "notify"}
NUDGE = dict(CFG, action="nudge")
T0 = 1_700_000_000.0
MIN = 60


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(stuck_chat.config({}), CFG)
        self.assertEqual(stuck_chat.config(None), CFG)
        self.assertEqual(stuck_chat.config({"stuck_chat": "oui"}), CFG)

    def test_valid_values(self):
        got = stuck_chat.config({"stuck_chat": {"enabled": False, "minutes": 5, "action": "nudge"}})
        self.assertEqual(got, {"enabled": False, "minutes": 5, "action": "nudge"})

    def test_invalid_values_fall_back_to_defaults(self):
        for bad in ({"minutes": 0}, {"minutes": -3}, {"minutes": "15"}, {"minutes": True},
                    {"minutes": 99999}, {"action": "relance"}, {"action": None},
                    {"enabled": "oui"}, {"enabled": 1}):
            with self.subTest(bad=bad):
                self.assertEqual(stuck_chat.config({"stuck_chat": bad}), CFG)


class StepTest(unittest.TestCase):
    def test_not_stuck_before_the_delay(self):
        w = stuck_chat.Watch()
        self.assertEqual(stuck_chat.step(w, True, T0, T0 + 14 * MIN, CFG), [])

    def test_detected_after_the_delay(self):
        w = stuck_chat.Watch()
        self.assertEqual(stuck_chat.step(w, True, T0, T0 + 15 * MIN, CFG), [("notify", 15, False)])

    def test_not_busy_or_disabled_is_never_stuck(self):
        w = stuck_chat.Watch()
        self.assertEqual(stuck_chat.step(w, False, T0, T0 + 60 * MIN, CFG), [])
        off = dict(CFG, enabled=False)
        self.assertEqual(stuck_chat.step(w, True, T0, T0 + 60 * MIN, off), [])

    def test_excluded_permission_question_or_quota(self):
        w = stuck_chat.Watch()
        self.assertEqual(stuck_chat.step(w, True, T0, T0 + 60 * MIN, CFG, excluded=True), [])

    def test_second_notice_then_nothing(self):
        w = stuck_chat.Watch()
        self.assertEqual(len(stuck_chat.step(w, True, T0, T0 + 15 * MIN, CFG)), 1)
        self.assertEqual(stuck_chat.step(w, True, T0, T0 + 20 * MIN, CFG), [])
        self.assertEqual(stuck_chat.step(w, True, T0, T0 + 30 * MIN, CFG), [("notify", 30, True)])
        for m in (31, 45, 60, 120):
            self.assertEqual(stuck_chat.step(w, True, T0, T0 + m * MIN, CFG), [])

    def test_nudge_once_per_block(self):
        w = stuck_chat.Watch()
        first = stuck_chat.step(w, True, T0, T0 + 15 * MIN, NUDGE)
        self.assertEqual(first, [("notify", 15, False), ("nudge",)])
        w.absorb(T0 + 15 * MIN)          # l'envoi de « Continue. » compte comme activité du moteur
        acts = [stuck_chat.step(w, True, T0 + 15 * MIN, T0 + m * MIN, NUDGE) for m in (16, 30, 45, 90)]
        self.assertNotIn(("nudge",), [a for batch in acts for a in batch])
        self.assertEqual(sum(1 for batch in acts for a in batch if a[0] == "notify"), 1)

    def test_new_activity_rearms(self):
        w = stuck_chat.Watch()
        stuck_chat.step(w, True, T0, T0 + 15 * MIN, NUDGE)
        later = T0 + 20 * MIN                 # Claude a repris
        self.assertEqual(stuck_chat.step(w, True, later, later + MIN, NUDGE), [])
        self.assertEqual(stuck_chat.step(w, True, later, later + 15 * MIN, NUDGE),
                         [("notify", 15, False), ("nudge",)])

    def test_messages(self):
        self.assertIn("15 min", stuck_chat.message(15, False, False))
        self.assertIn(stuck_chat.TEXT, stuck_chat.message(15, False, True))
        self.assertIn("toujours", stuck_chat.message(30, True, False))


class FakeEngine:
    def __init__(self, state="busy", last=T0):
        self.state = state
        self.session_id = "sid-1"
        self.last_activity = last
        self._activity_at = last
        self._perms = {}
        self.options = chat_options.ChatOptions()
        self.sent = []

    def send(self, text, images=(), uuid=None):
        self.sent.append(text)
        self.last_activity = self.now
        return True


def _fake_bridge():
    return types.SimpleNamespace(busy_checks=[], tick_hooks=[], close_hooks=[], prepare_hooks=[],
                                 stop_hooks=[], add_handlers=lambda handlers: None)


class StuckPassTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.conf = {"stuck_chat": dict(CFG)}
        self.marks = {}
        for target, value in (
                ("ccs_app.server.bridge_chat.ChatHub._settings", staticmethod(lambda: self.conf)),
                ("ccs_app.limit_events.load_all", lambda: self.marks),
                # filets : aucun vrai avis ne doit partir
                ("ccs_app.notify.send", mock.Mock(side_effect=AssertionError("vrai avis"))),
                ("ccs_app.phone.send", mock.Mock(side_effect=AssertionError("vrai avis")))):
            p = mock.patch(target, value)
            p.start()
            self.addCleanup(p.stop)
        self.hub = bridge_chat.ChatHub(_fake_bridge())
        self.hub._persist = lambda: None
        self.alerts = []
        self.hub.alert_sender = self.alerts.append
        self.engine = FakeEngine()
        chat = bridge_chat._Chat("c1-1", "/home/x/projet")
        chat.engine = self.engine
        chat.saved_sid = self.engine.session_id
        self.chat = chat
        self.hub.chats[chat.chat_id] = chat

    async def run_at(self, minutes):
        self.engine.now = T0 + minutes * MIN
        await self.hub.stuck_pass(now=self.engine.now)

    def notices(self):
        return [i["event"]["text"] for i in self.chat.buf if i["event"]["type"] == "Notice"]

    def test_registered_in_the_tick_hooks(self):
        self.assertIn(self.hub.stuck_pass, self.hub.bridge.tick_hooks)

    async def test_notify_only_by_default(self):
        await self.run_at(10)
        self.assertEqual(self.alerts, [])
        await self.run_at(15)
        self.assertEqual(len(self.alerts), 1)
        self.assertTrue(self.alerts[0].key.startswith("bloque:c1-1:"))
        self.assertEqual(self.engine.sent, [])
        self.assertEqual(len(self.notices()), 1)
        await self.run_at(16)                     # la note du fil ne réarme pas le suivi
        self.assertEqual(len(self.alerts), 1)
        await self.run_at(30)
        await self.run_at(60)
        self.assertEqual(len(self.alerts), 2)

    async def test_nudge_sent_once(self):
        self.conf["stuck_chat"]["action"] = "nudge"
        for m in (15, 16, 20, 30, 31, 45, 60, 90):
            await self.run_at(m)
        self.assertEqual(self.engine.sent, [stuck_chat.TEXT])
        self.assertEqual(len(self.alerts), 2)
        sent = [i["event"] for i in self.chat.buf if i["event"]["type"] == "UserSent"]
        self.assertEqual([e["text"] for e in sent], [stuck_chat.TEXT])

    async def test_waiting_for_permission_or_question(self):
        self.engine.state = "permission"
        await self.run_at(60)
        self.engine.state, self.engine._perms = "busy", {"r1": object()}
        await self.run_at(61)
        self.assertEqual(self.alerts, [])

    async def test_quota_pause(self):
        self.marks["sid-1"] = types.SimpleNamespace(outcome=limit_events.WAITING[0])
        await self.run_at(60)
        self.marks.clear()
        self.chat.follower.limit_seen = T0
        await self.run_at(61)
        self.chat.follower.limit_seen = None
        self.chat.quota_hit = (T0, "quota")
        await self.run_at(62)
        self.assertEqual(self.alerts, [])

    async def test_idle_chat_and_disabled(self):
        self.engine.state = "idle"
        await self.run_at(60)
        self.engine.state = "busy"
        self.conf["stuck_chat"]["enabled"] = False
        await self.run_at(61)
        self.assertEqual(self.alerts, [])

    async def test_invalid_settings_use_defaults(self):
        self.conf["stuck_chat"] = {"minutes": "x", "action": "boum"}
        await self.run_at(14)
        self.assertEqual(self.alerts, [])
        await self.run_at(15)
        self.assertEqual(len(self.alerts), 1)
        self.assertEqual(self.engine.sent, [])

    async def test_activity_in_the_feed_counts(self):
        await self.run_at(15)
        self.hub._record(self.chat, bridge_chat.chat_engine.StateChanged("busy"))
        self.chat.buf[-1]["ts"] = T0 + 20 * MIN
        await self.run_at(30)                     # activité à 20 min : plus de second avis à 30
        self.assertEqual(len(self.alerts), 1)


if __name__ == "__main__":
    unittest.main()
