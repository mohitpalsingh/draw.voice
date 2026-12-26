"""Exercise continuous helper failures over a real pipe without audio or permissions."""
import pathlib
import tempfile
import time
import unittest

from drawvoice.voice import Voice


class ContinuousWire(unittest.TestCase):
    def run_peer(self, body, *, ptt=False):
        with tempfile.TemporaryDirectory() as directory:
            helper = pathlib.Path(directory) / "peer"
            helper.write_text("""#!/usr/bin/env python3
import json, pathlib, sys
with pathlib.Path(__file__).with_suffix('.calls').open('a') as calls:
    print(' '.join(sys.argv[1:]), file=calls)
if sys.argv[1] == 'authorize':
    print(json.dumps({'ready':True}), flush=True)
    sys.exit()
stream = int(sys.argv[2])
def emit(kind, **fields):
    print(json.dumps(dict(event=kind,stream=stream,**fields)), flush=True)
emit('armed')
assert input() == 'start'
emit('ready')
""" + body + "\n")
            helper.chmod(0o700)
            voice = Voice(helper)
            session = voice.start_ptt() if ptt else voice.start()
            events = []
            try:
                end = time.monotonic() + 4
                while time.monotonic() < end:
                    events.extend(voice.poll())
                    if events and events[-1].kind in ("turn_error", "error"):
                        break
                    time.sleep(0.005)
                else:
                    self.fail(f"expected terminal event; got {events}")
                self.assertTrue(all(e.session == session for e in events))
                self.assertEqual(helper.with_suffix(".calls").read_text().splitlines(),
                                 ["authorize", f"session {session} {'ptt' if ptt else 'speakers'}"])
            finally:
                voice.stop()
            return [(e.kind, e.turn) for e in events]

    def test_recoverable_turns_do_not_reauthorize_or_close_before_next_final(self):
        observed = self.run_peer("""
emit('partial', turn=1, text='remove Database')
emit('idle', turn=1)
for n, code in enumerate(('no_speech','no_speech','no_speech','no_final','early_endpoint','turn_too_long'), 2):
    emit('turn_error', turn=n, code=code)
emit('utterance', turn=8, text='Draw a box labeled RAM')
""")
        self.assertEqual(observed, [('ready',0),('partial',1)] +
                         [('turn_dropped',i) for i in range(1,8)] +
                         [('final',8),('error',0)])  # EOF, no hidden retry

    def test_fail_closed_for_session_errors_unknown_turn_errors_and_invalid_turn_id(self):
        for row, terminal in [
            ("emit('error',code='no_speech')", ('error',0)),
            ("emit('error',code='input_changed')", ('error',0)),
            ("emit('turn_error',turn=1,code='permission_changed')", ('turn_error',1)),
            ("emit('turn_error',turn=1,code='future_code')", ('turn_error',1)),
            ("emit('turn_error',turn=True,code='no_final')", ('error',0)),
        ]:
            with self.subTest(row=row):
                self.assertEqual(self.run_peer(row + "\nemit('utterance',turn=2,text='Draw DB')"),
                                 [('ready',0),terminal])

    def test_ptt_does_not_consume_another_turn_after_an_error(self):
        self.assertEqual(self.run_peer("emit('turn_error',turn=1,code='no_speech')\n"
                                      "emit('utterance',turn=2,text='Draw DB')", ptt=True),
                         [('ready',0),('turn_error',1)])
