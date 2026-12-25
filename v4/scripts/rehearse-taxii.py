"""Rehearse paged TAXII import, subscription refresh and restore without network access."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, read


ENDPOINT = 'https://example.invalid/root/collections/00000000-0000-4000-8000-000000000001/objects/'
TOKEN = 'second/page+2='
CURSOR = '2026-02-01T00:00:00.123456Z'
HELPER = ROOT / 'scripts/taxii-feed.py'
FIXTURE = ROOT / 'tests/stix/review.json'


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode('utf-8')


def exercise(binary, work):
    spec = importlib.util.spec_from_file_location('taxii_feed', HELPER)
    feed = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = feed
    spec.loader.exec_module(feed)
    base, update, notebook = work / 'base', work / 'update', work / 'notebook'
    mark, original, revoked, edge = json.loads(FIXTURE.read_bytes())['objects']
    identity = dict(type='identity', spec_version='2.1', id=edge['target_ref'], name='Example team',
                    identity_class='organization', created=revoked['created'], modified=revoked['modified'])

    def run(cache, *options, response=None, consumed=0, after=None, cursor=CURSOR, error=None, namespace='local'):
        args = [str(cache), '--endpoint', ENDPOINT, '--binary', str(binary),
                '--namespace', namespace, '--license', 'Internal', '--limit', '2', *options]
        if after:
            args.extend(['--after', str(after)])
        if response is not None:
            args.append('--fetch')
        stdout, stderr = StringIO(), StringIO()
        with patch.object(feed, 'fetch_page', side_effect=[response]) as fetch:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = feed.main(args)
            if response is None:
                fetch.assert_not_called()
            else:
                fetch.assert_called_once_with(ENDPOINT, limit=2, next_token=TOKEN if consumed else None,
                                              max_bytes=feed.MAX_TRANSFER - consumed,
                                              added_after=cursor if after else None, auth_env=None)
        if error:
            assert code != 0 and not stdout.getvalue() and error in stderr.getvalue(), stderr.getvalue()
            return
        if isinstance(response, ValueError):
            assert code != 0
            return
        assert code == 0, stderr.getvalue()
        return json.loads(stdout.getvalue())

    def sync(cache, review, *, created=True):
        result = run(cache, '--sync', '--data-dir', str(notebook), '--review-id', review['review_id'])
        assert result['created'] is created and result['snapshot_id'] == review['snapshot_id']
        return result['snapshot_id']

    def cli(*args):
        return read(binary, '--data-dir', notebook, *args)

    def guard(status):
        return ('--sync', '--data-dir', str(notebook), '--subscription', 'notices',
                '--expect-state-id', status['state_id'])

    # A failed request must leave the first page and its opaque continuation usable.
    first = (encode(dict(objects=[mark, original], more=True, next=TOKEN)),
             '2026-01-15T00:00:00.000001Z', '2026-01-15T00:00:00.000002Z')
    pending = run(base, '--max-pages', '1', response=first)
    assert not pending['complete'] and pending['pages'] == 1 and pending['objects'] == 2
    run(base, response=ValueError('interrupted transfer'), consumed=len(first[0]))
    second = (encode(dict(objects=[edge])), CURSOR, CURSOR)
    review = run(base, response=second, consumed=len(first[0]))
    assert review['complete'] and review['pages'] == 2 and review['objects'] == 3
    assert run(base)['review_id'] == review['review_id']
    cli('init')
    run(base, '--sync', '--data-dir', str(notebook), '--review-id', '0'*64, error='review ID mismatch')
    assert not cli('datasets', 'list')['snapshots']
    before = sync(base, review)
    sync(base, review, created=False)
    baseline = cli('datasets', 'search', before)
    assert baseline['snapshot']['stix']['unresolved_references'] == 1
    old = {row['id']: row for row in baseline['records']}
    assert old[original['id']]['revoked'] is False
    assert old[edge['id']]['links'][0]['target_present'] is False
    cli('datasets', 'save-search', '--name', 'review', 'search-across', '--snapshot-id', before, '--id', 'REVIEW-7')
    saved = cli('datasets', 'run-search', 'review')
    initial = cli('datasets', 'subscribe', 'notices', '--snapshot-id', before, '--search', 'review', '--inbox')
    assert initial.pop('created') and initial['due']
    hashes = file_hashes(notebook)

    # A changed object with an unchanged version must fail native validation
    # without publishing a receipt or modifying the working snapshot.
    broken = work / 'conflicting'
    later = '2026-03-09T00:00:00.000003Z'
    conflict = (encode(dict(objects=[dict(original, name='Inconsistent version')])), later, later)
    run(broken, *guard(initial), response=conflict, after=base, error='native STIX operation failed')
    assert not (broken / 'receipt.json').exists()
    assert len(cli('datasets', 'list')['snapshots']) == 1 and cli('datasets', 'search', before) == baseline

    # Never promote a partial revocation page. A failed continuation must
    # preserve both the resume point and the subscription's due state.
    start, end = '2026-03-10T00:00:00.000001Z', '2026-03-10T00:00:00.000002Z'
    delta = (encode(dict(objects=[revoked], more=True, next=TOKEN)), start, start)
    paused = run(update, *guard(initial), '--max-pages', '1', response=delta, after=base)
    assert paused == dict(complete=False, pages=1, received=1, objects=4, fetched=True)
    run(update, *guard(initial), after=base, error='incomplete acquisition')
    run(update, *guard(initial), response=ValueError('interrupted refresh'), consumed=len(delta[0]), after=base)
    assert not (update / 'receipt.json').exists()
    assert not cli('datasets', 'list-inbox')['items']
    assert cli('datasets', 'subscription-status', 'notices') == initial and file_hashes(notebook) == hashes

    # Both pages use the server's prior date-added cursor, independent of STIX modified.
    final = (encode(dict(objects=[identity])), end, end)
    changed = run(update, *guard(initial), response=final, consumed=len(delta[0]), after=base)
    assert changed['complete'] and changed['created'] and changed['fetched']
    assert changed['objects'] == 5 and changed['received'] == 2 and changed['review_id'] != review['review_id']
    after, updated = changed['snapshot_id'], changed['subscription']
    assert updated.pop('applied') and updated['outcome'] == 'updated' and not updated['due']
    assert updated['previous_state_id'] == initial['state_id'] and updated['current']['snapshot_id'] == after
    summary, = updated['last_update']['results']
    assert summary['name'] == 'review' and summary['counts'] == dict(added=0, changed=1, removed=0, unchanged=0)
    assert after != before and cli('datasets', 'search', before) == baseline
    current = cli('datasets', 'search', after)
    assert current['snapshot']['stix']['unresolved_references'] == 0
    rows = {row['id']: row for row in current['records']}
    assert rows.keys() == old.keys() | {identity['id']}
    assert rows[edge['id']]['links'][0]['target_present'] is True
    latest = rows[original['id']]
    previous, = latest['previous_versions']
    assert latest['revoked'] is True and previous['revoked'] is False
    for row, obj in [(latest, revoked), (previous, original)]:
        assert row['modified'] == obj['modified'] and row['object_marking_refs'] == [mark['id']]
        assert row['citation']['sha256'] == hashlib.sha256(encode(obj)).hexdigest()

    # A retry may replay the exact reviewed cache offline. An old state ID
    # or a mismatched prior cache must stop an online poll before transport.
    sealed = json.loads((update / 'receipt.json').read_bytes())
    assert 'subscription' not in sealed and 'fetched' not in sealed and sealed['last_added'] == end
    replay = run(update, *guard(initial), '--review-id', changed['review_id'], after=base)
    assert not replay['fetched'] and not replay['created'] and replay['subscription'] == dict(updated, applied=False)
    run(work / 'stale', *guard(initial), '--fetch', after=base, error='subscription state mismatch')
    run(work / 'wrong', *guard(updated), '--fetch', after=base, error='prior TAXII cache differs')
    run(work / 'other', *guard(updated), '--fetch', namespace='other', after=update,
        error='subscription source mismatch')
    assert cli('datasets', 'subscription-status', 'notices') == updated

    # An empty poll counts as a check. Reusing its completed cache cannot
    # stand in for another poll or overwrite the last meaningful comparison.
    empty = (b'{}', None, None)
    checked = run(work / 'empty', *guard(updated), response=empty, after=update, cursor=end)
    assert checked['fetched'] and not checked['created'] and checked['snapshot_id'] == after
    same = checked['subscription']
    assert same.pop('applied') and same['outcome'] == 'unchanged' and same['previous_state_id'] == updated['state_id']
    run(work / 'empty', *guard(same), '--fetch', after=update, error='use a new cache')
    assert same['last_update'] == updated['last_update'] and cli('datasets', 'run-search', 'review') == saved
    diff = cli('datasets', 'diff-subscription', 'notices', '--search', 'review', '--expect-state-id', same['state_id'])
    item, = cli('datasets', 'list-inbox')['items']
    assert item['search'] == 'review' and item['state_id'] == updated['state_id']
    retained = cli('datasets', 'diff-inbox-item', item['item_id'])
    assert retained['changes'] == diff['changes']
    change, = diff['changes']
    assert change['change'] == 'changed' and diff['counts'] == summary['counts']
    for side, snapshot, obj in [('before', before, original), ('after', after, revoked)]:
        row = change[side]
        assert row['snapshot_id'] == snapshot and row['id'] == obj['id']
        assert row['revoked'] is obj.get('revoked', False)
        assert row['citation']['sha256'] == hashlib.sha256(encode(obj)).hexdigest()

    backup, restored = work / 'backup', work / 'restored'
    receipt = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    hashes = file_hashes(restored)
    with mcp_client(binary, restored, dict(os.environ)) as request:
        for tool, params, expected in [('search_dataset', dict(snapshot_id=before), baseline),
                                       ('search_dataset', dict(snapshot_id=after), current),
                                       ('subscription_status', dict(name='notices'), same),
                                       ('diff_inbox_item', retained['pin'], retained),
                                       ('diff_subscription', diff['pin'], diff)]:
            reply = request('tools/call', dict(name=tool, arguments=params))
            assert reply['result']['structuredContent'] == expected
    assert file_hashes(restored) == hashes
    # Exclude per-notebook IDs, local paths, check times and opaque continuation tokens.
    return dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                taxii_feed_sha256=digest(HELPER), taxii_pages_sha256=digest(ROOT / 'scripts/taxii_pages.py'),
                feed_subscription_sha256=digest(ROOT / 'scripts/feed_subscription.py'),
                stix_parser_sha256=digest(ROOT / 'src/datasets/stix.rs'),
                fixtures={FIXTURE.name: digest(FIXTURE)}, synthetic_taxii=True,
                baseline_sha256=review['sha256'], updated_sha256=changed['sha256'],
                baseline_objects=review['objects'], cumulative_objects=changed['objects'],
                incremental_pages=changed['pages'], incremental_objects=changed['received'],
                subscription_refresh_checked=True, inbox_change_verified=True, diff=diff['counts'], revocation_history_verified=True,
                partial_refresh_preserved_state=True, offline_retry_reused=True, stale_state_rejected=True,
                wrong_source_rejected=True, wrong_prior_rejected=True, completed_cache_poll_rejected=True,
                empty_poll_preserved_diff=True, saved_baseline_preserved=True,
                restored_mcp_matches_cli=True, reads_preserved_files=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if args.binary is None and not (args.target and args.archive):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    if args.binary and (args.target or args.archive):
        parser.error('--binary cannot be combined with a package')
    with package_workspace('tinybrain-taxii-') as work:
        if args.binary:
            binary = args.binary.absolute()
        else:
            binary = extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        args.receipt.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print('Passed offline TAXII resume, reviewed import, guarded refresh, revocation history and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
