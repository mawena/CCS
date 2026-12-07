"""Liens de partage en lecture seule (ShareStore) : création, expiration, révocation, purge."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ccs_app.server import shares
from ccs_app.server.shares import ShareStore
from ccs_app.server.tokens import session_hash

NOW = 1_700_000_000.0


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        return self.t


class ShareStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-shares-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = Path(self.tmp) / "etat" / "shares.json"
        self.clock = Clock()
        self.store = ShareStore(self.path, clock=self.clock)

    def test_create_fields_and_long_token(self):
        e = self.store.create("alice", "/home/alice/.claude/projects/-p/abc.jsonl", 24, "Titre")
        self.assertGreaterEqual(len(e["token"]), 40)
        self.assertEqual(e["user"], "alice")
        self.assertEqual(e["conversation"], "/home/alice/.claude/projects/-p/abc.jsonl")
        self.assertEqual(e["title"], "Titre")
        self.assertEqual(e["created"], int(NOW))
        self.assertEqual(e["expires"], int(NOW) + 24 * 3600)
        self.assertFalse(e["revoked"])
        other = self.store.create("alice", "/c.jsonl", 1)
        self.assertNotEqual(other["token"], e["token"])
        self.assertEqual(len(self.store.create("alice", "/c.jsonl", 1, "x" * 500)["title"]), 200)

    def test_file_is_0600_and_keyed_by_hash(self):
        e = self.store.create("alice", "/c.jsonl", 2)
        self.assertEqual(oct(self.path.stat().st_mode & 0o777), "0o600")
        data = json.loads(self.path.read_text())
        self.assertEqual(list(data), [session_hash(e["token"])])
        self.assertFalse(any(p.name.endswith(".tmp") for p in self.path.parent.iterdir()))

    def test_lookup_valid_then_expired(self):
        e = self.store.create("alice", "/c.jsonl", 2)
        found = self.store.lookup(e["token"])
        self.assertEqual(found["conversation"], "/c.jsonl")
        self.assertEqual(found["hash"], session_hash(e["token"]))
        # un autre magasin sur le même fichier le voit aussi
        self.assertIsNotNone(ShareStore(self.path, clock=self.clock).lookup(e["token"]))
        self.clock.t += 2 * 3600 - 1
        self.assertIsNotNone(self.store.lookup(e["token"]))
        self.clock.t += 1
        self.assertIsNone(self.store.lookup(e["token"]))

    def test_lookup_unknown_or_altered(self):
        e = self.store.create("alice", "/c.jsonl", 2)
        t = e["token"]
        for bad in ("", None, 42, "inconnu", t[:-1], t + "x", t[:-1] + ("A" if t[-1] != "A" else "B")):
            self.assertIsNone(self.store.lookup(bad), bad)

    def test_lookup_entry_with_mismatched_token(self):
        # entrée trafiquée : clé d'un jeton, jeton stocké différent → refus
        e = self.store.create("alice", "/c.jsonl", 2)
        data = json.loads(self.path.read_text())
        data[session_hash(e["token"])]["token"] = "autre"
        self.path.write_text(json.dumps(data))
        self.assertIsNone(ShareStore(self.path, clock=self.clock).lookup(e["token"]))

    def test_invalid_hours(self):
        for bad in (0, -1, 721, "24", True, False, 1.5, None, 24.0):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.store.create("alice", "/c.jsonl", bad)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.store.create("alice", "/c.jsonl", 720)["expires"], int(NOW) + 720 * 3600)
        self.assertEqual(self.store.create("alice", "/c.jsonl", 1)["expires"], int(NOW) + 3600)

    def test_revoke_owner_only(self):
        e = self.store.create("alice", "/c.jsonl", 2)
        self.assertFalse(self.store.revoke("bob", e["token"]))
        self.assertIsNotNone(self.store.lookup(e["token"]))
        self.assertFalse(self.store.revoke("alice", "inconnu"))
        self.assertFalse(self.store.revoke("alice", None))
        self.assertTrue(self.store.revoke("alice", e["token"]))
        self.assertIsNone(self.store.lookup(e["token"]))
        self.assertIsNone(ShareStore(self.path, clock=self.clock).lookup(e["token"]))   # écrit sur disque
        self.assertFalse(self.store.revoke("alice", e["token"]))       # déjà révoqué
        self.assertEqual(self.store.list("alice"), [])

    def test_list_sorted_and_filtered(self):
        a1 = self.store.create("alice", "/1.jsonl", 2)
        self.clock.t += 10
        self.store.create("bob", "/b.jsonl", 2)
        self.clock.t += 10
        a2 = self.store.create("alice", "/2.jsonl", 3)
        self.clock.t += 10
        a3 = self.store.create("alice", "/3.jsonl", 1)
        self.store.revoke("alice", a3["token"])
        self.assertEqual([e["token"] for e in self.store.list("alice")], [a2["token"], a1["token"]])
        self.assertEqual([e["conversation"] for e in self.store.list("bob")], ["/b.jsonl"])
        self.assertEqual(self.store.list("carole"), [])
        self.clock.t = NOW + 2 * 3600 + 5                # a1 expirée, a2 encore valide
        self.assertEqual([e["token"] for e in self.store.list("alice")], [a2["token"]])

    def test_purge_after_seven_days(self):
        old = self.store.create("alice", "/old.jsonl", 1)
        h = session_hash(old["token"])
        self.clock.t += 3600 + shares.KEEP_DEAD            # morte depuis exactement 7 j : gardée
        self.store.create("alice", "/n.jsonl", 1)
        self.assertIn(h, json.loads(self.path.read_text()))
        self.clock.t += 1
        self.store.create("alice", "/n2.jsonl", 1)
        self.assertNotIn(h, json.loads(self.path.read_text()))

    def test_junk_entries_purged(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"x": "pas un dict"}))
        e = self.store.create("alice", "/c.jsonl", 1)
        self.assertEqual(list(json.loads(self.path.read_text())), [session_hash(e["token"])])

    def test_corrupt_file_is_empty(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{pas du json")
        self.assertEqual(self.store.list("alice"), [])
        self.assertIsNone(self.store.lookup("x"))

    def test_too_many_active(self):
        old = shares.MAX_PER_USER
        shares.MAX_PER_USER = 3
        self.addCleanup(setattr, shares, "MAX_PER_USER", old)
        made = [self.store.create("alice", "/c.jsonl", 1) for _ in range(3)]
        with self.assertRaises(OverflowError):
            self.store.create("alice", "/c.jsonl", 1)
        self.store.create("bob", "/c.jsonl", 1)               # compté par compte
        self.store.revoke("alice", made[0]["token"])
        self.store.create("alice", "/c.jsonl", 1)

    def test_ticket_message(self):
        self.assertEqual(shares.ticket_message("h", "/c.jsonl", 12.7), b"share\0h\0/c.jsonl\x0012")


if __name__ == "__main__":
    unittest.main()
