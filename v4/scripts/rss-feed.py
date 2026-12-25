"""Stage an RSS 2.0 document for offline review. Only --fetch can contact the HTTPS endpoint."""
import argparse
from contextlib import closing
from email.utils import format_datetime, parsedate_to_datetime
import hashlib
from http.client import HTTPException, HTTPSConnection
from ipaddress import IPv4Address, IPv6Address
import json
import os
from pathlib import Path
import re
import ssl
import stat
import subprocess
import sys
import tempfile

from feed_subscription import preflight


MAX_BYTES = 4 * 1024**2
FORMAT = 'tinybrain.rss-feed.v1'
PARSER = 'tinybrain.rss.v1'
AUTHORITY = r'(?P<host>\[[0-9A-Fa-f:.]+\]|[a-zA-Z0-9.-]+)(?::(?P<port>[1-9][0-9]{0,4}))?'
ENDPOINT = re.compile(r'https://' + AUTHORITY + r'(?P<path>/(?:[a-zA-Z0-9._~-]+/)*[a-zA-Z0-9._~-]*)')
PROXY = re.compile(r'http://' + AUTHORITY + r'/?')
DNS_LABEL = re.compile(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?')


class FeedError(ValueError):
    """Local diagnostics only. Do not print URLs, headers or publisher content."""


def check(condition, message):
    if not condition:
        raise FeedError(message)


def endpoint_parts(endpoint):
    # The source URL becomes permanent notebook metadata. Exclude userinfo,
    # query strings, fragments, ambiguous hosts and path normalization.
    match = len(endpoint) <= 2048 and ENDPOINT.fullmatch(endpoint)
    check(match and all(part not in ('.', '..') for part in match['path'].split('/')),
          'expected an exact public HTTPS feed URL without credentials or query parameters')
    host, port = authority(match, 443)
    return host, port, match['path']


def authority(match, default_port):
    host, port = match['host'], int(match['port'] or default_port)
    check(port <= 65535, 'invalid port')
    try:
        if host.startswith('['):
            host = host[1:-1]
            IPv6Address(host)
        elif re.fullmatch(r'[0-9]+|0[xX][0-9a-fA-F]+', host.split('.')[-1]):
            IPv4Address(host)
        elif len(host) > 253 or not all(DNS_LABEL.fullmatch(part) for part in host.split('.')):
            raise ValueError
    except ValueError:
        raise FeedError('invalid host') from None
    return host, port


def proxy_address(name):
    check(re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]{0,127}', name), 'invalid proxy environment variable')
    value = os.environ.get(name, '')
    match = len(value) <= 2048 and PROXY.fullmatch(value)
    check(match, 'expected an HTTP proxy origin without credentials, path or query')
    return authority(match, 80)


def validate_headers(etag, last_modified):
    # Only these two response headers can become outbound request headers.
    if etag is not None:
        check(isinstance(etag, str) and re.fullmatch(r'(?:W/)?"[!#-~]{0,512}"', etag), 'invalid ETag')
    if last_modified is not None:
        check(isinstance(last_modified, str) and len(last_modified) == 29, 'invalid Last-Modified date')
        try:
            valid = format_datetime(parsedate_to_datetime(last_modified), usegmt=True) == last_modified
        except (TypeError, ValueError, OverflowError):
            valid = False
        check(valid, 'invalid Last-Modified date')


def read_response(response, etag, last_modified):
    def header(name):
        values = response.headers.get_all(name, [])
        if not values:
            return None
        check(len(values) == 1 and len(values[0]) <= 520 and values[0].isascii(),
              'invalid or duplicate HTTP header')
        return values[0].strip(' \t')

    check(response.status in (200, 304), f'RSS request failed with HTTP {response.status}')
    encoding = header('Content-Encoding')
    check(not response.headers.defects and header('Content-Range') is None
          and (encoding is None or encoding.lower() == 'identity'), 'unexpected HTTP response')
    tag, modified = header('ETag'), header('Last-Modified')
    validate_headers(tag, modified)
    if response.status == 304:
        check(etag or last_modified, 'unexpected HTTP 304 without a conditional request')
        if etag and tag:
            check(etag.removeprefix('W/') == tag.removeprefix('W/'), 'inconsistent HTTP 304 ETag')
        if not etag and modified:
            check(last_modified == modified, 'inconsistent HTTP 304 Last-Modified date')
        return None, tag, modified

    media = (header('Content-Type') or '').lower()
    check(re.fullmatch(r'(?:application/(?:rss\+xml|atom\+xml|xml)|text/xml)'
                       r'(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-?8|"utf-?8"))?', media),
          'expected an RSS or XML response')
    length, transfer = header('Content-Length'), header('Transfer-Encoding')
    check(transfer is None or (transfer.lower() == 'chunked' and length is None),
          'unsupported transfer encoding')
    check(length is None or (length.isdecimal() and int(length) <= MAX_BYTES),
          'invalid or oversized response length')
    body = bytearray()
    while chunk := response.read(min(65536, MAX_BYTES + 1 - len(body))):
        body.extend(chunk)
        check(len(body) <= MAX_BYTES, 'RSS response exceeds 4 MiB')
    check(body and (length is None or len(body) == int(length)), 'empty or truncated RSS response')
    return bytes(body), tag, modified


def fetch_feed(endpoint, *, etag=None, last_modified=None, proxy_env=None):
    host, port, path = endpoint_parts(endpoint)
    validate_headers(etag, last_modified)
    headers = {'Accept': 'application/rss+xml, application/xml, text/xml',
               'Accept-Encoding': 'identity', 'Connection': 'close', 'User-Agent': 'TinyBrain-RSS/1'}
    if etag:
        headers['If-None-Match'] = etag
    if last_modified:
        headers['If-Modified-Since'] = last_modified
    peer = (host, port)
    if proxy_env is not None:
        check(':' not in host, 'proxy mode requires a DNS or IPv4 feed host')
        peer = proxy_address(proxy_env)
    try:
        with closing(HTTPSConnection(*peer, timeout=30, context=ssl.create_default_context())) as conn:
            if proxy_env is not None:
                # CONNECT carries only the destination. The feed path and
                # validators are sent after TLS verifies the origin hostname.
                conn.set_tunnel(host, port)
            conn.request('GET', path, headers=headers)
            with conn.getresponse() as response:
                return read_response(response, etag, last_modified)
    except FeedError:
        raise
    except (HTTPException, OSError, ValueError, OverflowError):
        raise FeedError('RSS HTTPS request failed') from None


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def exists(path, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    check(expected(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
          'unsafe cache entry')
    return True


def read(path, limit):
    check(exists(path), 'missing cached input')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    check(0 < len(data) <= limit, 'empty or oversized cache entry')
    return data


def native(args, command, directory):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'HOME', 'USERPROFILE', 'PATH')}
    result = subprocess.run([args.binary.absolute(), '--data-dir', directory.absolute(), 'datasets', *command],
                            env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    check(result.returncode == 0, 'native RSS operation failed, check the input and notebook')
    return json.loads(result.stdout)


def command(args, directory, receipt):
    return ['import-rss', receipt['snapshot_id'], '--file', (directory/'feed.xml').absolute(),
            '--source', args.endpoint, f'--namespace={args.namespace}', f'--license={args.license}',
            '--edition', receipt['edition'], '--sha256', receipt['sha256']]


def review(args, directory, body, status, etag, last_modified, after_id):
    # A changed validator or an additional poll does not change snapshot identity.
    validate_headers(etag, last_modified)
    check(after_id is None or re.fullmatch('[0-9a-f]{64}', after_id), 'invalid prior review ID')
    check(status == 200 or (status == 304 and after_id and (etag or last_modified)), 'invalid HTTP receipt')
    source = digest(encode([args.endpoint, args.namespace, args.license]))
    sha = digest(body)
    receipt = dict(format=FORMAT, parser=PARSER, source_sha256=source, status=status,
                   snapshot_id='rss-' + digest(encode([source, sha])), sha256=sha, bytes=len(body),
                   edition=sha, etag=etag, last_modified=last_modified, after_review_id=after_id)
    dry = native(args, [*command(args, directory, receipt), '--dry-run'], directory/'unused')
    meta = dry['metadata']
    check(dry['dry_run'] is True and dry['parser'] == PARSER and dry['sha256'] == sha
          and dry['bytes'] == len(body) and meta['namespace'] == args.namespace
          and meta['edition'] == sha and meta['license'] == args.license
          and type(meta['count']) is int and meta['count'] >= 0 and isinstance(meta['rss'], dict),
          'native validation disagrees with staged RSS document')
    receipt.update(count=meta['count'], metadata_sha256=digest(encode(meta)))
    receipt['review_id'] = digest(encode(receipt))
    return receipt, meta


def replay(args, directory):
    check(exists(directory, True), 'missing cache directory')
    raw = read(directory/'receipt.json', 8192)
    saved = json.loads(raw)
    body = read(directory/'feed.xml', MAX_BYTES)
    receipt, meta = review(args, directory, body, saved['status'], saved['etag'],
                           saved['last_modified'], saved['after_review_id'])
    check(encode(receipt) == raw, 'cached RSS document, receipt or source differs')
    return receipt, meta, body


def save(path, data):
    # The temporary directory and both files remain private even when the
    # caller pre-created an empty cache directory with broader permissions.
    with path.open('xb') as out:
        if os.name != 'nt':
            os.fchmod(out.fileno(), 0o600)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def stage(args, subscription):
    prior, _, old = replay(args, args.after) if args.after else ({}, None, None)
    if prior and subscription:
        subscription.check_prior(prior)
    cache = args.directory
    if exists(cache, True) and any(cache.iterdir()):
        receipt, meta, body = replay(args, cache)
        if prior:
            check(receipt['after_review_id'] == prior['review_id']
                  and (receipt['status'] != 304 or body == old), 'previous RSS acquisition differs')
        return receipt, meta, False

    check(args.fetch, 'missing cache, use --fetch to authorize acquisition')
    cache.mkdir(mode=0o700, exist_ok=True)
    body, tag, modified = fetch_feed(args.endpoint, etag=prior.get('etag'),
                                     last_modified=prior.get('last_modified'), proxy_env=args.proxy_env)
    status = 200
    if body is None:
        check(prior.get('etag') or prior.get('last_modified'), 'unexpected HTTP 304')
        status, body = 304, old
        tag, modified = tag or prior['etag'], modified or prior['last_modified']
    # Validate before publishing either file. Exclusive links never replace a
    # concurrently written acquisition. An incomplete pair cannot be replayed.
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        staging = Path(tmp)
        save(staging/'feed.xml', body)
        receipt, meta = review(args, staging, body, status, tag, modified, prior.get('review_id'))
        save(staging/'receipt.json', encode(receipt))
        for name in ('feed.xml', 'receipt.json'):
            os.link(staging/name, cache/name)
    return receipt, meta, True


def run(args):
    endpoint_parts(args.endpoint)
    check(re.fullmatch('[a-zA-Z0-9_.-]{1,128}', args.namespace) and args.license.strip()
          and len(args.license.encode()) <= 512, 'invalid namespace or license')
    check(args.fetch or args.proxy_env is None, '--proxy-env requires --fetch')
    check(args.sync == bool(args.data_dir), '--sync and --data-dir must be supplied together')
    if args.review_id is not None:
        check(args.sync and not args.fetch and re.fullmatch('[0-9a-f]{64}', args.review_id),
              '--review-id requires offline --sync and a SHA-256 digest')
    paths = [p.resolve() for p in (args.directory, args.after, args.data_dir) if p]
    for i, a in enumerate(paths):
        check(all(not a.is_relative_to(b) and not b.is_relative_to(a) for b in paths[:i]),
              'keep caches and notebook in separate directories')
    subscription = preflight(args, native, check, 'RSS', PARSER)
    receipt, meta, fetched = stage(args, subscription)
    if subscription:
        subscription.check_fetch(fetched)
    if args.review_id is not None:
        check(receipt['review_id'] == args.review_id, 'review ID mismatch')
    # Conditional validators are private cache state, not terminal output.
    result = {k: v for k, v in receipt.items() if k not in ('etag', 'last_modified')}
    if args.sync:
        publish = command(args, args.directory, receipt)
        if subscription:
            subscription.guard_import(publish, receipt)
        imported = native(args, publish, args.data_dir)
        snapshot = imported['snapshot']
        check(all(snapshot[k] == receipt[k] for k in ('snapshot_id', 'sha256', 'parser', 'bytes'))
              and snapshot['source'] == args.endpoint and all(snapshot[k] == v for k, v in meta.items())
              and (not subscription or snapshot['engagement_id'] == subscription.owner),
              'unexpected RSS import receipt')
        verified = native(args, ['verify', receipt['snapshot_id']], args.data_dir)
        check(verified['snapshot'] == snapshot, 'imported RSS snapshot failed verification')
        result.update(created=imported['created'], engagement_id=snapshot['engagement_id'])
        if subscription:
            result.update(subscription=subscription.refresh(receipt), fetched=fetched)
    return result


class Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error('invalid RSS arguments, see --help')


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('directory', type=Path, help='private cache outside the notebook, one directory per poll')
    parser.add_argument('--endpoint', required=True, help='exact public HTTPS feed URL, no query or credentials')
    parser.add_argument('--namespace', required=True, help='stable name for the feed')
    parser.add_argument('--license', required=True, help='terms or usage restrictions for this source')
    parser.add_argument('--binary', required=True, type=Path, help='local TinyBrain executable with import-rss')
    parser.add_argument('--fetch', action='store_true', help='authorize a single request to the selected endpoint')
    parser.add_argument('--proxy-env', help='variable containing an HTTP CONNECT proxy origin for --fetch')
    parser.add_argument('--after', type=Path, help='prior acquisition for a conditional request')
    parser.add_argument('--sync', action='store_true', help='import the validated feed into the notebook')
    parser.add_argument('--data-dir', type=Path, help='initialized notebook for --sync')
    parser.add_argument('--review-id', help='require this exact prior review for offline --sync')
    parser.add_argument('--subscription', help='refresh this RSS subscription after a verified --sync')
    parser.add_argument('--expect-state-id', help='require the state ID from datasets subscription-status')
    try:
        result = run(parser.parse_args(argv))
    except FeedError as exc:
        print(f'rss-feed: {exc}', file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RuntimeError,
            subprocess.SubprocessError, KeyboardInterrupt):
        print('rss-feed: interrupted, inaccessible cache or invalid native reply', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
