"""Reopen saved dataset queries and compare cited results in a disposable local notebook."""
import argparse
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, read


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode()


def fixtures():
    def row(key, text, *targets):
        return dict(id=key, kind='control', text=text, links=[dict(relation='see', target=t) for t in targets])

    def edition(name, *records, namespace='demo'):
        return encode(dict(format='tinybrain.catalog.v1', namespace=namespace, edition=name,
                           license='Internal', records=records))

    # The seed's links are byte-identical. B changes, C resolves, and D just
    # moves. E stops matching the text query and drops its incoming link.
    seed = row('seed', 'Entry', 'B', 'C', 'D')
    stable = row('D', 'Review annually')
    return {
        'base': edition('1', seed, row('B', 'Review Café'), stable, row('E', 'Review', 'seed')),
        'next': edition('2', stable, row('E', 'Archived'), row('F', 'Review', 'seed'), seed,
                        row('C', 'Review'), row('B', 'Review Café again')),
        'gone': edition('3', stable),
        'side': edition('4', row('B', 'Review separate B')),
        'foreign': edition('5', seed, namespace='unrelated'),
    }


def cited(sources, record):
    raw = sources[record['snapshot_id']]
    ref = record['citation']
    start = ref['offset']
    block = raw[start:start + ref['bytes']]
    assert sha(block) == ref['sha256'] and json.loads(block)['id'] == record['id'] == ref['id']


def check_changes(sources, report, before, after, field, key, expected):
    assert report['next_after'] is None
    for side, result in [('before', before), ('after', after)]:
        assert report[side]['pin'] == result['pin']
        assert report[side]['snapshots'] == result['snapshots']
        assert report[side]['total_' + ('edges' if field == 'edges' else 'matches')] == len(result[field])
    assert report['counts'] == {change: list(expected.values()).count(change)
                                for change in ('added', 'removed', 'changed', 'unchanged')}
    changes = {}
    for item in report['changes']:
        identity = key(item['before'] or item['after'])
        assert identity not in changes
        changes[identity] = item['change']
        for side, result in [('before', before), ('after', after)]:
            row = item[side]
            reference = next((r for r in result[field] if key(r) == identity), None)
            if reference and field == 'records':
                slot = result['pin']['snapshot_ids'].index(reference['snapshot_id'])
                reference = dict(reference, slot=slot)
            assert row == reference
            if row is None:
                continue
            if field == 'edges':
                for part in ('claim', 'source', 'target'):
                    if row[part]['present']:
                        cited(sources, row[part])
            else:
                cited(sources, row)
    assert changes == {k: v for k, v in expected.items() if v != 'unchanged'}


def secondary_evidence(cli, work, sources):
    # Change the bytes of a separate CSF projection and a historical STIX
    # version while leaving the matching element and newest object untouched.
    tests = Path(__file__).resolve().parents[1] / 'tests'
    csf = (tests / 'csf/core-1.json').read_bytes()
    stix = (tests / 'stix/review.json').read_bytes()
    revised = csf.replace(b'"dest_element_identifier":"PR.AA-01"', b'"dest_element_identifier": "PR.AA-01"', 1)
    updated = stix.replace(b'Example team', b'Review team', 1)
    for name, raw in [('csf', csf), ('revised', revised), ('bundle', stix), ('update', updated)]:
        path = work / 'supplement'
        path.write_bytes(raw)
        if name in ('csf', 'revised'):
            command = ('import-csf', '--filters', 'Active only')
        else:
            command = ('import-stix', '--namespace', 'demo', '--edition', name, '--license', 'Synthetic')
        cli(*command, name, '--source', 'Exercise', '--file', path, '--sha256', sha(raw))
        path.unlink()
        sources[name] = raw

    def verify(record, citation):
        start = citation['offset']
        assert sha(sources[record['snapshot_id']][start:start + citation['bytes']]) == citation['sha256']
        return citation['sha256']

    for name, old, new, key, detail in [
            ('element', 'csf', 'revised', 'PR.AA-01', 'projections'),
            ('object', 'bundle', 'update', 'REVIEW-7', 'previous_versions')]:
        cli('save-search', '--name', name, 'search-across', '--snapshot-id', old, '--id', key)
        result = cli('diff-search', name, '--replace', f'{old}={new}')
        item, = result['changes']
        assert item['change'] == 'changed'
        a, b = item['before'], item['after']
        assert verify(a, a['citation']) == verify(b, b['citation'])
        assert [verify(a, v['citation']) for v in a[detail]] != [verify(b, v['citation']) for v in b[detail]]

    cli('save-search', '--name', 'isolated', '--history-limit', '1', 'trace',
        '--snapshot-id', 'side', '--start-snapshot', 'side', '--id', 'B')
    result = cli('diff-search', 'isolated', '--replace', 'side=gone', '--remember')
    assert not result['changes'] and result['start_change'] == 'removed'
    entry, = cli('run-search', 'isolated')['saved']['history']
    assert entry['start_change'] == 'removed' and entry['pin'] == result['pin']


def exercise(binary, work):
    book, other, backup, restored = (work / key for key in ('live', 'other', 'backup', 'restored'))
    sources = fixtures()

    def cli(*args, root=book, reject=False):
        args = ('--data-dir', root, 'datasets', *args)
        if not reject:
            return read(binary, *args)
        failure = subprocess.run([binary, *args], capture_output=True, timeout=60)
        assert failure.returncode > 0 and not failure.stdout, args

    owner = read(binary, '--data-dir', book, 'init')['engagement_id']
    assert read(binary, '--data-dir', other, 'init')['engagement_id'] != owner
    for name, raw in sources.items():
        path = work / 'input copy'
        path.write_bytes(raw)
        for root in (book, other):
            assert cli('import', name, '--source', 'Synthetic', '--sha256', sha(raw), '--file', path, root=root)['created']
        path.unlink()

    def records(snapshot):
        return ('search-across', '--snapshot-id', snapshot, '--snapshot-id', 'side', '--text', 'review')

    def trace(snapshot):
        return ('trace', '--snapshot-id', snapshot, '--start-snapshot', snapshot, '--id', 'seed', '--depth', '2')

    baseline, links = cli(*records('base')), cli(*trace('base'))
    assert baseline['total_matches'] == links['total_edges'] == 4
    assert cli('list-searches')['searches'] == []
    save = ('save-search', '--name', 'records', '--history-limit', '2', *records('base'))
    for args in [(*save, '--expect-search-id', '0' * 64), (*save, '--limit', '1'),
                 ('save-search', '--name', 'records', '--history-limit', '21', *records('base')),
                 ('save-search', '--name', 'records', *trace('gone'))]:
        cli(*args, reject=True)
    assert not cli('list-searches')['searches']
    saved = cli(*save, '--expect-search-id', baseline['pin']['expect_search_id'])
    saved_id = saved['saved_id']
    assert saved['created'] and saved['pin'] == baseline['pin'] and saved['engagement_id'] == owner
    assert saved['history_limit'] == 2 and saved['history'] == []
    assert cli(*save) == dict(saved, created=False)
    cli('save-search', '--name', 'records', '--history-limit', '2', *records('next'), reject=True)
    cli('save-search', '--name', 'records', *records('base'), reject=True)
    walk = ('save-search', '--name', 'trace', *trace('base'))
    traced = cli(*walk, '--expect-trace-id', links['pin']['expect_trace_id'])
    assert traced['history_limit'] == 0 and traced['pin'] == links['pin']
    listing = cli('list-searches')
    assert [s['name'] for s in listing['searches']] == ['records', 'trace']
    first = cli('list-searches', '--limit', '1')
    last = cli('list-searches', '--after', first['next_after'])
    assert first['searches'] + last['searches'] == listing['searches'] and last['next_after'] is None
    assert not cli('list-searches', root=other)['searches']
    cli('run-search', 'records', root=other, reject=True)
    assert cli(*save, root=other)['saved_id'] != saved_id

    guard = ('--expect-saved-id', saved_id)
    cli('run-search', 'records', *guard, root=other, reject=True)
    check = ('diff-search', 'records', '--replace', 'base=next')
    follow = ('diff-search', 'trace', '--replace', 'base=next')
    hashes = file_hashes(book)
    original = cli('run-search', 'records', *guard)
    assert original == dict(baseline, saved=original['saved']) and original['saved']['saved_id'] == saved_id
    original_trace = cli('run-search', 'trace')
    assert original_trace == dict(links, saved=original_trace['saved'])
    changed = cli(*check)
    pin = changed['pin']
    assert pin == dict(name='records', replace=['base=next'], expect_saved_id=saved_id,
                       expect_diff_id=pin['expect_diff_id'])
    check_changes(sources, changed, baseline, cli(*records('next')), 'records',
                  lambda r: (r['snapshot_id'] == 'side', r['id']),
                  {(False, 'B'): 'changed', (False, 'C'): 'added', (False, 'D'): 'unchanged',
                   (False, 'E'): 'removed', (False, 'F'): 'added', (True, 'B'): 'unchanged'})
    edges = cli(*follow)
    assert edges['start_change'] == 'unchanged'
    check_changes(sources, edges, links, cli(*trace('next')), 'edges',
                  lambda e: (e['source']['id'], e['target']['id']),
                  {('seed', 'B'): 'changed', ('seed', 'C'): 'changed', ('seed', 'D'): 'unchanged',
                   ('E', 'seed'): 'removed', ('F', 'seed'): 'added'})
    absent = cli('diff-search', 'trace', '--replace', 'base=gone')
    assert absent['start_change'] == 'removed' and not absent['after']['start']['present']
    assert absent['counts']['removed'] == 4 and absent['after']['total_edges'] == 0

    for args, full in [(check, changed), (follow, edges)]:
        page = cli(*args, '--limit', '1')
        token = page['next_after']
        assert token and page == dict(full, changes=full['changes'][:1], next_after=token)
        tail = cli(*args, '--after', token, '--expect-diff-id', full['pin']['expect_diff_id'])
        assert tail == dict(full, changes=full['changes'][1:])
        cli(*args[:-1], 'base=gone', '--after', token, reject=True)
    cli(*check, '--after', cli(*check, '--limit', '1')['next_after'], root=other, reject=True)
    for replacement in ['base=foreign', 'base=side', 'missing=next', 'base=missing', 'bad']:
        cli(*check[:-1], replacement, reject=True)
    cli(*check, '--replace', 'base=gone', reject=True)
    both = cli(*check, '--replace', 'side=gone')
    assert both['after']['pin']['snapshot_ids'] == ['next', 'gone']
    assert both['counts'] == dict(added=3, changed=1, removed=2, unchanged=1)
    cli(*check[:-1], 'base=gone', '--expect-diff-id', pin['expect_diff_id'], reject=True)
    assert file_hashes(book) == hashes
    cli(*follow, '--remember', reject=True)
    assert cli('run-search', 'trace')['saved']['history'] == []

    # Persist only explicitly requested summaries. A duplicate request should
    # be safe to repeat, even when it uses another page size.
    history = []
    for replacement in ('base=gone', 'side=gone', 'base=next'):
        result = cli(*check[:-1], replacement, *guard, '--remember')
        history.append(dict(pin=result['pin'], counts=result['counts']))
        assert result['saved']['history'] == history[-2:]
    replay = cli(*check, '--limit', '1', '--remember')
    assert replay['saved']['history'] == history[-2:]
    current = cli('run-search', 'records', *guard)
    assert current == dict(original, saved=dict(original['saved'], history=history[-2:]))
    latest = cli(*check)
    assert latest == dict(changed, saved=current['saved'])

    copied = read(binary, '--data-dir', book, 'backup', '--into', backup)
    book.rename(work / 'offline')
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == copied
    hashes = file_hashes(restored)
    assert cli('run-search', 'records', *guard, root=restored) == current
    assert cli(*follow, root=restored) == edges
    assert cli(*check, '--after', replay['next_after'], root=restored) == dict(latest, changes=latest['changes'][1:])
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def call(tool, **params):
            return request('tools/call', dict(name=tool, arguments=params))

        assert call('list_saved_searches')['result']['structuredContent'] == listing
        for result in [current, original_trace]:
            info = result['saved']
            answer = call('run_saved_search', name=info['name'], expect_saved_id=info['saved_id'])
            assert answer['result']['structuredContent'] == result
        for result in [latest, edges]:
            assert call('diff_saved_search', **result['pin'])['result']['structuredContent'] == result
        for extra in [dict(remember=True), dict(data_dir=str(other)), dict(expect_saved_id='0' * 64)]:
            reply = call('diff_saved_search', **dict(pin, **extra))
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == hashes

    # A damaged candidate cannot be treated as an empty edition, or cause
    # the saved baseline to move. Removing the definition requires its own pin.
    raw = sources['next']
    (restored / 'originals-v1' / sha(raw)).write_bytes(raw.replace(b'again', b'other'))
    for args in (check, follow):
        cli(*args, '--limit', '1', root=restored, reject=True)
    assert cli('run-search', 'records', root=restored) == current
    delete = ('delete-search', 'records')
    cli(*delete, '--expect-saved-id', traced['saved_id'], root=restored, reject=True)
    assert cli(*delete, *guard, root=restored)['deleted']
    cli('run-search', 'records', root=restored, reject=True)
    recreated = cli(*save, root=restored)
    assert recreated['saved_id'] != saved_id and not recreated['history']
    cli(*delete, *guard, root=restored, reject=True)
    assert cli('run-search', 'trace', root=restored) == original_trace

    secondary_evidence(partial(cli, root=other), work, sources)
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                sources={name: sha(raw) for name, raw in sources.items()}, history_limit=saved['history_limit'],
                record_changes=changed['counts'], trace_changes=edges['counts'], missing_trace_start_checked=True,
                restored_mcp_matches_cli=True, reads_preserved_files=True, cross_engagement_rejected=True,
                damaged_source_rejected=True, guarded_delete_and_recreate=True,
                secondary_citations_checked=True, isolated_start_retained=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-saved-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed saved search replay, cited changes, retention, isolation, restored MCP reads and guarded deletion.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
