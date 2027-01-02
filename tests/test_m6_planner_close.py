"""Shutdown ownership regressions; deterministic fake-child only, no model or UI."""
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from drawvoice import planner


class DelayedChild:
    stdin = stdout = stderr = None

    def __init__(self):
        self.signals = []
        self.terminated = threading.Event()
        self.release = threading.Event()
        self.dead = threading.Event()

    def poll(self):
        return 0 if self.dead.is_set() else None

    def terminate(self):
        self.signals.append("terminate")
        self.terminated.set()

    def wait(self, timeout):
        if not self.release.wait(timeout):
            raise planner.subprocess.TimeoutExpired("fake-child", timeout)
        self.dead.set()
        return 0

    def kill(self):
        self.signals.append("kill")


class PlannerCloseTests(unittest.TestCase):
    def setUp(self):
        with patch.object(planner, "model_paths", return_value=tuple(map(Path,(
                "/inert/python","/inert/model","/inert/cache")))):
            self.owner=planner.LocalPlanner()
        self.child=DelayedChild()
        self.owner.proc=self.child
        self.owner._state="ready"
        self.addCleanup(self._retire_fake)

    def _retire_fake(self):
        self.child.release.set()
        self.owner.close()

    def _start_close(self):
        result=[]
        done=threading.Event()
        def close():
            try:result.append(self.owner.close())
            finally:done.set()
        thread=threading.Thread(target=close)
        thread.start()
        self.addCleanup(thread.join, 2)
        return result,done,thread

    def test_close_waits_until_exact_child_has_reaped(self):
        result,done,thread=self._start_close()
        try:
            self.assertTrue(self.child.terminated.wait(1))
            self.assertFalse(done.wait(.03))
            self.assertFalse(self.child.dead.is_set())
        finally:
            self.child.release.set()
        thread.join(2)
        self.assertEqual(result,[True])
        self.assertTrue(self.child.dead.is_set())
        self.assertTrue(self.owner.close())  # idempotent
        self.assertEqual(self.child.signals,["terminate"])

    def test_close_waits_for_child_already_retiring_after_cancel(self):
        self.owner._state="busy"
        # UI cancellation returns before the fake child's deliberate delayed exit.
        self.owner.cancel()
        self.assertTrue(self.child.terminated.wait(1))
        self.assertFalse(self.child.dead.is_set())
        result,done,thread=self._start_close()
        try:self.assertFalse(done.wait(.03))
        finally:self.child.release.set()
        thread.join(2)
        self.assertEqual(result,[True])
        self.assertEqual(self.child.signals,["terminate"])

    def test_unsettled_close_is_bounded_and_reports_uncertainty(self):
        with patch.object(planner,"CLOSE_TIMEOUT",.05):
            self.assertFalse(self.owner.close())
        self.assertTrue(self.child.terminated.is_set())
        self.assertFalse(self.child.dead.is_set())
        self.assertTrue(self.owner.memory_receipt["cleanup_unconfirmed"])
        self.child.release.set()
        self.assertTrue(self.child.dead.wait(1))
        # Once a close deadline is missed, don't silently claim clean success.
        self.assertFalse(self.owner.close())

    def test_cold_close_does_not_retire_any_process(self):
        self.owner.proc=None
        self.owner._state="cold"
        self.assertTrue(self.owner.close())
        self.assertEqual(self.child.signals,[])


if __name__=="__main__":
    unittest.main()
