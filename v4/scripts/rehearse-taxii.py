"""Rehearse a paged TAXII import, incremental update and restore without network access."""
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
from upgrade_packages import ROOT, extract_binary, package_workspace, read


ENDPOINT = 'https://example.invalid/root/collections/00000000-0000-4000-8000-000000000001/objects/'
TOKEN = 'second/page+2='
CURSOR = '2026-02-01T00:00:00.123456Z'


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode('utf-8')


def exercise(binary, work):
    spec = importlib.util.spec_from_file_location('taxii_feed', ROOT / 'scripts/taxii-feed.py')
    feed = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = feed
    spec.loader.exec_module(feed)
    base, update, notebook = work / 'base', work / 'update', work / 'notebook'
    mark, original, revoked, edge = json.loads((ROOT / 'tests/stix/review.json').read_bytes())['objects']
    identity = dict(type='identity', spec_version='2.1', id=edge['target_ref'], name='Example team',
                    identity_class='organization', created=revoked['created'], modified=revoked['modified'])

    def run(cache, *options, response=None, token=None, after=None, error=None):
        args = [str(cache), '--endpoint', ENDPOINT, '--binary', str(binary),
                '--namespace', 'local', '--license', 'Internal', '--limit', '2', *options]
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
                remaining = feed.MAX_TRANSFER - (len(first[0]) if token else 0)
                fetch.assert_called_once_with(ENDPOINT, limit=2, next_token=token, max_bytes=remaining,
                                              added_after=CURSOR if after else None, auth_env=None)
        if error:
            assert code != 0 and not stdout.getvalue() and error in stderr.getvalue()
            return
        if isinstance(response, ValueError):
            assert code != 0
            return
        assert code == 0, stderr.getvalue()
        return json.loads(stdout.getvalue())

    def sync(cache, review, *, after=None, created=True):
        result = run(cache, '--sync', '--data-dir', str(notebook), '--review-id', review['review_id'],
                     after=after)
        assert result['created'] is created and result['snapshot_id'] == review['snapshot_id']
        return result['snapshot_id']

    def cli(*args):
        return read(binary, '--data-dir', notebook, *args)

    # A failed request must leave the first page and its opaque continuation usable.
    first = (encode(dict(objects=[mark, original], more=True, next=TOKEN)),
             '2026-01-15T00:00:00.000001Z', '2026-01-15T00:00:00.000002Z')
    pending = run(base, '--max-pages', '1', response=first)
    assert not pending['complete'] and pending['pages'] == 1 and pending['objects'] == 2
    run(base, response=ValueError('interrupted transfer'), token=TOKEN)
    second = (encode(dict(objects=[edge])), CURSOR, CURSOR)
    review = run(base, response=second, token=TOKEN)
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

    # A changed object with an unchanged version must fail native validation
    # without publishing a receipt or modifying the working snapshot.
    broken = work / 'conflicting'
    later = '2026-03-09T00:00:00.000003Z'
    conflict = (encode(dict(objects=[dict(original, name='Inconsistent version')])), later, later)
    run(broken, '--sync', '--data-dir', str(notebook), response=conflict, after=base,
        error='native STIX operation failed')
    assert not (broken / 'receipt.json').exists()
    assert len(cli('datasets', 'list')['snapshots']) == 1 and cli('datasets', 'search', before) == baseline

    # The new page uses the server's date-added cursor, independent of STIX modified.
    delta = (encode(dict(objects=[revoked, identity])), '2026-03-10T00:00:00.000001Z',
             '2026-03-10T00:00:00.000002Z')
    changed = run(update, response=delta, after=base)
    assert changed['complete'] and changed['objects'] == 5 and changed['review_id'] != review['review_id']
    after = sync(update, changed, after=base)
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

    backup, restored = work / 'backup', work / 'restored'
    receipt = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    with mcp_client(binary, restored, dict(os.environ)) as request:
        for key, expected in [(before, baseline), (after, current)]:
            reply = request('tools/call', dict(name='search_dataset', arguments=dict(snapshot_id=key)))
            assert reply['result']['structuredContent'] == expected
    print('Passed offline TAXII resume, reviewed import, incremental history and restored MCP reads.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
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
        exercise(binary, work)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
