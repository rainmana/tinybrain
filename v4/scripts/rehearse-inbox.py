"""Check offline intake, review and historical replay of synthetic intelligence changes."""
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
    def catalog(edition, **records):
        rows = [dict(id=key, kind='control', text=value) for key, value in records.items()]
        return json.dumps(dict(format='tinybrain.catalog.v1', namespace='policies', edition=edition,
                               license='Internal', records=rows), ensure_ascii=False).encode()

    # The query matches A, B and C in January. B stays in the document but
    # leaves the results in February. Z is a trace start with no incident edges.
    return {
        'jan': catalog('1', A='Review café', B='Review badges', C='Review exports', Z='Policy'),
        'feb': catalog('2', A='Review café logs', B='Archived', C='Review exports', D='Review backups'),
        'mar': catalog('3', A='Archive logs', C='Review exports', D='Review backups', Z='Policy'),
        'fixed': catalog('other', X='Unrelated'),
    }


def check_citation(sources, snapshot, row):
    citation = row['citation']
    offset = citation['offset']
    block = sources[snapshot][offset:offset + citation['bytes']]
    assert sha(block) == citation['sha256'] and row['snapshot_id'] == snapshot
    assert json.loads(block)['id'] == row['id'] == citation['id']


def check_february(sources, records, trace):
    assert records['counts'] == dict(added=1, removed=1, changed=1, unchanged=1)
    expected = {'A': 'changed', 'B': 'removed', 'D': 'added'}
    for change in records['changes']:
        key = (change['before'] or change['after'])['id']
        assert change['change'] == expected.pop(key)
        for side, snapshot, missing in [('before', 'jan', 'added'), ('after', 'feb', 'removed')]:
            row = change[side]
            assert (row is None) == (change['change'] == missing)
            if row is not None:
                assert row['id'] == key
                check_citation(sources, snapshot, row)
    assert not expected
    assert trace['start_change'] == 'removed' and not trace['changes'] and not any(trace['counts'].values())
    assert trace['before']['start']['id'] == 'Z' and not trace['after']['start']['present']
    check_citation(sources, 'jan', trace['before']['start'])


def exercise(binary, work):
    book, other, backup, restored = (work / key for key in ('live', 'other', 'backup', 'restored'))

    def cli(*args, root=book, reject=False):
        command = ('--data-dir', root, 'datasets', *args)
        if not reject:
            return read(binary, *command)
        failure = subprocess.run([binary, *command], capture_output=True, timeout=60)
        assert failure.returncode > 0 and not failure.stdout, args

    owner = read(binary, '--data-dir', book, 'init')['engagement_id']
    assert read(binary, '--data-dir', other, 'init')['engagement_id'] != owner
    sources = fixtures()
    for name, raw in sources.items():
        path = work / 'source file'
        path.write_bytes(raw)
        assert cli('import', name, '--file', path, '--source', 'Synthetic', '--sha256', sha(raw))['created']
        path.unlink()

    original = ('--snapshot-id', 'jan')
    records = cli('save-search', '--name', 'reviews', 'search-across', *original, '--text', 'review')
    cli('save-search', '--name', 'policy', 'trace', *original, '--start-snapshot', 'jan', '--id', 'Z')
    cli('save-search', '--name', 'stable', 'search-across', *original, '--snapshot-id', 'fixed', '--id', 'C')

    def refresh(state, name, **options):
        return cli('refresh-subscription', state['name'], '--expect-state-id', state['state_id'],
                   '--snapshot-id', name, **options)

    def inbox(*args, **options):
        return cli('list-inbox', *args, **options)

    def show(item_id, **options):
        return cli('inbox-item', item_id, **options)

    def diff(item_id, *args, **options):
        return cli('diff-inbox-item', item_id, *args, **options)

    quiet = cli('subscribe', 'quiet', *original, '--search', 'reviews')
    assert not quiet['inbox']
    quiet = refresh(quiet, 'feb')
    assert quiet['changed_searches'] == ['reviews'] and inbox('--status', 'all')['items'] == []
    cli('unsubscribe', 'quiet', '--expect-state-id', quiet['state_id'])

    registration = ('subscribe', 'monthly', *original, '--search', 'reviews', '--search', 'policy',
                    '--search', 'stable')
    subscribed = cli(*registration, '--inbox')
    assert subscribed['inbox'] and subscribed['created']
    cli(*registration, reject=True)
    # The last watch already selects fixed. The first two comparisons must
    # leave no items behind if substituting the third would duplicate a slot.
    refresh(subscribed, 'fixed', reject=True)
    assert not inbox('--status', 'all')['items']
    assert cli('subscription-status', 'monthly')['state_id'] == subscribed['state_id']
    feb = refresh(subscribed, 'feb')
    assert feb['inbox'] and feb['changed_searches'] == ['reviews', 'policy']
    listed = inbox()
    assert listed['engagement_id'] == owner and listed['next_after'] is None
    items = {row['search']: row for row in listed['items']}
    assert len(listed['items']) == 2 and set(items) == {'reviews', 'policy'}
    for item in items.values():
        assert item['subscription'] == 'monthly' and item['status'] == 'new' and item['review_count'] == 0
        for field, name in [('from', 'jan'), ('to', 'feb')]:
            assert item[field]['snapshot_id'] == name and item[field]['sha256'] == sha(sources[name])
    assert inbox('--subscription', 'monthly', '--status', 'new') == listed
    assert not inbox('--subscription', 'quiet')['items']
    assert not inbox('--search', 'stable')['items']
    assert inbox('--search', 'policy')['items'] == [items['policy']]
    first = inbox('--limit', '1')
    assert first['next_after'] and len(first['items']) == 1
    last = inbox('--after', first['next_after'])
    assert first['items'] + last['items'] == listed['items'] and last['next_after'] is None
    inbox('--limit', '0', reject=True)
    inbox('--limit', '101', reject=True)
    assert not inbox('--status', 'all', root=other)['items']
    key, trace_key = (items[name]['item_id'] for name in ('reviews', 'policy'))
    assert key != trace_key
    show(key, root=other, reject=True)
    diff(key, root=other, reject=True)
    initial = show(key)
    assert initial['reviews'] == [] and initial['revision_id'] == items['reviews']['revision_id']
    assert initial['saved_id'] == records['saved_id'] and initial['state_id'] == feb['state_id']
    assert initial['query_pin'] == records['pin'] and initial['publisher_authenticated'] is False
    record_diff, trace_diff = diff(key), diff(trace_key)
    check_february(sources, record_diff, trace_diff)
    for item, changes in [(items['reviews'], record_diff), (items['policy'], trace_diff)]:
        assert item['counts'] == changes['counts']
        assert changes['pin'] == dict(item_id=item['item_id'])
        current = cli('diff-subscription', 'monthly', '--search', item['search'], '--expect-state-id', feb['state_id'])
        for field in ('before', 'after', 'counts', 'changes'):
            assert changes[field] == current[field]
    page = diff(key, '--limit', '1')
    cursor = page['next_after']
    assert cursor and page['changes'] == record_diff['changes'][:1]
    diff(trace_key, '--after', cursor, reject=True)

    # Neither a lost reply nor a successful recheck creates a duplicate.
    assert not refresh(subscribed, 'feb')['applied']
    refresh(subscribed, 'mar', reject=True)
    same = refresh(feb, 'feb')
    assert same['outcome'] == 'unchanged' and inbox() == listed
    # Repeat the same transition after a reversal. The two occurrences
    # must be separately reviewable, even if the source bytes are identical.
    march = refresh(same, 'mar')
    back = refresh(march, 'feb')
    latest = refresh(back, 'mar')
    all_items = inbox()['items']
    assert len(all_items) == len({i['item_id'] for i in all_items}) == 8
    forward = [i for i in all_items if i['search'] == 'policy' and i['from']['snapshot_id'] == 'feb']
    assert len(forward) == 2
    for item in forward:
        assert item['to']['snapshot_id'] == 'mar' and diff(item['item_id'])['start_change'] == 'added'
    assert diff(key) == record_diff and diff(trace_key) == trace_diff
    assert not inbox('--subscription', 'monthly', '--search', 'stable', '--status', 'all')['items']

    def review(item, status, note, *args, role='human', **options):
        return cli('review-inbox-item', item['item_id'], '--expect-revision-id', item['revision_id'],
                   '--author', 'alex', '--role', role, '--status', status, '--note', note, *args, **options)

    def delete(item, **options):
        return cli('delete-inbox-item', item['item_id'], '--expect-revision-id', item['revision_id'], **options)

    delete(initial, reject=True)
    review(initial, 'acknowledged', 'Seen', root=other, reject=True)
    review(initial, 'acknowledged', 'Seen', '--observation-id', 'missing', reject=True)
    assert show(key) == initial
    ack = review(initial, 'acknowledged', 'Seen')
    assert ack.pop('applied') and ack == show(key) and ack['review_count'] == 1
    assert ack['revision_id'] != initial['revision_id']
    assert review(initial, 'acknowledged', 'Seen') == dict(ack, applied=False)
    review(initial, 'dismissed', 'Stale', reject=True)
    review(ack, 'investigating', ' ', reject=True)
    assert inbox('--status', 'acknowledged')['items'][0]['item_id'] == key
    raw = b'Synthetic review record'
    put = subprocess.check_output([binary, '--data-dir', book, 'observation', 'put', 'memo',
                                   '--source', 'Reviewer'], input=raw, timeout=60)
    assert json.loads(put)['sha256'] == sha(raw)
    active = review(ack, 'investigating', 'Check archive', '--observation-id', 'memo', role='model')
    assert active['applied'] and active['status'] == 'investigating'
    review(ack, 'investigating', 'Check archive', role='model', reject=True)
    note = active['reviews'][-1]
    assert note['role'] == 'model' and note['author'] == 'alex' and note['note'] == 'Check archive'
    assert note['observation']['observation_id'] == 'memo' and note['observation']['sha256'] == sha(raw)
    annotated = review(active, 'investigating', 'Confirmed by reviewer')
    resolved = review(annotated, 'resolved', 'Recorded')
    assert resolved.pop('applied') and resolved['review_count'] == 4
    assert [r['status'] for r in resolved['reviews']] == ['acknowledged', 'investigating', 'investigating', 'resolved']
    assert resolved['reviews'][:2] == active['reviews']
    assert len({i['revision_id'] for i in (initial, ack, active, annotated, resolved)}) == 5
    # Matching the latest note alone is insufficient for a lost-reply retry.
    review(active, 'resolved', 'Recorded', reject=True)
    assert review(annotated, 'resolved', 'Recorded') == dict(resolved, applied=False)
    assert show(key) == resolved
    delete(annotated, reject=True)
    dismissed = review(items['policy'], 'dismissed', 'Outside scope')
    assert dismissed['applied'] and dismissed['status'] == 'dismissed'
    assert inbox('--status', 'resolved')['items'][0]['item_id'] == key
    assert inbox('--status', 'dismissed')['items'][0]['item_id'] == trace_key
    assert {i['item_id'] for i in inbox()['items']} == {i['item_id'] for i in all_items} - {key, trace_key}
    assert cli('subscription-status', 'monthly')['state_id'] == latest['state_id']

    # Remove the live definitions and reuse their names. The original query
    # pins in the inbox must still reproduce the first pair on a new host.
    cli('unsubscribe', 'monthly', '--expect-state-id', latest['state_id'])
    cli('delete-search', 'reviews', '--expect-saved-id', records['saved_id'])
    changed = cli('save-search', '--name', 'reviews', 'search-across', *original, '--id', 'A')
    assert changed['saved_id'] != records['saved_id']
    renewed = cli('subscribe', 'monthly', *original, '--search', 'reviews', '--inbox')
    update = refresh(renewed, 'feb')
    new, = [i for i in inbox()['items'] if i['state_id'] == update['state_id']]
    assert new['saved_id'] == changed['saved_id'] and new['item_id'] != key
    closed = review(new, 'resolved', 'Handled separately')
    assert delete(closed)['deleted']
    # A retry of the original refresh must not resurrect a deleted item.
    assert not refresh(renewed, 'feb')['applied']
    show(new['item_id'], reject=True)
    inventory = inbox('--status', 'all')
    assert len(inventory['items']) == 8 and show(key) == resolved
    receipt = read(binary, '--data-dir', book, 'backup', '--into', backup)
    book.rename(work / 'offline')
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    hashes = file_hashes(restored)
    assert show(key, root=restored) == resolved and diff(key, root=restored) == record_diff
    remainder = diff(key, '--after', cursor, root=restored)
    assert remainder['changes'] == record_diff['changes'][1:] and remainder['next_after'] is None
    with mcp_client(binary, restored, dict(os.environ)) as request:
        for tool, params, expected in [('list_inbox', dict(status='all'), inventory),
                                       ('inbox_item', dict(item_id=key), resolved),
                                       ('diff_inbox_item', record_diff['pin'], record_diff),
                                       ('diff_inbox_item', trace_diff['pin'], trace_diff),
                                       ('diff_inbox_item', dict(item_id=key, after=cursor), remainder)]:
            response = request('tools/call', dict(name=tool, arguments=params))
            assert response['result']['structuredContent'] == expected
        for args in [dict(item_id=key, data_dir=str(other)), dict(item_id=key, status='dismissed')]:
            reply = request('tools/call', dict(name='inbox_item', arguments=args))
            assert 'error' in reply or reply['result']['isError']
    with mcp_client(binary, restored, dict(os.environ), allow_write=True) as request:
        tools = {t['name'] for t in request('tools/list')['result']['tools']}
        assert not tools.intersection({'review_inbox_item', 'delete_inbox_item'})
    assert file_hashes(restored) == hashes

    reopened = review(resolved, 'investigating', 'New evidence', root=restored)
    assert reopened['applied'] and reopened['status'] == 'investigating' and reopened['review_count'] == 5
    delete(resolved, root=restored, reject=True)
    delete(reopened, root=restored, reject=True)
    delete(dismissed, root=restored)
    show(trace_key, root=restored, reject=True)
    assert len(inbox('--status', 'all', root=restored)['items']) == 7
    raw = sources['jan']
    (restored / 'originals-v1' / sha(raw)).write_bytes(raw.replace(b'badges', b'BADGES'))
    diff(key, root=restored, reject=True)
    review(reopened, 'resolved', 'Cannot verify', root=restored, reject=True)
    assert show(key, root=restored)['revision_id'] == reopened['revision_id']
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                sources={name: sha(value) for name, value in sources.items()}, retained_items=len(all_items),
                record_changes=record_diff['counts'], isolated_start_change=trace_diff['start_change'],
                review_count=resolved['review_count'], opt_in_verified=True, retry_deduplicated=True,
                restored_mcp_matches_cli=True, reads_preserved_files=True, cross_engagement_rejected=True,
                damaged_original_rejected=True, linked_observation_verified=True, guarded_deletion=True,
                replay_after_name_reuse=True, repeated_transition_preserved=True, deleted_retry_stayed_deleted=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-inbox-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed inbox intake, guarded reviews, observation links, restored replay and failure isolation.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
