"""Quality gate tests. All data here are fictitious and never scored as release evidence."""
import importlib.util
from pathlib import Path
import unittest

path=Path(__file__).resolve().parents[1]/"scripts"/"score-m2-physical.py"
spec=importlib.util.spec_from_file_location("m2_score",path)
module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


def positive():
    doc=module.blank()
    doc["participant_consented"]=True
    for i,row in enumerate(doc["runs"]):
        row.update(duration_seconds=1200,observed_events=[module.EVENTS[i]],expected_visible_speech_turns=10,
                   spoken_end_to_visible_ms=[1500]*10,accepted_edits=10,accepted_edits_lost=0,
                   duplicate_edits=0,unintended_destructive_edits=0,correction_actions=[2],
                   save_reopen_checked=2,graph_and_export_exact=2,rss_start_bytes=1000,rss_end_bytes=2000,
                   rss_peak_bytes=3000,escape_to_capture_stopped_ms=[250],microphone_active_after_stop=False)
    return doc


class PhysicalScore(unittest.TestCase):
    def test_boundaries_and_denominators(self):
        result=module.score(positive())
        self.assertEqual((result["gate"],result["observed_turns"],result["median_ms"],
                          result["nearest_rank_p95_ms"],result["worst_capture_stop_ms"]),("pass",30,1500,1500,250))
    def test_unmeasured_and_synthetic_never_pass(self):
        for key,value in (("input","simulated"),("participant_consented",False),("runs",[])):
            d=positive();d[key]=value
            with self.assertRaises(ValueError):module.score(d)
        d=positive();d["runs"][0]["duration_seconds"]=None
        with self.assertRaises(ValueError):module.score(d)
    def test_release_thresholds_fail_individually(self):
        for field,val in (("duration_seconds",1199),("accepted_edits_lost",1),("duplicate_edits",1),
                          ("unintended_destructive_edits",1),("correction_actions",[3]),("graph_and_export_exact",1),
                          ("microphone_active_after_stop",True),("escape_to_capture_stopped_ms",[250.1]),
                          ("spoken_end_to_visible_ms",[1500]*8+[3001]*2),("observed_events",[]),
                          ("expected_visible_speech_turns",11)):
            with self.subTest(field=field):
                d=positive();d["runs"][0][field]=val
                self.assertEqual(module.score(d)["gate"],"fail")
    def test_bad_aggregate_shape_and_private_fields_are_not_accepted(self):
        for field,val in (("rss_peak_bytes",999),("graph_and_export_exact",4),
                          ("observed_events",["personal text"]),("spoken_end_to_visible_ms",[float("nan")]),
                          ("transcript","secret")):
            with self.subTest(field=field):
                d=positive();d["runs"][0][field]=val
                with self.assertRaises(ValueError):module.score(d)
