"""Replay overlapping changes and verify the historical records suggested for review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixtures():
    def catalog(edition, records):
        rows = [dict(id=key, kind='control', text=value) for key, value in records.items()]
        # The same claim links to A and C. Inserting B moves both indices.
        # In April only the endpoints B and C change, while A stays put.
        targets = 'AC' if edition == '1' else 'BAC'
        rows.append(dict(id='P', kind='policy', text='Plan',
                         links=[dict(relation='covers', target=key) for key in targets]))
        return json.dumps(dict(format='tinybrain.catalog.v1', namespace='policies', edition=edition,
                               license='Internal', records=rows)).encode()

    # A changes only in February. Q changes only in March. B leaves the
    # search and later returns. The isolated trace start Z disappears too.
    jan = dict.fromkeys('ABCDE', 'Review annually')
    feb = dict.fromkeys('ABCDE', 'Review monthly')
    feb['B'] = 'Archived'
    mar = dict(feb, Q='Review quarterly')
    apr = dict(mar, **dict.fromkeys('BCDE', 'Review weekly'), Z='Policy')
    return dict(jan=catalog('1', dict(jan, Z='Policy')), feb=catalog('2', feb),
                mar=catalog('3', mar), apr=catalog('4', apr))


def exercise(binary, work):
    book, backup, restored = (work / name for name in ('live', 'backup', 'restored'))

    def cli(*args, body=None, reject=False):
        result = subprocess.run([binary, '--data-dir', book, *args], input=body, capture_output=True, timeout=60)
        if reject:
            assert result.returncode > 0 and not result.stdout, args
            return
        assert result.returncode == 0, (args, result.stderr)
        return json.loads(result.stdout)

    def ds(*args, **kwargs):
        return cli('datasets', *args, **kwargs)

    def refresh(state, edition):
        state = ds('refresh-subscription', 'monthly', '--expect-state-id', state['state_id'], '--snapshot-id', edition)
        rows = ds('list-inbox')['items']
        return state, {row['search']: row for row in rows if row['state_id'] == state['state_id']}

    def review(item, status, link=True):
        target = ('--target', 'finding', '--target-id', 'schedule', '--target-revision', '1') if link else ()
        return ds('review-inbox-item', item['item_id'], '--expect-revision-id', item['revision_id'],
                  '--status', status, '--note', 'Private review note', *actor, *target)

    owner = cli('init')['engagement_id']
    sources = fixtures()
    for name, data in sources.items():
        path = work / 'catalog.json'
        path.write_bytes(data)
        ds('import', name, '--source', 'Checklist', '--file', path, '--sha256', sha(data))
        path.unlink()
    actor = ('--author', 'sam', '--role', 'human')
    log = b'Last review completed'
    cli('artifact', 'put', 'log', '--source', 'Synthetic', body=log)
    cli('finding', 'open', 'schedule', '--asset', 'schedule', '--title', 'Timing', '--confidence', 'medium',
        '--evidence', 'log', *actor)
    save = ('save-search', '--name', 'checks', 'search-across', '--snapshot-id', 'jan', '--text', 'review')
    saved = ds(*save)
    ds('save-search', '--name', 'policy', 'trace', '--snapshot-id', 'jan', '--start-snapshot', 'jan', '--id', 'Z')
    ds('save-search', '--name', 'plan', 'trace', '--snapshot-id', 'jan', '--start-snapshot', 'jan', '--id', 'P')
    ds('save-search', '--name', 'control', 'trace', '--snapshot-id', 'jan', '--start-snapshot', 'jan', '--id', 'C')
    subscribe = ('subscribe', 'monthly', '--snapshot-id', 'jan', '--search', 'checks', '--inbox')
    state, feb = refresh(ds(*subscribe, '--search', 'policy', '--search', 'plan', '--search', 'control'), 'feb')
    old = review(review(feb['checks'], 'investigating'), 'investigating')
    old = review(old, 'resolved', link=False)
    old_trace = review(feb['policy'], 'dismissed')
    old_plan = review(feb['plan'], 'acknowledged', link=False)
    review(feb['control'], 'resolved')
    state, mar = refresh(state, 'mar')
    review(mar['checks'], 'investigating')
    state, apr = refresh(state, 'apr')
    key = apr['checks']['item_id']
    trace_key = apr['policy']['item_id']
    assert old['checked_unix_ms'] < mar['checks']['checked_unix_ms'] < apr['checks']['checked_unix_ms']

    # Identical query text and names do not imply the same saved search.
    ds('unsubscribe', 'monthly', '--expect-state-id', state['state_id'])
    ds('delete-search', 'checks', '--expect-saved-id', saved['saved_id'])
    assert ds(*save)['saved_id'] != saved['saved_id']
    _, renewed = refresh(ds(*subscribe), 'feb')
    assert not ds('inbox-impact', renewed['checks']['item_id'])['matches']
    assert not ds('inbox-impact', old['item_id'])['scanned']

    first = ds('inbox-impact', key, '--limit', '1')
    cursor = first['next_after']
    assert cursor and first['scanned'] == first['compared'] == 1 and not first['matches']
    second = ds('inbox-impact', key, '--after', cursor)
    assert second['next_after'] is None and second['scanned'] == second['compared'] == 1
    full = ds('inbox-impact', key, '--limit', '8')
    assert full['engagement_id'] == owner and full['item_id'] == key and full['matches'] == second['matches']
    assert 'Private review note' not in json.dumps(full)
    match, = full['matches']
    assert all(match[field] == old[field] for field in ('item_id', 'revision_id', 'status'))
    assert match['research'] == [dict(old['reviews'][0]['research'], review_numbers=[1, 2])]
    assert match['overlap_count'] == 4 and len(match['examples']) == 3
    assert len({e['id'] for e in match['examples']}) == 3
    for example in match['examples']:
        assert example['kind'] == 'record' and example['id'] in set('BCDE')
        for side, item_id, change in [('earlier', old['item_id'], 'removed'), ('current', key, 'added')]:
            pin = example[side]['pin']
            assert pin['item_id'] == item_id and pin['limit'] == 1
            after = ('--after', pin['after']) if pin.get('after') else ()
            row, = ds('diff-inbox-item', item_id, '--limit', '1', *after)['changes']
            assert row['change'] == example[side]['change'] == (change if example['id'] == 'B' else 'changed')
            assert (row['before'] or row['after'])['id'] == example['id']

    trace = ds('inbox-impact', trace_key)
    prior, = trace['matches']
    assert prior['item_id'] == old_trace['item_id'] and prior['overlap_count'] == 1
    start, = prior['examples']
    assert start['kind'] == 'start' and start['id'] == 'Z'
    assert start['earlier']['change'] == 'removed' and start['current']['change'] == 'added'
    plan_key = apr['plan']['item_id']
    # Items are ordered by refresh. Their links reflect all retained reviews,
    # including notes recorded after the later refresh.
    unlinked = ds('inbox-impact', plan_key)
    assert unlinked['scanned'] == 1 and unlinked['compared'] == 0 and not unlinked['matches']
    old_plan = review(old_plan, 'investigating')
    plan = ds('inbox-impact', plan_key)
    related, = plan['matches']
    assert related['item_id'] == old_plan['item_id'] and related['overlap_count'] == 2
    assert plan['start_change'] == 'unchanged'
    for example, target in zip(related['examples'], 'BC', strict=True):
        assert example['kind'] == 'edge' and example['id'] == 'P'
        for side in ('earlier', 'current'):
            pin = example[side]['pin']
            after = ('--after', pin['after']) if pin.get('after') else ()
            row, = ds('diff-inbox-item', pin['item_id'], '--limit', '1', *after)['changes']
            assert row['after']['target']['id'] == target
            assert example[side]['change'] == row['change']
            if target == 'C' and side == 'earlier':
                assert row['before']['link_index'] == 1 and row['after']['link_index'] == 2
    ds('inbox-impact', trace_key, '--after', cursor, reject=True)
    ds('inbox-impact', key, '--after', cursor[:-1], reject=True)
    ds('inbox-impact', '0' * 64, reject=True)
    for limit in ('0', '9'):
        ds('inbox-impact', key, '--limit', limit, reject=True)

    # From C, the changed start and the incoming P -> C edge share the
    # same pin. Their report ranges must still describe different roles.
    for search, kinds in [('policy', ['start']), ('plan', ['edge', 'edge']), ('control', ['start', 'edge'])]:
        export = ds('reassessment-report', '--search', search, '--limit', '8',
                    '--target', 'finding', '--target-id', 'schedule', '--target-revision', '1')
        reason, = [r for r in export['report']['reasons'] if r['basis'] == 'same_query'
                   and r['current']['item_id'] == apr[search]['item_id']]
        if search == 'control':
            origin, edge = reason['examples']
            for side in ('current', 'earlier'):
                assert origin[side]['pin'] == edge[side]['pin'] and 'after' not in origin[side]['pin']
                targets = [dict(c, role='start') for c in edge[side]['citations'] if c['role'] == 'target']
                assert origin[side]['citations'] == targets and len(targets) == 2
        for example, kind in zip(reason['examples'], kinds, strict=True):
            assert example['kind'] == kind
            for side in ('current', 'earlier'):
                ranges = example[side]['citations']
                roles = {'start'} if kind == 'start' else {'claim', 'source', 'target'}
                assert {c['role'] for c in ranges} == roles
                for cite in ranges:
                    raw = sources[cite['snapshot_id']]
                    start = cite['offset']
                    assert sha(raw[start:start + cite['bytes']]) == cite['sha256']
        path = work / 'trace-report.json'
        path.write_text(json.dumps(export))
        assert ds('verify-reassessment-report', '--file', path)['verified']

    receipt = cli('backup', '--into', backup)
    book.rename(work / 'offline')
    book = restored
    assert cli('restore', '--from', backup) == receipt
    before = file_hashes(book)
    assert ds('inbox-impact', key, '--limit', '8') == full
    with mcp_client(binary, book, dict(os.environ)) as request:
        for args, expected in [(dict(item_id=key, limit=1), first), (dict(item_id=key, after=cursor), second),
                               (dict(item_id=trace_key), trace), (dict(item_id=plan_key), plan)]:
            reply = request('tools/call', dict(name='inbox_impact', arguments=args))
            assert reply['result']['structuredContent'] == expected
        bad = request('tools/call', dict(name='inbox_impact', arguments=dict(item_id=key, status='resolved')))
        assert 'error' in bad or bad['result']['isError']
    assert file_hashes(book) == before
    for data in (sources['jan'], sources['apr'], log):
        path = book / 'originals-v1' / sha(data)
        assert path.read_bytes() == data
        path.write_bytes(data.swapcase())
        ds('inbox-impact', key, '--limit', '8', reject=True)
        path.write_bytes(data)
    assert ds('inbox-impact', key, '--limit', '8') == full
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                record_overlaps=match['overlap_count'], replayed_example_pairs=len(match['examples']),
                isolated_start_verified=True, edge_overlaps=related['overlap_count'], moved_link_verified=True,
                repeated_citation_grouped=True, late_review_verified=True, empty_page_continued=True,
                recreated_search_excluded=True, reads_preserved_files=True, restored_mcp_matches_cli=True,
                damaged_originals_rejected=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-inbox-impact-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed historical impact matching, exact evidence replay and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
