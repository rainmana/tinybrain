"""Deterministic checks for the ingestion rehearsal's timing and table counts."""
import base64
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

rehearsal = runpy.run_path(str(Path(__file__).with_name('rehearse-ingestion.py')))


class IngestionTests(unittest.TestCase):
    def test_slow_reply_does_not_bank_time_for_later_batches(self):
        now = 0
        sent = []

        def wait(seconds):
            nonlocal now
            now += round(seconds * 1_000_000_000)

        def request(method, params, timeout):
            sent.append(now)
            if len(sent) == 1:
                wait(5)
            rows = []
            for item in params['arguments']['observations']:
                data = base64.b64decode(item['content_base64'], validate=True)
                rows.append(dict(engagement_id='test', observation_id=item['id'], source=item['source'],
                                 bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), created=True))
            return {'result': {'structuredContent': dict(engagement_id='test', observations=rows)}}

        with patch('time.monotonic_ns', lambda: now), patch('time.sleep', wait):
            result = rehearsal['write_interval'](request, 'test', 0, 5, 2, 2, hashlib.sha256())
        # Two full batches and a half batch. The second request is already
        # due when the first returns. The third must still wait half a second.
        self.assertEqual(sent, [1_000_000_000, 6_000_000_000, 6_500_000_000])
        self.assertEqual(result['elapsed_ns'], sent[-1])
        self.assertEqual(result['max_ns'], 5_000_000_000)

    def test_inventory_counts_physical_tables_once(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            engine = root / 'engagement'
            (engine / 'manifest').mkdir(parents=True)
            (engine / 'compacted').mkdir()
            for i in (9, 10):
                (engine / 'manifest' / f'{i}.manifest').write_bytes(bytes([i]))
            for name, length in [('a.sst', 3), ('b.sst', 5)]:
                (engine / 'compacted' / name).write_bytes(bytes(length))
            usage = dict(components=dict(compacted=dict(files=2, bytes=8)))
            previous = {'b.sst': 5, 'old.sst': 11}

            def decode(command, stdin, timeout):
                self.assertEqual(stdin.read(), bytes([10]))
                return b'["b.sst", "b.sst"]'

            with patch('subprocess.check_output', decode):
                result, _ = rehearsal['inventory']('probe', root, usage, previous)
            self.assertEqual(result, dict(active=dict(files=1, bytes=5), outside_latest=dict(files=1, bytes=3),
                                          added=dict(files=1, bytes=3), disappeared=dict(files=1, bytes=11)))
            with patch('subprocess.check_output', return_value=b'["missing.sst"]'):
                with self.assertRaisesRegex(AssertionError, 'missing active table'):
                    rehearsal['inventory']('probe', root, usage, previous)


if __name__ == '__main__':
    unittest.main()
