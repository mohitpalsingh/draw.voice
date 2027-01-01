"""Public, synthetic transcript contract; expectations are independent of the grammar."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from drawvoice.baseline import propose
from drawvoice.board import Board, Rejected
from drawvoice.export import svg

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "tests/fixtures/m1-transcripts.json").read_text())


def seed(name):
    board = Board()
    for idx, row in enumerate(CASES["seeds"][name]):
        if row[0] == "n":
            _, title, kind, x, y = row
            uid = f"n{idx + 1}"
            board.nodes[uid] = dict(label=title, kind=kind, x=x, y=y, color="blue", instances=1)
            board.last = uid
        else:
            _, a, b, heads, label = row
            ids = {v["label"]: k for k, v in board.nodes.items()}
            board.edges[f"e{idx + 1}"] = {
                "from": ids[a], "to": ids[b], "label": label, "heads": heads, "color": "white", "direction": "auto"
            }
    return board


def readable_ids(rows, key, label):
    ids = [i for i, row in rows.items() if row[key] == label]
    if len(ids) != 1:
        raise AssertionError(f"test oracle expected a unique {label!r}; got {ids!r}")
    return ids[0]


def check_edits(c, before, after, expected):
    """Verify the *entire* board delta, ID continuity, direction and one revision. Match
    added IDs to their semantic labels, never to strings such as 'n1' from an engine."""
    c.assertEqual(after["revision"], before["revision"] + 1)
    nodes = copy.deepcopy(before["nodes"])
    edges = copy.deepcopy(before["edges"])
    new_nodes = set(after["nodes"]) - set(nodes)
    new_edges = set(after["edges"]) - set(edges)
    get = lambda label: readable_ids(nodes, "label", label)

    def new_id(candidates, matches):
        choices = [uid for uid in candidates if matches(uid)]
        c.assertEqual(len(choices), 1, f"unmatched or multiply-matched new object: {choices}")
        candidates.remove(choices[0])
        return choices[0]

    def position(a, direction, anchor):
        target = nodes[get(anchor)]
        delta = (a["x"] - target["x"], a["y"] - target["y"])
        if direction in ("left", "right"):
            c.assertEqual(delta[1], 0)
            c.assertGreater(delta[0] * (1 if direction == "right" else -1), 0)
        else:
            c.assertEqual(delta[0], 0)
            c.assertGreater(delta[1] * (1 if direction == "up" else -1), 0)

    for edit in expected:
        op, *args = edit
        if op == "add":
            title, kind, count, *loc = args
            # A later rename in the same transaction need not expose the intermediate label.
            final_label = next((v[2] for v in expected if v[0] == "rename" and v[1] == title), title)
            i = new_id(new_nodes, lambda k: after["nodes"][k]["label"] == final_label)
            row = copy.deepcopy(after["nodes"][i])
            c.assertEqual(row["kind"], kind)
            c.assertEqual(row.get("instances", 1), count)
            if loc:
                position(row, *loc)
            elif not nodes:
                c.assertEqual((row["x"], row["y"]), (0, 0))
            row["label"] = title
            nodes[i] = row
        elif op == "connect":
            a, b, heads, title = args
            pair = (get(a), get(b))
            i = new_id(new_edges, lambda k: (after["edges"][k]["from"], after["edges"][k]["to"]) == pair)
            row = after["edges"][i]
            c.assertEqual((row["heads"], row["label"]), (heads, title))
            edges[i] = copy.deepcopy(row)
        elif op == "rename":
            nodes[get(args[0])]["label"] = args[1]
        elif op == "rename-edge":
            edges[readable_ids(edges, "label", args[0])]["label"] = args[1]
        elif op == "move":
            i = get(args[0])
            row = after["nodes"][i]
            position(row, args[1], args[2])
            nodes[i].update(x=row["x"], y=row["y"])
        elif op == "color":
            nodes[get(args[0])]["color"] = args[1]
        elif op == "delete":
            i = get(args[0])
            del nodes[i]
            edges = {k: v for k, v in edges.items() if i not in (v["from"], v["to"])}
        else:
            raise AssertionError(f"unhandled oracle operation: {op}")
    c.assertFalse(new_nodes, f"unexpected extras: {new_nodes}")
    c.assertFalse(new_edges, f"unexpected extras: {new_edges}")
    c.assertEqual(nodes, after["nodes"])
    c.assertEqual(edges, after["edges"])


class M1Transcripts(unittest.TestCase):
    def test_public_fixture_size(self):
        self.assertGreaterEqual(len(CASES["positive"]), 40)
        self.assertGreaterEqual(len(CASES["negative"]), 15)
        self.assertEqual(len(CASES["ten_turn"]), 10)
        all_ids = [r[0] for name in ("positive", "negative") for r in CASES[name]]
        self.assertEqual(len(all_ids), len(set(all_ids)))

    def test_stale_edit_does_not_change_scene_or_undo(self):
        board = seed("pair")
        old = propose("Rename RAM to Memory.", board.context())
        board.apply(propose("Rename CPU to Processor.", board.context()))
        before = copy.deepcopy((board.snapshot(), board.history))
        with self.assertRaises(Rejected):
            board.apply(old)
        self.assertEqual((board.snapshot(), board.history), before)

    def test_compound_and_reverse_are_two_independent_undo_entries(self):
        b = Board()
        cmd, edits = CASES["positive"][36][2:]
        before = b.snapshot()
        b.apply(propose(cmd, b.context()))
        compound = b.snapshot()
        check_edits(self, before, compound, edits)
        self.assertEqual(len(b.history), 1)
        b.apply(propose("Connect this box to the previous box with a one-way arrow.", b.context()))
        check_edits(self, compound, b.snapshot(), [["connect","Gateway","API","end",""]])
        self.assertEqual(len(b.history), 2)
        self.assertTrue(b.undo()); self.assertEqual(b.nodes, compound["nodes"]); self.assertEqual(b.edges, compound["edges"])
        self.assertEqual(b.revision, 3)
        self.assertTrue(b.undo()); self.assertEqual(b.nodes, {}); self.assertEqual(b.edges, {}); self.assertEqual(b.revision, 4)

    def test_acceptance_sequence_semantics(self):
        self.replay_ten_turns()

    def replay_ten_turns(self):
        b = Board()
        snapshots = []
        for cmd, expected in CASES["ten_turn"]:
            before = b.snapshot()
            hist = copy.deepcopy(b.history)
            if expected[0][0] == "clarify":
                try:
                    msg = b.apply(propose(cmd, b.context()))
                except Rejected as exc:
                    msg = str(exc)
                self.assertTrue(msg.strip())
                self.assertIn("ram", msg.casefold(), f"clarification should identify the ambiguous RAM: {msg!r}")
                self.assertEqual((b.snapshot(), b.history), (before, hist))
            elif expected[0][0] == "undo":
                self.assertTrue(b.undo())
                self.assertEqual(b.revision, before["revision"] + 1)
                self.assertEqual(b.nodes, snapshots[6]["nodes"]); self.assertEqual(b.edges, snapshots[6]["edges"])
            else:
                b.apply(propose(cmd, b.context()))
                check_edits(self, before, b.snapshot(), expected)
                self.assertEqual(len(b.history), len(hist) + 1)
            snapshots.append(b.snapshot())
        return b

    def test_cli_default_acceptance_sequence_exports_expected_labels(self):
        with tempfile.TemporaryDirectory(prefix="drawvoice-m1-") as work:
            image = Path(work) / "trial.svg"
            proc = subprocess.run([sys.executable, str(ROOT / "scripts/draw-cli.py"), "--output", str(image)],
                input="\n".join(r[0] for r in CASES["ten_turn"]) + "\n", encoding="utf-8",
                capture_output=True, timeout=20)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("no app-owned Gemma session", proc.stderr)
            self.assertEqual(proc.stdout, "")
            self.assertFalse(image.exists())
            from drawvoice.persistence import export_svg
            export_svg(image, self.replay_ten_turns())
            root = ET.parse(image).getroot()
            labels = ["".join(t.itertext()).strip() for t in root.iter("{http://www.w3.org/2000/svg}text")]
            for title in ("RAM", "CPU", "Workers", "Jobs", "Read", "Redis"):
                self.assertEqual(labels.count(title), 1, (title, labels))
            self.assertNotIn("Cache", labels)


def supported(row):
    def test(c):
        _, source, cmd, expected = row
        b = seed(source)
        before = b.snapshot()
        msg = b.apply(propose(cmd, b.context()))
        c.assertEqual(len(b.history), 1, f"{cmd}: {msg}")
        check_edits(c, before, b.snapshot(), expected)
        # Crossing the portable presenter boundary matters: a correct graph
        # can still exceed layout/label bounds and never become visible.
        # svg() invokes the same geometry used to stage the native drawing.
        root = ET.fromstring(svg(b))
        c.assertCountEqual([e.get("data-node") for e in root.iter() if e.get("data-node")], b.nodes)
        c.assertCountEqual([e.get("data-edge") for e in root.iter() if e.get("data-edge")], b.edges)
        for uid, edge in b.edges.items():
            c.assertEqual(sum(e.get("data-tip") == uid for e in root.iter()),
                          {"both": 2, "end": 1, "none": 0}[edge["heads"]])
        c.assertTrue(b.undo())
        c.assertEqual(b.nodes, before["nodes"]); c.assertEqual(b.edges, before["edges"])
        c.assertEqual(b.revision, before["revision"] + 2)
    return test


def negative(row):
    def test(c):
        _, source, cmd = row
        b = seed(source)
        before = copy.deepcopy((b.snapshot(), b.history))
        try:
            doc = propose(cmd, b.context())
            msg = b.apply(doc)
        except Rejected as exc:
            msg = str(exc)
        c.assertTrue(isinstance(msg, str) and msg.strip(), cmd)
        c.assertEqual((b.snapshot(), b.history), before, f"refusal mutated state: {cmd}")
    return test


def superseded_stack_count(row):
    def test(c):
        _, source, cmd, _ = row
        b = seed(source)
        before = copy.deepcopy((b.snapshot(), b.history, b.redo_history, b.next_ids))
        doc = propose(cmd, b.context())
        c.assertEqual(doc.get("status"), "clarify", cmd)
        c.assertNotIn("ops", doc)
        msg = b.apply(doc)
        c.assertIn("three boxes", msg, cmd)
        c.assertEqual((b.snapshot(), b.history, b.redo_history, b.next_ids), before)
    return test


# Keep the historical M1 fixture and its positive expectations byte-for-byte.
# Current policy supersedes these four commands, which now decline unchanged.
for _row in CASES["positive"]:
    if _row[0] in {"P17", "P18", "P19", "P20"}:
        setattr(M1Transcripts, f"test_{_row[0]}_fixed_three_no_change", superseded_stack_count(_row))
    else:
        setattr(M1Transcripts, f"test_{_row[0]}_supported", supported(_row))
for _row in CASES["negative"]:
    setattr(M1Transcripts, f"test_{_row[0]}_unchanged", negative(_row))

if __name__ == "__main__":
    unittest.main()
