"""Check milestone writes, restored samples and table turnover on tiny fixtures."""
import argparse
import base64
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

capacity = runpy.run_path(str(Path(__file__).with_name('benchmark-capacity.py')))
search = capacity['search']
validate = runpy.run_path(str(Path(__file__).with_name('check-capacity.py')))['validate']
tracing = runpy.run_path(str(Path(__file__).with_name('trace-compactions.py')))
sizes = runpy.run_path(str(Path(__file__).with_name('benchmark-table-sizes.py')))
STUDY = Path(__file__).resolve().parents[1] / 'evidence/storage/4.0.0-beta.9.dev.2'
bin_dir = None


def receipt(key, body):
    return dict(engagement_id='test', observation_id=key, source='fieldbook', bytes=len(body),
                sha256=hashlib.sha256(body).hexdigest())


class CapacityTests(unittest.TestCase):
    def test_table_study_rotates_all_writers_and_checks_each_restore(self):
        validate_study = sizes['validate']
        for workload, seed in [('identifiers', 'table-seed-identifiers'), ('large', 'capacity-100000')]:
            data = json.loads((STUDY / f'table-sizes-{workload}.json').read_bytes())
            log = (STUDY / f'{seed}.jsonl').read_bytes()
            self.assertEqual(data['seed_log_sha256'], hashlib.sha256(log).hexdigest())
            self.assertEqual(data['seed_records'], json.loads(log.splitlines()[-1])['records'])
            self.assertEqual(data['corpus'], json.loads(log.splitlines()[0])['corpus'])
            validate_study(data)
            order = [t['writer'] for t in data['trials']]
            for i in range(3):
                self.assertCountEqual(order[i::3], [512, 256, 128])
                self.assertCountEqual(order[3*i:3*i+3], [512, 256, 128])
        trial = data['trials'][-1]
        backup = trial['snapshot']['backup_storage']
        digests = data['writers_sha256']
        for obj, field, value in [
                (data, 'trials', data['trials'][:-1]), (digests, '256', digests['512']),
                (trial, 'writer', 512), (trial, 'added_sha256', '0' * 64),
                (trial, 'elapsed_ns', trial['store_elapsed_ns']), (trial, 'writer_user_seconds', float('nan')),
                (backup, 'remaining_files', 0), (trial['snapshot'], 'restored_files_unchanged', False),
                (trial['jobs'], 'observed_failed', 1)]:
            with self.subTest(field=field), patch.dict(obj, {field: value}), self.assertRaises(ValueError):
                validate_study(data)

    def test_growth_and_compaction_history_match_the_same_table_writer(self):
        study = json.loads((STUDY / 'table-sizes-large.json').read_bytes())
        for size in ('128', '512'):
            raw = (STUDY / f'table-growth-{size}.jsonl').read_bytes()
            jobs = json.loads((STUDY / f'table-jobs-{size}.json').read_bytes())
            rows = [json.loads(line) for line in raw.splitlines()]
            validate(rows)
            self.assertEqual(rows[0]['binary_sha256'], study['writers_sha256'][size])
            self.assertEqual(jobs['capacity_sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(jobs['probe_sha256'], study['jobs_probe_sha256'])
            self.assertTrue(jobs['contiguous_from_start'])
            self.assertFalse(jobs['missed_milestones'])
            for stop, snapshot in zip(jobs['milestones'], rows[2:-1:2], strict=True):
                inventory = snapshot['backup_storage']['components']['compactions']
                self.assertEqual(stop['observations'], snapshot['records'])
                self.assertEqual((stop['records'], stop['bytes']), (inventory['files'], inventory['bytes']))

    def test_sample_indices_span_the_notebook_without_repetition(self):
        indices = capacity['indices']
        self.assertEqual(indices(100_000, 100), [i * 99_999 // 99 for i in range(100)])
        self.assertEqual(indices(10, 1), [0])
        self.assertEqual(indices(3, 3), [0, 1, 2])
        self.assertEqual(indices(3, 100), [0, 1, 2])
        self.assertEqual(indices(1, 100), [0])

    def test_next_milestone_continues_ids_and_hash_across_partial_batches(self):
        sent = []

        def write(method, params, timeout):
            self.assertEqual(params['name'], 'store_observations')
            items = params['arguments']['observations']
            sent.append(len(items))
            rows = []
            for item in items:
                key = item['id']
                body = base64.b64decode(item['content_base64'], validate=True)
                rows.append(dict(receipt(key, body), created=True))
            return {'result': {'structuredContent': dict(engagement_id='test', observations=rows)}}

        corpus = hashlib.sha256()
        for first, count in [(0, 3), (3, 36)]:
            result = search['populate'](write, 'test', count, 32, 'padded', first=first, corpus=corpus)
            expected = hashlib.sha256(b''.join(search['sample'](i)[2] for i in range(count))).hexdigest()
            self.assertEqual(result['corpus_sha256'], expected)
            self.assertEqual(corpus.hexdigest(), expected)
        self.assertEqual(sent, [3, 32, 1])

    def test_duplicate_write_is_not_a_new_record(self):
        def duplicate(method, params, timeout):
            key, _, body = search['sample'](3)
            rows = [dict(receipt(key, body), created=False)]
            return {'result': {'structuredContent': dict(engagement_id='test', observations=rows)}}

        prefix = hashlib.sha256(b''.join(search['sample'](i)[2] for i in range(3)))
        with self.assertRaises(AssertionError):
            search['populate'](duplicate, 'test', 4, 32, 'padded', first=3, corpus=prefix)

    def test_sparse_reads_check_exact_bytes_even_with_consistent_wrong_digest(self):
        selected = list(range(0, 65, 2))
        expected = {key: body for key, _, body in map(search['sample'], selected)}
        stored = expected.copy()
        requested = []

        def read(method, params, timeout):
            self.assertEqual(params['name'], 'read_artifacts')
            keys = params['arguments']['ids']
            requested.append(keys)
            rows = [dict(receipt(k, stored[k]), content_base64=base64.b64encode(stored[k]).decode()) for k in keys]
            return {'result': {'structuredContent': dict(engagement_id='test', observations=rows)}}

        actual = search['verify_originals'](read, 'test', 65, 'padded', indices=selected)
        self.assertEqual(requested, [list(expected)[:32], list(expected)[32:]])
        self.assertEqual(actual, hashlib.sha256(b''.join(expected.values())).hexdigest())
        stored[search['sample'](64)[0]] = search['sample'](0)[2]
        with self.assertRaises(AssertionError):
            search['verify_originals'](read, 'test', 65, 'padded', indices=selected)

    @unittest.skipUnless(sys.platform == 'linux', 'Linux benchmark')
    def test_failed_verification_brings_source_back_and_stops_the_report(self):
        exercise = capacity['exercise']
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            live, offline = root / 'live', root / 'offline'
            live.mkdir()
            (live / 'original').write_bytes(b'preserved')
            args = SimpleNamespace(output=root, binary='candidate', milestones=[1, 2], samples=1,
                                   corpus='padded', sst_compression='zstd', after_idle_seconds=0)
            events = []

            def command(binary, *argv):
                if argv[0] == '--data-dir':
                    self.assertEqual(argv[1:3], (live, 'backup'))
                    return dict(engagement_id='test'), 1
                self.assertEqual(argv[0], 'verify-backup')
                self.assertFalse(live.exists())
                self.assertEqual((offline / 'original').read_bytes(), b'preserved')
                raise OSError('failed to verify')

            stubs = dict(inputs=lambda args: {}, timed_command=command,
                         run=lambda *a: f"tinybrain {capacity['VERSION']}".encode(),
                         read=lambda *a: dict(engagement_id='test'),
                         mcp_client=lambda *a, **kw: nullcontext(),
                         search=dict(host_info=lambda: {}, populate=lambda *a, **kw: dict(corpus_sha256='test')))
            with patch.dict(exercise.__globals__, stubs), patch('builtins.print'), \
                    self.assertRaisesRegex(OSError, 'failed to verify'):
                exercise(args, events.append)
            self.assertEqual((live / 'original').read_bytes(), b'preserved')
            self.assertFalse(offline.exists())
            self.assertEqual([row['event'] for row in events], ['start', 'written'])

    def test_trace_retains_earlier_records_separately_from_a_closed_snapshot(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive, snapshots = root / 'archive', {}
            archive.mkdir()
            directory = root / 'live/engagement/compactions'
            directory.mkdir(parents=True)
            one = directory / '00000000000000000001.compactions'
            one.write_bytes(b'first')
            tracing['collect'](root, archive, snapshots)
            self.assertFalse(one.samefile(archive / one.name))
            one.unlink()
            two = directory / '00000000000000000002.compactions'
            two.write_bytes(b'second')
            (root / 'live').rename(root / 'offline')
            (root / 'results.jsonl').write_text(json.dumps(dict(event='written', records=35)) + '\n')
            collect = tracing['collect']
            with patch.dict(collect.__globals__, closed_milestone=unittest.mock.Mock(side_effect=[2, 35])):
                collect(root, archive, snapshots)
            self.assertEqual(snapshots, {})
            collect(root, archive, snapshots)
            self.assertEqual(snapshots, {35: [two.name]})
            self.assertEqual((archive / one.name).read_bytes(), b'first')
            self.assertEqual((archive / two.name).read_bytes(), b'second')

    def test_inventory_and_turnover_must_balance_in_files_and_bytes(self):
        validate = capacity['validate_tables']
        groups = dict(active=dict(files=2, bytes=13), checkpoint_only=dict(files=1, bytes=5),
                      other=dict(files=1, bytes=7), checkpoints=2, checkpoint_manifests=2)
        storage = dict(components=dict(compacted=dict(files=4, bytes=25)))
        previous = dict(components=dict(compacted=dict(files=5, bytes=32)))
        validate(groups, storage, None)
        tables = dict(groups, added=dict(files=2, bytes=10), disappeared=dict(files=3, bytes=17))
        validate(tables, storage, previous)
        for group in ('active', 'checkpoint_only', 'other', 'added', 'disappeared'):
            for field in ('files', 'bytes'):
                with self.subTest(group=group, field=field), self.assertRaises(AssertionError):
                    changed = {**tables[group], field: tables[group][field] + 1}
                    validate({**tables, group: changed}, storage, previous)


class NativeCapacityTests(unittest.TestCase):
    def test_restored_milestones_and_compaction_metadata(self):
        if bin_dir is None:
            self.skipTest('supply --bin-dir for the Linux executable and probes')
        binary = bin_dir / 'tinybrain'
        probe = bin_dir / 'examples/active_tables'
        jobs = bin_dir / 'examples/compaction_jobs'
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / 'test/growth'
            args = [binary, '--table-probe', probe, '--milestones', '2', '35',
                    '--samples', '3', '--after-idle-seconds', '1']
            trace = tracing['trace'](jobs, output.parent, args, interval=0.05)
            source = (output / 'results.jsonl').read_bytes()
            self.assertEqual(trace['capacity_sha256'], hashlib.sha256(source).hexdigest())
            sampled = [s['observations'] for s in trace['milestones']]
            self.assertEqual(sorted(sampled + trace['missed_milestones']), [2, 35, 291])
            rows = [json.loads(line) for line in source.splitlines()]
            inputs = capacity['inputs'](SimpleNamespace(binary=binary, table_probe=probe))
            validate(rows, inputs)
            self.assertEqual([s['originals_checked'] for s in rows[2:-1:2]], [2, 35, 3])
            self.assertEqual(rows[-1]['records'], 291)
            with self.assertRaises(ValueError):
                validate(rows[:-1], inputs)
            with self.assertRaises(ValueError):
                validate(rows, dict(inputs, binary_sha256='0' * 64))
            for row, field, value in [(rows[1], 'corpus_sha256', '0' * 64), (rows[4], 'originals_checked', 3),
                                      (rows[4], 'checked_sha256', '0' * 64), (rows[5], 'start_ns', 0),
                                      (rows[4], 'read_ns', rows[4]['elapsed_ns']),
                                      (rows[6]['backup_storage'], 'remaining_files', 50000)]:
                with self.subTest(field=field), patch.dict(row, {field: value}), self.assertRaises(ValueError):
                    validate(rows, inputs)
            with patch.dict(rows[4], duplicate_tables=0, duplicate_bytes=1), self.assertRaises(ValueError):
                validate(rows, inputs)
            tables = rows[4]['tables']
            for k in ('files', 'bytes'):
                with self.subTest(field=k), patch.dict(tables['added']), patch.dict(tables['disappeared']):
                    for group in ('added', 'disappeared'):
                        tables[group][k] += 1_000_000_000
                    with self.assertRaises(ValueError):
                        validate(rows, inputs)
            # This closed disposable notebook must still match the last restore.
            directory = output / 'live/engagement/compactions'
            result = json.loads(subprocess.check_output([jobs, directory], timeout=30))
            metadata = rows[-2]['backup_storage']['components']['compactions']
            self.assertEqual((result['records'], result['bytes']), (metadata['files'], metadata['bytes']))
            h = hashlib.sha256()
            for path in sorted(directory.glob('*.compactions')):
                h.update(int(path.stem).to_bytes(8, 'big'))
                h.update(hashlib.sha256(path.read_bytes()).digest())
            self.assertEqual(h.hexdigest(), result['records_sha256'])
            self.assertEqual(result['last_version'], trace['observed_history']['last_version'])
            self.assertGreaterEqual(trace['observed_history']['records'], result['records'])
            self.assertEqual(sum(result['jobs_by_distinct_running_workers'].values()), result['jobs_seen'])
            self.assertLessEqual(result['outputs_reused'], result['outputs_resumed'])
            self.assertLessEqual(result['outputs_resumed'], result['outputs_saved'])

            # Use the same binary in both positions to exercise the comparison
            # without adding any network or older package dependency to CI.
            before = capacity['file_hashes'](output)
            command = [sys.executable, Path(__file__).with_name('benchmark-sustained.py'), binary, binary,
                       '--table-probe', probe, '--jobs-probe', jobs, '--seed', output,
                       '--batches', '1', '--samples', '1', '--rounds', '2']
            report = json.loads(subprocess.check_output(command, timeout=300))
            self.assertEqual(report['seed_records'], 291)
            trials = report['trials']
            self.assertEqual([t['writer'] for t in trials], ['reference', 'candidate', 'candidate', 'reference'])
            added = hashlib.sha256(b''.join(search['sample'](i)[2] for i in range(291, 323))).hexdigest()
            for trial in trials:
                self.assertEqual(trial['added_sha256'], added)
                self.assertEqual(trial['store_requests']['count'], 1)
                self.assertTrue(trial['snapshot']['restored_files_unchanged'])
            self.assertEqual(capacity['file_hashes'](output), before)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--bin-dir', type=Path)
    args, rest = parser.parse_known_args()
    bin_dir = args.bin_dir
    unittest.main(argv=[sys.argv[0], *rest])
