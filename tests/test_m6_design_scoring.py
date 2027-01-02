"""Synthetic scorer controls, not app test results or source-signoff evidence."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
try:
    from .m6_support import scoring as q
except ImportError:  # unittest discover -s tests
    from m6_support import scoring as q


def snapshots(design, variant="forward"):
    """An explicitly synthetic publisher; distinct ID namespace from reference facts."""
    result, actual, names = [], {"nodes": {}, "edges": {}, "revision": 0, "last": None}, {}
    for turn in design["scripts"][variant]:
        group = turn["op"] + "s"
        ref = next(n for n in design[group] if n["id"] == turn["ref"])
        key = "observed-" + str(100 + actual["revision"])
        names[ref["id"]] = key
        if group == "nodes":
            record = {name: ref[name] for name in ("kind", "instances", "label")}
            record.update(x=0, y=0, color="blue")
            actual["last"] = key
        else:
            n = len(actual["edges"])
            record = {"from": names[ref["from"]], "to": names[ref["to"]],
                      "heads": "end", "direction": "auto", "color": "white",
                      "label": "Arrow" if n == 0 else f"Arrow {n}"}
            if ref["relation"]:
                record["caption"] = ref["relation"] + ": " + ref["caption"]
        actual[group][key] = record
        actual["revision"] += 1
        result.append(deepcopy(actual))
    return result


class PublicM6GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = q.load_corpus()
        cls.small = q.youtube_slice(cls.ds["youtube"])

    def test_source_cards_and_frozen_matrices(self):
        self.assertEqual(len(set(q.public_matrix(self.ds))), 48)
        for key, d in self.ds.items():
            with self.subTest(key=key):
                self.assertGreaterEqual(len(d["nodes"]), 8)
                self.assertGreaterEqual(len(d["edges"]), 10)
                self.assertRegex(d["source"]["raw_sha256"], r"^[a-f0-9]{64}$")
                self.assertGreater(d["source"]["raw_bytes"], 0)
                self.assertNotEqual(d["scripts"]["forward"], d["scripts"]["alternate"])
                for s in d["scripts"].values():
                    self.assertEqual(len(s), len(d["nodes"])+len(d["edges"]))
                self.assertTrue((q.PUBLIC / (key+".dot")).read_text().startswith("// Original"))
        for v in ("../interview-prep", "../../interview-prep"):
            workspace = Path(__file__).resolve().parents[1] / v / "chunks"
            if workspace.is_dir():
                for key, file in (("youtube","h05-youtube.md"), ("uber","h07-uber.md")):
                    self.assertTrue(q.verify_source_artifact(self.ds[key], workspace/file))
                break

    def test_reference_digest_rejects_changed_source(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "source"; p.write_bytes(b"Not the source")
            self.assertFalse(q.verify_source_artifact(self.ds["youtube"], p))

    def test_all_public_synthetic_first_attempts(self):
        for key, d in self.ds.items():
            for variant in d["scripts"]:
                with self.subTest(key=key,variant=variant):
                    result = q.score_journey(d, variant, snapshots(d,variant), edge_schema="semantic-v3")
                    self.assertTrue(result["public_graph_exact"])
                    self.assertIsNone(result["first_nonpass"])
                    for name in ("nodes","edges"):
                        self.assertEqual(result[name]["recall"], 1)
                        self.assertEqual(result[name]["precision"], 1)

    def final_snapshot(self, d, sample, previous=None, edge_schema=None):
        if edge_schema is None and not d.get("topology_only"):
            edge_schema = "semantic-v3"
        return q.score_snapshot(d,q.expected_state(d,d["scripts"]["forward"]),sample,
                                previous=previous,edge_schema=edge_schema)

    def test_receiver_first_queue_slice_and_stack(self):
        s = snapshots(self.small)
        self.assertTrue(q.score_journey(self.small,"forward",s)["public_graph_exact"])
        self.assertTrue(self.small["scripts"]["forward"][-1]["text"].startswith("Transcoding Workers consume"))
        e = list(s[-1]["edges"].values())[-1]
        e["from"],e["to"]=e["to"],e["from"]
        result = self.final_snapshot(self.small,s[-1])
        self.assertFalse(result["exact"])
        self.assertEqual(len(result["missing_edges"]),1)
        self.assertEqual(len(result["extra_edges"]),1)
        self.assertTrue(any(i.startswith("broken_critical_path:") for i in result["errors"]))

    def test_stack_is_one_node_with_three_cards_not_three_boxes(self):
        s = snapshots(self.small)[-1]
        k = next(i for i,n in s["nodes"].items() if n["instances"]==3)
        s["nodes"][k]["instances"]=1
        s["nodes"]["duplicate1"]=dict(s["nodes"][k])
        s["nodes"]["duplicate2"]=dict(s["nodes"][k])
        r = self.final_snapshot(self.small,s)
        self.assertIn("duplicate_node:worker",r["errors"])
        self.assertEqual((r["nodes"]["matched"],r["nodes"]["drawn"]),(2,5))
        self.assertEqual(len(r["extra_nodes"]),3)

    def test_count_type_and_literal_case_are_not_normalized(self):
        for mutation in ({"instances":True}, {"instances":2}, {"kind":"circle"},{"label":"job queue"}):
            with self.subTest(mutation=mutation):
                s = snapshots(self.small)[-1]
                n = next(n for n in s["nodes"].values() if n["label"]=="Job Queue")
                n.update(mutation)
                self.assertEqual(self.final_snapshot(self.small,s)["nodes"]["matched"],2)

    def test_generated_arrow_handle_is_not_evidence_of_relation(self):
        d = self.ds["vllm"]; s = snapshots(d)[-1]
        e = next(e for e in s["edges"].values() if e["caption"].startswith("contains:"))
        original = dict(e)
        for fake in ("Arrow", "Arrow 999", "contains","call: scheduler module"):
            with self.subTest(fake=fake):
                e["caption"]=fake; r=self.final_snapshot(d,s)
                self.assertFalse(r["exact"])
                self.assertEqual(len(r["missing_edges"]),1)
                self.assertEqual(len(r["extra_edges"]),1)
        e.clear(); e.update(original); e["relation"]="call"
        self.assertFalse(self.final_snapshot(d,s)["exact"])
        del e["relation"]; e["label"]="contains: scheduler module"
        self.assertFalse(self.final_snapshot(d,s)["exact"])

    def test_no_unversioned_shadow_caption_or_v2_combined_label_credit(self):
        d = self.ds["vllm"]; s = snapshots(d)[-1]
        # The graph has exactly the v3 captions and handles, but the native
        # snapshot is untagged. Scoring by default must not assume the renderer.
        expected = q.expected_state(d,d["scripts"]["forward"])
        bad=q.score_snapshot(d,expected,s)
        self.assertFalse(bad["exact"])
        self.assertEqual(bad["edges"]["matched"],0)
        self.assertEqual(len(bad["extra_edges"]),len(d["edges"]))
        self.assertTrue(q.score_snapshot(d,expected,s,edge_schema="semantic-v3")["exact"])
        for row in s["edges"].values():
            row["label"]=row.pop("caption")
        # A legacy edge's label is visible but cannot satisfy a v3 semantic
        # caption+independent voice handle requirement.
        self.assertEqual(q.score_snapshot(d,expected,s)["edges"]["matched"],0)
        self.assertFalse(q.score_snapshot(d,expected,s,edge_schema="semantic-v3")["exact"])

    def test_versioned_saved_schema_refuses_v2_shadow(self):
        d=self.ds["vllm"]; s=snapshots(d)[-1]
        for group in ("nodes","edges"):
            s[group]=[{"id":i,**row} for i,row in s[group].items()]
        s.update(format="draw.voice",version=3,next_ids={"n":1,"e":1},next_labels={key:100 for key in q.COUNTERS})
        expected=q.expected_state(d,d["scripts"]["forward"])
        self.assertTrue(q.score_snapshot(d,expected,s)["exact"])
        s["version"]=2
        bad=q.score_snapshot(d,expected,s,edge_schema="semantic-v3")
        self.assertEqual(bad["edges"]["matched"],0)
        self.assertFalse(bad["exact"])
        del s["version"]
        with self.assertRaises(ValueError):
            q.score_snapshot(d,expected,s)

    def test_real_board_geometry_and_save_use_the_scored_field(self):
        # Pure deterministic production Board and SVG only. No worker, controller,
        # window, or evidence of what a real model would propose.
        from drawvoice.board import Board
        from drawvoice.export import svg
        from drawvoice.geometry import build_geometry
        from drawvoice.persistence import save_board, load_board
        d=self.ds["youtube"]
        expected=q.expected_state(d,[
            {"op":"node","ref":"coordinator"}, {"op":"node","ref":"queue"}, {"op":"edge","ref":"r4"}])
        fact=expected["edges"]["r4"]
        caption=fact["relation"]+": "+fact["caption"]
        board=Board()
        for op in (
            {"op":"add","id":"n1","kind":"box","label":"Upload Coordinator"},
            {"op":"add","id":"n2","kind":"box","label":"Job Queue","anchor":"n1","direction":"right"},
            {"op":"connect","id":"e1","from":"n1","to":"n2","label":"Arrow","caption":caption},
        ):
            board.apply({"revision":board.revision,"ops":[op]})
        raw=board.snapshot()
        self.assertFalse(q.score_snapshot(d,expected,raw)["exact"])
        result=q.score_snapshot(d,expected,raw,edge_schema="semantic-v3")
        self.assertTrue(result["exact"],result)
        self.assertEqual(raw["edges"]["e1"]["label"],"Arrow")
        self.assertEqual(build_geometry(board).edges["e1"].label.value,caption)
        output=svg(board)
        self.assertIn(">"+caption+"</text>",output)
        self.assertNotIn(">Arrow</text>",output)
        with TemporaryDirectory() as directory:
            path=Path(directory)/"m6-public-v3.json"
            save_board(path,board)
            file=json.loads(path.read_text())
            self.assertEqual(file["version"],4)
            self.assertEqual(set(file["auto_nodes"]),board.auto_nodes)
            self.assertTrue(q.score_snapshot(d,expected,file,previous=result["bindings"])["exact"])
            self.assertTrue(q.score_snapshot(d,expected,load_board(path).snapshot(),
                                             previous=result["bindings"],edge_schema="semantic-v3")["exact"])

    def test_duplicate_generated_handles_are_not_credited(self):
        d=self.small; s=snapshots(d)[-1]
        first, second=list(s["edges"].values())
        second["label"]=first["label"]
        r=self.final_snapshot(d,s)
        self.assertFalse(r["exact"])
        self.assertEqual(r["edges"]["matched"],0)
        self.assertEqual(len(r["extra_edges"]),2)
        self.assertTrue(any(reason.startswith("duplicate_arrow_handle:") for reason in r["errors"]))

    def test_forbidden_shortcut_not_redeemed_by_reachable_path(self):
        d=self.ds["stripe"];s=snapshots(d)[-1]; ok=self.final_snapshot(d,s)
        ids=ok["bindings"];s["edges"]["rogue"]={"from":ids["landing"],"to":ids["delivery"],
            "heads":"end","direction":"auto","color":"white","label":"Arrow 999","caption":"control: eligible delivery"}
        r=self.final_snapshot(d,s)
        self.assertIn("forbidden:landing->delivery", r["errors"])
        self.assertEqual(r["edges"]["drawn"], r["edges"]["required"]+1)

    def test_duplicate_reverse_or_ambiguous_arrowheads(self):
        for fault in ("duplicate","both","none","dangling"):
            with self.subTest(fault=fault):
                s=snapshots(self.small)[-1];e=next(iter(s["edges"].values()))
                if fault=="duplicate": s["edges"]["new"]=dict(e,label="Arrow 999")
                elif fault=="dangling": e["from"]="missing"
                else: e["heads"]=fault
                r=self.final_snapshot(self.small,s)
                self.assertFalse(r["exact"])
                self.assertEqual(len(r["extra_edges"]),1)
                self.assertEqual(len(r["missing_edges"]),0 if fault=="duplicate" else 1)
                self.assertEqual(len(r["extra_edges"]),r["edges"]["drawn"]-r["edges"]["matched"])

    def test_temporal_identity_and_first_failures_survive_later_correction(self):
        s=snapshots(self.small); k=next(iter(s[0]["nodes"]))
        s[1]["nodes"]["replacement"]=s[1]["nodes"].pop(k)
        r=q.score_journey(self.small,"forward",s)
        self.assertFalse(r["public_graph_exact"])
        self.assertEqual(r["first_nonpass"],2)
        self.assertIn("identity_changed:coordinator",r["turns"][1]["errors"])
        self.assertEqual(r["turns"][-1]["status"],"exact")

    def test_ids_stable_across_reopen(self):
        d=self.small; s=snapshots(d)[-1]; prior=self.final_snapshot(d,s)["bindings"]
        reopened=deepcopy(s)
        for group in ("nodes","edges"):
            reopened[group]=[{"id":i,**row} for i,row in s[group].items()]
        reopened.update(format="draw.voice",version=2,next_ids={"n":1,"e":1},next_labels={key:100 for key in q.COUNTERS})
        self.assertTrue(self.final_snapshot(d,reopened,prior)["exact"])
        reopened["edges"][0]["id"]="different-edge-id"
        self.assertIn("identity_changed:r4",self.final_snapshot(d,reopened,prior)["errors"])
        reopened["edges"][1]["id"]="different-edge-id"
        self.assertIn("duplicate_id",self.final_snapshot(d,reopened,prior)["errors"])

    def test_partial_and_extra_attempts_not_dropped(self):
        s=snapshots(self.small);r=q.score_journey(self.small,"forward",s[:2])
        self.assertEqual(r["unrun"],3)
        self.assertEqual(r["nodes"]["required"],12)
        self.assertAlmostEqual(r["nodes"]["recall"],3/12)
        self.assertIsNone(r["edges"]["precision"])
        self.assertEqual(r["edges"]["recall"],0)
        self.assertFalse(r["public_graph_exact"])
        with self.assertRaises(ValueError): q.score_journey(self.small,"forward",s+[s[-1]])

    def test_midrun_gap_revision_and_malformed_state(self):
        s=snapshots(self.small);s[1]=None;s[3]={"nodes":[]};s[-1]["revision"]+=2
        r=q.score_journey(self.small,"forward",s)
        self.assertIn("missing_predecessor",r["turns"][2]["errors"])
        self.assertIn("invalid_snapshot",r["turns"][3]["errors"])
        self.assertIn("unexpected_revision",r["turns"][4]["errors"])
        fake = deepcopy(snapshots(self.small)[-1])
        fake["unversioned_caption_adapter"] = True
        bad=q.score_journey(self.small,"forward",[fake])
        self.assertIn("invalid_snapshot",bad["turns"][0]["errors"])
        self.assertEqual(bad["turns"][0]["edges"]["drawn"],2)
        self.assertEqual(bad["turns"][0]["edges"]["matched"],0)

    def test_invalid_fixture_rejected_before_any_app_call(self):
        for fault in ("alias","missing_endpoint","duplicate_semantics","order","approval"):
            with self.subTest(fault=fault):
                d=deepcopy(self.small)
                if fault=="alias": d["nodes"][0]["aliases"]=["Job Queue"]
                elif fault=="missing_endpoint": d["edges"][0]["to"]="absent"
                elif fault=="duplicate_semantics": d["edges"].append({**d["edges"][0],"id":"other"})
                elif fault=="order": d["scripts"]["forward"].reverse()
                else: d["scripts"]["forward"][-1]["approval"]=False
                with self.assertRaises(ValueError):q.validate(d)
