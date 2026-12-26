"""One public Gemma-first launch; no device, model inference or display."""
import contextlib
import io
import pathlib
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drawvoice.app import options, model_paths, _MODEL_NAME


class AppOptions(unittest.TestCase):
    def test_removed_mode_flags_and_public_fixture_flag_are_rejected(self):
        with patch.dict("os.environ", {}, clear=True), contextlib.redirect_stderr(io.StringIO()):
            for argv in (["--baseline"], ["--experiment-d"], ["--stack-preview"],
                         ["--hybrid", "preview"], ["--hybrid", "shadow"], ["--fixture-png", "capture.png"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    options(argv)

    def test_default_and_explicit_asset_arguments_are_accepted(self):
        self.assertFalse(options([]).ptt)
        opts = options(["--model", "weights", "--npu-python", "worker", "--review-voice"])
        self.assertEqual((opts.model, opts.npu_python, opts.review_voice), ("weights", "worker", True))

    def test_d_discovers_an_installed_pair_without_creating_files(self):
        with TemporaryDirectory() as tmp, patch("pathlib.Path.home", return_value=pathlib.Path(tmp)), \
                patch.dict("os.environ", {}, clear=True):
            home = pathlib.Path(tmp)
            with self.assertRaisesRegex(ValueError, "setup was not found"):
                model_paths(options([]))
            self.assertEqual(list(home.iterdir()), [])
            existing = home / ".cache/ai-pr-review"
            py = existing / "litert-venv/bin/python"
            py.parent.mkdir(parents=True)
            py.touch()
            py.chmod(0o700)
            model = existing / "models" / _MODEL_NAME
            model.parent.mkdir()
            model.touch()
            self.assertEqual(model_paths(options([]))[:2], (py, model))
            invalid = home / "missing.litertlm"
            with self.assertRaisesRegex(ValueError, "model is missing"):
                model_paths(options(["--model",str(invalid)]))
            alt = home / "alternative"
            alt.touch()
            chosen = home / "explicit-cache"
            with patch.dict("os.environ", {"DRAWVOICE_MODEL":str(invalid), "DRAWVOICE_NPU_PYTHON":str(py)}):
                self.assertEqual(model_paths(options(["--model",str(alt),"--cache",str(chosen)])), (py,alt,chosen))
            self.assertFalse(chosen.exists())
