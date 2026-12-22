"""Exercise checkpoint, validation and publication boundaries without a network or notebook."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('taxii_feed', Path(__file__).with_name('taxii-feed.py'))
feed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feed)
URL = 'https://example.invalid/taxii/collections/test/objects/'
TOKEN = 'private/cursor+2=='
FIRST = '2026-01-01T00:00:00.000000Z'
SECOND = '2026-01-01T00:00:00.000001Z'
AUTH = 'EXAMPLE_API_AUTH'
SECRET = 'Bearer synthetic-credential'
A, B, B2, C = json.loads((Path(__file__).parents[1]/'tests/stix/review.json').read_bytes())['objects']


def page(*items, date=FIRST, token=None):
    result = dict(objects=items) if items else {}
    if token:
        result.update(more=True, next=token)
    return feed.encode(result), date, date


class FeedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root/'base'
        self.update = self.root/'update'
        self.sync = ['--sync', '--data-dir', str(self.root/'notebook')]
        self.auth = ['--auth-env', AUTH]
        self.after = ['--after', str(self.base)]
        self.native = self.enterContext(patch.object(feed, 'native', side_effect=self.validate))

    def validate(self, args, command, directory):
        # Only allow dry runs here. The package rehearsal exercises actual writes.
        self.assertIn('--dry-run', command)
        body = (args.directory/'bundle.json').read_bytes()
        bundle = json.loads(body)
        count = len(bundle['objects'])
        meta = dict(namespace=args.namespace, license=args.license, count=count,
                    edition=command[command.index('--edition')+1],
                    stix=dict(objects=count, bundle_id=bundle['id'], unresolved_references=0))
        return dict(dry_run=True, parser='tinybrain.stix.v1', bytes=len(body),
                    sha256=feed.digest(body), metadata=meta)

    def call(self, *flags, cache=None, responses=(), error=None):
        out, err = StringIO(), StringIO()
        args = [str(cache or self.base), '--endpoint', URL, '--binary', 'tinybrain',
                '--namespace', 'test', '--license', 'Internal', *flags]
        with patch.object(feed, 'fetch_page', side_effect=list(responses)) as fetch:
            with redirect_stdout(out), redirect_stderr(err):
                code = feed.main(args)
        self.assertEqual(fetch.call_count, len(responses))
        self.fetch = fetch
        for sensitive in (TOKEN, SECRET, AUTH):
            self.assertNotIn(sensitive, out.getvalue()+err.getvalue())
        if error is not None:
            self.assertEqual(code, 1)
            self.assertIn(error, err.getvalue())
            self.assertEqual(out.getvalue(), '')
            return
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def test_requires_explicit_access_and_separate_directories(self):
        for flags, error in [
            ([], 'cache missing'), (self.auth, 'require --fetch'), (['--sync'], 'supplied together'),
            (['--fetch', '--review-id', '0'*64, *self.sync], 'offline'),
            (['--limit', '1001', '--fetch'], 'limit'), (['--fetch', '--max-pages', '0'], 'budget'),
            (['--fetch', '--namespace', 'bad:name'], 'namespace'),
            (['--fetch', '--sync', '--data-dir', str(self.base/'inside')], 'separate'),
            (['--fetch', '--sync', '--data-dir', str(self.root)], 'separate'),
        ]:
            self.call(*flags, error=error)
        self.assertFalse(self.base.exists())
        self.native.assert_not_called()

    def test_resume_requires_identical_plan_and_stops_at_terminal_page(self):
        first = page(A, token=TOKEN)
        result = self.call('--fetch', *self.auth, *self.sync, '--max-pages', '1', responses=[first])
        self.assertFalse(result['complete'])
        self.assertFalse((self.base/'receipt.json').exists())
        self.call(error='incomplete')
        for extra in (['--endpoint', URL.replace('/test/', '/other/')], ['--limit', '2'],
                      ['--namespace', 'changed'], ['--license', 'other'], ['--auth-env', 'DIFFERENT']):
            self.call('--fetch', *self.auth, *extra, error='request differs')
        self.call('--fetch', error='request differs')
        self.native.assert_not_called()
        review = self.call('--fetch', *self.auth, responses=[page(B)])
        self.fetch.assert_called_once_with(URL, limit=500, next_token=TOKEN, added_after=None,
                                           auth_env=AUTH, max_bytes=feed.MAX_TRANSFER-len(first[0]))
        self.assertEqual(self.call('--fetch', *self.auth), review)
        self.assertEqual(self.call(), review)
        self.assertEqual(review['pages'], 2)
        self.assertEqual(review['objects'], 2)
        for name in ['request.json', 'receipt.json', 'bundle.json']:
            contents = (self.base/name).read_text()
            self.assertNotIn(TOKEN, contents)
            self.assertNotIn(AUTH, contents)
        self.call(*self.sync, '--review-id', '0'*64, error='review ID mismatch')

    def test_invalid_pages_never_reach_native(self):
        for i, (responses, error) in enumerate([
            ([page(A, token=TOKEN), page(B, token=TOKEN)], 'repeated'),
            ([page(B, token=TOKEN), page(B2)], 'duplicate STIX ID'),
            ([page(A, A)], 'duplicate STIX ID'),
            ([page(A, date=SECOND, token=TOKEN), page(C)], 'backwards'),
            ([(page(A)[0], FIRST, SECOND)], 'single object'),
            ([(page(A, B)[0], SECOND, FIRST)], 'inverted'),
            ([page(A, date=None)], 'UTC timestamp'),
            ([(b'{"objects":null}', FIRST, SECOND)], 'envelope'),
        ]):
            cache = self.root/str(i)
            self.call('--fetch', *self.sync, cache=cache, responses=responses, error=error)
            self.assertFalse((cache/'receipt.json').exists())
        self.native.assert_not_called()

    def test_bounds_include_replayed_pages(self):
        first = page(A, token=TOKEN)
        self.call('--fetch', '--limit', '1', responses=[page(A, B)], error='requested limit')
        self.call('--fetch', '--limit', '1', '--max-pages', '1', responses=[first])
        with patch.object(feed, 'MAX_TRANSFER', len(first[0])):
            self.call('--fetch', '--limit', '1', error='budget exhausted')
        with patch.object(feed, 'MAX_BUNDLE_OBJECTS', 1):
            self.call('--fetch', '--limit', '1', responses=[page(B)], error='bundle limit')
        self.native.assert_not_called()

    def test_invalid_midnight_does_not_advance_the_cursor(self):
        self.call('--fetch', responses=[page(A)])
        self.call('--fetch', *self.after, cache=self.update,
                  responses=[page(B, date='2026-01-01T24:00:00.000000Z')], error='UTC timestamp')
        self.assertFalse((self.update/'page-0001').exists())
        self.assertFalse((self.update/'receipt.json').exists())

        midnight = '2026-01-02T00:00:00.000000Z'
        retry = self.call('--fetch', *self.after, cache=self.update, responses=[page(B, date=midnight)])
        self.assertEqual(self.fetch.call_args.kwargs['added_after'], FIRST)
        self.assertEqual(retry['last_added'], midnight)

    def test_cache_damage_never_triggers_a_silent_redownload(self):
        self.call('--fetch', responses=[page(A, token=TOKEN), page(B)])
        for name in ('request.json', 'page-0001', 'page-0002', 'bundle.json', 'receipt.json'):
            path = self.base/name
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            self.call('--fetch', *self.sync, error='taxii-feed')
            path.write_bytes(original)
        for name in ('page-0001', 'page-0002'):
            path = self.base/name
            original = path.read_bytes()
            path.unlink()
            self.call('--fetch', *self.sync, error='taxii-feed')
            path.write_bytes(original)

    def test_checkpoint_splicing_and_extra_pages(self):
        self.call('--fetch', responses=[page(A, token=TOKEN), page(C)])
        self.call('--fetch', cache=self.update, responses=[page(B, token=TOKEN), page(C)])
        (self.base/'page-0002').write_bytes((self.update/'page-0002').read_bytes())
        self.call('--fetch', error='different traversal')
        (self.update/'page-0003').write_bytes(b'')
        self.call('--fetch', cache=self.update, error='after final')

    def test_no_partial_import_or_receipt_on_native_disagreement(self):
        self.native.side_effect = None
        self.native.return_value = dict(metadata={}, dry_run=False)
        self.call('--fetch', *self.sync, responses=[page(A)], error='native validation')
        self.assertFalse((self.base/'receipt.json').exists())
        self.assertEqual(self.native.call_count, 1)

    def test_empty_initial_response_cannot_advance_a_cursor(self):
        review = self.call('--fetch', *self.sync, responses=[page()])
        self.assertEqual(review['objects'], 0)
        self.assertIsNone(review['last_added'])
        self.assertFalse((self.base/'bundle.json').exists())
        self.call('--fetch', *self.after, cache=self.update, error='no dated objects')
        self.native.assert_not_called()

    def test_delta_requires_matching_base_and_exclusive_dates(self):
        review = self.call('--fetch', responses=[page(A, B)])
        for flags in (self.auth, ['--namespace', 'new']):
            self.call('--fetch', *self.after, *flags, cache=self.update, error='differs')
        self.call('--fetch', *self.after, cache=self.update, responses=[page(C)], error='added_after')
        delta = self.call('--fetch', *self.after, cache=self.update,
                          responses=[page(A, date=SECOND, token=TOKEN), page(B2, C, date=SECOND)])
        for call in self.fetch.call_args_list:
            self.assertEqual(call.kwargs['added_after'], FIRST)
        self.assertEqual(delta['received'], 3)
        self.assertEqual(delta['objects'], 4)
        self.assertEqual(delta['after_review_id'], review['review_id'])
        self.assertEqual(self.call(*self.after, cache=self.update), delta)
        self.assertEqual(self.call(), review)
        (self.base/'bundle.json').write_bytes(b'{}')
        self.call('--fetch', *self.after, cache=self.update, error='prior bundle digest')

    def test_no_change_reuses_exact_snapshot(self):
        base = self.call('--fetch', responses=[page(A)])
        for i, response in enumerate([page(date=None), page(A, date=SECOND)]):
            result = self.call('--fetch', *self.after, cache=self.root/str(i), responses=[response])
            self.assertEqual(result['snapshot_id'], base['snapshot_id'])
            self.assertEqual(result['last_added'], SECOND if i else FIRST)
            self.assertEqual(result['edition'], FIRST)

    def test_native_does_not_inherit_credentials_or_show_untrusted_errors(self):
        args = unittest.mock.Mock(binary=self.root/'tinybrain', auth_env=AUTH)
        with patch.dict(os.environ, {AUTH: SECRET}), patch.object(feed.subprocess, 'run') as execute:
            execute.return_value.returncode = 1
            execute.return_value.stderr = SECRET.encode()
            with self.assertRaises(feed.TaxiiError) as exc:
                self.actual_native(args, ['verify', 'id'], self.root)
            self.assertNotIn(AUTH, execute.call_args.kwargs['env'])
            self.assertNotIn(SECRET, str(exc.exception))

    actual_native = staticmethod(feed.native)


if __name__ == '__main__':
    unittest.main()
