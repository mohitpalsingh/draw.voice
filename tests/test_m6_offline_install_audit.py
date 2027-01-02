"""Independent M6 §6 offline rehearsals. Only synthetic artifacts in temporary HOME.

The wheelhouse tests execute real uv in explicit offline mode with small inert
wheel files and a test-copy model pin; the renderer's Swift build is a stub.
These checks are not a clean install of the pinned packages or actual weights.
"""
from base64 import urlsafe_b64encode
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
from zipfile import ZipFile

from drawvoice import runtime_paths as paths
from drawvoice.board import Board, Rejected
from drawvoice.controller import Controller
from drawvoice.model_authority import compile_plan, PlanError
from drawvoice.npu_worker import MODEL_SHA
from drawvoice.persistence import export_svg, load_board, save_board
from drawvoice.export import svg

ROOT=Path(__file__).resolve().parents[1]
NATIVE_INSTALL=(platform.system()=="Darwin" and platform.machine()=="arm64"
                and sys.version_info[:2]==(3,13) and bool(shutil.which("uv"))
                and bool(shutil.which("python3.13")))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def make_wheel(wheelhouse, i):
    name=f"dv_fixture_{i}"
    version="0.1.0"
    stem=f"{name}-{version}"
    info=f"{stem}.dist-info"
    files={f"{name}.py":b"VALUE = 'inert installation audit only'\n",
           f"{info}/METADATA":f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n".encode(),
           f"{info}/WHEEL":b"Wheel-Version: 1.0\nGenerator: drawvoice-audit\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    listing=[]
    for filename,data in files.items():
        value=urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
        listing.append(f"{filename},sha256={value},{len(data)}")
    files[f"{info}/RECORD"]=("\n".join(listing+[f"{info}/RECORD,,"])+"\n").encode()
    wheel=wheelhouse/f"{stem}-py3-none-any.whl"
    with ZipFile(wheel,"w") as archive:
        for filename,data in files.items():
            archive.writestr(filename,data)
    return wheel,f"{name}=={version} --hash=sha256:{digest(wheel)}\n"


def manifest(folder):
    """Only synthetic fixtures in test-owned directories; no symlink traversal."""
    return {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob("*")
            if p.is_file() and not p.is_symlink()}


@skipUnless(NATIVE_INSTALL,"offline uv and reference Python/macOS arm64 required")
class InstallerWheelhouseAudit(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name).resolve()/"home";self.home.mkdir()
        self.repo=self.home/"checkout";self.scripts=self.repo/"scripts";self.scripts.mkdir(parents=True)
        self.worker_wheels=self.home/"worker-wheels";self.worker_wheels.mkdir()
        self.render_wheels=self.home/"render-wheels";self.render_wheels.mkdir()
        self.model=self.home/"synthetic-model";self.model.write_bytes(b"tiny inert artifact for copied installer")
        self.runtime=self.home/"Library/Application Support/draw.voice/runtime-v1"
        self.board=self.home/"Documents/design.drawvoice.json";self.board.parent.mkdir()
        self.board.write_bytes(b"owned board sentinel")
        self.shared=self.home/".cache/ai-pr-review";self.shared.mkdir(parents=True)
        (self.shared/"weights").write_bytes(b"owned foreign cache sentinel")
        (self.shared/"settings").write_bytes(b"owned foreign configuration sentinel")
        self.wheels=[]
        lock=""
        for i in range(9):
            wheel,pin=make_wheel(self.worker_wheels,i);self.wheels.append(wheel);lock+=pin
        (self.repo/"requirements-worker-macos-arm64.lock").write_text(lock)
        _,pin=make_wheel(self.render_wheels,99)
        (self.repo/"requirements-renderer-macos-arm64.lock").write_text(pin)
        # Real shell scripts, copied. Only the tiny model fixture's pin and size
        # differ; no production artifacts or backend may execute in this test.
        worker=(ROOT/"scripts/setup-npu.sh").read_text().replace("3199664784",str(self.model.stat().st_size))
        worker=worker.replace(MODEL_SHA,digest(self.model))
        (self.scripts/"setup-npu.sh").write_text(worker)
        shutil.copyfile(ROOT/"scripts/setup.sh",self.scripts/"setup.sh")
        (self.scripts/"build-voice.sh").write_text("#!/bin/bash\nset -e\nprintf 'synthetic Swift build stub' > build/stub\n")
        (self.scripts/"build-voice.sh").chmod(0o700)
        # Force the test's HOME/cache and remove inherited uv/index/config state.
        self.env={"HOME":str(self.home),"PATH":os.environ["PATH"],"LANG":"en_US.UTF-8",
                  "TMPDIR":self.tmp.name}
        self.sentinels=(self.board.read_bytes(),manifest(self.shared),manifest(self.worker_wheels),manifest(self.render_wheels))
        self.model_original=self.model.read_bytes()

    def renderer(self):
        return self.invoke("setup.sh","--wheelhouse",str(self.render_wheels))

    def worker(self):
        return self.invoke("setup-npu.sh","--wheelhouse",str(self.worker_wheels),"--model-file",str(self.model))

    def invoke(self,script,*args):
        return subprocess.run(["bash",str(self.scripts/script),*args],cwd=self.repo,env=self.env,
                              capture_output=True,text=True,timeout=45)

    def assert_ok(self,result):
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def assert_sentinels(self):
        self.assertEqual((self.board.read_bytes(),manifest(self.shared),manifest(self.worker_wheels),
                          manifest(self.render_wheels)),self.sentinels)

    def test_actual_offline_uv_wheelhouses_reinstall_refusal_reversible_removal_restore(self):
        self.assert_ok(self.renderer())
        marker=self.repo/"build/stub"
        self.assertEqual(marker.read_text(),"synthetic Swift build stub")
        own=self.repo/"build/user-design.svg";own.write_bytes(b"preserve even inside build")
        renderer_before=manifest(self.repo/"build")
        again=self.renderer()
        self.assertNotEqual(again.returncode,0);self.assertIn("left untouched",again.stderr)
        self.assertEqual(manifest(self.repo/"build"),renderer_before)
        self.assert_ok(self.worker())
        with patch.dict(os.environ,HOME=str(self.home)):
            python,model,cache=paths.model_paths()
            self.assertEqual(model.read_bytes(),self.model_original)
            # Inert package import in isolated installed interpreter, never a real worker.
            result=subprocess.run([str(python),"-I","-B","-c","import dv_fixture_5;print(dv_fixture_5.VALUE)"],
                                  env=self.env,capture_output=True,text=True,timeout=10)
            self.assert_ok(result)
            self.assertEqual(result.stdout.strip(),"inert installation audit only")
            good=manifest(self.runtime)
            retry=self.worker()
            self.assertNotEqual(retry.returncode,0);self.assertIn("left untouched",retry.stderr)
            self.assertEqual(manifest(self.runtime),good)
            backup=self.runtime.with_name("runtime-v1.audit-backup")
            self.runtime.rename(backup)
            with self.assertRaises(ValueError):paths.model_paths()
            self.assert_sentinels();self.assertEqual(self.model.read_bytes(),self.model_original)
            self.assertEqual(manifest(backup),good)
            # Reinstall after removal uses a *different* new runtime; both
            # installations and all independently owned data remain intact.
            self.assert_ok(self.worker())
            fresh=self.runtime.with_name("runtime-v1.audit-new")
            self.runtime.rename(fresh)
            backup.rename(self.runtime)
            self.assertEqual(manifest(self.runtime),good)
            self.assertEqual(paths.model_paths()[1].read_bytes(),self.model_original)
            self.assertTrue((fresh/"READY").is_file())
            self.assertEqual(own.read_bytes(),b"preserve even inside build")
            self.assert_sentinels()

    def test_interrupted_setup_and_redirected_install_parent_are_fail_closed(self):
        self.assert_ok(self.renderer())
        # A redirected installation destination must not receive any writes.
        foreign=self.home/"foreign-install-target";foreign.mkdir()
        (foreign/"user-board").write_bytes(b"do not write here")
        (self.home/"Library").symlink_to(foreign,target_is_directory=True)
        denied=self.worker()
        self.assertNotEqual(denied.returncode,0)
        self.assertEqual(manifest(foreign),{"user-board":sha256(b"do not write here").hexdigest()})
        (self.home/"Library").unlink()
        installer=self.scripts/"setup-npu.sh";original=installer.read_text()
        # Controlled interruption immediately prior to READY in the test copy,
        # after actual offline uv dependency sync. No real installer edited.
        marker="printf 'draw.voice offline runtime v1"
        self.assertIn(marker,original)
        installer.write_text(original.replace(marker,"exit 75\n"+marker,1))
        interrupted=self.worker()
        self.assertEqual(interrupted.returncode,75,interrupted.stdout+interrupted.stderr)
        installer.write_text(original)
        self.assertFalse((self.runtime/"READY").exists())
        self.assertFalse((self.runtime/"READY.tmp").exists())
        partial=manifest(self.runtime)
        retry=self.worker();self.assertNotEqual(retry.returncode,0)
        self.assertEqual(manifest(self.runtime),partial)
        self.runtime.rename(self.runtime.with_name("runtime-v1.interrupted"))
        self.assert_ok(self.worker())
        self.assertTrue((self.runtime/"READY").is_file())
        self.assert_sentinels()

    def test_missing_corrupt_and_foreign_artifacts_fail_before_ready_and_preserve_bytes(self):
        self.assert_ok(self.renderer())
        wheel=self.wheels[0]
        old=wheel.read_bytes()
        moved=self.home/wheel.name
        wheel.rename(moved)
        absent=self.worker()
        self.assertNotEqual(absent.returncode,0);self.assertIn("Missing pinned wheels",absent.stderr)
        self.assertFalse(self.runtime.exists());self.assertEqual(moved.read_bytes(),old)
        moved.rename(wheel)
        wheel.write_bytes(old+b"tamper")
        corrupt=self.worker()
        self.assertNotEqual(corrupt.returncode,0);self.assertIn("Wheel fingerprint mismatch",corrupt.stderr)
        self.assertFalse(self.runtime.exists());self.assertEqual(wheel.read_bytes(),old+b"tamper")
        wheel.write_bytes(old)
        extra=self.worker_wheels/"foreign.whl";extra.write_bytes(b"foreign")
        foreign=self.worker()
        self.assertNotEqual(foreign.returncode,0);self.assertFalse(self.runtime.exists())
        self.assertEqual(extra.read_bytes(),b"foreign");extra.unlink()
        # Same-size wrong model can enter the unready scratch destination
        # but the copy checksum must fail before uv and READY. Never overwrite
        # the bad partial installation on an ordinary retry.
        self.model.write_bytes(b"x"*len(self.model_original))
        bad=self.worker();self.assertNotEqual(bad.returncode,0)
        self.assertFalse((self.runtime/"READY").exists())
        partial=manifest(self.runtime)
        self.model.write_bytes(self.model_original)
        refused=self.worker();self.assertNotEqual(refused.returncode,0)
        self.assertIn("left untouched",refused.stderr);self.assertEqual(manifest(self.runtime),partial)
        self.runtime.rename(self.runtime.with_name("runtime-v1.partial"))
        self.assert_ok(self.worker());self.assertTrue((self.runtime/"READY").exists())
        self.assert_sentinels()


# Fixed documents assembled independently of save_board()/compile_plan().
FIXTURES=ROOT/"tests/fixtures/m6_legacy"


def legacy_fixture(version):
    if digest(FIXTURES/"SHA256SUMS")!="d261ec9150e2c6d4c65507878f44c36564663dff4b85ca1c80efa13736d1e05b":
        raise ValueError("Frozen legacy manifest changed")
    for row in (FIXTURES/"SHA256SUMS").read_text().splitlines():
        expected,name=row.split()
        if digest(FIXTURES/name)!=expected:
            raise ValueError("Frozen legacy fixture changed")
    return json.loads((FIXTURES/f"legacy-v{version}.drawvoice.json").read_text())


def offer(c,text,statement):
    assert c.submit(text)
    req=c.route(c.advance(),worker_ready=True)
    assert req
    c.model_result(req,json.dumps({"v":"plan","ops":[statement]}))
    return c.reviewable_proposal()


class LegacyMigrationAudit(TestCase):
    def test_legacy_reverse_blank_caption_duplicate_names_and_number_continuation(self):
        from xml.etree import ElementTree as ET
        for v in (1,2):
            with self.subTest(v=v),TemporaryDirectory() as folder:
                source=Path(folder)/"legacy.drawvoice.json"
                legacy_fixture(v)  # verifies frozen manifest and all fixture bytes
                source.write_bytes((FIXTURES/f"legacy-v{v}.drawvoice.json").read_bytes())
                original=source.read_bytes()
                b=load_board(source)
                self.assertEqual(source.read_bytes(),original)
                self.assertEqual(list(b.nodes),["n2","n5","n7"]);self.assertEqual(list(b.edges),["e3","e6","e9"])
                self.assertEqual(b.edges["e3"]["label"],"")
                reverse=b.edges["e6"]
                self.assertEqual((reverse["from"],reverse["to"],reverse["label"]),("n5","n2","data: return"))
                self.assertNotIn("caption",reverse)
                graph=ET.fromstring(svg(b))
                expected=ET.parse(FIXTURES/"expected-topology.svg").getroot()
                expected_pairs={e.attrib["data-edge"]:(e.attrib["data-from"],e.attrib["data-to"])
                                for e in expected.findall(".//*[@data-edge]")}
                self.assertEqual(expected_pairs,{k:(e["from"],e["to"]) for k,e in b.edges.items()})
                self.assertEqual({e.attrib["data-tip"] for e in graph.findall(".//{*}polygon[@data-tip]")},set(expected_pairs))
                self.assertTrue({x.text for x in expected.findall(".//*[@data-object]")}
                                <= {x.text for x in graph.findall(".//{*}text")})
                snapshot=b.snapshot()
                # Ambiguous legacy reference/normalization must not be guessed,
                # nor may a new semantic caption be fabricated from old text.
                with self.assertRaises(PlanError):compile_plan(json.dumps({"v":"plan","ops":["CONNECT Client -> Store"]}),b)
                c=Controller(board=b,clock=lambda:0.)
                self.assertIsNone(offer(c,"normalize labels","CONTROL NORMALIZE"))
                self.assertIsNone(c.staged);self.assertEqual(c.board.snapshot(),snapshot)
                # A distinct new arrow to a unique new node starts after the
                # persisted/seeded high-water sequence and leaves old IDs stable.
                plan=compile_plan(json.dumps({"v":"plan","ops":["BOX @","CONNECT Store -> $1 : write: cells"]}),b)
                before=deepcopy(b.snapshot())
                b.ack(b.stage(plan.document))
                new_handle="Arrow 9" if v==1 else "Arrow 15"
                self.assertEqual(tuple(b.nodes)[-1],"n31")
                self.assertEqual((b.edges["e40"]["label"],b.edges["e40"]["caption"]),(new_handle,"write: cells"))
                self.assertTrue(all(b.edges[k]==e for k,e in before["edges"].items()))
                migrated=Path(folder)/"new.drawvoice.json"
                save_board(migrated,b)
                saved=json.loads(migrated.read_text())
                self.assertEqual(saved["version"],4)
                # Legacy positions remain anchored; only the newly created
                # box has automatic placement provenance.
                self.assertEqual(saved["auto_nodes"],["n31"])
                restored=load_board(migrated)
                self.assertEqual(restored.snapshot(),b.snapshot())
                self.assertEqual(restored.auto_nodes,frozenset({"n31"}))
                self.assertEqual(restored.next_labels,b.next_labels)
                self.assertEqual(restored.next_ids,b.next_ids)
                self.assertEqual(source.read_bytes(),original)
                graphic=Path(folder)/"check.svg";export_svg(graphic,restored)
                self.assertEqual(graphic.read_text(),svg(b))

    def test_only_exact_blank_unique_edge_can_be_remediated_and_undo_restores(self):
        with TemporaryDirectory() as folder:
            source=Path(folder)/"legacy.json"
            doc=legacy_fixture(2)
            doc["nodes"]=doc["nodes"][:2];doc["last"]="n5"
            doc["edges"]=doc["edges"][:1]
            source.write_text(json.dumps(doc));original=source.read_bytes()
            board=load_board(source);c=Controller(board=board,clock=lambda:0.)
            before=c.board.snapshot()
            p=offer(c,"normalize labels","CONTROL NORMALIZE")
            self.assertIsNotNone(p);self.assertFalse(c.approve_proposal(p))
            c.proposal_presented(p);self.assertTrue(c.approve_proposal(p))
            self.assertEqual(c.board.snapshot(),before)
            self.assertTrue(c.ack(c.staged[0]))
            self.assertEqual((board.edges["e3"]["from"],board.edges["e3"]["to"],board.edges["e3"]["label"]),
                             ("n2","n5","Arrow 15"))
            self.assertNotIn("caption",board.edges["e3"])
            self.assertTrue(c.undo_from_ui());self.assertTrue(c.ack(c.staged[0]))
            self.assertEqual(board.edges,before["edges"]);self.assertEqual(board.next_labels["Arrow"],16)
            self.assertEqual(source.read_bytes(),original)

    def test_invalid_legacy_input_never_changes_source_bytes_or_live_board(self):
        with TemporaryDirectory() as folder:
            source=Path(folder)/"bad.json"
            live=Board()
            before=live.snapshot()
            bads=(lambda d:d.update(version=99),lambda d:d["nodes"][0].update(label=""),
                  lambda d:d["edges"][0].update(**{"from":"missing"}),
                  lambda d:d["edges"][0].update(caption="unversioned"),
                  lambda d:d["edges"][0].update(id="n2"))
            for mutate in bads:
                doc=legacy_fixture(1);mutate(doc);source.write_text(json.dumps(doc));raw=source.read_bytes()
                with self.assertRaises(Rejected):live.stage_open(load_board(source))
                self.assertEqual(source.read_bytes(),raw);self.assertEqual(live.snapshot(),before)
