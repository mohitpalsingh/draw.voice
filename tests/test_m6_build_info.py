"""M6 provenance controls. All provisioning integration writes are in a disposable HOME."""
import hashlib
import importlib.util
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from drawvoice import build_info as bi, runtime_paths as paths

ROOT = Path(__file__).resolve().parents[1]
COPY_SCRIPT = ROOT / "scripts/setup_worker_copy.py"
spec = importlib.util.spec_from_file_location("setup_worker_copy", COPY_SCRIPT)
copy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(copy)


class Provenance(unittest.TestCase):
    def test_source_includes_all_bridges_and_unknowns_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {n: None for n in bi.BRIDGES}):
            root = Path(tmp).resolve()
            for name in (*bi.REQUIRED, "native/Info.plist"):
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"original")
            before = bi._source(root)[0]
            self.assertNotEqual(before, bi.UNKNOWN)
            bridge = root / "choice_protocol.py"
            bridge.write_bytes(b"changed same filename")
            self.assertNotEqual(before, bi._source(root)[0])
            bridge.unlink()
            self.assertEqual(bi._source(root)[0], bi.UNKNOWN)
            bridge.symlink_to(root / "native/Info.plist")
            self.assertEqual(bi._source(root)[0], bi.UNKNOWN)
            with patch.dict(sys.modules, {"endpoint_entry": types.SimpleNamespace(__file__=str(bridge))}):
                self.assertEqual(bi._source(root)[2], ["endpoint_entry"])

    def test_receipt_detached_and_model_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp, "weights")
            model.write_bytes(b"unit fixture")
            with patch.object(bi, "model_paths", return_value=(Path(sys.executable), model, Path(tmp))), \
                 patch.object(bi, "_sha", wraps=bi._sha) as hashed, \
                 patch.object(bi, "_git", return_value=None):
                build = bi.capture_build_identity()
            self.assertNotIn(model, [args.args[0] for args in hashed.call_args_list])
            a = build.receipt(mode="Commands", input_channel="injected-final", model_state="starting")
            a["bridge_sha256"].clear()
            b = build.receipt(mode="Describe", input_channel="typed", model_state="ready")
            self.assertEqual(a["build_id"], b["build_id"])
            self.assertEqual(len(b["bridge_sha256"]), 3)
            self.assertEqual(b["git_exact_tags"], bi.UNKNOWN)
            self.assertEqual(b["source_dirty"], bi.UNKNOWN)
            self.assertEqual(b["model_bytes"], model.stat().st_size)
            self.assertEqual(b["model_verified_sha256_at_capture"], bi.UNKNOWN)
            self.assertEqual(b["model_state"], "ready")
            self.assertTrue(b["launch_utc"].endswith("+00:00"))

    def test_unknown_and_absent_model_never_trigger_setup(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            b = bi.capture_build_identity().receipt()
            self.assertEqual(b["model_path"], bi.UNKNOWN)
            self.assertIn("draw.voice/runtime-v1/models", b["model_configured_path"])
            self.assertEqual(list(Path(home).iterdir()), [])


class OwnedRuntime(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        p = patch.dict(os.environ, HOME=str(self.home))
        p.start()
        self.addCleanup(p.stop)
        self.root = paths.runtime_root()

    def fixture(self):
        root = self.root
        for sub in ("models", "npu-cache", "litert-venv/bin"):
            (root / sub).mkdir(parents=True, mode=0o700)
        (root / "READY").write_bytes(paths.OWNER_MARKER)
        (root / "litert-venv/bin/python").symlink_to(sys.executable)
        (root / "models" / paths.MODEL_NAME).write_bytes(b"not actual weights")

    def test_shared_only_is_never_a_runtime(self):
        legacy = self.home / ".cache/ai-pr-review"
        for sub in ("models", "litert-venv/bin"):
            (legacy / sub).mkdir(parents=True)
        (legacy / "litert-venv/bin/python").symlink_to(sys.executable)
        (legacy / "models" / paths.MODEL_NAME).write_bytes(b"keep")
        with self.assertRaises(ValueError):
            paths.model_paths()
        self.assertFalse(self.root.exists())
        self.assertEqual((legacy / "models" / paths.MODEL_NAME).read_bytes(), b"keep")

    def test_partial_or_symlinked_install_never_usable(self):
        self.fixture()
        python, model, cache = paths.model_paths()
        self.assertTrue(all(x.is_relative_to(self.root) for x in (python, model, cache)))
        (self.root / "READY").write_bytes(b"partial")
        with self.assertRaises(ValueError): paths.model_paths()
        (self.root / "READY").write_bytes(paths.OWNER_MARKER)
        cache.rmdir()
        cache.symlink_to(self.home)
        with self.assertRaises(ValueError): paths.model_paths()
        cache.unlink()
        cache.mkdir()
        model.unlink()
        model.symlink_to(self.home / "foreign")
        with self.assertRaises(ValueError): paths.model_paths()

    def test_migration_pins_content_and_never_copies_source_hooks(self):
        known = {"sample.py"}
        source = self.home / "source"
        source.mkdir()
        (source / "sample.py").write_bytes(b"x=1\n")
        (source / "_virtualenv.pth").write_bytes(b"not to be copied")
        target = self.root / "litert-venv/lib/python3.13/site-packages"
        target.mkdir(parents=True)
        with patch.object(copy, "KNOWN", known):
            pin = copy.fingerprint(copy.inventory(source))
            with patch.object(copy, "EXPECTED", pin):
                copy.import_packages(source, target)
                self.assertFalse((target / "_virtualenv.pth").exists())
                self.assertEqual((target / "sample.py").read_bytes(), b"x=1\n")
                (source / "sample.py").write_bytes(b"x=2\n")
                with self.assertRaises(ValueError): copy.import_packages(source)
                (source / "sample.py").unlink()
                with self.assertRaises(ValueError): copy.import_packages(source)
                (source / "sample.py").symlink_to(target / "sample.py")
                with self.assertRaises(ValueError): copy.import_packages(source)
                (source / "malicious.pth").write_bytes(b"import this")
                with self.assertRaises(ValueError): copy.import_packages(source)

    def test_changed_copy_fails_revalidation(self):
        source = self.home / "old-site"
        source.mkdir()
        (source / "sample.py").write_bytes(b"x=1")
        target = self.root / "litert-venv/lib/python3.13/site-packages"
        target.mkdir(parents=True)
        with patch.object(copy, "KNOWN", {"sample.py"}):
            expected = copy.fingerprint(copy.inventory(source))
            with patch.object(copy, "EXPECTED", expected), patch.object(copy.shutil, "copyfileobj",
                    side_effect=lambda reader, writer: writer.write(b"x=2")):
                with self.assertRaisesRegex(ValueError, "changed during transfer"):
                    copy.import_packages(source, target)
        self.assertFalse((self.root / "READY").exists())
        self.assertEqual((source / "sample.py").read_bytes(), b"x=1")

    @unittest.skipUnless(platform.system()=="Darwin" and platform.machine()=="arm64" and
                         sys.version_info[:2]==(3,13) and shutil.which("uv"), "reference Mac required")
    def test_synthetic_offline_installer_reinstall_and_rollback(self):
        # Change ONLY test-copy artifact pins; the real release artifacts are not read,
        # downloaded, executed, or installed. Never treat this as native acceptance.
        repo = self.home / "installer"
        scripts = repo / "scripts"
        scripts.mkdir(parents=True)
        venv = repo / ".venv/bin"
        venv.mkdir(parents=True)
        (venv / "python").symlink_to(sys.executable)
        source = self.home / "foreign"
        site = source / "lib/python3.13/site-packages"
        site.mkdir(parents=True)
        (site / "sample.py").write_bytes(b"x=1\n")
        model = self.home / "source-model"
        model.write_bytes(b"synthetic test bytes")
        with patch.object(copy, "KNOWN", {"sample.py"}):
            pin = copy.fingerprint(copy.inventory(site))
        helper = COPY_SCRIPT.read_text().replace(f"EXPECTED = {copy.EXPECTED!r}", f"EXPECTED = {pin!r}")
        helper = helper.replace("SKIP_ROOT = ", "KNOWN = frozenset(('sample.py',))\nSKIP_ROOT = ")
        (scripts / "setup_worker_copy.py").write_text(helper)
        setup = (ROOT / "scripts/setup-npu.sh").read_text().replace(
            "3199664784", str(model.stat().st_size)).replace(bi.MODEL_SHA, hashlib.sha256(model.read_bytes()).hexdigest())
        installer = scripts / "setup-npu.sh"
        installer.write_text(setup)
        board = self.home / "design.drawvoice"
        board.write_bytes(b"user owned")
        cmd = ["bash", str(installer), "--import-installed", str(source), "--model-file", str(model)]
        def invoke():
            return subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        first = invoke()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(paths.model_paths()[1].read_bytes(), model.read_bytes())
        second = invoke()
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("left untouched", second.stderr)
        self.root.rename(self.root.with_name("runtime-v1.saved"))
        with self.assertRaises(ValueError): paths.model_paths()
        self.assertEqual(board.read_bytes(), b"user owned")
        self.assertEqual((site / "sample.py").read_bytes(), b"x=1\n")
        self.assertEqual(model.read_bytes(), b"synthetic test bytes")
        # Same-sized wrong source: the final copy must be verified, never published;
        # the preexisting good install is still safely held in the backup.
        model.write_bytes(b"X" * model.stat().st_size)
        bad = invoke()
        self.assertNotEqual(bad.returncode, 0)
        self.assertFalse((self.root / "READY").exists())
        with self.assertRaises(ValueError): paths.model_paths()
        self.assertEqual((self.root.with_name("runtime-v1.saved") / "READY").read_bytes(), paths.OWNER_MARKER)
        self.assertEqual(board.read_bytes(), b"user owned")


if __name__ == "__main__":
    unittest.main()
