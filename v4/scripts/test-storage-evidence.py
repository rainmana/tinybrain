"""Exercise the Linux assembly checks with the storage reports from the native job."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

from storage_evidence import check_storage
from upgrade_packages import digest


class StorageEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = package.parent
        cls.checksum = digest(package)
        with zipfile.ZipFile(package) as archive:
            cls.build = json.loads(archive.read('build.json'))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.slow = json.loads((self.base / 'slow-storage.json').read_bytes())
        self.original = json.loads((self.base / 'original-publication.json').read_bytes())
        self.search = json.loads((self.base / 'search-benchmark.json').read_bytes())

    def verify(self, **overrides):
        for name, data in [('original-publication', self.original), ('slow-storage', self.slow),
                           ('search-benchmark', self.search)]:
            (self.directory / f'{name}.json').write_text(json.dumps(data))
        inputs = dict(target=self.build['target'], version=self.build['version'],
                      binary_hash=self.build['binary_sha256'], zip_hash=self.checksum)
        check_storage(self.directory, **(inputs | overrides))

    def test_package_and_script_identity(self):
        self.verify()
        for key, value in (('target', 'different-target'), ('version', 'wrong-version'),
                           ('binary_hash', '0' * 64), ('zip_hash', '0' * 64)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(**{key: value})
        for report in (self.original, self.slow, self.search):
            report['sst_compression'] = 'none'
            with self.assertRaises(ValueError):
                self.verify()
            report['sst_compression'] = 'zstd'
            original = report['scripts_sha256']
            report['scripts_sha256'] = {}
            with self.assertRaises(ValueError):
                self.verify()
            report['scripts_sha256'] = original

    def test_both_atomic_outcomes_are_valid_in_either_directory(self):
        for trial in self.slow['trials']:
            for visible in (True, False):
                trial.update(before_retry=8 if visible else 4, pending_visible=visible, retry_created=not visible)
                self.verify()
            for field, value in (('before_retry', 6), ('retry_created', False),
                                 ('search_verified', False), ('restored_originals', 8)):
                original = trial[field]
                trial[field] = value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    self.verify()
                trial[field] = original

    def test_requires_delays_and_both_interruptions(self):
        self.slow['writes'][0]['delayed_syncs'] = 0
        with self.assertRaises(ValueError):
            self.verify()
        self.slow['writes'][0]['delayed_syncs'] = 1
        self.slow['trials'].pop()
        with self.assertRaises(ValueError):
            self.verify()

    def test_complete_publication_matrix(self):
        trials = self.original['trials']
        trial = trials.pop()
        with self.assertRaises(ValueError):
            self.verify()
        trials.append(trials[0])
        with self.assertRaises(ValueError):
            self.verify()
        trials[-1] = trial
        stream = self.original['large_stream']
        stream['peak_child_rss_kib'] = stream['bytes'] // 1024
        with self.assertRaises(ValueError):
            self.verify()

    def test_publication_requires_consistent_retry_and_restore(self):
        trial = next(t for t in self.original['trials'] if t['boundary'] == 'wal-sync')
        for visible in (True, False):
            trial.update(before_retry='committed' if visible else 'orphan',
                         retry_created=not visible, backup_refused=not visible)
            self.verify()
        for field, value in (('before_retry', 'clean'), ('retry_created', False), ('backup_refused', False),
                             ('retry_without_staging', False), ('replay_without_staging', False),
                             ('conflicts_refused', False), ('restored_acquisitions', 1), ('verified_blobs', 2)):
            original = trial[field]
            trial[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify()
            trial[field] = original

    def test_backup_inventory_and_headroom(self):
        storage = self.search['backup_storage']
        for field in ('remaining_files', 'remaining_manifest_bytes', 'manifest_bytes',
                      'payload_bytes', 'total_bytes'):
            storage[field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify()
            storage[field] -= 1
        self.search.update(backup_storage={'total_bytes': 1}, restored_files=1)
        with self.assertRaises(ValueError):
            self.verify()

    def test_searches_must_pair_and_match_the_restored_corpus(self):
        searches = self.search['searches']
        for record, field, value in ((self.search, 'corpus', 'identifiers'),
                                     (self.search, 'restored_corpus_sha256', '0' * 64),
                                     (self.search, 'restored_files_unchanged', False),
                                     (searches, 'indices', list(range(100))),
                                     (searches['fresh_request'], 'p95_ns', 0),
                                     (searches['reused_request'], 'samples_ns', [])):
            original = record[field]
            record[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify()
            record[field] = original
        # Keep percentiles internally consistent while breaking the paired measurements.
        total = searches['fresh_through_reply']
        total['samples_ns'][0] += 1
        for p in (50, 95, 99):
            total[f'p{p}_ns'] = sorted(total['samples_ns'])[p - 1]
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path, help='native ZIP alongside storage reports')
    args, flags = parser.parse_known_args()
    package = args.package
    unittest.main(argv=[sys.argv[0], *flags])
