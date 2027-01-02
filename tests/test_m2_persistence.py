"""M2.4 real-files and frame-boundary contracts; no display, audio or model needed."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from drawvoice.board import Board, Rejected
from drawvoice.export import svg
from drawvoice.persistence import MAX_BYTES, export_svg, load_board, save_board


def fixture():
    b = Board()
    b.apply({"revision": 0, "ops": [
        {"op": "add", "id": "n8", "label": "API <&λ>", "kind": "box", "instances": 3, "color": "green"},
        {"op": "add", "id": "n2", "label": "DB", "kind": "circle"},
        {"op": "connect", "id": "e5", "from": "n8", "to": "n2", "heads": "both",
         "direction": "right", "label": "write"},
    ]})
    b.ack(b.stage_drag("n2", 1.375, 0.5625))
    b.apply({"revision": b.revision, "ops": [
        {"op": "add", "id": "n22", "kind": "text", "label": "SECRET_REMOVED_LABEL"}
    ]})
    b.ack(b.stage_undo())
    return b


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "session.drawvoice.json"

    def test_explicit_save_and_roundtrip_graph_route_svg_allocator_order(self):
        b = fixture()
        self.assertEqual(list(self.dir.iterdir()), [])
        b.last_transcript = "SECRET_UTTERANCE"
        b.audio = b"SECRET_AUDIO"
        b.selected = "SECRET_SELECTION"
        before_snapshot = b.snapshot()
        before_history = deepcopy(b.history)
        save_board(self.path, b)
        raw = self.path.read_text()
        doc = json.loads(raw)
        self.assertEqual(set(doc), {"format","version","revision","last","next_ids","next_labels","nodes","edges","auto_nodes"})
        self.assertNotIn("SECRET", raw)
        self.assertEqual(b.history, before_history)
        self.assertTrue(b.redo_history)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        restored = load_board(self.path)
        self.assertEqual(restored.snapshot(), before_snapshot)
        self.assertEqual(restored.auto_nodes,b.auto_nodes)
        self.assertEqual(list(restored.nodes), ["n8", "n2"])
        self.assertEqual(restored.next_ids, {"n": 23, "e": 6})
        self.assertEqual((restored.history, restored.redo_history), ([], []))
        self.assertEqual(b.edges, restored.edges)
        self.assertEqual(svg(restored), svg(b))
        export_svg(self.dir / "after.svg", restored)
        self.assertEqual((self.dir / "after.svg").read_bytes(), svg(b).encode())
        self.assertEqual([g.get("data-node") for g in ElementTree.fromstring(svg(b)).iter()
                          if g.get("data-node")], ["n8", "n2"])

    def test_preexisting_parallel_and_undirected_edges_round_trip(self):
        b = Board()
        b.apply({"revision": 0, "ops": [
            {"op": "add", "id": "n1", "label": "Client", "kind": "box"},
            {"op": "add", "id": "n2", "label": "Journal", "kind": "box"},
            {"op": "connect", "id": "e1", "from": "n1", "to": "n2", "heads": "end", "label": "known"},
            {"op": "connect", "id": "e2", "from": "n1", "to": "n2", "heads": "none", "label": "reference"},
        ]})
        save_board(self.path, b)
        restored = load_board(self.path)
        self.assertEqual(restored.snapshot(), b.snapshot())
        self.assertEqual(list(restored.edges), ["e1", "e2"])
        self.assertEqual([e["heads"] for e in restored.edges.values()], ["end", "none"])
        self.assertEqual(restored.next_ids, {"n": 3, "e": 3})
        self.assertEqual(svg(restored), svg(b))

    def test_replacement_staged_until_ack_stale_candidate_leaves_current_scene(self):
        b = fixture()
        save_board(self.path, b)
        dest = Board()
        loaded = load_board(self.path)
        staged = dest.stage_open(loaded)
        self.assertEqual(dest.nodes, {})
        self.assertIsNone(dest.stage_undo())
        self.assertEqual(svg(staged), svg(b))
        self.assertEqual(dest.revision, 0)
        dest.apply({"revision": 0, "ops": [{"op":"add", "id":"old", "kind":"box", "label":"Current"}]})
        with self.assertRaises(Rejected):
            dest.ack(staged)
        self.assertEqual(list(dest.nodes), ["old"])
        self.assertTrue(dest.history)
        dest.ack(dest.stage_open(loaded))
        self.assertEqual(svg(dest), svg(b))
        self.assertEqual(dest.revision, 2)
        self.assertEqual(dest.next_ids, b.next_ids)
        self.assertFalse(dest.history or dest.redo_history)

    def test_unpresented_graph_cannot_be_saved_or_exported(self):
        b = Board()
        staged = b.stage({"revision":0, "ops":[{"op":"add","id":"n1","kind":"box","label":"New"}]})
        for op in (save_board, export_svg):
            with self.assertRaises(Rejected): op(self.path, staged)
        self.assertFalse(self.path.exists())

    def test_closed_schema_counts_identifiers_geometry_and_fields(self):
        b = fixture()
        save_board(self.path, b)
        original = json.loads(self.path.read_text())
        patches = [
            ("unknown_version", lambda d: d.update(version=5)),
            ("missing_auto_provenance", lambda d: d.pop("auto_nodes")),
            ("bad_auto_provenance", lambda d: d.update(auto_nodes=["missing"])),
            ("wrong_format", lambda d: d.update(format="other")),
            ("bool_version", lambda d: d.update(version=True)),
            ("nonint_rev", lambda d: d.update(revision=1.5)),
            ("raw_session", lambda d: d.update(history=["private"])),
            ("low_highwater", lambda d: d["next_ids"].update(n=8)),
            ("bool_highwater", lambda d: d["next_ids"].update(n=True)),
            ("bad_last", lambda d: d.update(last="does_not_exist")),
            ("no_last", lambda d: d.update(last=None)),
            ("nodes_object", lambda d: d.update(nodes={})),
            ("too_many_nodes", lambda d: d.update(nodes=d["nodes"]*13)),
            ("too_many_edges", lambda d: d.update(edges=d["edges"]*49)),
            ("bad_id", lambda d: d["nodes"][0].update(id="../hello")),
            ("duplicate", lambda d: d["edges"][0].update(id="n8")),
            ("unknown_node", lambda d: d["nodes"][0].update(kind="unknown")),
            ("bad_color", lambda d: d["nodes"][0].update(color=[])),
            ("bool_x", lambda d: d["nodes"][0].update(x=True)),
            ("abs_coordinate", lambda d: d["nodes"][0].update(x=-4097)),
            ("out_of_span", lambda d: d["nodes"][0].update(y=-50)),
            ("too_close", lambda d: d["nodes"][1].update(x=.00001,y=.00001)),
            ("unexpected_node_field", lambda d: d["nodes"][0].update(audio="secret")),
            ("oversize_label", lambda d: d["nodes"][0].update(label="x"*81)),
            ("nonprinting_label", lambda d: d["nodes"][0].update(label="x\ny")),
            ("stacked_circle", lambda d: d["nodes"][1].update(instances=2)),
            ("negative_count", lambda d: d["nodes"][0].update(instances=-1)),
            ("wrong_edge_heads", lambda d: d["edges"][0].update(heads=["end"])),
            ("invalid_endpoint", lambda d: d["edges"][0].update(to="missing")),
            ("malformed_endpoint", lambda d: d["edges"][0].update(to=["n8"])),
            ("self_edge", lambda d: d["edges"][0].update(to="n8")),
            ("wrong_direction", lambda d: d["edges"][0].update(direction="left")),
        ]
        for name, modify in patches:
            with self.subTest(name=name):
                d = deepcopy(original)
                modify(d)
                self.path.write_text(json.dumps(d))
                with self.assertRaises(Rejected): load_board(self.path)

    def test_bounded_decode_nonfiles_and_noncanonical_values(self):
        for raw in [b"{}", b"null", b"\xff", b'{"x":1,"x":2}', b"["*1500 + b"]"*1500,
                    b" "*MAX_BYTES+b"1", b'{"n":NaN}', b'{"n":Infinity}', b"9"*10000]:
            with self.subTest(size=len(raw)):
                self.path.write_bytes(raw)
                with self.assertRaises(Rejected): load_board(self.path)
        alias = self.dir / "alias"
        alias.symlink_to(self.path)
        fifo = self.dir / "pipe"
        os.mkfifo(fifo)
        for path in (alias, fifo, self.dir):
            with self.subTest(path=path.name):
                with self.assertRaises(Rejected): load_board(path)
                with self.assertRaises(Rejected): save_board(path, Board())
        with self.assertRaises(Rejected): load_board(self.dir / "not-here")

    def test_repeated_rejected_directory_opens_close_each_fd(self):
        real_open = os.open
        fds = []
        def track(*args, **kwargs):
            fd = real_open(*args, **kwargs)
            fds.append(fd)
            return fd
        with patch("drawvoice.persistence.os.open", side_effect=track):
            for _ in range(12):
                with self.assertRaises(Rejected): load_board(self.dir)
                with self.assertRaises(OSError): os.fstat(fds[-1])

    def test_empty_save_and_second_process_reopen(self):
        save_board(self.path, Board())
        self.assertEqual(load_board(self.path).context(), Board().context())
        save_board(self.path, fixture())
        svg_path = self.dir / "from-new-process.svg"
        subprocess.run([sys.executable, "-B", "-c", "import sys; from drawvoice.persistence import "
                        "load_board,export_svg; b=load_board(sys.argv[1]); assert b.revision==4 "
                        "and b.next_ids=={'n':23,'e':6}; export_svg(sys.argv[2],b)",
                        str(self.path), str(svg_path)], cwd=Path(__file__).resolve().parents[1], check=True)
        self.assertEqual(svg_path.read_text(), svg(fixture()))

    def test_replace_and_write_failure_preserve_old_bytes_remove_temp(self):
        save_board(self.path, Board())
        old = self.path.read_bytes()
        for operation in ("os.fsync", "os.replace"):
            with self.subTest(operation=operation), patch(f"drawvoice.persistence.{operation}",
                                                          side_effect=OSError("injected")):
                with self.assertRaisesRegex(Rejected,"previous file was not changed"): save_board(self.path, fixture())
            self.assertEqual(self.path.read_bytes(), old)
            self.assertEqual(list(self.dir.iterdir()), [self.path])
        with self.assertRaises(Rejected): save_board(self.dir / "missing"/"x", fixture())
        self.assertFalse((self.dir / "missing").exists())

    def test_after_replace_durability_failure_is_not_reported_as_rollback(self):
        save_board(self.path, Board())
        with patch("drawvoice.persistence.os.fsync", side_effect=[None, OSError("dir fsync failed")]):
            with self.assertRaisesRegex(Rejected,"File replaced"): save_board(self.path, fixture())
        self.assertEqual(svg(load_board(self.path)), svg(fixture()))

    def test_process_dies_before_replace_original_graph_still_opens(self):
        original = fixture()
        save_board(self.path, original)
        old_bytes = self.path.read_bytes()
        stopped = subprocess.run([sys.executable, "-B","-c",
            "import os,sys; from drawvoice.board import Board; from drawvoice.persistence import save_board;"
            "os.replace=lambda *args: os._exit(77); save_board(sys.argv[1],Board())", str(self.path)],
            cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(stopped.returncode, 77)
        self.assertEqual(self.path.read_bytes(), old_bytes)
        self.assertEqual(load_board(self.path).snapshot(), original.snapshot())
        save_board(self.path, Board())
        self.assertEqual(load_board(self.path).nodes, {})


if __name__ == "__main__":
    unittest.main()
