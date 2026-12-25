"""Check the reassessment queue against synthetic reviews, citations and restored evidence."""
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

    def queue(*args, **kwargs):
        return ds('reassessment-queue', *args, **kwargs)

    def watch(subscription, search, start, key):
        ds('save-search', '--name', search, 'search-across', '--snapshot-id', start, '--id', key)
        return ds('subscribe', subscription, '--snapshot-id', start, '--search', search, '--inbox')

    def refresh(state, end):
        state = ds('refresh-subscription', state['name'], '--expect-state-id', state['state_id'], '--snapshot-id', end)
        current, = ds('list-inbox', '--subscription', state['name'])['items']
        return state, current

    def review(item, status, *target, reject=False):
        return ds('review-inbox-item', item['item_id'], '--expect-revision-id', item['revision_id'],
                  '--status', status, '--note', 'Private review note', *actor, *target, reject=reject)

    owner = cli('init')['engagement_id']
    sources = {}
    for name in ('jan', 'feb', 'mar'):
        records = [dict(id=key, kind='control', text=key + ' ' + name) for key in ('A', 'B')]
        raw = json.dumps(dict(format='tinybrain.catalog.v1', namespace='policy', edition=name,
                              license='Internal', records=records)).encode()
        sources[name] = raw
        path = work / 'policy.json'
        path.write_bytes(raw)
        ds('import', name, '--source', 'Policy', '--file', path, '--sha256', sha(raw))
        path.unlink()

    actor = ('--author', 'reviewer', '--role', 'human')
    log = b'Observed delay'
    cli('artifact', 'put', 'log', '--source', 'Synthetic', body=log)
    cli('finding', 'open', 'delay', '--asset', 'schedule', '--title', 'Timing', '--confidence', 'medium',
        '--evidence', 'log', *actor)
    cli('hypothesis', 'propose', 'delay', '--claim', 'Check clock settings', '--stance', 'uncertain',
        '--confidence', 'medium', '--supports', 'delay@1', '--note', 'Time check', *actor)
    finding = ('--target', 'finding', '--target-id', 'delay', '--target-revision', '1')
    hypothesis = ('--target', 'hypothesis', *finding[2:])

    # The same finding is cited twice. A hypothesis shares its ID and sequence.
    state, old = refresh(watch('monthly', 'checks', 'jan', 'A'), 'feb')
    initial = queue()
    assert initial['scanned'] == 1 and not initial['items'] and initial['next_after'] is None
    old = review(review(old, 'acknowledged', *finding), 'investigating', *finding)
    old = review(old, 'resolved', *hypothesis)
    cli('finding', 'remediate', 'delay', '--base', '1', '--note', 'Updated', '--evidence', 'log', *actor)

    # A more recent review concerns B. It should consume one scan without
    # adding a reason when both open changes concern A.
    _, unrelated = refresh(watch('other', 'unrelated', 'jan', 'B'), 'feb')
    review(unrelated, 'dismissed', *finding)
    _, same = refresh(state, 'mar')
    _, cross = refresh(watch('audit', 'signoff', 'feb', 'A'), 'mar')
    assert old['checked_unix_ms'] < unrelated['checked_unix_ms'] < same['checked_unix_ms'] < cross['checked_unix_ms']

    full = queue('--limit', '8')
    assert full['engagement_id'] == owner and full['publisher_authenticated'] is False
    assert full['scanned'] == 4 and full['next_after'] is None
    assert 'Private review note' not in json.dumps(full)
    assert len(full['items']) == 2
    grouped = {entry['research']['target']: entry for entry in full['items']}
    for target, numbers in [('finding', [1, 2]), ('hypothesis', [3])]:
        entry = grouped[target]
        assert entry['research'] == old['reviews'][numbers[0] - 1]['research']
        assert len(entry['reasons']) == 2
        for reason, item, basis in zip(entry['reasons'], [same, cross], ['same_query', 'shared_record'], strict=True):
            assert reason['basis'] == basis and reason['review_numbers'] == numbers and reason['overlap_count'] == 1
            for side, expected in [('current', item), ('earlier', old)]:
                for field in ('item_id', 'revision_id', 'search', 'subscription', 'status', 'checked_unix_ms'):
                    assert reason[side][field] == expected[field]

    for reason in grouped['finding']['reasons']:
        example, = reason['examples']
        assert example['id'] == 'A'
        for side, edition in [('earlier', 'after'), ('current', 'before')]:
            pin = example[side]['pin']
            assert pin == dict(item_id=reason[side]['item_id'], limit=1)
            row, = ds('diff-inbox-item', pin['item_id'], '--limit', '1')['changes']
            citation = row[edition]['citation']
            start = citation['offset']
            data = sources['feb'][start:start + citation['bytes']]
            assert row[edition]['snapshot_id'] == 'feb' and sha(data) == citation['sha256']
            assert json.loads(data)['id'] == 'A'

    filtered = queue(*finding, '--search', 'signoff', '--subscription', 'audit')
    assert filtered['items'] == [dict(grouped['finding'], reasons=grouped['finding']['reasons'][1:])]
    assert not queue(*finding[:-1], '2')['items']
    assert not queue('--subscription', 'monthly', '--search', 'signoff')['items']
    first = queue('--limit', '1')
    cursor = first['next_after']
    assert cursor and first['scanned'] == 1 and not first['items']
    second = queue('--after', cursor, '--limit', '1')
    assert second['next_after'] and second['items'] == [dict(row, reasons=row['reasons'][:1]) for row in full['items']]
    remaining = queue('--after', second['next_after'])
    assert remaining['next_after'] is None
    assert remaining['items'] == [dict(row, reasons=row['reasons'][1:]) for row in full['items']]
    for args in [('--limit', '0'), ('--limit', '9'), finding[:-2], ('--after', cursor[:-1]),
                 ('--after', cursor, '--subscription', 'monthly'), ('--after', cursor, '--search', 'checks'),
                 ('--after', cursor, *finding)]:
        queue(*args, reject=True)
    ds('inbox-impact', same['item_id'], '--after', cursor, reject=True)

    backup = work / 'backup'
    receipt = cli('backup', '--into', backup)
    book.rename(work / 'offline')
    book = work / 'other'
    assert cli('init')['engagement_id'] != owner
    queue('--after', cursor, reject=True)
    book = work / 'restored'
    assert cli('restore', '--from', backup) == receipt
    before = file_hashes(book)
    assert queue('--limit', '8') == full
    with mcp_client(binary, book, dict(os.environ)) as request:
        params = dict(target='finding', target_id='delay', target_revision=1, search='signoff', subscription='audit')
        for args, expected in [(dict(limit=8), full), (dict(after=cursor, limit=1), second), (params, filtered)]:
            reply = request('tools/call', dict(name='reassessment_queue', arguments=args))
            assert reply['result']['structuredContent'] == expected
        for invalid in [dict(limit=9), dict(status='resolved'), dict(target='finding'), dict(data_dir=str(work))]:
            bad = request('tools/call', dict(name='reassessment_queue', arguments=invalid))
            assert 'error' in bad or bad['result']['isError']
    assert file_hashes(book) == before
    for raw in (sources['jan'], sources['mar'], log):
        path = book / 'originals-v1' / sha(raw)
        assert path.read_bytes() == raw
        path.write_bytes(raw.swapcase())
        queue('--limit', '8', reject=True)
        path.write_bytes(raw)
    assert queue('--limit', '8') == full

    # Closing the partially scanned item must reset the inner cursor.
    current = grouped['finding']['reasons'][0]['current']
    active = review(current, 'acknowledged')
    review(current, 'resolved', reject=True)
    assert queue('--search', 'checks')['items'][0]['reasons'][0]['current']['revision_id'] == active['revision_id']
    review(active, 'resolved')
    assert queue('--after', cursor) == queue()
    investigating = review(cross, 'investigating')
    assert queue()['items'][0]['reasons'][0]['current']['status'] == 'investigating'
    review(investigating, 'dismissed')
    closed = queue()
    assert not closed['items'] and closed['scanned'] == 0 and closed['next_after'] is None
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                grouped_decisions=len(full['items']), reasons_per_decision=2, replayed_example_pairs=2,
                repeated_citation_grouped=True, guarded_triage_verified=True, cursor_isolation_verified=True,
                closed_during_pagination=True, empty_page_continued=True, restored_mcp_matches_cli=True,
                reads_preserved_files=True, damaged_originals_rejected=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-reassessment-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed grouped reassessment, guarded review, pagination and restored MCP replay.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
