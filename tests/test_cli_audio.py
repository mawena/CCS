"""`ccs audio` (ccs_app/cli_audio.py, extrait de cli.py) : l'analyseur de la CLI y mène bien."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest import mock

from ccs_app import audio, cli, cli_audio


class CmdAudioTest(unittest.TestCase):
    def test_parser_pointe_vers_le_module(self):
        args = cli.build_parser().parse_args(["audio", "status"])
        self.assertIs(args.func, cli_audio.cmd_audio)

    def test_etat_affiche_le_diagnostic(self):
        out = io.StringIO()
        with mock.patch.object(audio, "check", return_value=["a", "b"]), redirect_stdout(out):
            code = cli_audio.cmd_audio(SimpleNamespace(action="etat"))
        self.assertEqual((code, out.getvalue()), (0, "a\nb\n"))

    def test_erreur_audio_code_1(self):
        err = io.StringIO()
        with mock.patch.object(audio, "check", side_effect=audio.AudioError("panne")), redirect_stderr(err):
            code = cli_audio.cmd_audio(SimpleNamespace(action="etat"))
        self.assertEqual((code, err.getvalue()), (1, "panne\n"))


if __name__ == "__main__":
    unittest.main()
