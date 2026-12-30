"""Check paired search timings and the restored corpus verification."""
import base64
from contextlib import contextmanager
import hashlib
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

bench = runpy.run_path(str(Path(__file__).with_name('benchmark-search.py')))


class SearchTests(unittest.TestCase):
    def test_nearest_rank_only_for_at_least_a_hundred_samples(self):
        samples = list(range(100, 0, -1))
        self.assertEqual(bench['summary'](samples[:-1]), dict(count=99, samples_ns=samples[:-1]))
        self.assertEqual(bench['summary'](samples),
                         dict(count=100, samples_ns=samples, p50_ns=50, p95_ns=95, p99_ns=99))

    def test_startup_warmup_and_shutdown_are_outside_request_samples(self):
        now = launches = 0
        calls = []

        @contextmanager
        def client(binary, restored, env):
            nonlocal now, launches
            now += 10
            instance = launches
            launches += 1

            def request(method, params, timeout):
                nonlocal now
                self.assertEqual((method, params['name']), ('tools/call', 'search_observations'))
                index = int(params['arguments']['query'].removeprefix('quartz'))
                now += 50 if not calls else 2 if instance else 1
                calls.append((instance, index))
                row = dict(key=bench['sample'](index)[0], source='fieldbook')
                return dict(result=dict(structuredContent=dict(hits=[row])))

            yield request
            now += 100  # Process exit is outside even the launch-through-reply time.

        compare = bench['compare']
        with patch.dict(compare.__globals__, mcp_client=client), patch('time.perf_counter_ns', lambda: now):
            result = compare(None, None, 10, 3)
        self.assertEqual(result['indices'], [0, 4, 9])
        self.assertEqual(calls, [(0, 0), (1, 0), (0, 0), (0, 4), (2, 4), (3, 9), (0, 9)])
        for key, expected in [('fresh_before_request', 10), ('fresh_request', 2),
                              ('fresh_through_reply', 12), ('reused_request', 1)]:
            self.assertEqual(result[key], {'count': 3, 'samples_ns': [expected] * 3})

    def test_both_readers_agreeing_on_the_wrong_result_cannot_pass(self):
        key, token, _ = bench['sample'](0)
        hit = dict(key=key, source='fieldbook')
        for hits in ([], [hit, hit], [dict(hit, source='wrong')], [dict(hit, key='wrong')]):
            def request(method, params, timeout):
                return dict(result=dict(structuredContent=dict(hits=hits)))
            with self.subTest(hits=hits), self.assertRaises(AssertionError):
                bench['search'](request, key, token)

    def test_partial_last_batch_and_self_consistent_substitution(self):
        expected = {}
        for i in range(33):
            key, _, body = bench['sample'](i)
            expected[key] = body
        items = expected.copy()

        def request(method, params, timeout):
            rows = []
            for key in params['arguments']['ids']:
                body = items[key]
                rows.append(dict(engagement_id='test', observation_id=key, source='fieldbook',
                                 content_base64=base64.b64encode(body).decode(), bytes=len(body),
                                 sha256=hashlib.sha256(body).hexdigest()))
            return dict(result=dict(structuredContent=dict(engagement_id='test', observations=rows)))

        self.assertEqual(bench['verify_originals'](request, 'test', 33),
                         hashlib.sha256(b''.join(expected.values())).hexdigest())
        items[bench['sample'](32)[0]] = bench['sample'](0)[2]
        with self.assertRaises(AssertionError):
            bench['verify_originals'](request, 'test', 33)


if __name__ == '__main__':
    unittest.main()
