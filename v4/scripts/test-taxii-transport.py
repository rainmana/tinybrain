"""Offline transport tests with a real HTTP response parser and no sockets."""
from http.client import BadStatusLine, HTTPResponse
import io
import os
import ssl
import traceback
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import taxii_transport as transport


PATH = '/api/v2/collections/named-collection/objects/'
ENDPOINT = 'https://server.invalid:8443' + PATH
DATE = '2026-06-01T01:02:03.456789Z'
ENV = 'TINYBRAIN_TEST_TAXII_AUTH'
TYPE = b'Content-Type: application/taxii+json;version=2.1\r\n'


class TransportTests(unittest.TestCase):
    def setUp(self):
        connection = patch.object(transport, 'HTTPSConnection')
        self.factory = connection.start()
        self.addCleanup(connection.stop)
        self.conn = self.factory.return_value

    def reply(self, *, status=200, media=TYPE, headers=b'', body=b'{}'):
        data = f'HTTP/1.1 {status} hidden-reason\r\n'.encode() + media + headers + b'\r\n' + body
        socket = Mock()
        socket.makefile.return_value = io.BytesIO(data)
        response = HTTPResponse(socket, method='GET')
        response.begin()
        self.conn.getresponse.return_value = response
        return response

    def fetch(self, endpoint=ENDPOINT, **kwargs):
        options = dict(limit=100, added_after=None, next_token=None, auth_env=None)
        return transport.fetch_page(endpoint, **{**options, **kwargs})

    def test_explicit_collection_endpoints(self):
        for host in ('localhost', 'example.invalid', 'server-1.internal:9443', '127.0.0.1', '[::1]:443'):
            for name in ('local', 'example_v1.1', 'ff51ea2a-df06-4ea3-bf35-fb6670bfde7e'):
                url = f'https://{host}/collections/{name}/objects/'
                self.assertEqual(transport.validate_endpoint(url), url)
        self.factory.assert_not_called()

    def test_reject_ambiguous_endpoints_before_opening_a_connection(self):
        for url in ('', 'http://host' + PATH, '//host' + PATH, ENDPOINT[:-1], ' ' + ENDPOINT, ENDPOINT + '\n',
                    ENDPOINT + '?', ENDPOINT + '#', ENDPOINT + '?next=secret', ENDPOINT + '#secret',
                    ENDPOINT.replace('/objects/', '/objects/other/'), ENDPOINT.replace('collections', 'objects'),
                    'https://host/' + 'a' * 2048 + PATH):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.fetch(url)
        for host in ('', 'user@host', 'user:secret@host', 'host:0', 'host:', 'host:01', 'host:65536',
                     'host:port', 'host.', '.host', '-host', 'server..invalid', 'server invalid', 'host\t',
                     'host%2einvalid', 'höst', 'host\\other', '[::1%25eth0]', '[::1]host', '[::xyz]', '::1',
                     '127.1', '127.0.01.1', '0x7f000001', '2130706433', '300.1.2.3', 'a' * 64):
            with self.subTest(host=host), self.assertRaises(ValueError):
                self.fetch('https://' + host + PATH)
        for segment in ('', '.', '..', '%2e%2e', '..%2f', 'foo\\bar', 'a/b', 'a:b', 'foo?bar', 'x\ny'):
            with self.subTest(segment=segment), self.assertRaises(ValueError):
                self.fetch(ENDPOINT.replace('named-collection', segment))
        self.factory.assert_not_called()

    def test_https_direct_get_only_and_opaque_next(self):
        body = b' {\n "objects": [] }\n'
        dates = ''.join(f'X-TAXII-Date-Added-{name}: {DATE}\r\n' for name in ('First', 'Last'))
        response = self.reply(media=b'Content-type: Application/TAXII+JSON; charset=UTF-8; version="2.1"\r\n',
                              headers=dates.encode(), body=body)
        token = 'https://other.invalid/path?next=a+b%20&limit=1#cursor=\u0394'
        with patch.dict(os.environ, {ENV: 'Bearer fake-token', 'HTTPS_PROXY': 'https://proxy.invalid'}):
            self.assertEqual(self.fetch(added_after=DATE, next_token=token, auth_env=ENV), (body, DATE, DATE))
        self.factory.assert_called_once()
        self.assertEqual(self.factory.call_args.args, ('server.invalid', 8443))
        options = self.factory.call_args.kwargs
        self.assertEqual(options['timeout'], 30)
        self.assertTrue(options['context'].check_hostname)
        self.assertEqual(options['context'].verify_mode, ssl.CERT_REQUIRED)
        self.conn.request.assert_called_once()
        method, target = self.conn.request.call_args.args
        self.assertEqual(method, 'GET')
        self.assertTrue(target.startswith(PATH + '?'))
        self.assertNotIn('https://', target)
        self.assertEqual(parse_qs(urlsplit(target).query),
                         {'limit': ['100'], 'added_after': [DATE], 'next': [token], 'match[spec_version]': ['2.1']})
        headers = self.conn.request.call_args.kwargs['headers']
        self.assertEqual(headers['Accept'], transport.MEDIA_TYPE)
        self.assertEqual(headers['Accept-Encoding'], 'identity')
        self.assertEqual(headers['Authorization'], 'Bearer fake-token')
        self.conn.close.assert_called_once()
        self.assertTrue(response.isclosed())

    def test_optional_authorization_is_explicit(self):
        with patch.dict(os.environ, {ENV: 'Basic VGVzdDph'}):
            self.reply()
            self.assertEqual(self.fetch(), (b'{}', None, None))
            self.assertNotIn('Authorization', self.conn.request.call_args.kwargs['headers'])
            self.reply()
            self.fetch(auth_env=ENV)
            self.assertEqual(self.conn.request.call_args.kwargs['headers']['Authorization'], 'Basic VGVzdDph')

    def test_invalid_parameters_or_auth_fail_before_connect(self):
        for options in (dict(limit=True), dict(limit=0), dict(limit=1001), dict(next_token=''),
                        dict(next_token='x' * 4097), dict(next_token='\n'), dict(added_after='\n'),
                        dict(auth_env='not a variable'), dict(auth_env='')):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.fetch(**options)
        for value in ('', 'secret', 'Bearer ', 'Bearer secret\r\nX-Injected: 1', 'Basic secret value',
                      'Other secret', 'Bearer ' + 'x' * 8192):
            with patch.dict(os.environ, {ENV: value}), self.assertRaises(ValueError) as caught:
                self.fetch(auth_env=ENV)
            self.assertNotIn('secret', str(caught.exception))
        self.factory.assert_not_called()

    def test_no_redirects_or_automatic_retries(self):
        for status in (206, 301, 302, 303, 307, 308, 401, 429, 503):
            self.factory.reset_mock()
            response = self.reply(status=status, headers=b'Location: https://other.invalid/secret\r\n', body=b'secret')
            with self.subTest(status=status), self.assertRaises(ValueError) as caught:
                self.fetch()
            self.assertEqual(str(caught.exception), f'TAXII request failed with HTTP {status}')
            self.factory.assert_called_once()
            self.conn.request.assert_called_once()
            self.conn.close.assert_called_once()
            self.assertTrue(response.isclosed())

    def test_media_type_and_headers(self):
        for media in (b'', TYPE * 2, b'Content-Type: application/json\r\n',
                      TYPE.replace(b';version=2.1', b''), TYPE.replace(b'2.1', b'2.0'),
                      TYPE.replace(b'2.1', b'2.1;version=2.1'), TYPE.replace(b'2.1', b'2.1;charset=utf-16')):
            self.reply(media=media)
            with self.subTest(media=media), self.assertRaises(ValueError):
                self.fetch()
        for headers in (b'Content-Encoding: gzip\r\n', b'Transfer-Encoding: deflate\r\n',
                        b'Transfer-Encoding: chunked\r\nContent-Length: 2\r\n', b'Content-Length: 2\r\n' * 2,
                        b'Content-Length: -1\r\n', b'Content-Length: 3\r\n',
                        b'X-TAXII-Date-Added-Last: secret\r\n', b'X-TAXII-Date-Added-First: 1\r\n' * 2):
            self.reply(headers=headers)
            with self.subTest(headers=headers), self.assertRaises(ValueError):
                self.fetch()

    def test_page_limit_applies_with_or_without_content_length(self):
        with patch.object(transport, 'MAX_PAGE_BYTES', 2):
            for headers, body in ((b'', b'{}x'), (b'Content-Length: 3\r\n', b'{}x'),
                                  (b'Transfer-Encoding: chunked\r\n', b'3\r\n{}x\r\n0\r\n\r\n')):
                self.reply(headers=headers, body=body)
                with self.assertRaises(ValueError):
                    self.fetch()
            self.reply(headers=b'Transfer-Encoding: chunked\r\n', body=b'2\r\n{}\r\n0\r\n\r\n')
            self.assertEqual(self.fetch()[0], b'{}')
            self.reply(headers=b'Content-Length: 2\r\n')
            self.assertEqual(self.fetch()[0], b'{}')

    def test_transfer_budget_includes_prior_pages(self):
        self.reply(headers=b'Content-Length: 3\r\n', body=b'{} ')
        with self.assertRaisesRegex(ValueError, 'length'):
            self.fetch(max_bytes=2)
        self.reply(body=b'{} ')
        with self.assertRaisesRegex(ValueError, 'oversized'):
            self.fetch(max_bytes=2)
        self.reply(body=b'{}')
        self.assertEqual(self.fetch(max_bytes=2)[0], b'{}')

    def test_transport_failures_do_not_expose_server_or_credential_data(self):
        for exc in (OSError('secret'), BadStatusLine('secret'), ssl.SSLError('secret'), TimeoutError('secret')):
            self.conn.getresponse.side_effect = exc
            with self.subTest(kind=type(exc)), self.assertRaises(ValueError) as caught:
                self.fetch(next_token='secret')
            self.assertNotIn('secret', ''.join(traceback.format_exception(caught.exception)))


if __name__ == '__main__':
    unittest.main()
