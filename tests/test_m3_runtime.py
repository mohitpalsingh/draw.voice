"""Model-free admission/monitor tests. No weights, capture or OS permissions required."""
import unittest
from unittest.mock import patch
from drawvoice import runtime_guard as g
from scripts import m3_runtime as h


class RuntimeGuardTests(unittest.TestCase):
    def setUp(self):
        self.s = dict(physical_bytes=48*g.GIB,host_nonfile_proxy_bytes=31*g.GIB,
                      host_headroom_proxy_bytes=17*g.GIB,swap_used_bytes=200,pressure_level=1)

    def test_admit_existing_swap_unchanged_and_two_separate_budgets(self):
        r=g.check_admission(self.s,3*g.GIB)
        self.assertEqual(r['projected_headroom_proxy_bytes'],10*g.GIB)
        self.assertEqual(r['stack_reservation_bytes'],7*g.GIB)
        self.assertEqual(self.s['swap_used_bytes'],200)
        with self.assertRaisesRegex(RuntimeError,'75%'):
            g.check_admission(dict(self.s,host_headroom_proxy_bytes=48*g.GIB),33*g.GIB)
        with self.assertRaisesRegex(RuntimeError,'reserve'):
            g.check_admission(dict(self.s,host_headroom_proxy_bytes=13*g.GIB),3*g.GIB)
        with self.assertRaisesRegex(RuntimeError,'normal'):
            g.check_admission(dict(self.s,pressure_level=2),100)
        with self.assertRaisesRegex(RuntimeError,'Missing'):
            g.check_admission(self.s,0)

    def test_fail_closed_without_counters(self):
        with patch.object(g,'_output',side_effect=PermissionError):
            with self.assertRaisesRegex(RuntimeError,'Permission denied'):
                g.require_admission(100)
        self.assertEqual(g._swap('total = 2G used = 1024.5M free = 1G'),int(1024.5*1024**2))
        with self.assertRaises(ValueError):
            g._swap('permission denied')
        fixture='(page size of 16384 bytes)\nAnonymous pages: 3.\nPages wired down: 2.\nPages occupied by compressor: 4.\nFile-backed pages: 20.\nPages stored in compressor: 16.'
        self.assertEqual(g._vm_used(fixture),9*16384)

    def test_swap_growth_stops_only_owned_worker(self):
        calls=[]
        with patch.object(g,'host_sample',return_value=dict(self.s,swap_used_bytes=210)), \
             patch.object(g,'_rss',return_value=5*g.GIB):
            with g.Watch(self.s,lambda:12,lambda:calls.append('stop'),interval=30) as w:
                pass
        self.assertEqual(calls,['stop'])
        self.assertEqual(w.max_swap_growth_bytes,10)
        self.assertEqual(w.peak_worker_rss_bytes,5*g.GIB)
        self.assertIn('swap',w.reason)

    def test_permission_device_and_semantics_separate(self):
        self.assertEqual(h.classify(RuntimeError('generic'),['missing_metal_device']),'device_unavailable')
        self.assertEqual(h.classify(RuntimeError('inference timed out')),'timeout')
        self.assertEqual(h.classify(RuntimeError('cannot verify host memory, pressure and swap counters')),'counters_unavailable')

    def test_percentiles(self):
        self.assertIsNone(h.percentile([],.95))
        self.assertEqual(h.percentile([20,10,30],.95),30)


if __name__ == '__main__':
    unittest.main()
