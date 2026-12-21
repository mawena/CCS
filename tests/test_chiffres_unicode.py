"""Chiffres exotiques (« ² », « ³ ») : `str.isdigit()` les accepte mais `int()` les refuse, ce qui
faisait planter ces commandes au lieu de les refuser proprement."""

import unittest

from ccs_app import api_key, attention, distant_modal, file_history, quota_view, updates, weekly_report
from ccs_app.server import bridge_pilot, rpc


class ChiffresExotiquesTest(unittest.TestCase):
    def test_quota_refuse_proprement(self):
        sortie = []
        code = quota_view.command(["²"], accounts=[], projects_dir="/nonexistent", out=sortie.append)
        self.assertEqual(code, 2)
        self.assertEqual(sortie, [quota_view.USAGE])

    def test_quota_accepte_les_chiffres_ordinaires(self):
        sortie = []
        code = quota_view.command(["3"], accounts=[], projects_dir="/nonexistent", out=sortie.append)
        self.assertEqual(code, 0)

    def test_version_illisible(self):
        self.assertIsNone(updates.parse_version("1.2.²"))
        self.assertEqual(updates.parse_version("v1.2.3-rc.1"), ((1, 2, 3), ("rc", 1)))

    def test_pid_exotique(self):
        self.assertIsNone(attention._pid("²"))
        self.assertEqual(attention._pid("42"), 42)

    def test_rang_du_compte(self):
        self.assertEqual(api_key._rank("cle-²"), (999, "cle-²"))
        self.assertEqual(api_key._rank("cle-2"), (2, "cle-2"))

    def test_nombre_de_cartes_modal(self):
        with self.assertRaises(distant_modal.ModalError):
            distant_modal.normalize_gpu("A100:²")

    def test_rang_pilote_exotique(self):
        try:
            bridge_pilot.ordinal("-²")
        except rpc.RpcError:
            pass  # refusé proprement ; surtout pas de ValueError
        self.assertEqual(bridge_pilot.ordinal("3"), 3)

    def test_version_de_sauvegarde_exotique(self):
        sauvegarde = file_history.Backup("/tmp/x", "abc@v²", 2)
        self.assertIs(file_history._earliest("s", sauvegarde), sauvegarde)

    def test_alerte_de_session_exotique(self):
        self.assertEqual(weekly_report._alert_label("session²"), "session²")
        self.assertEqual(weekly_report._alert_label("session80"), "session à 80 %")


if __name__ == "__main__":
    unittest.main()
