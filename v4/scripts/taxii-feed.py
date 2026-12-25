"""Stage one TAXII 2.1 Get Objects traversal. Only --fetch can contact the endpoint."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from uuid import NAMESPACE_URL, uuid5

from feed_subscription import preflight
from taxii_pages import (MAX_BUNDLE_BYTES, MAX_BUNDLE_OBJECTS, MAX_OBJECTS, MAX_PAGE_BYTES,
                         TaxiiError, bundle_objects, parse_page, timestamp)
from taxii_transport import fetch_page, validate_endpoint


MAX_TRANSFER = 128 * 1024**2
MAX_PAGES = 4096
MAX_META = 16 * 1024
FORMAT = 'tinybrain.taxii.v1'
PARSER = 'tinybrain.stix.v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def check(condition, message):
    if not condition:
        raise TaxiiError(message)


def exists(path, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    check(expected(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
          'unsafe cache entry')
    return True


def read(path, maximum):
    check(exists(path), 'missing cached input')
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    check(len(data) <= maximum, 'oversized cache entry')
    return data


def publish(path, data):
    """No replacement or partially written file, including on concurrent retry."""
    if exists(path):
        check(read(path, len(data)) == data, 'cached contents differ, use a new directory')
        return
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.part-', delete=False)
    try:
        with temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary.name, path)
    finally:
        os.unlink(temporary.name)


def metadata(raw):
    try:
        value = json.loads(raw)
        if isinstance(value, dict) and encode(value) == raw:
            return value
    except (ValueError, OverflowError, RecursionError):
        pass
    raise TaxiiError('invalid cache metadata')


def baseline(directory, source):
    """Use the exact locally reviewed bundle. Earlier page files are not needed to read it."""
    if directory is None:
        return {}, []
    check(exists(directory, True), 'missing prior cache')
    prior = metadata(read(directory/'receipt.json', MAX_META))
    identity = prior.pop('review_id', None)
    check(identity == digest(encode(prior)) and prior.get('format') == FORMAT and prior.get('complete') is True,
          'invalid prior receipt')
    check(prior.get('source_sha256') == source, 'prior endpoint, namespace or license differs')
    check(prior.get('objects') and prior.get('last_added'), 'prior acquisition has no dated objects')
    timestamp(prior['last_added'])
    data = read(directory/'bundle.json', MAX_BUNDLE_BYTES)
    check(digest(data) == prior.get('sha256'), 'prior bundle digest mismatch')
    objects = bundle_objects(data)
    check(len(objects) == prior['objects'], 'prior object count mismatch')
    prior['review_id'] = identity
    return prior, objects


def checkpoint(body, first, last, previous):
    # Bind dates to the exact HTTP entity and the preceding checkpoint. The
    # raw envelope may contain an opaque server cursor. Keep this file private.
    record = encode(dict(first=first, last=last, previous=previous)) + b'\n' + body
    return digest(record).encode() + b'\n' + record


def replay(path, previous):
    checksum, _, record = read(path, MAX_PAGE_BYTES + 1024).partition(b'\n')
    check(checksum == digest(record).encode(), 'damaged TAXII checkpoint')
    header, sep, body = record.partition(b'\n')
    check(sep and len(header) <= 512, 'invalid TAXII checkpoint header')
    fields = metadata(header)
    check(fields.get('previous') == previous and set(fields) == {'first', 'last', 'previous'},
          'checkpoint belongs to a different traversal')
    return body, fields['first'], fields['last']


def next_date(first, last, count, after, previous):
    if not count and first is None and last is None:
        return previous
    start, end = timestamp(first), timestamp(last)
    check(start <= end, 'inverted TAXII date range')
    check(count != 1 or start == end, 'conflicting TAXII dates for a single object')
    if not count:
        return previous
    check(after is None or start > timestamp(after), 'TAXII page does not follow added_after')
    check(previous is None or start >= timestamp(previous), 'TAXII page dates moved backwards')
    return last


def acquire(args, source, prior, objects):
    cache = args.directory
    after = prior.get('last_added')
    plan = dict(format=FORMAT, source_sha256=source, limit=args.limit,
                after_review_id=prior.get('review_id'), added_after=after)
    if not exists(cache, True):
        check(args.fetch, 'cache missing, use --fetch for an explicit acquisition')
        cache.mkdir(mode=0o700)
    plan_path = cache/'request.json'
    # Bind retries to the same credential selector without storing a secret or
    # its hash. Offline checks do not need the variable to exist.
    if args.fetch:
        selector = digest(args.auth_env.encode()) if args.auth_env else None
    else:
        selector = metadata(read(plan_path, MAX_META))['auth_selector_sha256']
    check(selector is None or re.fullmatch('[0-9a-f]{64}', selector), 'invalid credential selector')
    check(not prior or prior['auth_selector_sha256'] == selector, 'prior credential selector differs')
    plan['auth_selector_sha256'] = selector
    if not exists(plan_path):
        check(args.fetch and all(f.name.startswith('.part-') for f in cache.iterdir()),
              'start with an empty private cache directory')
        publish(plan_path, encode(plan))
    check(read(plan_path, MAX_META) == encode(plan), 'cache request differs, use a new directory')
    pages = sorted(p.name for p in cache.iterdir() if p.name.startswith('page-'))
    check(len(pages) <= MAX_PAGES and pages == [f'page-{i:04d}' for i in range(1, len(pages) + 1)],
          'invalid checkpoint sequence')
    sealed = exists(cache/'receipt.json')
    check(not args.review_id or sealed, 'missing review receipt')
    chain = digest(encode(plan))
    base = {digest(o) for o in objects}
    total = sum(len(o) + 2 for o in objects)
    received, tokens = set(), set()
    token, last = None, after
    downloaded = transferred = 0
    for i in range(1, MAX_PAGES + 1):
        path = cache/f'page-{i:04d}'
        cached = i <= len(pages)
        if cached:
            raw, first, end = replay(path, chain)
        else:
            check(not sealed and not exists(cache/'bundle.json'), 'missing page from a completed acquisition')
            check(args.fetch, 'incomplete acquisition, resume with --fetch')
            if downloaded == args.max_pages:
                return dict(complete=False, pages=i - 1, received=len(received), objects=len(objects)), bool(downloaded)
            check(transferred < MAX_TRANSFER, 'TAXII transfer budget exhausted')
            raw, first, end = fetch_page(args.endpoint, limit=args.limit, added_after=after,
                                         next_token=token, auth_env=args.auth_env, max_bytes=MAX_TRANSFER - transferred)
            downloaded += 1
        transferred += len(raw)
        check(transferred <= MAX_TRANSFER, 'TAXII transfer exceeds 128 MiB')
        page = parse_page(raw)
        check(len(page.objects) <= args.limit, 'TAXII response exceeds requested limit')
        last = next_date(first, end, len(page.objects), after, last)
        token = page.next_token
        if page.more:
            check(token not in tokens, 'repeated TAXII continuation')
            tokens.add(token)
        # The default version filter is last. Multiple versions of an ID
        # belong in separate acquisitions, never in this single traversal.
        for ident, obj in zip(page.ids, page.objects, strict=True):
            check(ident not in received, 'duplicate STIX ID in TAXII traversal')
            received.add(ident)
            if digest(obj) in base:
                continue
            total += len(obj) + 2
            check(total <= MAX_BUNDLE_BYTES and len(objects) < MAX_BUNDLE_OBJECTS, 'STIX bundle limit exceeded')
            objects.append(obj)
        packed = checkpoint(raw, first, end, chain)
        if not cached:
            publish(path, packed)
        chain = digest(packed)
        if not page.more:
            check(i >= len(pages), 'unexpected cached pages after final response')
            return dict(**plan, complete=True, pages=i, pages_sha256=chain, received=len(received),
                        objects=len(objects), last_added=last, transferred_bytes=transferred), bool(downloaded)
    raise TaxiiError('too many TAXII pages')


def native(args, command, directory):
    # The credential is only for the HTTPS client. Do not inherit the helper's
    # complete environment or echo errors containing publisher-controlled data.
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'HOME', 'USERPROFILE', 'PATH')
           and k.upper() != (args.auth_env or '').upper()}
    result = subprocess.run([args.binary.absolute(), '--data-dir', directory.absolute(), 'datasets', *command],
                            env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    check(result.returncode == 0, 'native STIX operation failed, check the bundle and notebook')
    try:
        return json.loads(result.stdout)
    except (ValueError, RecursionError):
        raise TaxiiError('invalid TinyBrain reply') from None


def assemble(args, receipt, prior, objects):
    # The bundle wrapper is synthetic. Only the object slices are publisher
    # bytes. Identical cumulative content produces an identical bundle.
    content = b',\n'.join(objects)
    uid = uuid5(NAMESPACE_URL, FORMAT + ':' + digest(content))
    bundle = b'{"type":"bundle","id":"bundle--' + str(uid).encode() + b'","objects":[' + content + b']}'
    check(len(bundle) <= MAX_BUNDLE_BYTES, 'STIX bundle exceeds 64 MiB')
    sha = digest(bundle)
    edition = prior['edition'] if sha == prior.get('sha256') else receipt['last_added']
    snapshot_id = 'taxii-' + digest(encode([receipt['source_sha256'], edition, sha]))
    path = args.directory/'bundle.json'
    publish(path, bundle)
    command = ['import-stix', snapshot_id, '--file', path.absolute(), '--source', args.endpoint,
               f'--namespace={args.namespace}', f'--license={args.license}', '--edition', edition,
               '--sha256', sha]
    dry = native(args, [*command, '--dry-run'], args.directory/'unused')
    expected = dict(namespace=args.namespace, edition=edition, license=args.license)
    meta = dry['metadata']
    check(dry['dry_run'] is True and dry['parser'] == PARSER and dry['sha256'] == sha
          and dry['bytes'] == len(bundle) and all(meta[k] == v for k, v in expected.items())
          and meta['stix']['objects'] == len(objects) and meta['stix']['bundle_id'] == f'bundle--{uid}',
          'native validation disagrees with staged bundle')
    receipt.update(sha256=sha, edition=edition, snapshot_id=snapshot_id, bytes=len(bundle),
                   count=meta['count'], parser=dry['parser'], unresolved_references=meta['stix']['unresolved_references'])
    return command, meta


def run(args):
    validate_endpoint(args.endpoint)
    check(re.fullmatch('[a-zA-Z0-9_.-]{1,128}', args.namespace) and args.license.strip()
          and len(args.license.encode()) <= 512, 'invalid namespace or license')
    check(1 <= args.limit <= MAX_OBJECTS, 'invalid page limit')
    if args.max_pages is not None:
        check(1 <= args.max_pages <= MAX_PAGES, 'invalid page budget')
    if args.auth_env is not None:
        check(re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]{0,127}', args.auth_env), 'invalid authorization variable')
    check(args.fetch or (args.auth_env is None and args.max_pages is None), 'network options require --fetch')
    check(args.sync == bool(args.data_dir), '--sync and --data-dir must be supplied together')
    if args.review_id is not None:
        check(args.sync and not args.fetch and re.fullmatch('[0-9a-f]{64}', args.review_id),
              '--review-id requires offline --sync and a SHA-256 digest')
    for directory in (args.directory, args.after):
        if directory and args.data_dir:
            a, b = directory.resolve(), args.data_dir.resolve()
            check(not a.is_relative_to(b) and not b.is_relative_to(a), 'keep cache and notebook separate')
    subscription = preflight(args, native, check, 'TAXII', PARSER, require_after=True)
    source = digest(encode([args.endpoint, args.namespace, args.license]))
    prior, objects = baseline(args.after, source)
    if subscription:
        subscription.check_prior(prior)
    receipt, fetched = acquire(args, source, prior, objects)
    if subscription:
        subscription.check_fetch(fetched)
    if not receipt['complete']:
        if subscription:
            receipt.update(fetched=fetched)
        return receipt
    if subscription and subscription.retry:
        # A lost confirmation implies a previously sealed traversal. A stale
        # state ID must never finish staging an unreviewed checkpoint.
        check(exists(args.directory/'receipt.json'), 'missing review receipt')
    if objects:
        command, meta = assemble(args, receipt, prior, objects)
    receipt['review_id'] = digest(encode(receipt))
    publish(args.directory/'receipt.json', encode(receipt))
    if args.review_id is not None:
        check(receipt['review_id'] == args.review_id, 'review ID mismatch')
    if args.sync and objects:
        if subscription:
            subscription.guard_import(command, receipt)
        imported = native(args, command, args.data_dir)
        snapshot = imported['snapshot']
        check(snapshot['snapshot_id'] == receipt['snapshot_id'] and snapshot['sha256'] == receipt['sha256']
              and snapshot['parser'] == receipt['parser'] and snapshot['source'] == args.endpoint
              and all(snapshot[k] == v for k, v in meta.items())
              and (not subscription or snapshot['engagement_id'] == subscription.owner),
              'unexpected STIX import receipt')
        verified = native(args, ['verify', receipt['snapshot_id']], args.data_dir)
        check(verified['snapshot'] == snapshot, 'imported snapshot failed verification')
        receipt.update(created=imported['created'], engagement_id=snapshot['engagement_id'])
        if subscription:
            receipt.pop('auth_selector_sha256')
            receipt.update(subscription=subscription.refresh(receipt), fetched=fetched)
    return receipt


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can quote a malformed URL or a secret passed by mistake.
        super().error('invalid TAXII arguments, see --help')


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('directory', type=Path, help='private cache for this traversal, outside the notebook')
    parser.add_argument('--endpoint', required=True, help='exact HTTPS collection objects URL, including trailing slash')
    parser.add_argument('--namespace', required=True, help='stable collection name for comparing snapshots')
    parser.add_argument('--license', required=True, help='terms or usage restrictions for this source')
    parser.add_argument('--binary', required=True, type=Path, help='local TinyBrain executable with import-stix')
    parser.add_argument('--fetch', action='store_true', help='authorize requests to this endpoint only')
    parser.add_argument('--auth-env', help='environment variable containing a Basic or Bearer Authorization value')
    parser.add_argument('--limit', type=int, default=500, help='requested objects per page (1 to 1000, default 500)')
    parser.add_argument('--max-pages', type=int, help='pause after this many new pages')
    parser.add_argument('--after', type=Path, help='prior complete cache to extend with later additions')
    parser.add_argument('--sync', action='store_true', help='import the completed bundle into the notebook')
    parser.add_argument('--data-dir', type=Path, help='initialized notebook for --sync')
    parser.add_argument('--review-id', help='require an exact prior review for offline --sync')
    parser.add_argument('--subscription', help='refresh this TAXII subscription after a verified --sync with --after')
    parser.add_argument('--expect-state-id', help='require the state ID from datasets subscription-status')
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except TaxiiError as exc:
        print(f'taxii-feed: {exc}', file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RuntimeError,
            subprocess.SubprocessError, KeyboardInterrupt):
        print('taxii-feed: interrupted, inaccessible cache or invalid native reply', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
