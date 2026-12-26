"""Black-box bridge tests with a pipe protocol peer. No audio, device or permissions."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import time
import unittest

from drawvoice.voice import Voice

HELPER = """#!/usr/bin/env python3
import json, sys, time
def emit(**kw): print(json.dumps(kw), flush=True)
if sys.argv[1] == 'authorize':
    AUTH
    emit(ready=True)
else:
    sid = int(sys.argv[2])
    assert sys.argv[3] == 'ptt'
    def row(kind,**kw): emit(event=kind, stream=sid, **kw)
    row('armed')
    assert input() == 'start'
    row('ready')
    BODY
"""


@contextmanager
def peer(body, auth="pass"):
    with tempfile.TemporaryDirectory() as root:
        f = Path(root)/"fake"
        f.write_text(HELPER.replace("    BODY", "\n".join("    "+s for s in body.splitlines()))
                     .replace("    AUTH","    "+auth))
        f.chmod(0o700)
        v = Voice(f)
        try:
            yield v
        finally:
            v.stop()


def until(v, condition, timeout=3):
    events = []
    limit = time.monotonic()+timeout
    while time.monotonic()<limit:
        events.extend(v.poll())
        if condition(events):
            return events
        time.sleep(.004)
    raise AssertionError(f"Timed out: {events}")


def kind(k):
    return lambda ev: any(e.kind==k for e in ev)


class HoldToTalk(unittest.TestCase):
    def test_release_delivers_one_final_after_stopped_never_a_partial(self):
        with peer("""row('partial',turn=1,text='A misleading partial')
assert input() == 'finish'
row('capture_stopped')
row('utterance',turn=1,text='Draw a box called RAM')
row('utterance',turn=1,text='Duplicate')
row('ptt_done')""") as v:
            g = v.start_ptt()
            early = until(v,kind("partial"))
            self.assertEqual([e.kind for e in early], ["ready","partial"])
            self.assertFalse(v.release_ptt(g+1))
            self.assertTrue(v.release_ptt(g))
            self.assertFalse(v.release_ptt(g))
            final = until(v,kind("ptt_done"))
            self.assertEqual([e.kind for e in final], ["capture_stopped","final","ptt_done"])
            self.assertEqual(final[1].text,"Draw a box called RAM")
            self.assertTrue(all(e.session==g for e in early+final))

    def test_release_during_authorization_does_not_arm_capture_or_submit(self):
        with peer("raise AssertionError('capture must not start')", "time.sleep(.09)") as v:
            g = v.start_ptt()
            self.assertTrue(v.release_ptt(g))
            self.assertEqual([e.kind for e in until(v,kind('ptt_done'))],["capture_stopped","ptt_done"])
            time.sleep(.12)
            self.assertEqual(v.poll(),())
            self.assertFalse(v.release_ptt(g))

    def test_incomplete_turn_and_route_change_never_commit_partial(self):
        cases = [
            ("row('error',code='no_final',message='No final.');",True),
            ("row('ptt_done')",False),
            ("row('error',code='input_changed',message='Device changed.')",True)
        ]
        for finish, is_error in cases:
            with self.subTest(finish=finish), peer("row('partial',turn=1,text='delete DB')\n"
                "assert input() == 'finish'\nrow('capture_stopped')\n"+finish) as v:
                g=v.start_ptt()
                until(v,kind('partial'))
                v.release_ptt(g)
                events=until(v,kind('error' if is_error else 'ptt_done'))
                self.assertEqual([e.kind for e in events],['capture_stopped','error' if is_error else 'ptt_done'])

    def test_held_key_can_never_commit_early_provider_final(self):
        with peer("row('utterance',turn=1,text='Draw RAM')\ntime.sleep(.2)") as v:
            v.start_ptt()
            events=until(v,kind("error"))
            self.assertNotIn("final",[e.kind for e in events])

    def test_watchdog_stops_unresponsive_capture_and_never_substitutes_partial(self):
        with peer("assert input()=='finish'\ntime.sleep(3)") as v:
            g=v.start_ptt()
            until(v,kind('ready'))
            start=time.monotonic()
            v.release_ptt(g)
            events=until(v,kind("error"),timeout=1.8)
            # Semantic timeout, not a claim about physical microphone teardown.
            self.assertLess(time.monotonic()-start,1.8)
            self.assertFalse(any(e.kind in {'final','ptt_done'} for e in events))
            self.assertIn("Push-to-talk closed",events[-1].text)

    def test_escape_reaps_signal_resistant_helper_with_no_final(self):
        # Use a real process ignoring TERM; an in-memory stop flag cannot pass.
        with peer("import signal\nsignal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
                  "row('partial',turn=1,text='partial only')\ntime.sleep(4)") as v:
            v.start_ptt()
            until(v,kind('partial'))
            with v._lock:
                child = v._proc
            v.stop()
            child.wait(timeout=1.8)
            self.assertIsNotNone(child.returncode)
            self.assertEqual(v.poll(),())

    def test_escape_after_capture_stops_invalidates_late_final(self):
        with peer("assert input() == 'finish'\nrow('capture_stopped')\ntime.sleep(.25)\n"
                  "row('utterance',turn=1,text='Delete DB')\nrow('ptt_done')") as v:
            g=v.start_ptt()
            until(v,kind('ready'))
            v.release_ptt(g)
            until(v,kind('capture_stopped'))
            v.stop()
            time.sleep(.28)
            self.assertEqual(v.poll(),())
            self.assertFalse(v.release_ptt(g))
