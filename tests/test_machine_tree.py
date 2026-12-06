"""Arbre des machines de la page Sessions (appli de bureau) : clés d'onglet, adresses de
projet, racines, état des nœuds, état déplié et machines rattachées (logique pure)."""

import json
import os
import tempfile
import unittest

from ccs_app import machine_tree as mt


class KeysTest(unittest.TestCase):
    def test_tab_key_round_trip(self):
        self.assertEqual(mt.tab_key(mt.LOCAL, "c1"), "c1")
        self.assertEqual(mt.tab_key("vps", "c1"), "m~vps~c1")
        self.assertEqual(mt.split_key("m~vps~c1"), ("vps", "c1"))
        self.assertEqual(mt.split_key("c1"), (mt.LOCAL, "c1"))
        self.assertEqual(mt.split_key("m~vps~a~b"), ("vps", "a~b"))

    def test_project_addresses(self):
        self.assertEqual(mt.project_sub(mt.LOCAL, "/home/c/A"), "projet//home/c/A")
        self.assertEqual(mt.project_sub("vps", "/home/c/A"), "projet~vps//home/c/A")
        self.assertEqual(mt.parse_project("projet//home/c/A"), (mt.LOCAL, "/home/c/A"))
        self.assertEqual(mt.parse_project("projet~vps//home/c/A"), ("vps", "/home/c/A"))
        for bad in (None, "", "conversation/x", "projet~/x", "projet~vps"):
            self.assertIsNone(mt.parse_project(bad))


class RootsAndStatusTest(unittest.TestCase):
    def test_roots_this_pc_first_without_duplicates(self):
        r = mt.roots(["vps", "", "vps", "nas"])
        self.assertEqual([m.id for m in r], [mt.LOCAL, "vps", "nas"])
        self.assertEqual(r[0].name, mt.LOCAL_NAME)
        self.assertFalse(r[0].server)
        self.assertTrue(r[1].server)
        self.assertEqual(len(mt.roots(None)), 1)

    def test_status_texts(self):
        here, vps = mt.roots(["vps"])
        self.assertEqual(mt.status(here), ("machine pilotée", False))
        self.assertEqual(mt.status(here, live=2, tabs=1), ("machine pilotée · 2 en cours · 1 ouvert", False))
        self.assertEqual(mt.status(vps), ("le serveur", False))
        self.assertEqual(mt.status(vps, "online", tabs=3), ("connecté · 3 ouverts", False))
        self.assertEqual(mt.status(vps, "offline", live=4, tabs=1), ("injoignable · 1 ouvert", True))
        self.assertTrue(mt.status(vps, "auth")[1])
        self.assertFalse(mt.status(here, "offline")[1])    # ce poste n'est jamais hors ligne

    def test_tabs_by_machine(self):
        self.assertEqual(mt.tabs_by_machine([None, "vps", None, "vps", "nas"]),
                         {mt.LOCAL: 2, "vps": 2, "nas": 1})


class TreeStateTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ccs-tree-")
        self.file = os.path.join(self.dir, mt.FILE_NAME)

    def test_open_by_default_only_this_pc(self):
        t = mt.empty()
        self.assertTrue(mt.is_open(t, mt.LOCAL))
        self.assertFalse(mt.is_open(t, "vps"))
        self.assertTrue(mt.toggle(t, "vps"))
        self.assertFalse(mt.toggle(t, mt.LOCAL))
        self.assertEqual(t["open"], {"vps": True, mt.LOCAL: False})

    def test_attach_and_sync(self):
        t = mt.empty()
        self.assertTrue(mt.attach(t, "vps"))
        self.assertFalse(mt.attach(t, "vps"))
        self.assertFalse(mt.attach(t, mt.LOCAL))
        # Un onglet sur « nas », plus aucun sur « vps » : nas rattaché, vps détaché.
        self.assertTrue(mt.sync_attached(t, {mt.LOCAL: 3, "nas": 1}))
        self.assertEqual(t["attached"], ["nas"])
        self.assertFalse(mt.sync_attached(t, {"nas": 2}))

    def test_to_restore_attached_or_open_and_still_paired(self):
        t = {"open": {"vps": True, "nas": False, mt.LOCAL: True, "old": True}, "attached": ["nas", "vps"]}
        self.assertEqual(mt.to_restore(t, {"vps", "nas"}), ["nas", "vps"])
        self.assertEqual(mt.to_restore(t, set()), [])

    def test_save_and_load(self):
        t = mt.empty()
        mt.toggle(t, "vps")
        mt.attach(t, "vps")
        mt.save(t, self.file)
        self.assertEqual(mt.load(self.file), {"open": {"vps": True}, "attached": ["vps"]})

    def test_load_bad_files(self):
        self.assertEqual(mt.load(self.file), mt.empty())             # absent
        with open(self.file, "w") as f:
            f.write("{pas du json")
        self.assertEqual(mt.load(self.file), mt.empty())
        with open(self.file, "w") as f:
            json.dump({"open": {"vps": 1, "x": 0}, "attached": ["vps", 3, "vps"]}, f)
        self.assertEqual(mt.load(self.file), {"open": {"vps": True, "x": False}, "attached": ["vps"]})
        with open(self.file, "w") as f:
            json.dump([1, 2], f)
        self.assertEqual(mt.load(self.file), mt.empty())


if __name__ == "__main__":
    unittest.main()
