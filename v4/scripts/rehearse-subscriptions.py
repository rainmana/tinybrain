"""Exercise offline subscription refreshes, rolling changes and replay on a restored notebook."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, read


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixtures():
    def row(key, text, *targets):
        return dict(id=key, kind='control', text=text, links=[dict(relation='see', target=t) for t in targets])

    def catalog(edition, *records, namespace='demo', terms='Internal'):
        return json.dumps(dict(format='tinybrain.catalog.v1', namespace=namespace, edition=edition,
                               license=terms, records=records), ensure_ascii=False).encode()

    # The root never changes. Its first target changes, the second appears,
    # and the third keeps its original bytes despite moving to another offset.
    seed = row('seed', 'Directory', 'A', 'B', 'C')
    stable = row('C', 'Review exports')
    return {
        'base': catalog('1', seed, row('A', 'Review café'), stable, row('D', 'Review archives')),
        'next': catalog('2', stable, row('D', 'Archived'), row('B', 'Review badges'), seed,
                        row('A', 'Review café monthly'), row('E', 'Review receipts')),
        'occupied': catalog('3', row('A', 'Review twice')),
        'foreign': catalog('4', seed, namespace='foreign'),
        'other-terms': catalog('5', seed, terms='External'),
        'other-source': catalog('6', seed),
        'lines': b'Review checklist\n',
    }


def check_transition(sources, update, results, old, new):
    assert update['from']['snapshot_id'] == old and update['to']['snapshot_id'] == new
    assert update['from']['sha256'] == sha(sources[old]) and update['to']['sha256'] == sha(sources[new])
    summarized = {s['name']: s for s in update['results']}
    assert len(update['results']) == len(summarized) == 2
    assert summarized['trace']['start_change'] == results['trace']['start_change'] == 'unchanged'
    forward = old == 'base'
    expected = {
        'records': {'A': 'changed', 'B': 'added', 'D': 'removed', 'E': 'added'},
        'trace': {'A': 'changed', 'B': 'changed'},
    }
    reverse = {'changed': 'changed', 'added': 'removed', 'removed': 'added'}
    for name, result in results.items():
        assert result['next_after'] is None
        assert result['before']['pin']['snapshot_ids'][0] == old
        assert result['after']['pin']['snapshot_ids'][0] == new
        changes = expected[name] if forward else {k: reverse[v] for k, v in expected[name].items()}
        counts = {k: list(changes.values()).count(k) for k in reverse}
        assert result['counts'] == summarized[name]['counts'] == dict(counts, unchanged=1)
        assert len(result['changes']) == len(changes)
        for change in result['changes']:
            item = change['before'] or change['after']
            key = item['id'] if name == 'records' else item['target']['id']
            assert changes.pop(key) == change['change']
            for side, snapshot, absent in [('before', old, 'added'), ('after', new, 'removed')]:
                evidence = change[side]
                assert (evidence is None) == (change['change'] == absent)
                if evidence is None:
                    continue
                records = [evidence] if name == 'records' else [evidence[k] for k in ('source', 'target', 'claim')]
                for record in records:
                    assert record['snapshot_id'] == snapshot
                    if not record.get('present', True):
                        assert snapshot == 'base' and record['id'] == 'B'
                        continue
                    citation = record['citation']
                    offset = citation['offset']
                    block = sources[snapshot][offset:offset + citation['bytes']]
                    assert sha(block) == citation['sha256']
                    assert json.loads(block)['id'] == record['id'] == citation['id']
        assert not changes


def exercise(binary, work):
    book, other, backup, restored = (work / key for key in ('live', 'other', 'backup', 'restored'))
    sources = fixtures()

    def cli(*args, root=book, reject=False):
        command = ('--data-dir', root, 'datasets', *args)
        if not reject:
            return read(binary, *command)
        failure = subprocess.run([binary, *command], capture_output=True, timeout=60)
        assert failure.returncode > 0 and not failure.stdout, args

    owner = read(binary, '--data-dir', book, 'init')['engagement_id']
    assert read(binary, '--data-dir', other, 'init')['engagement_id'] != owner
    sources['copy'] = sources['base']
    for name, raw in sources.items():
        path = work / 'local edition'
        path.write_bytes(raw)
        command = ('import', name)
        if name == 'lines':
            command = ('import-lines', name, '--namespace', 'demo', '--edition', '7',
                       '--license', 'Internal', '--kind', 'control')
        source = 'Other' if name == 'other-source' else 'Synthetic'
        for root in ([book, other] if name == 'base' else [book]):
            assert cli(*command, '--file', path, '--source', source, '--sha256', sha(raw), root=root)['created']
        path.unlink()

    baseline = ('--snapshot-id', 'base')
    records = ('save-search', '--name', 'records', '--history-limit', '2', 'search-across',
               *baseline, '--text', 'review')
    saved = cli(*records)
    traced = cli('save-search', '--name', 'trace', 'trace', *baseline, '--snapshot-id', 'occupied',
                 '--start-snapshot', 'base', '--id', 'seed')
    ids = {'records': saved['saved_id'], 'trace': traced['saved_id']}
    original = {k: cli('run-search', k) for k in ids}
    create = ('subscribe', 'weekly', *baseline, '--search', 'records', '--search', 'trace', '--interval-hours', '168')
    status = ('subscription-status', 'weekly')
    remove = ('unsubscribe', 'weekly')
    delete = ('delete-search', 'records', '--expect-saved-id', ids['records'])

    def refresh(snapshot, guard, **options):
        return cli('refresh-subscription', 'weekly', '--snapshot-id', snapshot, '--expect-state-id', guard, **options)

    def diff(search, guard, *args, **options):
        return cli('diff-subscription', 'weekly', '--search', search, '--expect-state-id', guard, *args, **options)

    excessive = [arg for n in range(9) for arg in ('--search', f'q{n}')]
    for args in [('subscribe', 'weekly', *baseline, *excessive), (*create[:-1], '0'), (*create, '--search', 'records'), (*create, '--search', 'missing'),
                 ('subscribe', 'weekly', '--snapshot-id', 'next', '--search', 'records')]:
        cli(*args, reject=True)
    assert not cli('list-subscriptions')['subscriptions']
    initial = cli(*create)
    pin = initial['state_id']
    assert initial.pop('created') and len(pin) == 64 and initial['previous_state_id'] is None
    assert initial == cli(*status) and cli(*create) == dict(initial, created=False)
    assert initial['engagement_id'] == owner and initial['source'] == 'Synthetic'
    assert initial['parser'] == 'tinybrain.catalog.v1'
    assert initial['namespace'] == 'demo' and initial['license'] == 'Internal'
    assert initial['baseline'] == initial['current'] and initial['baseline']['sha256'] == sha(sources['base'])
    assert {s['name']: s['saved_id'] for s in initial['searches']} == ids
    assert initial['changed_searches'] == [] and initial['publisher_authenticated'] is False
    assert initial['interval_hours'] == 168 and initial['due'] and initial['outcome'] == 'initial'
    assert initial['last_update'] is initial['checked_unix_ms'] is initial['next_check_unix_ms'] is None
    cli(*create[:-1], '24', reject=True)
    cli(*delete, reject=True)
    diff('records', pin, reject=True)
    # The isolated record has no incident edges. Its loss and return must
    # remain visible even when all relationship counts are zero.
    cli('save-search', '--name', 'isolated', 'trace', *baseline, '--start-snapshot', 'base', '--id', 'D')
    second = cli('subscribe', 'also', *baseline, '--search', 'isolated')
    for snapshot, change in [('occupied', 'removed'), ('base', 'added')]:
        second = cli('refresh-subscription', 'also', '--snapshot-id', snapshot, '--expect-state-id', second['state_id'])
        assert second['changed_searches'] == ['isolated']
        summary, = second['last_update']['results']
        replay = cli('diff-subscription', 'also', '--search', 'isolated', '--expect-state-id', second['state_id'])
        assert replay['start_change'] == summary['start_change'] == change
        assert not replay['changes'] and not any(summary['counts'].values())

    # A separate acquisition can update the edition without changing a result.
    copied = cli('refresh-subscription', 'also', '--snapshot-id', 'copy', '--expect-state-id', second['state_id'])
    assert copied['outcome'] == 'updated' and copied['changed_searches'] == []
    assert copied['last_update']['results'][0]['start_change'] == 'unchanged'
    assert copied['current']['sha256'] == copied['baseline']['sha256']
    assert copied['current']['snapshot_id'] == 'copy'
    page = cli('list-subscriptions', '--limit', '1')
    tail = cli('list-subscriptions', '--after', page['next_after'])
    assert [s['name'] for s in page['subscriptions'] + tail['subscriptions']] == ['also', 'weekly']
    assert tail['next_after'] is None
    assert not cli('list-subscriptions', root=other)['subscriptions']
    cli(*records, root=other)
    foreign = cli('subscribe', 'weekly', *baseline, '--search', 'records', root=other)
    assert foreign['state_id'] != pin
    refresh('base', pin, root=other, reject=True)

    # The occupied slot is valid for the record query but would duplicate
    # the trace's other edition. Never commit just the first comparison.
    for invalid in ['missing', 'other-source', 'foreign', 'other-terms', 'lines', 'occupied']:
        refresh(invalid, pin, reject=True)
    assert cli(*status) == initial
    updated = refresh('next', pin)
    assert updated.pop('applied') and updated['previous_state_id'] == pin and updated['state_id'] != pin
    assert updated['changed_searches'] == ['records', 'trace']
    assert updated['outcome'] == 'updated' and not updated['due']
    assert updated['next_check_unix_ms'] - updated['checked_unix_ms'] == 168 * 3600_000
    assert updated['baseline'] == initial['baseline'] and updated['current']['snapshot_id'] == 'next'
    assert {s['name']: s['saved_id'] for s in updated['last_update']['results']} == ids
    assert cli(*create) == dict(updated, created=False)
    assert refresh('next', pin) == dict(updated, applied=False)
    refresh('base', pin, reject=True)
    cli(*remove, '--expect-state-id', pin, reject=True)

    same = refresh('next', updated['state_id'])
    current = same['state_id']
    assert same.pop('applied') and same['outcome'] == 'unchanged' and current != updated['state_id']
    assert same['changed_searches'] == []
    assert same['last_update'] == updated['last_update'] and same['current'] == updated['current']
    diff('records', updated['state_id'], reject=True)
    refresh('next', pin, reject=True)
    assert cli(*status) == same
    hashes = file_hashes(book)
    results = {name: diff(name, current) for name in ids}
    check_transition(sources, same['last_update'], results, 'base', 'next')
    first = diff('records', current, '--limit', '1')
    assert first['changes'] == results['records']['changes'][:1] and first['next_after']
    diff('trace', current, '--after', first['next_after'], reject=True)
    assert {name: cli('run-search', name) for name in ids} == original
    listed = cli('list-subscriptions')
    assert file_hashes(book) == hashes

    copied = read(binary, '--data-dir', book, 'backup', '--into', backup)
    book.rename(work / 'offline')
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == copied
    hashes = file_hashes(restored)
    assert cli(*status, root=restored) == same
    remainder = diff('records', current, '--after', first['next_after'], root=restored)
    assert remainder['changes'] == results['records']['changes'][1:] and remainder['next_after'] is None
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def call(tool, **params):
            return request('tools/call', dict(name=tool, arguments=params))

        assert call('list_subscriptions')['result']['structuredContent'] == listed
        assert call('subscription_status', name='weekly')['result']['structuredContent'] == same
        for name, result in results.items():
            assert result['pin'] == dict(name='weekly', search=name, expect_state_id=current)
            assert call('diff_subscription', **result['pin'])['result']['structuredContent'] == result
        for extra in (dict(data_dir=str(other)), dict(expect_state_id=pin), dict(remember=True)):
            reply = call('diff_subscription', **dict(first['pin'], **extra))
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == hashes

    # Returning to a previously seen edition must compare against the last
    # successful refresh. The saved definitions remain pinned to the original.
    reverted = refresh('base', current, root=restored)
    guard = reverted['state_id']
    assert reverted.pop('applied') and reverted['outcome'] == 'updated' and reverted['current'] == initial['baseline']
    diff('records', guard, '--after', first['next_after'], root=restored, reject=True)
    reverse = {k: diff(k, guard, root=restored) for k in ids}
    check_transition(sources, reverted['last_update'], reverse, 'next', 'base')
    assert {name: cli('run-search', name, root=restored) for name in ids} == original
    raw = sources['next']
    (restored / 'originals-v1' / sha(raw)).write_bytes(raw.replace(b'monthly', b'weekly!'))
    refresh('next', guard, root=restored, reject=True)
    diff('records', guard, root=restored, reject=True)
    assert cli(*status, root=restored) == reverted
    assert cli(*remove, '--expect-state-id', guard, root=restored)['deleted']
    cli(*status, root=restored, reject=True)
    replacement = cli(*create, root=restored)
    assert replacement['state_id'] not in (pin, guard)
    cli(*remove, '--expect-state-id', guard, root=restored, reject=True)
    # Rechecking the exact same ID must still verify its original bytes.
    raw = sources['base']
    (restored / 'originals-v1' / sha(raw)).write_bytes(raw.replace(b'archives', b'archive!'))
    refresh('base', replacement['state_id'], root=restored, reject=True)
    assert cli(*status, root=restored)['state_id'] == replacement['state_id']
    cli(*remove, '--expect-state-id', replacement['state_id'], root=restored)
    assert cli(*delete, root=restored)['deleted']
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                sources={k: sha(v) for k, v in sources.items()}, interval_hours=initial['interval_hours'],
                record_changes=results['records']['counts'], trace_changes=results['trace']['counts'],
                same_edition_rechecked=True, saved_baseline_preserved=True, rollback_compared_to_previous=True,
                isolated_start_reappeared=True, identical_reacquisition_silent=True,
                stale_state_rejected=True, damaged_source_rejected=True, cross_engagement_rejected=True,
                restored_mcp_matches_cli=True, reads_preserved_files=True, guarded_unsubscribe=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-subscriptions-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed local subscription refresh, guarded replay, restored MCP comparisons and failure isolation.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
