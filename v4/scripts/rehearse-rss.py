"""Check RSS acquisition, immutable originals and read-only queries with synthetic feeds."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import timezone
from email.utils import parsedate_to_datetime
import hashlib
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch
import xml.etree.ElementTree as ET

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, read, run


ENDPOINT = 'https://example.invalid/feed.xml'
NAMESPACE = 'demo.rss'
FIXTURES = ROOT / 'tests/rss'
HELPER = ROOT / 'scripts/rss-feed.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_rows(result, raw):
    """Compare every native projection and byte range with the small known XML fixtures."""
    snapshot = result['snapshot']
    assert snapshot['source'] == ENDPOINT and snapshot['publisher_authenticated'] is False
    assert snapshot['namespace'] == NAMESPACE and snapshot['license'] == 'MIT'
    assert snapshot['sha256'] == sha(raw) and snapshot['bytes'] == len(raw)
    assert snapshot['parser'] == 'tinybrain.rss.v1' and snapshot['count'] == 3
    assert snapshot['rss']['title'] == 'Updates & notices' and snapshot['rss']['undated_items'] == 1
    assert snapshot['rss']['link'] == 'https://example.invalid/updates'
    rows = {r['id']: r for r in result['records']}
    assert len(rows) == 3 and result['next_after'] is None
    for match in re.finditer(rb'<item>.*?</item>', raw, re.DOTALL):
        item = ET.fromstring(match.group())
        key = 'guid' if item.find('guid') is not None else 'link'
        identity = json.dumps([NAMESPACE, key, item.findtext(key)], ensure_ascii=False, separators=(',', ':'))
        ident = 'rss-' + sha(identity.encode())
        row = rows.pop(ident)
        assert row['kind'] == 'rss-item' and row['identity_source'] == key
        assert row['citation'] == dict(id=ident, offset=match.start(), bytes=len(match.group()),
                                       sha256=sha(match.group()))
        for field in ('title', 'link', 'guid', 'description', 'author'):
            assert row[field] == item.findtext(field)
        assert row['categories'] == [tag.text for tag in item.findall('category')]
        assert row['pub_date'] == item.findtext('pubDate')
        if row['pub_date']:
            utc = parsedate_to_datetime(row['pub_date']).astimezone(timezone.utc)
            assert row['published_utc'] == utc.strftime('%Y-%m-%dT%H:%M:%SZ')
        else:
            assert row['published_utc'] is None
    assert not rows


def helper(binary):
    """Stub only delivery. All validation, import and monitoring use the real binary."""
    spec = importlib.util.spec_from_file_location('rss_feed', HELPER)
    feed = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = feed
    spec.loader.exec_module(feed)

    def invoke(cache, *flags, response=None, after=None, error=None, endpoint=ENDPOINT):
        args = [str(cache), '--endpoint', endpoint, '--binary', str(binary),
                '--namespace', NAMESPACE, '--license', 'MIT', *flags]
        if after:
            args.extend(['--after', str(after)])
        if response:
            args.append('--fetch')
        out, err = StringIO(), StringIO()
        with patch.object(feed, 'fetch_feed', return_value=response) as fetch:
            if isinstance(response, Exception):
                fetch.side_effect = response
            with redirect_stdout(out), redirect_stderr(err):
                code = feed.main(args)
            if response:
                fetch.assert_called_once()
                assert fetch.call_args.args[0] == ENDPOINT
                if after:
                    expected = json.loads((after / 'receipt.json').read_bytes())['etag']
                    assert expected and fetch.call_args.kwargs['etag'] == expected
            else:
                fetch.assert_not_called()
        if error:
            assert code and error in err.getvalue() and not out.getvalue()
            return
        assert code == 0, err.getvalue()
        return json.loads(out.getvalue())

    return invoke


def reviewed_update(binary, work, notebook, raw):
    invoke = helper(binary)
    cache = work / 'reviewed'
    review = invoke(cache, response=(raw, '"review-2"', None))
    assert review['sha256'] == sha(raw) and review['status'] == 200
    assert review['review_id'] == invoke(cache)['review_id']
    sync = ['--sync', '--data-dir', str(notebook), '--review-id']
    before = file_hashes(notebook)
    invoke(cache, *sync, '0'*64, error='review ID mismatch')
    assert file_hashes(notebook) == before
    created = invoke(cache, *sync, review['review_id'])
    assert created['created'] and created['snapshot_id'] == review['snapshot_id']
    again = work / 'unchanged'
    cached = invoke(again, after=cache, response=(None, None, None))
    assert cached['status'] == 304 and cached['sha256'] == review['sha256']
    retry = invoke(again, *sync, cached['review_id'], after=cache)
    assert not retry['created'] and retry['snapshot_id'] == created['snapshot_id']
    return created['snapshot_id']


def subscription_refresh(binary, work, first, second):
    """A failed check must leave the last good edition and saved query intact."""
    notebook = work / 'monitor'
    read(binary, '--data-dir', notebook, 'init')
    invoke = helper(binary)
    old_cache, new_cache = work / 'poll 1', work / 'poll 2'
    sync = ('--sync', '--data-dir', str(notebook))

    def cli(*args):
        return read(binary, '--data-dir', notebook, 'datasets', *args)

    def status():
        return cli('subscription-status', 'news')

    def refresh(state):
        return (*sync, '--subscription', 'news', '--expect-state-id', state['state_id'])

    first_poll = invoke(old_cache, *sync, response=(first.read_bytes(), '"review-1"', None))
    original = first_poll['snapshot_id']
    saved = cli('save-search', '--name', 'windows', 'search-across', '--snapshot-id', original,
                '--text', 'maintenance')
    initial = cli('subscribe', 'news', '--snapshot-id', original, '--search', 'windows', '--inbox')
    assert initial['outcome'] == 'initial' and initial['last_update'] is None
    initial_status = status()
    assert initial_status['state_id'] == initial['state_id']
    assert initial_status['current']['snapshot_id'] == original
    guard = refresh(initial)

    # A different source or stale guard must fail before opening the connection.
    files = file_hashes(notebook)
    invoke(work / 'foreign', *guard, '--fetch', endpoint='https://other.invalid/feed.xml',
           error='source mismatch')
    invoke(work / 'offline', *guard, after=old_cache, response=OSError('unavailable'), error='rss-feed:')
    invoke(work / 'truncated', *guard, after=old_cache, response=(b'<rss>', '"bad"', None),
           error='native RSS operation failed')
    wrong = subprocess.run([binary, '--data-dir', notebook, 'datasets', 'import-rss', 'wrong-owner',
                            '--source', ENDPOINT, '--namespace', NAMESPACE, '--edition', '2', '--license', 'MIT',
                            '--file', second, '--sha256', digest(second),
                            '--expected-engagement', '00000000-0000-0000-0000-000000000000'],
                           capture_output=True, timeout=60)
    assert wrong.returncode > 0 and not wrong.stdout and b'engagement identity changed' in wrong.stderr
    assert not cli('list-inbox')['items']
    assert status() == initial_status and file_hashes(notebook) == files

    update = invoke(new_cache, *guard, after=old_cache, response=(second.read_bytes(), '"review-2"', None))
    assert update['created'] and update['fetched'] and update['status'] == 200
    updated = update['subscription']
    assert updated['applied'] and updated['outcome'] == 'updated'
    assert updated['current']['snapshot_id'] == update['snapshot_id'] and updated['current']['sha256'] == digest(second)
    result, = updated['last_update']['results']
    assert result['name'] == 'windows' and result['saved_id'] == saved['saved_id']
    assert result['counts'] == dict(added=1, changed=1, removed=1, unchanged=0)
    comparison = cli('diff-search', 'windows', '--replace', original + '=' + update['snapshot_id'])
    assert result['counts'] == comparison['counts']
    item, = cli('list-inbox')['items']
    assert item['search'] == 'windows' and item['state_id'] == updated['state_id']
    assert cli('diff-inbox-item', item['item_id'])['changes'] == comparison['changes']
    latest = status()
    assert latest['state_id'] == updated['state_id'] != initial['state_id']

    # Recover a lost confirmation offline. Neither a stale online request nor
    # a conditional request using the old edition's cache may roll it back.
    retry = invoke(new_cache, *guard, '--review-id', update['review_id'], after=old_cache)
    assert not retry['fetched'] and not retry['created'] and not retry['subscription']['applied']
    invoke(work / 'stale', *guard, '--fetch', error='state mismatch')
    invoke(work / 'outdated', *refresh(latest), '--fetch', after=old_cache, error='prior RSS cache')
    assert status() == latest

    same = invoke(work / 'poll 3', *refresh(latest), after=new_cache, response=(None, None, None))
    assert same['fetched'] and same['status'] == 304 and not same['created']
    unchanged = same['subscription']
    assert unchanged['applied'] and unchanged['outcome'] == 'unchanged'
    assert unchanged['last_update'] == latest['last_update'] and unchanged['current'] == latest['current']
    assert unchanged['checked_unix_ms'] >= latest['checked_unix_ms']
    assert status()['state_id'] == unchanged['state_id'] != updated['state_id']
    assert cli('list-inbox')['items'] == [item]
    assert len(cli('list')['snapshots']) == 2
    assert cli('run-search', 'windows')['pin'] == saved['pin']


def exercise(binary, work):
    notebook = work / 'notebook'
    first, second = (FIXTURES / f'review-{n}.xml' for n in (1, 2))
    before = 'rss.1'

    def cli(*args):
        return read(binary, '--data-dir', notebook, *args)

    def reject(*args):
        failed = subprocess.run([binary, '--data-dir', notebook, *args], capture_output=True, timeout=60)
        assert failed.returncode > 0 and not failed.stdout

    def ingest(path):
        return ('datasets', 'import-rss', before, '--source', ENDPOINT, '--namespace', NAMESPACE,
                '--edition', '1', '--license', 'MIT', '--file', path)

    dry = cli(*ingest(first), '--dry-run')
    assert not notebook.exists() and dry['dry_run'] and dry['sha256'] == digest(first)
    assert dry['metadata']['rss']['last_build_utc'] == '2026-01-02T08:00:00Z'
    cli('init')
    empty = file_hashes(notebook)
    reject(*ingest(first), '--sha256', '0'*64)
    malformed = work / 'incomplete.xml'
    malformed.write_bytes(first.read_bytes().split(b'</channel>')[0])
    reject(*ingest(malformed), '--sha256', digest(malformed))
    assert file_hashes(notebook) == empty

    publish = (*ingest(first), '--sha256', dry['sha256'])
    original = cli(*publish)
    assert original['created'] and original['snapshot']['rss'] == dry['metadata']['rss']
    assert cli(*publish) == dict(original, created=False)
    baseline = cli('datasets', 'search', before)
    after = reviewed_update(binary, work, notebook, second.read_bytes())
    current = cli('datasets', 'search', after)
    assert cli('datasets', 'search', before) == baseline and len(cli('datasets', 'list')['snapshots']) == 2
    for result, path in ((baseline, first), (current, second)):
        check_rows(result, path.read_bytes())
        assert cli('datasets', 'verify', result['snapshot']['snapshot_id'])['snapshot'] == result['snapshot']

    old, removed, guide = baseline['records']
    added, revised, moved = current['records']
    assert old['published_utc'] == '2026-01-01T22:30:00Z'
    assert added['source'] == dict(title='Partner notices', url='https://example.invalid/partners.xml')
    assert old['id'] == revised['id'] and old['link'] != revised['link']
    assert guide['id'] == moved['id'] and guide['citation']['offset'] != moved['citation']['offset']
    diff = cli('datasets', 'diff', before, after)
    assert diff['counts'] == dict(added=1, removed=1, changed=1, unchanged=1)
    assert {c['id']: c['change'] for c in diff['changes']} == {
        added['id']: 'added', removed['id']: 'removed', revised['id']: 'changed'}

    search = ('datasets', 'search', after)
    assert cli(*search, '--kind', 'rss-item', '--text', 'postponed')['records'] == [revised]
    since, until = '2026-01-02T12:00:00+02:00', '2026-01-03T07:00:00Z'
    dated = cli(*search, '--published-since', since, '--published-before', until)
    assert dated['records'] == [revised]
    assert cli(*search, '--published-before', until)['records'] == [revised]
    reject(*search, '--published-since', until, '--published-before', since)
    assert cli(*search, '--category', 'Operations')['records'] == [revised]
    assert not cli(*search, '--category', 'operations')['records']
    page = cli(*search, '--limit', '1')
    assert page['records'] == [added] and page['next_after']
    reject(*search, '--after', page['next_after'], '--published-since', since)
    reject(*search, '--after', page['next_after'], '--category', 'Operations')

    backup, restored = work / 'backup', work / 'restored'
    receipt = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    for key, path in ((before, first), (after, second)):
        assert run(binary, '--data-dir', restored, 'artifact', 'get', key) == path.read_bytes()
    files = file_hashes(restored)
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def query(tool, **kwargs):
            return request('tools/call', dict(name=tool, arguments=kwargs))['result']['structuredContent']

        assert query('diff_datasets', before_id=before, after_id=after) == diff
        assert query('search_dataset', snapshot_id=before) == baseline
        assert query('search_dataset', snapshot_id=after) == current
        assert query('search_dataset', snapshot_id=after, published_since=since, published_before=until) == dated
        assert query('search_dataset', snapshot_id=after, category='Operations')['records'] == [revised]
        assert query('search_dataset', snapshot_id=after, after=page['next_after'])['records'] == [revised, moved]
    assert file_hashes(restored) == files

    subscription_refresh(binary, work, first, second)
    return dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                query_sha256=digest(ROOT / 'src/datasets/query.rs'),
                feed_subscription_sha256=digest(ROOT / 'scripts/feed_subscription.py'),
                rss_feed_sha256=digest(HELPER), rss_parser_sha256=digest(ROOT / 'src/datasets/rss.rs'),
                fixtures={p.name: digest(p) for p in (first, second)}, synthetic_rss=True,
                checked_citations=6, diff=diff['counts'], conditional_retry_reused=True,
                restored_originals_match=True, restored_mcp_matches_cli=True, subscription_refresh_checked=True,
                inbox_change_verified=True)


def scale(binary, work):
    """Check the item limit and page across ties, then reverse the exact same item bytes."""
    notebook, feed = work / 'scale-book', work / 'large.xml'

    def cli(*args):
        return read(binary, '--data-dir', notebook, *args)

    def ingest(key, items):
        data = (b'<rss version="2.0"><channel><title>Notices</title><link>https://example.invalid/</link>'
                b'<description/>' + b''.join(items) + b'</channel></rss>')
        feed.write_bytes(data)
        return ('datasets', 'import-rss', key, '--source', ENDPOINT, '--namespace', NAMESPACE,
                '--edition', key, '--license', 'MIT', '--file', feed, '--sha256', sha(data))

    def item(i):
        date = f'<pubDate>Thu, 01 Jan 2026 {i % 19:02d}:00:00 GMT</pubDate>' if i % 10 else ''
        return (f'<item><guid isPermaLink="false">notice.{i}</guid><title>Review {i} Δ</title>'
                f'{date}<link>https://example.invalid/{i}</link></item>').encode()

    cli('init')
    entries = [item(i) for i in range(10_000)]
    empty = file_hashes(notebook)
    over = ingest('over', [*entries, item(10_000)])
    failed = subprocess.run([binary, '--data-dir', notebook, *over], capture_output=True, timeout=60)
    assert failed.returncode > 0 and b'too many RSS items' in failed.stderr
    assert file_hashes(notebook) == empty
    initial = cli(*ingest('large', entries))['snapshot']
    assert initial['count'] == 10_000 and initial['rss']['undated_items'] == 1000
    raw = feed.read_bytes()
    expected = {}
    offset = 0
    for i, entry in enumerate(entries):
        offset = raw.index(entry, offset)
        ident = 'rss-' + sha(json.dumps([NAMESPACE, 'guid', f'notice.{i}'], separators=(',', ':')).encode())
        when = f'2026-01-01T{i % 19:02d}:00:00Z' if i % 10 else None
        expected[ident] = (when, dict(id=ident, offset=offset, bytes=len(entry), sha256=sha(entry)))
        offset += len(entry)

    # Sort independently of the reader. Equal dates retain ascending ID order.
    order = sorted(sorted(expected), key=lambda k: expected[k][0] or '', reverse=True)
    cursor = []
    for start in range(0, len(order), 100):
        result = cli('datasets', 'search', 'large', '--limit', '100', *cursor)
        for row, ident in zip(result['records'], order[start:start+100], strict=True):
            assert row['id'] == ident and (row['published_utc'], row['citation']) == expected[ident]
        assert (result['next_after'] is None) == (start + 100 == len(order))
        cursor = ['--after', result['next_after']]
    reversed_feed = cli(*ingest('reversed', reversed(entries)))['snapshot']
    diff = cli('datasets', 'diff', 'large', 'reversed')
    assert diff['counts'] == dict(added=0, removed=0, changed=0, unchanged=10_000)
    return dict(checked_citations=len(order), pages=len(order)//100, undated=initial['rss']['undated_items'],
                source_sha256=initial['sha256'], reversed_sha256=reversed_feed['sha256'],
                over_limit_rejected=True, reversed_diff=diff['counts'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--scale', action='store_true', help='also check 10,000 items and reversed order')
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-rss-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
        if args.scale:
            report['scale'] = scale(binary, work)
            print('Checked 10,000 RSS item citations, pagination, limits and reordering.')
    if args.receipt:
        args.receipt.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print('Passed offline RSS review, subscription refresh, conditional retry, edition diff, restored originals and MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
