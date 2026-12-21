"""Exercise the annual feed helper without contacting NIST or using publisher data."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('feed', Path(__file__).with_name('nvd-feed.py'))
feed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feed)

STEM = 'nvdcve-2.0-2002'
DATA = b'{"synthetic":true}\n'
GZIP = gzip.compress(DATA, mtime=0)
DIGEST = hashlib.sha256(DATA).hexdigest()
META = (f'lastModifiedDate:2024-07-19T04:04:10-04:00\r\nsize:{len(DATA)}\r\n'
        f'zipSize:256\r\ngzSize:{len(GZIP)}\r\nsha256:{DIGEST.upper()}\r\n').encode()


class FeedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.meta = self.root / (STEM + '.meta')
        self.archive = self.root / (STEM + '.json.gz')
        self.raw = self.root / (STEM + '.json')
        network = patch.object(feed, 'build_opener', side_effect=AssertionError('unexpected network'))
        self.addCleanup(network.stop)
        self.opener = network.start()

    def cli(self, *args, success=True):
        output = io.StringIO()
        with patch.object(sys, 'argv', ['nvd-feed.py', str(self.root), *args]), redirect_stdout(output):
            self.assertEqual(feed.main(), 0 if success else 1)
        result = json.loads(output.getvalue())
        self.assertIs(result['complete'], success)
        return result

    def test_offline_expand_then_verify_without_archive(self):
        self.meta.write_bytes(META)
        self.archive.write_bytes(GZIP)
        with patch.object(feed, 'CHUNK', 3):
            result = self.cli('--year', '2002')
        self.assertEqual(self.raw.read_bytes(), DATA)
        self.assertEqual(self.archive.read_bytes(), GZIP)
        self.assertEqual(result['feeds'][0]['sha256'], DIGEST)
        self.assertEqual(result['feeds'][0]['meta_sha256'], hashlib.sha256(META).hexdigest())
        self.assertEqual(result['downloaded'], 0)
        self.assertIsNone(result['records'])
        self.archive.unlink()
        self.assertEqual(self.cli('--year', '2002'), result)
        self.raw.write_bytes(b'x' * len(DATA))
        self.cli('--year', '2002', success=False)
        self.assertEqual(self.raw.read_bytes(), b'x' * len(DATA))

    def test_bad_meta(self):
        for bad in (b'', META + b'\r\n', META + b'size:1', META.replace(b'07-19', b'02-31'),
                    META.replace(b'04:00', b'04:61'), META.replace(b'gzSize', b'unknown'),
                    META.replace(b'size:', b'size:-'), META.replace(b'zipSize:256', b'zipSize:0'),
                    META.replace(b'\r\nsize:', b'\r\nsize:9999999999'),
                    META.replace(b'sha256:', b'sha256:x'), b'x' * (feed.MAX_META + 1)):
            with self.subTest(data=bad[:80]), self.assertRaises(ValueError):
                feed.parse_meta(bad)

    def test_malformed_gzip_size_and_digest_leave_no_json(self):
        for meta, archive in (
            (META, GZIP[:-1]), (META, b'x' * len(GZIP)), (META, GZIP[:-1] + b'X'),
            (META.replace(DIGEST.upper().encode(), b'0' * 64), GZIP),
            (META.replace(f'size:{len(DATA)}'.encode(), b'size:1'), GZIP),
            (META.replace(f'size:{len(DATA)}'.encode(), b'size:1000'), GZIP),
        ):
            self.meta.write_bytes(meta)
            self.archive.write_bytes(archive)
            self.cli('--year', '2002', success=False)
            self.assertEqual(set(self.root.iterdir()), {self.archive, self.meta})

    def test_no_clobber_even_after_staging(self):
        with self.assertRaises(FileExistsError), feed.publish(self.raw) as output:
            output.write(DATA)
            self.raw.write_bytes(b'concurrent')
        self.assertEqual(self.raw.read_bytes(), b'concurrent')

    def test_unsafe_files_and_ambiguous_arguments(self):
        self.meta.mkdir()
        self.cli('--year', '2002', success=False)
        for args in (['--year', '2001'], ['--all', '--year', '2002'], ['--year', '2002', '--f'],
                     ['--all', '--binary', 'tinybrain'], ['--all', '--data-dir', 'book'],
                     ['--all', '--data-dir', str(self.root), '--binary', 'tinybrain']):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.cli(*args)

    def test_fetch_new_resume_and_refuse_new_edition(self):
        def response(data):
            stream = io.BytesIO(data)
            stream.status = 200
            return stream

        self.opener.side_effect = None
        get = self.opener.return_value.open
        get.side_effect = [response(x) for x in
                           (META, GZIP, META, META.replace(DIGEST.upper().encode(), b'a' * 64))]
        self.assertEqual(self.cli('--year', '2002', '--fetch')['downloaded'], 1)
        self.assertEqual(self.cli('--year', '2002', '--fetch')['downloaded'], 0)
        result = self.cli('--year', '2002', '--fetch', success=False)
        self.assertIn('fresh directory', result['error'])
        self.assertEqual(self.meta.read_bytes(), META)
        self.assertEqual(self.raw.read_bytes(), DATA)
        self.assertFalse(self.archive.exists())
        self.assertEqual([c.args[0] for c in get.call_args_list],
                         ['https://nvd.nist.gov/feeds/json/cve/2.0/' + STEM + suffix
                          for suffix in ('.meta', '.json.gz', '.meta', '.meta')])
        self.assertTrue(all(isinstance(c.args[0], feed.NoRedirect) for c in self.opener.call_args_list))
        with self.assertRaises(ValueError):
            feed.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://example.invalid/')

    def test_failed_download_and_offline_missing_file(self):
        with patch.object(feed, 'download', side_effect=[io.BytesIO(META), io.BytesIO(GZIP[:-1])]):
            self.cli('--year', '2002', '--fetch', success=False)
        self.assertEqual(list(self.root.iterdir()), [])
        self.cli('--year', '2002', success=False)
        self.meta.write_bytes(META)
        self.cli('--year', '2002', success=False)

    def test_all_years_and_partial_failure(self):
        current = datetime.now(timezone.utc).year
        with patch.object(feed, 'verify', return_value={'downloaded': False}) as verify:
            result = self.cli('--all')
        self.assertEqual([c.args[1] for c in verify.call_args_list], list(range(2002, current + 1)))
        self.assertEqual(result['verified'], current - 2001)
        self.meta.write_bytes(META)
        self.raw.write_bytes(DATA)
        result = self.cli('--year', '2003', '--year', '2002', success=False)
        self.assertEqual((result['verified'], result['failed_year']), (1, 2003))

    def test_import_validates_receipt_and_reuses_stable_id(self):
        self.meta.write_bytes(META)
        self.raw.write_bytes(DATA)
        args = ('--year', '2002', '--binary', 'tinybrain', '--data-dir', 'book')
        key = 'nvd-2002-' + DIGEST
        snapshot = dict(snapshot_id=key, sha256=DIGEST, count=4)
        valid = dict(snapshot=snapshot, created=False, complete=True)
        with patch.object(feed.subprocess, 'run') as run:
            run.side_effect = subprocess.CalledProcessError(1, 'tinybrain')
            self.assertEqual(self.cli(*args, success=False)['imported'], 0)
            run.side_effect = None
            for bad in (dict(valid, complete=False), dict(valid, snapshot=dict(snapshot, sha256='bad')),
                        dict(valid, snapshot=dict(snapshot, snapshot_id='other')),
                        dict(valid, snapshot=dict(snapshot, count=True))):
                run.return_value.stdout = json.dumps(bad)
                self.assertEqual(self.cli(*args, success=False)['imported'], 0)
            run.return_value.stdout = json.dumps(valid)
            result = self.cli(*args)
            self.assertEqual((result['verified'], result['imported'], result['records']), (1, 1, 4))
            self.assertFalse(result['feeds'][0]['created'])
            self.assertEqual(run.call_args.args[0][1:], [
                '--data-dir', Path('book'), 'datasets', 'import-nvd', key,
                '--file', str(self.raw), '--source', feed.BASE + self.archive.name, '--sha256', DIGEST])


if __name__ == '__main__':
    unittest.main()
