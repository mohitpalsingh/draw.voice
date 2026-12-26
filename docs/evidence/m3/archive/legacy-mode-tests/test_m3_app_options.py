"""Consent and offline default are testable without a display or any model."""
import contextlib
import io
import pathlib
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from drawvoice.app import app_mode, d_paths, options, _D_MODEL_NAME


class AppOptions(unittest.TestCase):
    def test_settings_do_not_change_the_selected_mode(self):
        with patch.dict("os.environ",{"DRAWVOICE_MODEL":"configured","DRAWVOICE_NPU_PYTHON":"configured"}):
            self.assertIsNone(options([]).hybrid)
            self.assertFalse(options([]).stack_preview)
        self.assertIsNone(options(["--model","x","--npu-python","y"]).hybrid)

    def test_incompatible_modes_and_missing_config_are_rejected_before_startup(self):
        with patch.dict("os.environ",{},clear=True), contextlib.redirect_stderr(io.StringIO()):
            for argv in (["--hybrid","preview"], ["--model","x","--hybrid","shadow"],
                         ["--baseline","--hybrid","shadow"], ["--fixture-png","f","--hybrid","preview"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit): options(argv)

    def test_stack_preview_is_an_explicit_separate_opt_in(self):
        config = ["--model", "fixture", "--npu-python", "fixture"]
        ok = options(["--stack-preview", *config])
        self.assertTrue(ok.stack_preview)
        self.assertFalse(ok.baseline or ok.hybrid or ok.ptt)
        with patch.dict("os.environ", {}, clear=True), contextlib.redirect_stderr(io.StringIO()):
            for argv in ([], ["--model", "x"], ["--npu-python", "y"],
                         ["--baseline", *config], ["--fixture-png", "no-file", *config],
                         ["--hybrid", "preview", *config], ["--hybrid", "shadow", *config]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    options(["--stack-preview", *argv])

    def test_gemma_first_is_the_normal_mode_with_explicit_legacy_paths(self):
        pair = ["--model","fixture","--npu-python","python"]
        self.assertEqual(app_mode(options([])), "experiment-d")
        self.assertEqual(app_mode(options(pair)), "experiment-d")
        self.assertEqual(app_mode(options(["--experiment-d",*pair])), "experiment-d")
        self.assertEqual(app_mode(options(["--baseline",*pair])), "rules")
        self.assertEqual(app_mode(options(["--fixture-png","no-file",*pair])), "rules")
        self.assertEqual(app_mode(options(["--stack-preview",*pair])), "stack-preview")
        self.assertEqual(app_mode(options(["--hybrid","preview",*pair])), "preview")
        with patch.dict("os.environ", {}, clear=True), contextlib.redirect_stderr(io.StringIO()):
            for args in (["--baseline",*pair], ["--stack-preview",*pair],
                         ["--fixture-png","no-file",*pair], ["--hybrid","preview",*pair]):
                with self.subTest(args=args), self.assertRaises(SystemExit):
                    options(["--experiment-d",*args])

    def test_d_discovers_an_installed_pair_without_creating_files(self):
        with TemporaryDirectory() as tmp, patch("pathlib.Path.home", return_value=pathlib.Path(tmp)), \
                patch.dict("os.environ", {}, clear=True):
            home = pathlib.Path(tmp)
            with self.assertRaisesRegex(ValueError, "setup was not found"):
                d_paths(options([]))
            self.assertEqual(list(home.iterdir()), [])
            existing = home / ".cache/ai-pr-review"
            py = existing / "litert-venv/bin/python"
            py.parent.mkdir(parents=True)
            py.touch()
            py.chmod(0o700)
            model = existing / "models" / _D_MODEL_NAME
            model.parent.mkdir()
            model.touch()
            self.assertEqual(d_paths(options([]))[:2], (py, model))
            invalid = home / "missing.litertlm"
            with self.assertRaisesRegex(ValueError, "model is missing"):
                d_paths(options(["--model",str(invalid)]))
            alt = home / "alternative"
            alt.touch()
            chosen = home / "explicit-cache"
            with patch.dict("os.environ", {"DRAWVOICE_MODEL":str(invalid), "DRAWVOICE_NPU_PYTHON":str(py)}):
                self.assertEqual(d_paths(options(["--model",str(alt),"--cache",str(chosen)])), (py,alt,chosen))
            self.assertFalse(chosen.exists())

    def test_cli_model_flags_cannot_silently_publish_unreviewed_svg(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        p = subprocess.run([sys.executable,"-B","scripts/draw-cli.py","--model","fake",
                            "--npu-python","fake","--output","never-written.svg"],cwd=root,
                            capture_output=True,text=True,input="draw a box labeled test")
        self.assertNotEqual(p.returncode,0)
        self.assertIn("--hybrid preview",p.stderr)
        self.assertFalse((root/"never-written.svg").exists())
