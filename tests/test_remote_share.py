"""Partage depuis le bureau (phase 78.2) : choix du serveur et appels, sans réseau."""

import unittest

from ccs_app.remote import share
from ccs_app.remote.servers import Server

LOCAL = Server("vps", "https://ccs.example", "charles", "jeton")
OTHER = Server("pc", "https://pc.example", "autre", "jeton2")


class FakeCaller:
    def __init__(self, replies):
        self.replies, self.calls = replies, []

    def __call__(self, server, method, params):
        self.calls.append((server.name, method, params))
        reply = self.replies[method]
        if isinstance(reply, Exception):
            raise reply
        return reply


class RemoteShareTest(unittest.TestCase):
    def test_pick_server(self):
        self.assertIs(share.pick_server([OTHER, LOCAL], "charles"), LOCAL)
        self.assertIs(share.pick_server([OTHER], "charles"), OTHER)
        self.assertIsNone(share.pick_server([], "charles"))

    def test_no_server(self):
        with self.assertRaises(share.ShareError):
            share.create(None, "/x.jsonl", 24, caller=FakeCaller({}))

    def test_create(self):
        fake = FakeCaller({"share.create": {"token": "t", "url": "https://ccs.example/s/t", "expires": 9}})
        r = share.create(LOCAL, "/p/a.jsonl", "168", caller=fake)
        self.assertEqual(r["url"], "https://ccs.example/s/t")
        self.assertEqual(fake.calls, [("vps", "share.create", {"conversation": "/p/a.jsonl", "hours": 168})])

    def test_create_bad_hours(self):
        for bad in (0, 721, "x", None):
            with self.assertRaises(share.ShareError):
                share.create(LOCAL, "/p/a.jsonl", bad, caller=FakeCaller({}))

    def test_create_incomplete(self):
        with self.assertRaises(share.ShareError):
            share.create(LOCAL, "/p/a.jsonl", 1, caller=FakeCaller({"share.create": {}}))

    def test_error_passes_through(self):
        fake = FakeCaller({"share.create": share.ShareError("refusé")})
        with self.assertRaisesRegex(share.ShareError, "refusé"):
            share.create(LOCAL, "/p/a.jsonl", 1, caller=fake)

    def test_active(self):
        shares = [{"token": "a", "conversation": "/p/a.jsonl", "created": 1, "expires": 200},
                  {"token": "b", "conversation": "/p/a.jsonl", "created": 5, "expires": 300},
                  {"token": "c", "conversation": "/p/a.jsonl", "created": 9, "expires": 50},
                  {"token": "d", "conversation": "/p/b.jsonl", "created": 2, "expires": 300}]
        fake = FakeCaller({"share.list": {"shares": shares}})
        self.assertEqual([s["token"] for s in share.active(LOCAL, "/p/a.jsonl", caller=fake, now=100)],
                         ["b", "a"])
        self.assertEqual([s["token"] for s in share.active(LOCAL, caller=fake, now=100)], ["b", "d", "a"])

    def test_revoke(self):
        fake = FakeCaller({"share.revoke": {"revoked": True}})
        self.assertTrue(share.revoke(LOCAL, "tok", caller=fake))
        self.assertEqual(fake.calls[0][2], {"token": "tok"})

    def test_texts(self):
        self.assertEqual(share.expires_text(100, now=200), "expiré")
        self.assertEqual(share.expires_text(1000 + 600, now=1000), "expire dans 10 min")
        self.assertEqual(share.expires_text(1000 + 3 * 3600, now=1000), "expire dans 3 h")
        self.assertEqual(share.expires_text(1000 + 2 * 86400, now=1000), "expire dans 2 j")
        self.assertEqual(share.duration_label(168), "7 jours")
        self.assertEqual(share.duration_label(5), "5 h")
        self.assertEqual([h for h, _l in share.DURATIONS][:3], [1, 24, 168])


if __name__ == "__main__":
    unittest.main()
