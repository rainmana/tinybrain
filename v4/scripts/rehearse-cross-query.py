"""Verify cross-query research leads against exact snapshot records and replay both citations."""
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


def catalog(edition):
    # The shadow edition has identical February record bytes under another snapshot ID.
    schedule = dict.fromkeys('ABCD', 'annually' if edition == 'jan' else 'monthly')
    # B1 changes in the search but has no corresponding edge in the plan.
    schedule['B1'] = schedule['B']
    if edition == 'mar':
        schedule['A'] = 'weekly'
    rows = [dict(id=key, kind='control', text='Review ' + cadence) for key, cadence in schedule.items()]
    # A has two witnesses. P and Q both reference the stable T and the absent X.
    links = [dict(relation='covers', target=key) for key in 'ABCDTX']
    rows.extend([
        dict(id='P', kind='plan', text='Current' if edition == 'mar' else 'Draft',
             links=links + [dict(relation='requires', target='A')]),
        dict(id='Q', kind='plan', text='Old' if edition == 'jan' else 'New', links=links[-2:]),
        dict(id='T', kind='control', text='Stable'),
    ])
    return json.dumps(dict(format='tinybrain.catalog.v1', namespace='policy', edition=edition,
                           license='Internal', records=rows)).encode()


def expected_ranges(change, sources, control, role):
    """Reconstruct the report citations from a single-row pin replay."""
    snapshots = ('jan', 'feb') if role == 'record' else ('feb', 'mar')
    members = ('record',) if role == 'record' else ('claim', 'source', 'target')
    ranges = []
    for side, snapshot in zip(('before', 'after'), snapshots, strict=True):
        for member in members:
            row = change[side] if member == 'record' else change[side][member]
            assert row['snapshot_id'] == snapshot and row['id'] == (control if member == role else 'P')
            citation = row['citation']
            start, length = citation['offset'], citation['bytes']
            raw = sources[snapshot][start:start + length]
            assert sha(raw) == citation['sha256'] and json.loads(raw)['id'] == row['id']
            ranges.append(dict(side=side, role=member, snapshot_id=snapshot, snapshot_sha256=sha(sources[snapshot]),
                               offset=start, bytes=length, sha256=sha(raw)))
    return ranges


def exercise(binary, work):
    book = work / 'live'

    def cli(*args, body=None, reject=False):
        result = subprocess.run([binary, '--data-dir', book, *args], input=body, capture_output=True, timeout=60)
        if reject:
            assert result.returncode > 0 and not result.stdout, args
            return
        assert result.returncode == 0, (args, result.stderr)
        return json.loads(result.stdout)

    def ds(*args, **kwargs):
        return cli('datasets', *args, **kwargs)

    def update(name, start, end, queries, fixed=('anchor',)):
        # Move the refreshed slot between the earlier and current queries.
        selection = (*fixed, start) if start == 'jan' else (start, *fixed)
        snapshots = [arg for key in selection for arg in ('--snapshot-id', key)]
        watches = []
        for query, args in queries.items():
            ds('save-search', '--name', query, *args, *snapshots)
            watches.extend(['--search', query])
        state = ds('subscribe', name, '--snapshot-id', start, '--inbox', *watches)
        state = ds('refresh-subscription', name, '--expect-state-id', state['state_id'], '--snapshot-id', end)
        rows = ds('list-inbox', '--subscription', name)['items']
        ds('unsubscribe', name, '--expect-state-id', state['state_id'])
        assert {r['search'] for r in rows} == queries.keys()
        for row in rows:
            ds('delete-search', row['search'], '--expect-saved-id', row['saved_id'])
        return {r['search']: r['item_id'] for r in rows}

    def review(key, link=True):
        target = ('--target', 'finding', '--target-id', 'schedule', '--target-revision', '1') if link else ()
        revision = ds('inbox-item', key)['revision_id']
        return ds('review-inbox-item', key, '--expect-revision-id', revision, '--status', 'resolved',
                  '--note', 'Private decision', *actor, *target)

    owner = cli('init')['engagement_id']
    actor = ('--author', 'sam', '--role', 'human')
    log = b'Last review completed'
    cli('artifact', 'put', 'log', '--source', 'Synthetic', body=log)
    cli('finding', 'open', 'schedule', '--asset', 'schedule', '--title', 'Timing', '--confidence', 'medium',
        '--evidence', 'log', *actor)
    sources = {name: catalog(name) for name in ('anchor', 'jan', 'feb', 'shadow', 'mar')}
    for name, data in sources.items():
        path = work / 'catalog.json'
        path.write_bytes(data)
        ds('import', name, '--source', 'Policy', '--file', path, '--sha256', sha(data))
        path.unlink()

    records = ('search-across', '--text', 'review')
    earlier = update('first', 'jan', 'feb', dict(checks=records, unlinked=records,
                     unrelated=('trace', '--start-snapshot', 'jan', '--id', 'Q')))
    linked = review(earlier['checks'])
    review(earlier['unlinked'], link=False)
    review(earlier['unrelated'])
    shadow = update('second', 'jan', 'shadow', dict(copy=records))
    review(shadow['copy'])
    current = update('third', 'feb', 'mar', dict(plan=('trace', '--start-snapshot', 'feb', '--id', 'P'),
                                                schedule=records))
    key = current['plan']
    # A sibling from the very same refresh cannot count as an earlier item.
    review(current['schedule'])
    assert not ds('inbox-impact', key)['matches']
    direct, = ds('inbox-impact', current['schedule'], '--across-queries')['matches']
    assert direct['item_id'] == linked['item_id'] and direct['overlap_count'] == 1
    record, = direct['examples']
    assert record['snapshot_id'] == 'feb' and record['id'] == 'A'
    assert all(record[side]['role'] == 'record' and record[side]['direct'] for side in ('earlier', 'current'))
    query = ('inbox-impact', key, '--across-queries')
    first = ds(*query, '--limit', '1')
    cursor = first['next_after']
    assert cursor and first['scanned'] == 1 and not first['matches']
    ds('inbox-impact', key, '--after', cursor, reject=True)
    ds('inbox-impact', current['schedule'], '--across-queries', '--after', cursor, reject=True)
    rest = ds(*query, '--after', cursor)
    full = ds(*query, '--limit', '8')
    assert full['engagement_id'] == owner and full['across_queries'] is True
    assert full['scanned'] == 4 and rest['next_after'] is None and full['matches'] == rest['matches']
    assert 'Private decision' not in json.dumps(full)
    match, = full['matches']
    assert match['item_id'] == linked['item_id'] and match['status'] == 'resolved'
    assert match['research'] == [dict(linked['reviews'][0]['research'], review_numbers=[1])]
    assert match['overlap_count'] == 4 and len(match['examples']) == 3
    # Gaps fall in different places. The search includes B1 and the trace
    # visits A twice. Only A, B and C should supply examples on either side.
    records_page = ds('diff-inbox-item', linked['item_id'], '--limit', '4')['changes']
    edges_page = ds('diff-inbox-item', key, '--limit', '4')['changes']
    assert [r['after']['id'] for r in records_page] == ['A', 'B', 'B1', 'C']
    assert [r['before']['target']['id'] for r in edges_page] == ['A', 'A', 'B', 'C']
    export = ds('reassessment-report', '--search', 'plan', '--target', 'finding',
                '--target-id', 'schedule', '--target-revision', '1')
    reason, = export['report']['reasons']
    assert reason['overlap_count'] == 4 and len(reason['examples']) == 3
    for example, cited, key_id in zip(match['examples'], reason['examples'], 'ABC', strict=True):
        assert example['id'] == cited['id'] == key_id
        assert example['kind'] == 'shared_record' and example['snapshot_id'] == 'feb'
        for which, item, role, side in [('earlier', linked['item_id'], 'record', 'after'),
                                         ('current', key, 'target', 'before')]:
            witness = example[which]
            assert witness['role'] == role and witness['side'] == side
            assert witness['direct'] == (which == 'earlier' or example['id'] == 'A')
            pin = witness['pin']
            assert pin['item_id'] == item and pin['limit'] == 1
            after = ('--after', pin['after']) if pin.get('after') else ()
            change, = ds('diff-inbox-item', item, '--limit', '1', *after)['changes']
            assert change['change'] == witness['change'] == 'changed'
            assert cited[which] == dict(witness, citations=expected_ranges(change, sources, key_id, role))
    report = work / 'cross-query.json'
    report.write_text(json.dumps(export))
    assert ds('verify-reassessment-report', '--file', report)['verified']

    # A separate mapping changed its rationale. Both endpoints are stable.
    # The earlier search directly changed control B, so its review is relevant.
    standard = json.dumps(dict(format='tinybrain.catalog.v1', namespace='standard', edition='1',
                               license='Internal', records=[dict(id='S', kind='rule', text='Audit')])).encode()
    path.write_bytes(standard)
    ds('import', 'standard', '--source', 'Standard', '--file', path, '--sha256', sha(standard))
    for edition in ('draft', 'approved'):
        claim = dict(id='M', source='B', relation='supports', target='S', attribution='Reviewer',
                     basis='analyst', effective_from='2026-01-01T00:00:00Z', text=edition)
        mapping = {'format': 'tinybrain.mapping.v1', 'namespace': 'alignment', 'edition': edition,
                   'license': 'Internal', 'records': [claim],
                   'from': dict(namespace='policy', edition='feb', sha256=sha(sources['feb'])),
                   'to': dict(namespace='standard', edition='1', sha256=sha(standard))}
        data = json.dumps(mapping).encode()
        path.write_bytes(data)
        ds('import-mapping', edition, '--source', 'Crosswalk', '--file', path, '--sha256', sha(data))
    path.unlink()
    aligned = update('fourth', 'draft', 'approved', dict(rules=('trace', '--start-snapshot', 'standard',
                     '--id', 'S')), fixed=('feb', 'standard'))
    mapped = ds('inbox-impact', aligned['rules'], '--across-queries', '--limit', '8')
    lead, = mapped['matches']
    assert lead['item_id'] == linked['item_id'] and lead['overlap_count'] == 1
    example, = lead['examples']
    assert example['snapshot_id'] == 'feb' and example['id'] == 'B'
    assert example['earlier']['direct'] and not example['current']['direct']
    assert example['current']['role'] == 'source' and example['current']['side'] == 'before'
    edge, = ds('diff-inbox-item', aligned['rules'], '--limit', '1')['changes']
    assert edge['before']['claim']['id'] == 'M' and edge['before']['source']['id'] == 'B'
    assert edge['before']['source']['citation'] == edge['after']['source']['citation']

    backup = work / 'backup'
    receipt = cli('backup', '--into', backup)
    book.rename(work / 'offline')
    book = work / 'restored'
    assert cli('restore', '--from', backup) == receipt
    before = file_hashes(book)
    assert ds(*query, '--limit', '8') == full
    with mcp_client(binary, book, dict(os.environ)) as request:
        args = dict(item_id=aligned['rules'], across_queries=True, limit=8)
        reply = request('tools/call', dict(name='inbox_impact', arguments=args))
        assert reply['result']['structuredContent'] == mapped
        for options, expected in [(dict(limit=1), first), (dict(after=cursor), rest)]:
            args = dict(item_id=key, across_queries=True, **options)
            reply = request('tools/call', dict(name='inbox_impact', arguments=args))
            assert reply['result']['structuredContent'] == expected
    assert file_hashes(book) == before
    for raw in (sources['jan'], sources['feb'], sources['mar'], log):
        path = book / 'originals-v1' / sha(raw)
        assert path.read_bytes() == raw
        path.write_bytes(raw.swapcase())
        ds(*query, '--limit', '8', reject=True)
        path.write_bytes(raw)
    assert ds(*query, '--limit', '8') == full
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                shared_records=match['overlap_count'], replayed_example_pairs=len(match['examples']),
                mapping_source_verified=True, duplicate_endpoint_grouped=True,
                different_snapshot_excluded=True, simultaneous_refresh_excluded=True,
                indirect_pair_excluded=True, cursor_isolation_verified=True, reads_preserved_files=True,
                restored_mcp_matches_cli=True, damaged_originals_rejected=4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-cross-query-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed cross-query impact, exact snapshot correlation, evidence replay and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
