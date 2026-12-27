"""Recherche et journal sur toutes les machines depuis le bureau (`parc.py`)."""

import unittest

from ccs_app.parc import ATTENTE, ERREUR, OK, Parc, compte, fichiers, ranger
from tests.helpers import HomeTestCase


class ParcTest(HomeTestCase):
    MACHINES = [{"id": "vps", "local": True}, {"id": "pc", "host": "PC", "online": True, "tunnel": True},
                {"id": "a", "name": "A", "online": True, "mesh_ip": "100.64.0.9"}, {"id": "b", "name": "B", "online": False},
                {"id": "c", "name": "C", "online": True}, {"id": "d", "online": True, "tunnel": True, "shared_by": "x"}]

    def lancer(self, server_here=False, call=None):
        appels, vus, etats = [], {}, []

        def appel(method, **params):
            appels.append((method, params))
            if method == "machines.list":
                return {"machines": self.MACHINES}
            if params.get("machine") == "a":
                raise OSError("a n'a pas répondu")
            return {"de": params["machine"]}
        p = Parc(call or appel, lambda m, params: {"ici": m}, lambda: server_here, "pc", lambda fn: fn())

        def update(c, etat, v):
            etats.append(etat)
            vus[c] = (etat, v)
        p.interroger("search", {"query": "pont"}, update)
        return appels, ranger(vus), etats

    def test_ce_pc_le_serveur_puis_les_autres(self):
        appels, vus, etats = self.lancer()
        self.assertEqual([(c.nom, e, v) for c, (e, v) in vus], [
            ("Ce PC", OK, {"ici": "search"}), ("Serveur CCS", OK, {"de": ""}), ("A", ERREUR, "a n'a pas répondu"),
            ("B", ERREUR, "hors ligne"), ("C", ERREUR, "sans SSH")])
        self.assertEqual(etats[0], ATTENTE)
        # ce PC n'est jamais redemandé par le réseau, ni la machine d'un autre compte
        self.assertEqual([p.get("machine") for m, p in appels if m == "machines.search"], ["", "a"])

    def test_ce_pc_est_le_serveur(self):
        appels, vus, _ = self.lancer(server_here=True)
        self.assertEqual([c.nom for c, _ in vus][:2], ["Ce PC", "A"])
        self.assertEqual(vus[0][0].id, "")

    def test_sans_serveur_ce_pc_repond(self):
        def coupe(method, **_):
            raise OSError("aucun serveur")
        _, vus, _ = self.lancer(call=coupe)
        self.assertEqual([(c.nom, e) for c, (e, _v) in vus], [("Ce PC", OK), ("Serveur CCS", ERREUR)])

    def test_groupes_et_compte(self):
        hits = [{"root": "/p", "path": "x"}, {"root": "/p", "path": "y", "line": 1}, {"root": "/p", "path": "x", "line": 2}]
        self.assertEqual([(c, len(h)) for c, h in fichiers(hits)], [("/p/x", 2), ("/p/y", 1)])
        self.assertEqual(compte({"files": hits, "tasks": [1], "conversations": None}), 3)

    def test_lecture_directe_de_ce_pc(self):
        from ccs_app import action_log, parc
        action_log.record("root", "exécution", "ok", command="apt update")
        self.assertEqual(parc._ici("journal", {"limit": 5})["entries"][0]["command"], "apt update")
        self.assertEqual(parc._ici("search", {"query": "introuvablexyz"})["conversations"], [])


if __name__ == "__main__":
    unittest.main()
