"""Offline checks for the RSS acquisition, cache and reviewed import boundaries."""
from contextlib import redirect_stderr, redirect_stdout
from http.client import BadStatusLine, HTTPResponse
import importlib.util
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location('rss_feed', Path(__file__).with_name('rss-feed.py'))
feed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feed)
URL = 'https://example.invalid:8443/updates/rss.xml'
TYPE = b'Content-Type: application/rss+xml; charset="UTF-8"\r\n'
DATE = 'Tue, 02 Jan 2024 08:15:00 GMT'
TAG = 'W/"private-tag"'
BODY = b'<rss>private-body</rss>'


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.factory = self.enterContext(patch.object(feed, 'HTTPSConnection'))
        self.connection = self.factory.return_value

    def reply(self, status=200, media=TYPE, headers=b'', body=BODY):
        wire = f'HTTP/1.1 {status} private-reason\r\n'.encode() + media + headers + b'\r\n' + body
        response = HTTPResponse(Mock(makefile=Mock(return_value=BytesIO(wire))), method='GET')
        response.begin()
        self.connection.getresponse.return_value = response

    def test_only_explicit_https_path(self):
        for endpoint in ('http://example.invalid/rss', 'https://user:pwd@example.invalid/rss',
                         URL + '?subscription=private', URL + '#x', URL + '\n', URL + '/..',
                         URL + '/%2e%2e', URL + '//example.invalid/', 'https://host:65536/rss',
                         'https://127.1/rss', 'https://a..b/rss', 'https://[::1]extra/rss',
                         ' https://example.invalid/rss', 'https://host/' + 'x'*2048):
            with self.subTest(endpoint=endpoint), self.assertRaises(feed.FeedError):
                feed.fetch_feed(endpoint)
        self.factory.assert_not_called()

    def test_verified_tls_without_ambient_credentials_or_proxy(self):
        self.reply(headers=b'ETag: W/"private-tag"\r\nSet-Cookie: private-cookie\r\n')
        with patch.dict(os.environ, HTTPS_PROXY='https://other.invalid', RSS_AUTH='Bearer private'):
            self.assertEqual(feed.fetch_feed(URL), (BODY, TAG, None))
        self.factory.assert_called_once()
        self.assertEqual(self.factory.call_args.args, ('example.invalid', 8443))
        context = self.factory.call_args.kwargs['context']
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(self.factory.call_args.kwargs['timeout'], 30)
        request = self.connection.request.call_args
        self.assertEqual(request.args, ('GET', '/updates/rss.xml'))
        self.assertEqual(set(request.kwargs['headers']), {'Accept', 'Accept-Encoding', 'Connection', 'User-Agent'})
        self.assertEqual(request.kwargs['headers']['Accept-Encoding'], 'identity')
        self.connection.set_tunnel.assert_not_called()
        self.connection.close.assert_called_once()

    def test_explicit_proxy_tunnels_to_the_exact_feed_origin(self):
        self.reply()
        with patch.dict(os.environ, RSS_PROXY='http://proxy.invalid:8080/'):
            feed.fetch_feed(URL, etag=TAG, proxy_env='RSS_PROXY')
        self.assertEqual(self.factory.call_args.args, ('proxy.invalid', 8080))
        self.assertTrue(self.factory.call_args.kwargs['context'].check_hostname)
        self.connection.set_tunnel.assert_called_once_with('example.invalid', 8443)
        self.assertEqual(self.connection.request.call_args.args, ('GET', '/updates/rss.xml'))
        self.assertEqual(self.connection.request.call_args.kwargs['headers']['If-None-Match'], TAG)

    def test_reject_proxy_credentials_and_ambiguous_origins(self):
        for proxy in ('', 'https://proxy.invalid', 'http://user:private@host', 'http://host/script',
                      'http://host?secret', 'http://127.1', 'http://host:65536', 'http://host\n'):
            with patch.dict(os.environ, RSS_PROXY=proxy), self.assertRaises(feed.FeedError) as error:
                feed.fetch_feed(URL, proxy_env='RSS_PROXY')
            self.assertNotIn('private', str(error.exception))
        self.factory.assert_not_called()

    def test_no_redirects_retries_or_sensitive_errors(self):
        for status in (206, 301, 302, 307, 308, 401, 429, 500):
            self.connection.reset_mock()
            self.reply(status=status, headers=b'Location: https://other.invalid/private\r\n')
            with self.assertRaises(feed.FeedError) as error:
                feed.fetch_feed(URL)
            self.assertEqual(str(error.exception), f'RSS request failed with HTTP {status}')
            self.connection.request.assert_called_once()
        for exc in (ssl.SSLError('private'), BadStatusLine('private'), TimeoutError('private')):
            self.connection.getresponse.side_effect = exc
            with self.assertRaises(feed.FeedError) as error:
                feed.fetch_feed(URL)
            self.assertNotIn('private', str(error.exception))

    def test_xml_response_types_and_headers(self):
        for mime in ('text/xml', 'application/xml', 'application/rss+xml', 'application/atom+xml'):
            self.reply(media=f'Content-Type: {mime}\r\n'.encode())
            self.assertEqual(feed.fetch_feed(URL)[0], BODY)
        for media in (b'', TYPE*2, TYPE.replace(b'UTF-8', b'UTF-16'), b'Content-Type: text/html\r\n'):
            self.reply(media=media)
            with self.assertRaises(feed.FeedError):
                feed.fetch_feed(URL)
        for headers in (b'Content-Encoding: gzip\r\n', b'Content-Range: bytes 0-4/5\r\n',
                        b'Content-Length: 5\r\n'*2, b'Content-Length: 999\r\n',
                        b'Transfer-Encoding: chunked\r\nContent-Length: 1\r\n',
                        b'ETag: "x"\r\n'*2, b'Last-Modified: not-a-date\r\n'):
            self.reply(headers=headers)
            with self.assertRaises(feed.FeedError):
                feed.fetch_feed(URL)

    def test_length_and_streaming_bounds(self):
        with patch.object(feed, 'MAX_BYTES', 3):
            for headers, body in ((b'Content-Length: 4\r\n', b'abcd'), (b'', b'abcd'),
                                  (b'Transfer-Encoding: chunked\r\n', b'4\r\nabcd\r\n0\r\n\r\n')):
                self.reply(headers=headers, body=body)
                with self.assertRaises(feed.FeedError):
                    feed.fetch_feed(URL)
            self.reply(headers=b'Transfer-Encoding: chunked\r\n', body=b'3\r\nabc\r\n0\r\n\r\n')
            self.assertEqual(feed.fetch_feed(URL)[0], b'abc')

    def test_only_consistent_conditional_responses(self):
        for bad in (dict(etag='*'), dict(etag='"x"\r\nX-Test: y'), dict(last_modified=DATE + '\n')):
            with self.assertRaises(feed.FeedError):
                feed.fetch_feed(URL, **bad)
        self.factory.assert_not_called()
        for options in ({}, dict(etag='"other"'), dict(last_modified='Wed, 03 Jan 2024 08:15:00 GMT')):
            self.reply(304, b'', f'ETag: {TAG}\r\nLast-Modified: {DATE}\r\n'.encode(), b'')
            with self.assertRaises(feed.FeedError):
                feed.fetch_feed(URL, **options)
        self.reply(304, b'', b'ETag: "private-tag"\r\n', b'')
        self.assertEqual(feed.fetch_feed(URL, etag=TAG, last_modified=DATE), (None, '"private-tag"', None))
        headers = self.connection.request.call_args.kwargs['headers']
        self.assertEqual(headers['If-None-Match'], TAG)
        self.assertEqual(headers['If-Modified-Since'], DATE)


class HelperCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base, self.next = self.root/'base', self.root/'next'
        self.sync = ['--sync', '--data-dir', str(self.root/'book')]
        self.after = ['--after', str(self.base)]
        self.fetch = self.enterContext(patch.object(feed, 'fetch_feed', return_value=(BODY, TAG, DATE)))
        self.native = self.enterContext(patch.object(feed, 'native', side_effect=self.validate))

    def validate(self, args, command, directory):
        # Only permit dry runs. The packaged rehearsal exercises real imports.
        self.assertEqual(command[0], 'import-rss')
        self.assertEqual(command[-1], '--dry-run')
        body = command[command.index('--file') + 1].read_bytes()
        sha = feed.digest(body)
        self.assertEqual(command[command.index('--sha256') + 1], sha)
        meta = dict(namespace=args.namespace, edition=sha, license=args.license,
                    count=1, rss=dict(title='private-title'))
        return dict(dry_run=True, parser=feed.PARSER, sha256=sha, bytes=len(body), metadata=meta)

    def call(self, *flags, cache=None, error=None):
        argv = [str(cache or self.base), '--endpoint', URL, '--binary', 'tinybrain',
                '--namespace', 'updates', '--license', 'Internal', *flags]
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = feed.main(argv)
        self.assertNotIn('private', out.getvalue()+err.getvalue())
        if error:
            self.assertEqual(code, 1)
            self.assertIn(error, err.getvalue())
            self.assertEqual(out.getvalue(), '')
            return
        self.assertEqual(code, 0, err.getvalue())
        return json.loads(out.getvalue())


class CacheTests(HelperCase):
    def test_opt_in_and_separate_cache_paths(self):
        self.call('--proxy-env', 'RSS_PROXY', error='requires --fetch')
        for flags, error in [([], 'missing cache'), (['--sync'], 'supplied together'),
                             (['--fetch', *self.sync, '--review-id', '0'*64], 'offline'),
                             (['--fetch', '--endpoint', URL + '?private'], 'HTTPS'),
                             (['--fetch', '--sync', '--data-dir', str(self.base/'book')], 'separate'),
                             (['--fetch', *self.after], 'separate')]:
            self.call(*flags, error=error)
        self.fetch.assert_not_called()
        self.native.assert_not_called()
        self.assertFalse(self.base.exists())

    def test_replay_and_pinned_sync(self):
        review = self.call('--fetch')
        self.assertEqual(review['status'], 200)
        self.assertEqual((self.base/'feed.xml').read_bytes(), BODY)
        self.assertEqual(review['sha256'], feed.digest(BODY))
        self.assertEqual(self.call(), review)
        self.assertEqual(self.call('--fetch'), review)
        self.call(*self.sync, '--review-id', '0'*64, error='review ID mismatch')
        self.fetch.assert_called_once_with(URL, etag=None, last_modified=None, proxy_env=None)

    def test_conditional_reuse_and_independent_offline_review(self):
        first = self.call('--fetch')
        self.fetch.return_value = None, None, None
        next_review = self.call('--fetch', *self.after, cache=self.next)
        self.fetch.assert_called_with(URL, etag=TAG, last_modified=DATE, proxy_env=None)
        self.assertEqual((self.next/'feed.xml').read_bytes(), BODY)
        self.assertEqual(next_review['status'], 304)
        self.assertEqual(next_review['snapshot_id'], first['snapshot_id'])
        self.assertEqual(next_review['after_review_id'], first['review_id'])
        self.assertNotEqual(next_review['review_id'], first['review_id'])
        (self.base/'feed.xml').unlink()
        self.assertEqual(self.call(cache=self.next), next_review)
        self.assertEqual(self.fetch.call_count, 2)

    def test_updated_content_and_changed_validator(self):
        first = self.call('--fetch')
        self.fetch.return_value = BODY, '"new"', None
        repeated = self.call('--fetch', *self.after, cache=self.next)
        self.assertEqual(repeated['snapshot_id'], first['snapshot_id'])
        self.assertNotEqual(repeated['review_id'], first['review_id'])
        self.fetch.return_value = b'<rss>updated</rss>', None, None
        latest = self.call('--fetch', '--after', str(self.next), cache=self.root/'latest')
        self.fetch.assert_called_with(URL, etag='"new"', last_modified=None, proxy_env=None)
        self.assertNotEqual(latest['snapshot_id'], first['snapshot_id'])
        self.assertEqual(self.call(), first)

    def test_damaged_or_mismatched_cache_prevents_refetch_and_write(self):
        self.call('--fetch')
        for flags in (['--endpoint', URL + '.other'], ['--namespace', 'other'], ['--license', 'other']):
            self.call('--fetch', *self.after, *flags, cache=self.next, error='source differs')
        for name in ('feed.xml', 'receipt.json'):
            path = self.base/name
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            self.call('--fetch', *self.sync, error='source differs')
            self.call('--fetch', *self.after, cache=self.next, error='source differs')
            path.write_bytes(original)
        path = self.base/'receipt.json'
        path.write_bytes(feed.encode(dict(json.loads(path.read_bytes()), last_modified=1)))
        self.call('--fetch', *self.after, cache=self.next, error='Last-Modified')
        (self.base/'feed.xml').unlink()
        self.call('--fetch', error='missing cached input')
        self.assertEqual(self.fetch.call_count, 1)

    def test_failed_validation_does_not_publish_cache(self):
        self.native.side_effect = None
        self.native.return_value = dict(dry_run=False, metadata={})
        self.call('--fetch', *self.sync, error='native validation')
        self.assertFalse(any(self.base.iterdir()))
        self.assertEqual(self.native.call_count, 1)


class SubscriptionTests(HelperCase):
    def setUp(self):
        super().setUp()
        self.state = 'a' * 64
        self.owner = '20000000-0000-4000-8000-000000000001'
        self.bind = ['--subscription', 'news', '--expect-state-id', self.state]
        self.refresh = [*self.sync, *self.bind]
        self.status = dict(name='news', source=URL, namespace='updates', license='Internal',
                           parser=feed.PARSER, engagement_id=self.owner, state_id=self.state,
                           previous_state_id=None, current=dict(snapshot_id='initial', sha256='b' * 64))
        self.operations = []
        self.native.side_effect = self.respond
        self.override = {}

    def respond(self, args, command, directory):
        if command[-1] == '--dry-run':
            return self.validate(args, command, directory)
        self.assertEqual(directory, self.root/'book')
        self.operations.append(command[0])
        if command[0] == 'subscription-status':
            self.assertEqual(command, ['subscription-status', 'news'])
            return self.status
        if command[0] == 'import-rss':
            self.assertEqual(command[-2:], ['--expected-engagement', self.owner])
            dry = self.validate(args, [*command[:-2], '--dry-run'], directory)
            self.snapshot = dict(**dry['metadata'], bytes=dry['bytes'], parser=feed.PARSER,
                                 snapshot_id=command[1], sha256=dry['sha256'], source=URL,
                                 engagement_id=self.owner)
            return dict(created=False, snapshot=self.snapshot)
        if command[0] == 'verify':
            self.assertEqual(command, ['verify', self.snapshot['snapshot_id']])
            return dict(snapshot=self.snapshot)
        self.assertEqual(command, ['refresh-subscription', 'news', '--snapshot-id',
                                   self.snapshot['snapshot_id'], '--expect-state-id', self.state])
        current = {k: self.snapshot[k] for k in ('snapshot_id', 'sha256')}
        return {'name': 'news', 'engagement_id': self.owner, 'current': current, **self.override}

    def test_subscription_requires_explicit_guarded_sync(self):
        for flags in (self.bind, [*self.sync, *self.bind[:2]], [*self.sync, *self.bind[2:]],
                      [*self.sync, '--subscription', 'bad/id', *self.bind[2:]],
                      [*self.refresh[:-1], 'A' * 64]):
            self.call('--fetch', *flags, error='subscription')
        self.native.assert_not_called()
        self.fetch.assert_not_called()
        self.assertFalse(self.base.exists())

    def test_preflight_precedes_cache_and_network(self):
        for field in ('name', 'source', 'namespace', 'license', 'parser'):
            with self.subTest(field=field), patch.dict(self.status, {field: 'private-source'}):
                self.call('--fetch', *self.refresh, error='source mismatch')
        self.status.update(state_id='f' * 64, previous_state_id=self.state)
        self.call('--fetch', *self.refresh, error='state mismatch')
        self.call(*self.refresh[:-1], 'c' * 64, error='state mismatch')
        self.fetch.assert_not_called()
        self.assertEqual(set(self.operations), {'subscription-status'})
        self.assertFalse(self.base.exists())

    def test_subscription_conditional_fetch_and_replay(self):
        baseline = self.call('--fetch')
        self.fetch.reset_mock()
        for field, value in [('snapshot_id', 'unrelated'), ('sha256', 'e' * 64)]:
            self.status['current'] = {**baseline, field: value}
            self.call('--fetch', *self.refresh, *self.after, cache=self.next, error='prior RSS cache')
        self.fetch.assert_not_called()
        self.assertFalse(self.next.exists())
        self.status['current'] = baseline
        self.fetch.return_value = None, None, None
        current = self.call('--fetch', *self.refresh, *self.after, cache=self.next)
        self.assertTrue(current['fetched'])
        self.assertEqual(current['status'], 304)
        self.assertEqual(current['subscription']['current']['snapshot_id'], baseline['snapshot_id'])
        self.assertEqual(self.operations[-4:], ['subscription-status', 'import-rss', 'verify', 'refresh-subscription'])
        self.operations.clear()
        self.call('--fetch', *self.refresh, *self.after, cache=self.next, error='use a new cache')
        self.assertEqual(self.operations, ['subscription-status'])
        replay = self.call(*self.refresh, *self.after, cache=self.next)
        self.assertEqual(replay, dict(current, fetched=False))
        self.fetch.assert_called_once_with(URL, etag=TAG, last_modified=DATE, proxy_env=None)

    def test_previous_state_only_permits_exact_offline_retry(self):
        self.call('--fetch')
        self.fetch.return_value = b'<rss>updated</rss>', None, None
        updated = self.call('--fetch', *self.after, cache=self.next)
        self.fetch.reset_mock()
        self.status.update(state_id='d' * 64, previous_state_id=self.state, current=updated)
        self.call('--fetch', *self.refresh, cache=self.next, error='state mismatch')
        self.call(*self.refresh, error='retry differs')
        self.call(*self.refresh, '--review-id', '0' * 64, cache=self.next, error='review ID mismatch')
        with patch.dict(updated, snapshot_id='other'):
            self.call(*self.refresh, cache=self.next, error='retry differs')
        self.assertEqual(set(self.operations), {'subscription-status'})
        retried = self.call(*self.refresh, *self.after, '--review-id', updated['review_id'], cache=self.next)
        self.assertFalse(retried['fetched'])
        self.assertEqual(retried['subscription']['current']['sha256'], updated['sha256'])
        self.fetch.assert_not_called()

    def test_reject_unexpected_promotion_response(self):
        receipt = self.call('--fetch')
        for override in (dict(name='private-other'), dict(engagement_id='other'),
                         dict(current=dict(receipt, sha256='0' * 64)),
                         dict(current=dict(receipt, snapshot_id='other'))):
            self.override = override
            self.call(*self.refresh, error='unexpected RSS subscription receipt')


if __name__ == '__main__':
    unittest.main()
