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
STAMP = '2024-07-19T04:04:10-04:00'
BOOK = ('--binary', 'tinybrain', '--data-dir', 'book')
YEAR = ('--year', '2002', *BOOK)
OWNER = '11223344-5566-4789-9911-223344556677'
OTHER = '88332211-6655-4899-9988-776655443322'
EMPTY = dict(engagement_id=OWNER, revision=0, set_id=None, annual=[], modified=[])
SNAPSHOT = dict(engagement_id=OWNER, snapshot_id='nvd-2002-' + DIGEST, sha256=DIGEST, count=4, bytes=len(DATA),
                parser='tinybrain.nvd-cve.v1', source=feed.BASE + STEM + '.json.gz', edition='2024-07-19')
ANNUAL = dict(year=2002, snapshot_id=SNAPSHOT['snapshot_id'], sha256=DIGEST, count=4,
              bytes=len(DATA), edition=SNAPSHOT['edition'], last_modified=STAMP)
BASELINE = dict(engagement_id=OWNER, revision=1, set_id='1' * 64, previous_set_id=None,
                annual=[ANNUAL], modified=[])
PIN = ('pin-nvd', '--base', '0', '--expected-engagement', OWNER, '--annual', '2002=' + SNAPSHOT['snapshot_id'],
       '--annual-at', '2002=' + STAMP)
REVIEW = 'b' * 64
TOTALS = dict(added=0, removed=0, newer=0, older=0, conflicting=0, resolved=0, unchanged=4)


def page(*snapshots, after=None):
    return dict(engagement_id=OWNER, snapshots=list(snapshots), next_after=after)


def preview(base, **fields):
    result = dict(format='tinybrain.nvd-preview.v1', engagement_id=OWNER,
                  base=base['revision'], base_set_id=base['set_id'], review_id=REVIEW,
                  annual=[ANNUAL], modified=[], would_publish=True, unreconciled=None,
                  totals=TOTALS, changes=[], next_after=None)
    result.update(fields)
    return result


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
                     ['--modified'], ['--year', '2002', '--sync'], ['--all', '--check'],
                     [*YEAR, '--sync', '--check'], [*YEAR, '--check', '--rebase'],
                     [*BOOK, '--modified', '--sync', '--rebase'],
                     ['--all', '--preview'], [*BOOK, '--modified', '--preview', '--rebase'],
                     [*YEAR, '--preview', '--check'], [*YEAR, '--preview', '--sync'],
                     [*YEAR, '--preview', '--limit', '0'], [*YEAR, '--preview', '--limit', '101'],
                     [*YEAR, '--preview', '--after', 'a' * 97],
                     [*YEAR, '--preview', '--after', ''], [*YEAR, '--sync', '--after', 'cursor'],
                     [*YEAR, '--check', '--limit', '1'], [*YEAR, '--preview', '--review-id', REVIEW],
                     [*YEAR, '--sync', '--review-id', 'bad'], [*YEAR, '--sync', '--review-id', REVIEW.upper()],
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
        snapshot = SNAPSHOT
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

    def test_check_only_reads_status_and_meta(self):
        changed = META.replace(DIGEST.upper().encode(), b'a' * 64)
        with patch.object(feed, 'datasets', return_value=BASELINE) as run:
            with patch.object(feed, 'download', return_value=io.BytesIO(changed)) as remote:
                report = self.cli(*YEAR, '--check', '--fetch')
            remote.assert_called_once_with(self.meta.name)
            self.assertEqual(list(self.root.iterdir()), [])
            self.assertEqual(report['feeds'][0]['change'], 'changed')
            self.assertEqual(report['before'], report['after'])
            self.assertEqual(report['verified'], 0)
            self.meta.write_bytes(META)
            self.assertEqual(self.cli(*YEAR, '--check')['changed'], 0)
            self.assertEqual([c.args[1:] for c in run.call_args_list], [('nvd-status',)] * 2)

    def test_existing_import_can_be_pinned_without_feed_then_retried(self):
        self.meta.write_bytes(META)
        first = page(dict(engagement_id=OWNER, snapshot_id='a'), after='a')
        last = page(SNAPSHOT)
        pages = [EMPTY, first, last, dict(BASELINE, created=True), BASELINE, last, BASELINE]
        with patch.object(feed, 'datasets', side_effect=pages) as run:
            result = self.cli(*YEAR, '--sync')
            self.assertEqual(result['after'], BASELINE)
            self.assertEqual((result['imported'], result['reused'], result['records']), (0, 1, 4))
            self.assertEqual(run.call_args_list[2].args[1:], ('list', '--limit', '100', '--after', 'a'))
            self.assertEqual(run.call_args.args[1:], PIN)
            retry = self.cli(*YEAR, '--sync')
            self.assertFalse(retry['created'])
            self.assertEqual(retry['before'], retry['after'])
            self.assertEqual(run.call_count, 7)

    def test_preview_stages_then_pages_without_pinning(self):
        added = [dict(cve=f'CVE-2002-{1000+i}', change='added', before=[], after=[ANNUAL]) for i in range(4)]
        totals = dict(TOTALS, added=4, unchanged=0)
        first = preview(EMPTY, totals=totals, changes=added[:1], next_after='cursor')
        rest = preview(EMPTY, totals=totals, changes=added[1:])
        pages = [EMPTY, page(), dict(complete=True, created=True, snapshot=SNAPSHOT), first,
                 EMPTY, page(SNAPSHOT), rest]
        with patch.object(feed, 'datasets', side_effect=pages) as run, \
                patch.object(feed, 'download', side_effect=[io.BytesIO(x) for x in (META, GZIP, META)]) as get:
            report = self.cli(*YEAR, '--preview', '--fetch', '--limit', '1')
            self.assertEqual(report['mode'], 'preview')
            self.assertEqual((report['downloaded'], report['imported'], report['reused']), (1, 1, 0))
            self.assertEqual(report['preview'], first)
            self.assertEqual(report['before'], report['after'])
            self.assertFalse(report['created'])
            self.assertEqual((self.root / DIGEST / self.raw.name).read_bytes(), DATA)
            self.assertEqual(run.call_args_list[2].args[-2:], ('--expected-engagement', OWNER))
            self.assertEqual(run.call_args.args[1:], ('preview-nvd', *PIN[1:], '--limit', '1'))
            later = self.cli(*YEAR, '--preview', '--fetch', '--after', first['next_after'])
            self.assertEqual(later['preview'], rest)
            self.assertEqual((later['downloaded'], later['imported'], later['reused']), (0, 0, 1))
            self.assertEqual(get.call_count, 3)
            self.assertEqual(run.call_args.args[1:], ('preview-nvd', *PIN[1:], '--after', 'cursor'))
            self.assertNotIn('pin-nvd', [c.args[1] for c in run.call_args_list])

    def test_preview_rejects_invalid_receipts(self):
        self.meta.write_bytes(META)
        row = dict(cve='CVE-2002-1001', change='added', before=[], after=[ANNUAL])
        expected = preview(EMPTY, totals=dict(TOTALS, added=4, unchanged=0), changes=[row], next_after='cursor')
        for bad in (dict(format='other'), dict(engagement_id=OTHER), dict(base=False), dict(base_set_id=REVIEW),
                    dict(review_id='bad'), dict(would_publish=False), dict(annual=[dict(ANNUAL, year=2003)]),
                    dict(annual=[dict(ANNUAL, snapshot_id='other')]), dict(modified=[ANNUAL]),
                    dict(totals=dict(TOTALS, older=-1)), dict(unreconciled={}),
                    dict(changes=[{}]), dict(changes=[row, row]), dict(next_after='')):
            pages = [EMPTY, page(SNAPSHOT), dict(expected, **bad), EMPTY]
            with self.subTest(bad=bad), patch.object(feed, 'datasets', side_effect=pages) as run:
                report = self.cli(*YEAR, '--preview', success=False)
                self.assertNotIn('preview', report)
                self.assertEqual(report['after'], EMPTY)
                self.assertEqual([c.args[1] for c in run.call_args_list],
                                 ['nvd-status', 'list', 'preview-nvd', 'nvd-status'])

    def test_guarded_pin_accepts_concurrent_match_and_checks_echo(self):
        self.meta.write_bytes(META)
        for created in (True, False):
            pages = [EMPTY, page(SNAPSHOT), dict(BASELINE, created=created, review_id=REVIEW)]
            with patch.object(feed, 'datasets', side_effect=pages) as run:
                report = self.cli(*YEAR, '--sync', '--review-id', REVIEW)
                self.assertEqual(run.call_args.args[1:], (*PIN, '--review-id', REVIEW))
                self.assertEqual(report['after'], BASELINE)
                self.assertEqual(report['review_id'], REVIEW)
                self.assertIs(report['created'], created)
        for reply in (dict(BASELINE, created=True), dict(BASELINE, created=True, review_id='c' * 64)):
            with patch.object(feed, 'datasets', side_effect=[EMPTY, page(SNAPSHOT), reply, BASELINE]):
                report = self.cli(*YEAR, '--sync', '--review-id', REVIEW, success=False)
                self.assertNotIn('review_id', report)
                self.assertEqual(report['after'], BASELINE)

    def test_unchanged_sync_still_checks_review_id_at_current_head(self):
        self.meta.write_bytes(META)
        pages = [BASELINE, page(SNAPSHOT), preview(BASELINE, would_publish=False),
                 BASELINE, page(SNAPSHOT), dict(BASELINE, created=False, review_id=REVIEW),
                 BASELINE, page(SNAPSHOT), subprocess.CalledProcessError(1, 'tinybrain'), BASELINE]
        with patch.object(feed, 'datasets', side_effect=pages) as run:
            review = self.cli(*YEAR, '--preview')['preview']
            self.assertFalse(review['would_publish'])
            flags = ('pin-nvd', '--base', '1', '--expected-engagement', OWNER, '--base-set-id',
                     BASELINE['set_id'], *PIN[5:], '--review-id')
            report = self.cli(*YEAR, '--sync', '--review-id', review['review_id'])
            self.assertEqual(run.call_args.args[1:], (*flags, REVIEW))
            self.assertFalse(report['created'])
            self.assertEqual(report['review_id'], REVIEW)
            self.assertEqual(report['after'], BASELINE)
            stale = self.cli(*YEAR, '--sync', '--review-id', 'd' * 64, success=False)
            self.assertEqual(run.call_args_list[-2].args[1:], (*flags, 'd' * 64))
            self.assertEqual(stale['after'], BASELINE)
            self.assertNotIn('review_id', stale)

    def test_manual_annual_acquisition_matches_preview_and_sync(self):
        self.meta.write_bytes(META)
        for entry in (dict(ANNUAL, snapshot_id='manual'), dict(ANNUAL, last_modified='2024-07-19T08:04:10Z')):
            old = dict(BASELINE, annual=[entry])
            new = dict(BASELINE, revision=2, set_id='2' * 64, previous_set_id=old['set_id'])
            calls = [old, page(SNAPSHOT), preview(old), old, page(SNAPSHOT), dict(new, created=True)]
            with patch.object(feed, 'datasets', side_effect=calls):
                report = self.cli(*YEAR, '--preview')
                self.assertEqual(report['changed'], 1)
                self.assertEqual(report['preview']['annual'], self.cli(*YEAR, '--sync')['after']['annual'])

    def test_concurrent_pin_must_match_expected_set(self):
        self.meta.write_bytes(META)
        pages = [EMPTY, page(SNAPSHOT)]
        other = dict(BASELINE, annual=[dict(ANNUAL, snapshot_id='different')])
        with patch.object(feed, 'datasets', side_effect=[*pages, dict(other, created=False), other]):
            report = self.cli(*YEAR, '--sync', success=False)
            self.assertEqual(report['after'], other)
        with patch.object(feed, 'datasets', side_effect=[*pages, dict(BASELINE, created=False)]):
            report = self.cli(*YEAR, '--sync')
            self.assertEqual(report['after'], BASELINE)
            self.assertFalse(report['created'])

    def test_sync_rejects_wrong_canonical_source_or_hash(self):
        self.meta.write_bytes(META)
        for bad in (dict(SNAPSHOT, source='other'), dict(SNAPSHOT, sha256='0' * 64),
                    dict(SNAPSHOT, parser='tinybrain.catalog.v1'), dict(SNAPSHOT, bytes=1)):
            with patch.object(feed, 'datasets', side_effect=[EMPTY, page(bad), EMPTY]) as run:
                self.assertIn('does not match', self.cli(*YEAR, '--sync', success=False)['error'])
                self.assertEqual([c.args[1] for c in run.call_args_list], ['nvd-status', 'list', 'nvd-status'])

    def test_status_requires_engagement_and_matching_revision_identity(self):
        for state in (dict(EMPTY, engagement_id=None), dict(EMPTY, engagement_id='invalid'),
                      dict(EMPTY, set_id='0' * 64), dict(BASELINE, set_id=None),
                      dict(BASELINE, set_id='abc'), dict(BASELINE, set_id='F' * 64)):
            with self.subTest(state=state), patch.object(feed, 'datasets', return_value=state) as run:
                self.cli(*YEAR, '--check', '--fetch', success=False)
                self.assertEqual(run.call_count, 1)

    def test_rebinding_rejected_at_each_step(self):
        self.meta.write_bytes(META)
        self.raw.write_bytes(DATA)
        wrong = dict(SNAPSHOT, engagement_id=OTHER)
        attempts = [
            [dict(page(), engagement_id=OTHER)],
            [page(wrong)],
            [page(), dict(complete=True, created=True, snapshot=wrong)],
            [page(SNAPSHOT), dict(BASELINE, created=True, engagement_id=OTHER)],
            [page(SNAPSHOT), dict(BASELINE, created=True, previous_set_id='f' * 64)],
        ]
        for attempt in attempts:
            responses = [EMPTY, *attempt, dict(EMPTY, engagement_id=OTHER)]
            with self.subTest(attempt=attempt), patch.object(feed, 'datasets', side_effect=responses) as run:
                report = self.cli(*YEAR, '--sync', success=False)
                self.assertIsNone(report['after'])
                self.assertEqual(run.call_args.args[1:], ('nvd-status',))

    def test_annual_missing_timestamp_enriched_and_rollback_blocked(self):
        self.meta.write_bytes(META)
        old = dict(BASELINE, annual=[dict(ANNUAL, last_modified=None)])
        current = dict(BASELINE, revision=2, set_id='2' * 64, previous_set_id=old['set_id'])
        with patch.object(feed, 'datasets', side_effect=[old, page(SNAPSHOT), dict(current, created=True)]) as run:
            result = self.cli(*YEAR, '--sync')
            self.assertEqual(result['feeds'][0]['change'], 'metadata')
            self.assertEqual(result['after'], current)
            self.assertEqual(run.call_args.args[-2:], ('--annual-at', '2002=' + STAMP))
        self.meta.write_bytes(META.replace(b'07-19', b'07-18'))
        with patch.object(feed, 'datasets', return_value=current) as run:
            check = self.cli(*YEAR, '--check')
            self.assertIn('rollback', check['feeds'][0]['sync_blocked'])
            self.assertEqual(check['feeds'][0]['previous_last_modified'], STAMP)
            self.cli(*YEAR, '--sync', success=False)
            self.assertTrue(all(c.args[1] == 'nvd-status' for c in run.call_args_list))

    def test_modified_clock_and_continuity_checks(self):
        meta = self.root / 'nvdcve-2.0-modified.meta'
        older = dict(ANNUAL, last_modified='2020-01-01T00:00:00Z', sha256='b' * 64)
        baseline = dict(BASELINE, annual=[older])
        previous = dict(snapshot_id='previous', sha256='c' * 64, last_modified='2024-07-11T08:04:10Z')
        meta.write_bytes(META)
        with patch.object(feed, 'datasets', return_value=baseline):
            check = self.cli(*BOOK, '--modified', '--check')
            self.assertFalse(check['window_gap'])
            self.assertNotIn('sync_blocked', check['feeds'][0])
        for prior, expected in [
            (previous, 'window gap'),
            (dict(previous, last_modified=STAMP), 'did not advance'),
            (dict(previous, last_modified='2024-07-18T00:00:00Z', sha256=DIGEST), 'same SHA-256'),
        ]:
            state = dict(baseline, modified=[prior])
            with self.subTest(prior=prior), patch.object(feed, 'datasets', return_value=state) as run:
                check = self.cli(*BOOK, '--modified', '--check')
                self.assertTrue(check['stale_window'])
                self.assertIn(expected, check['feeds'][0]['sync_blocked'])
                if prior == previous:
                    self.assertTrue(check['window_gap'])
                    self.assertTrue(check['rebase_required'])
                    self.assertIn('--rebase', check['feeds'][0]['sync_blocked'])
                self.cli(*BOOK, '--modified', '--sync', success=False)
                self.cli(*BOOK, '--modified', '--preview', success=False)
                self.assertTrue(all(c.args[1] == 'nvd-status' for c in run.call_args_list))

    def test_remote_refresh_preserves_old_files(self):
        self.meta.write_bytes(b'old')
        self.raw.write_bytes(b'original')
        records = [EMPTY, page(), dict(complete=True, created=True, snapshot=SNAPSHOT),
                   dict(BASELINE, created=True)]
        with patch.object(feed, 'datasets', side_effect=records) as run, \
                patch.object(feed, 'download', side_effect=[io.BytesIO(META), io.BytesIO(GZIP)]) as get:
            report = self.cli(*YEAR, '--sync', '--fetch')
        self.assertEqual(report['downloaded'], 1)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(run.call_args_list[2].args[-2:], ('--expected-engagement', OWNER))
        self.assertEqual(run.call_args.args[1:], PIN)
        self.assertEqual(self.meta.read_bytes(), b'old')
        self.assertEqual(self.raw.read_bytes(), b'original')
        self.assertEqual((self.root / DIGEST / self.raw.name).read_bytes(), DATA)
        self.assertEqual((self.root / DIGEST / self.meta.name).read_bytes(), META)

    def test_failed_second_import_never_pins_first(self):
        self.meta.write_bytes(META)
        self.raw.write_bytes(DATA)
        (self.root / 'nvdcve-2.0-2003.meta').write_bytes(META)
        (self.root / 'nvdcve-2.0-2003.json').write_bytes(DATA)
        records = [EMPTY, page(), dict(complete=True, created=True, snapshot=SNAPSHOT),
                   dict(complete=False), EMPTY]
        with patch.object(feed, 'datasets', side_effect=records) as run:
            report = self.cli(*YEAR, '--year', '2003', '--sync', success=False)
        self.assertEqual((report['imported'], report['failed_year']), (1, 2003))
        self.assertNotIn('pin-nvd', [c.args[1] for c in run.call_args_list])
        self.assertEqual(report['before'], report['after'])

    def test_modified_requires_baseline_and_annual_requires_all_pinned_years(self):
        with patch.object(feed, 'datasets', return_value=EMPTY):
            report = self.cli(*BOOK, '--modified', '--sync', success=False)
            self.assertIn('annual baseline', report['error'])
        with patch.object(feed, 'datasets', return_value=BASELINE):
            report = self.cli(*BOOK, '--year', '2003', '--sync', success=False)
            self.assertIn('every pinned year', report['error'])

    def test_modified_then_explicit_rebase(self):
        self.meta.write_bytes(META)
        stamp = STAMP.replace('07-19', '07-20')
        digest = hashlib.sha256(DATA.upper()).hexdigest()
        meta = META.replace(STAMP.encode(), stamp.encode()).replace(DIGEST.upper().encode(), digest.encode())
        (self.root / 'nvdcve-2.0-modified.meta').write_bytes(meta)
        key = 'nvd-modified-' + digest
        modified = dict(SNAPSHOT, snapshot_id=key, sha256=digest, source=feed.BASE + 'nvdcve-2.0-modified.json.gz')
        overlay = dict(BASELINE, revision=2, set_id='2' * 64, previous_set_id=BASELINE['set_id'],
                       modified=[dict(snapshot_id=key, sha256=digest, last_modified=stamp)])
        staged = preview(BASELINE, modified=overlay['modified'])
        unchanged = preview(overlay, modified=overlay['modified'], would_publish=False)
        for base, expected in [(BASELINE, staged), (overlay, unchanged)]:
            with patch.object(feed, 'datasets', side_effect=[base, page(modified), expected]) as run:
                report = self.cli(*BOOK, '--modified', '--preview')
                self.assertEqual(report['after'], base)
                self.assertEqual(report['preview'], expected)
                self.assertEqual(run.call_args.args[1:], ('preview-nvd', '--base', str(base['revision']),
                                                         '--expected-engagement', OWNER, '--base-set-id',
                                                         base['set_id'], '--modified', key, '--modified-at', stamp))
        manual = dict(overlay, modified=[dict(overlay['modified'][0], snapshot_id='manual')])
        expected = preview(manual, modified=manual['modified'], would_publish=False)
        with patch.object(feed, 'datasets', side_effect=[manual, page(modified), expected]) as run:
            self.assertEqual(self.cli(*BOOK, '--modified', '--preview')['preview'], expected)
            self.assertEqual(run.call_args.args[-3], 'manual')
        pages = [BASELINE, page(modified), dict(overlay, created=True)]
        with patch.object(feed, 'datasets', side_effect=pages) as run:
            report = self.cli(*BOOK, '--modified', '--sync')
            self.assertEqual(run.call_args.args[1:], ('pin-nvd', '--base', '1', '--expected-engagement', OWNER,
                                                     '--base-set-id', BASELINE['set_id'], '--modified', key,
                                                     '--modified-at', stamp))
            self.assertEqual(report['after'], overlay)
        pages = [overlay, page(modified), overlay]
        with patch.object(feed, 'datasets', side_effect=pages) as run:
            retry = self.cli(*BOOK, '--modified', '--sync')
            self.assertFalse(retry['created'])
            self.assertNotIn('pin-nvd', [c.args[1] for c in run.call_args_list])
        with patch.object(feed, 'datasets', return_value=overlay):
            self.assertIn('--rebase', self.cli(*YEAR, '--sync', success=False)['error'])
            self.assertTrue(self.cli(*YEAR, '--check')['rebase_required'])
        counts = dict(missing=0, older=2, conflicting=1)
        pages = [overlay, page(SNAPSHOT), preview(overlay, unreconciled=counts)]
        with patch.object(feed, 'datasets', side_effect=pages) as run:
            report = self.cli(*YEAR, '--preview')
            self.assertTrue(report['rebase_required'])
            self.assertEqual(report['after'], overlay)
            self.assertEqual(report['preview']['unreconciled'], counts)
            self.assertEqual(run.call_args.args[1:], ('preview-nvd', '--base', '2', '--expected-engagement', OWNER,
                                                     '--base-set-id', overlay['set_id'], '--rebase', *PIN[5:]))
        pages = [overlay, page(SNAPSHOT), dict(BASELINE, revision=3, set_id='3' * 64, created=True,
                                               previous_set_id=overlay['set_id'], unreconciled=counts)]
        stderr = io.StringIO()
        with patch.object(feed, 'datasets', side_effect=pages) as run, redirect_stderr(stderr):
            report = self.cli(*YEAR, '--sync', '--rebase')
            self.assertEqual(run.call_args.args[1:], ('pin-nvd', '--base', '2', '--expected-engagement', OWNER,
                                                     '--base-set-id', overlay['set_id'], '--rebase', *PIN[5:]))
            self.assertEqual(report['after']['modified'], [])
            self.assertEqual(report['unreconciled'], counts)
            self.assertIn('--set-id ' + overlay['set_id'], report['warning'])
            self.assertIn(report['warning'], stderr.getvalue())


if __name__ == '__main__':
    unittest.main()
