"""Check the reassessment queue, reports, outcomes and inbox history against retained and restored evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import BETA6, scenario_hashes
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, published_binary


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


def outcome_args(path, digest, outcome):
    return ('--reassessment-report', path, '--expect-report-sha256', digest, '--outcome', outcome)


def outcome_row(item, state='pending', **details):
    return dict(item_id=item['item_id'], revision_id=item['revision_id'], status=item['status'], state=state, **details)


def recorded(item, report, outcome, number=1):
    decision = item['reviews'][number - 1]
    assert set(decision) == {'reviewed_unix_ms', 'status', 'author', 'role', 'note', 'observation',
                             'research', 'reassessment'}
    assert decision['research'] == report['report']['research']
    assert decision['reassessment'] == dict(report_sha256=report['sha256'], outcome=outcome)
    return outcome_row(item, 'recorded', review_number=number, author='reviewer', role='human', outcome=outcome)


def history_item(summary, item, *numbers):
    """Compare a history row with the list summary and specific original decisions."""
    assert summary['revision_id'] == item['revision_id']
    reviews = []
    for number in numbers:
        decision = dict(item['reviews'][number - 1], review_number=number)
        del decision['note']
        reviews.append(decision)
    return dict(summary, reviews=reviews)


def check_report(export, owner, group, sources):
    report = export['report']
    assert export['sha256'] == sha(compact(report)) and export['next_after'] is None
    assert report['format'] == 'tinybrain.reassessment-report.v1'
    assert report['engagement_id'] == owner and report['publisher_authenticated'] is False
    assert report['research'] == group['research']
    serialized = json.dumps(export)
    for private in ('Private review note', 'reviewer', 'control text', 'Observed delay', 'Timing', 'Policy'):
        assert private not in serialized
    for reason, expected in zip(report['reasons'], group['reasons'], strict=True):
        for field in ('basis', 'review_numbers', 'overlap_count'):
            assert reason[field] == expected[field]
        example, = reason['examples']
        for side, start, end, count in [('earlier', 'jan', 'feb', 3), ('current', 'feb', 'mar', 0)]:
            item = reason[side]
            assert all(item[k] == v for k, v in expected[side].items())
            assert item['kind'] == 'search-across' and item['review_count'] == count
            for field, name in [('from', start), ('to', end)]:
                assert item[field] == dict(snapshot_id=name, sha256=sha(sources[name]))
            assert example[side]['pin'] == expected['examples'][0][side]['pin']
            for citation, stage, name in zip(example[side]['citations'], ['before', 'after'], [start, end], strict=True):
                assert citation['side'] == stage and citation['role'] == 'record'
                assert citation['snapshot_id'] == name and citation['snapshot_sha256'] == sha(sources[name])
                offset = citation['offset']
                raw = sources[name][offset:offset + citation['bytes']]
                assert len(raw) == citation['bytes'] and sha(raw) == citation['sha256']
                assert json.loads(raw)['id'] == 'A'


def exercise(binary, work, previous):
    executable = previous or binary
    book = work / 'live'

    def cli(*args, body=None, reject=False, output=None):
        result = subprocess.run([executable, '--data-dir', book, *args], input=body, capture_output=True, timeout=60)
        if reject:
            assert result.returncode > 0 and not result.stdout, args
            return
        assert result.returncode == 0, (args, result.stderr)
        if output:
            output.write_bytes(result.stdout)
        if args[:2] in [('datasets', 'verify-reassessment-report'), ('datasets', 'inbox-history')] and '--text' in args:
            return result.stdout.decode('ascii')
        return json.loads(result.stdout)

    def ds(*args, **kwargs):
        return cli('datasets', *args, **kwargs)

    def queue(*args, **kwargs):
        return ds('reassessment-queue', *args, **kwargs)

    def history(*args, reject=False):
        result = ds('inbox-history', *args, reject=reject)
        if not reject:
            assert result['engagement_id'] == owner and result['publisher_authenticated'] is False
            serialized = json.dumps(result)
            for private in ('Private review note', 'control text', 'Observed delay', 'Timing confirmed', 'query_pin'):
                assert private not in serialized
            return result

    def export(*args, **kwargs):
        return ds('reassessment-report', *args, **kwargs)

    def verify(path, *args, reject=False):
        result = ds('verify-reassessment-report', '--file', path, *args, reject=reject)
        if not reject:
            assert result['verified'] is True and result['sha256'] == json.loads(path.read_bytes())['sha256']
            assert ('outcomes' in result) == ('--outcomes' in args) and 'Private review note' not in json.dumps(result)
            return result

    def watch(subscription, search, start, key):
        ds('save-search', '--name', search, 'search-across', '--snapshot-id', start, '--text', 'control text ' + key)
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
        records = [dict(id=key, kind='control', text=f'control text {key} {name}') for key in ('A', 'B')]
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
    unrelated = review(unrelated, 'dismissed', *finding)
    _, same = refresh(state, 'mar')
    _, cross = refresh(watch('audit', 'signoff', 'feb', 'A'), 'mar')
    assert old['checked_unix_ms'] < unrelated['checked_unix_ms'] < same['checked_unix_ms'] < cross['checked_unix_ms']

    full = queue('--limit', '8')
    if previous:
        # Exercise the candidate on a restored copy. Retain the original and
        # its Beta 6 backup for an independent rollback at the end.
        baseline, archive = book, work / 'beta6-backup'
        receipt6 = cli('backup', '--into', archive)
        baseline_hashes = file_hashes(baseline), file_hashes(archive)
        executable, book = binary, work / 'upgraded'
        assert cli('restore', '--from', archive) == receipt6
        assert queue('--limit', '8') == full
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

    # Default history includes closed items, repeated citations and changes awaiting a first review.
    inventory = ds('list-inbox', '--status', 'all')['items']
    earlier = history_item(inventory[0], old, 1, 2, 3)
    dismissed = history_item(inventory[1], unrelated, 1)
    pending = [dict(row, reviews=[]) for row in (same, cross)]
    initial_history = history()
    assert initial_history['items'] == [earlier, dismissed, *pending]
    assert initial_history['scanned'] == 4 and initial_history['next_after'] is None
    assert initial_history['summary'] == dict(items=4, open=2, unreviewed=2, reviews=4,
                                             outcomes=dict(unchanged=0, revise=0, inconclusive=0))
    assert history('--status', 'open')['items'] == pending
    assert history(*hypothesis)['items'] == [history_item(inventory[0], old, 3)]
    assert history(*finding)['items'] == [history_item(inventory[0], old, 1, 2), dismissed]
    assert not history(*finding[:-1], '2')['items']
    assert history('--subscription', 'monthly', '--search', 'checks')['items'] == [earlier, pending[0]]
    assert not history('--author', 'other')['items']

    # A continuation is scoped to this engagement, command and all filters, but not the page size.
    prefix = history('--limit', '1')
    resume = prefix['next_after']
    assert resume and prefix['items'] == [earlier] and prefix['scanned'] == 1
    assert history('--after', resume, '--limit', '8')['items'] == [dismissed, *pending]
    assert '--after ' + resume in ds('inbox-history', '--text', '--limit', '1')
    for extra in [('--status', 'open'), ('--author', 'reviewer'), ('--subscription', 'monthly'),
                  ('--search', 'checks'), finding, ('--outcome', 'revise'), ('--report-sha256', 'a' * 64)]:
        history('--after', resume, *extra, reject=True)
    for invalid in [('--limit', '0'), ('--limit', '9'), ('--after', cursor), ('--after', resume[:-1]),
                    ('--report-sha256', 'A' * 64), ('--outcome', 'resolved'), ('--author', 'Reviewer'), finding[:-2]]:
        history(*invalid, reject=True)

    saved, altered = work / 'report.json', work / 'changed.json'
    original = export(*finding, '--limit', '8', output=saved)
    uncertain = outcome_args(saved, original['sha256'], 'inconclusive')
    check_report(original, owner, grouped['finding'], sources)
    check_report(export(*hypothesis), owner, grouped['hypothesis'], sources)
    verify(saved, '--expect-sha256', original['sha256'])
    readable = ds('verify-reassessment-report', '--file', saved, '--text', '--expect-sha256', original['sha256'])
    for expected in ('Verified reassessment evidence', 'finding delay revision 1', original['sha256'],
                     'monthly/checks', 'audit/signoff', 'jan -> feb', 'feb -> mar', 'offset ', 'bytes '):
        assert expected in readable
    assert 'Private review note' not in readable and 'control text' not in readable
    verify(saved, '--expect-sha256', '0' * 64, reject=True)
    verify(saved, '--text', '--outcomes', reject=True)
    for args in [(), finding[:-2], (*finding, '--after', cursor), (*finding, '--limit', '9')]:
        export(*args, reject=True)
    empty = export(*finding, '--limit', '1', output=altered)
    assert empty['report'] is None and empty['sha256'] is None and empty['next_after']
    verify(altered, reject=True)
    page = export(*finding, '--after', empty['next_after'], '--limit', '1', output=altered)
    reasons = original['report']['reasons']
    assert page['report']['reasons'] == reasons[:1] and page['next_after']
    verify(altered)
    review(cross, 'resolved', *outcome_args(altered, page['sha256'], 'unchanged'), reject=True)
    assert export(*finding, '--after', page['next_after'])['report']['reasons'] == reasons[1:]
    selected = export(*finding, '--subscription', 'audit', '--search', 'signoff')
    assert selected['report']['reasons'] == reasons[1:]

    # A matching digest alone cannot establish that the bytes were cited.
    changed = json.loads(saved.read_bytes())
    altered.write_bytes(compact(changed) + b'\n')
    verify(altered)
    changed['report']['reasons'][0]['examples'][0]['earlier']['citations'][0]['offset'] += 1
    altered.write_bytes(compact(changed) + b'\n')
    verify(altered, reject=True)
    review(cross, 'resolved', *outcome_args(altered, changed['sha256'], 'unchanged'), reject=True)
    ds('verify-reassessment-report', '--file', altered, '--text', reject=True)
    changed['sha256'] = sha(compact(changed['report']))
    altered.write_bytes(compact(changed) + b'\n')
    verify(altered, reject=True)
    verify(altered, '--outcomes', reject=True)
    review(cross, 'resolved', *outcome_args(altered, changed['sha256'], 'unchanged'), reject=True)

    for invalid in [reasons[::-1], [reasons[0], reasons[0]], [reasons[0]] * 9]:
        changed = dict(original['report'], reasons=invalid)
        altered.write_bytes(compact(dict(original, report=changed, sha256=sha(compact(changed)))))
        verify(altered, reject=True)
    # A parser silently retaining the final property could hide appended evidence.
    altered.write_bytes(saved.read_bytes().replace(b'"reasons":', b'"reasons":[],"reasons":', 1))
    verify(altered, reject=True)
    altered.write_bytes(saved.read_bytes() + b' ' * (1024 * 1024))
    verify(altered, reject=True)

    backup = work / 'backup'
    receipt = cli('backup', '--into', backup)
    book.rename(work / 'offline')
    book = work / 'other'
    assert cli('init')['engagement_id'] != owner
    queue('--after', cursor, reject=True)
    history('--after', resume, reject=True)
    verify(saved, reject=True)
    book = work / 'restored'
    assert cli('restore', '--from', backup) == receipt
    before = file_hashes(book)
    assert queue('--limit', '8') == full
    assert history() == initial_history
    assert export(*finding) == original
    verify(saved)
    with mcp_client(binary, book, dict(os.environ)) as request:
        params = dict(target='finding', target_id='delay', target_revision=1, search='signoff', subscription='audit')
        reply = request('tools/call', dict(name='reassessment_report', arguments=params))
        assert reply['result']['structuredContent'] == selected
        for invalid in [{}, dict(params, file=str(saved))]:
            bad = request('tools/call', dict(name='reassessment_report', arguments=invalid))
            assert 'error' in bad or bad['result']['isError']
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
        history(reject=True)
        ds('inbox-history', '--text', reject=True)
        queue('--limit', '8', reject=True)
        export(*finding, reject=True)
        verify(saved, reject=True)
        review(same, 'investigating', *uncertain, reject=True)
        path.write_bytes(raw)
    assert queue('--limit', '8') == full

    # Closing the partially scanned item must reset the inner cursor.
    current = grouped['finding']['reasons'][0]['current']
    active = review(current, 'acknowledged')
    assert history('--status', 'acknowledged')['items'] == [
        history_item(ds('list-inbox', '--status', 'acknowledged')['items'][0], active, 1)]
    review(current, 'resolved', reject=True)
    review(active, 'investigating', *uncertain, reject=True)
    assert verify(saved, '--outcomes')['outcomes'] == [outcome_row(active, 'stale'), outcome_row(cross)]
    assert queue('--search', 'checks')['items'][0]['reasons'][0]['current']['revision_id'] == active['revision_id']
    advanced = export(*finding, '--search', 'checks', output=altered)
    assert advanced['report']['reasons'][0]['current']['revision_id'] == active['revision_id']
    review(active, 'resolved')
    assert queue('--after', cursor) == queue()
    investigating = review(cross, 'investigating')
    assert queue()['items'][0]['reasons'][0]['current']['status'] == 'investigating'
    review(investigating, 'dismissed')
    closed = queue()
    assert not closed['items'] and closed['scanned'] == 0 and closed['next_after'] is None
    assert export(*finding)['report'] is None
    latest = review(old, 'resolved', *finding)
    assert ds('verify-reassessment-report', '--file', saved, '--text') == readable
    verify(saved)
    verify(altered)
    ds('delete-inbox-item', old['item_id'], '--expect-revision-id', latest['revision_id'])
    verify(saved, reject=True)
    assert json.loads(saved.read_bytes()) == original

    # Review the same selection on an independent copy of the open queue.
    book = work / 'outcomes'
    assert cli('restore', '--from', backup) == receipt
    before = ds('list-inbox', '--status', 'all')
    assert verify(saved, '--outcomes')['outcomes'] == [outcome_row(same), outcome_row(cross)]
    for skip in (0, 2, 4):
        review(same, 'investigating', *uncertain[:skip], *uncertain[skip + 2:], reject=True)
    for args in [(*uncertain, *finding), (*uncertain, *hypothesis), (*uncertain[:-1], 'invalid'),
                 outcome_args(saved, '0' * 64, 'inconclusive')]:
        review(same, 'investigating', *args, reject=True)
    review(old, 'investigating', *uncertain, reject=True)  # Cited only as an earlier review.
    review(dict(same, revision_id=cross['revision_id']), 'investigating', *uncertain, reject=True)
    assert ds('list-inbox', '--status', 'all') == before and queue('--limit', '8') == full

    first = review(same, 'investigating', *uncertain)
    assert first.pop('applied') and first['review_count'] == 1
    assert review(same, 'investigating', *uncertain) == dict(first, applied=False)
    review(same, 'investigating', *finding, reject=True)
    review(same, 'investigating', *uncertain[:-1], 'revise', reject=True)
    # A different valid selection can pin the identical target and item.
    altered.write_bytes(compact(page))
    review(same, 'investigating', *outcome_args(altered, page['sha256'], 'inconclusive'), reject=True)
    review(first, 'investigating', *uncertain, reject=True)
    assert verify(saved, '--outcomes')['outcomes'] == [recorded(first, original, 'inconclusive'), outcome_row(cross)]

    # The first outcome now supplies another reason for the second item. The
    # newer report must still project one row per current item in reason order.
    followup = export(*finding, '--limit', '8', output=altered)
    assert len(followup['report']['reasons']) == 3
    assert verify(altered, '--outcomes')['outcomes'] == [outcome_row(first), outcome_row(cross)]
    revised = review(first, 'resolved', *outcome_args(altered, followup['sha256'], 'revise'))
    assert revised.pop('applied') and revised['review_count'] == 2
    review(same, 'investigating', *uncertain, reject=True)
    memo = cli('observation', 'put', 'memo', '--source', 'Reviewer', body=b'Timing confirmed')
    confirmed = review(cross, 'resolved', *outcome_args(saved, original['sha256'], 'unchanged'),
                       '--observation-id', 'memo')
    assert confirmed.pop('applied') and confirmed['review_count'] == 1
    assert confirmed['reviews'][0]['observation'] == dict(observation_id='memo', sha256=memo['sha256'])
    expected = [recorded(revised, original, 'inconclusive'), recorded(confirmed, original, 'unchanged')]
    assert verify(saved, '--outcomes', '--expect-sha256', original['sha256'])['outcomes'] == expected
    assert verify(altered, '--outcomes')['outcomes'] == [
        recorded(revised, followup, 'revise', number=2), outcome_row(confirmed, 'stale')]

    # Neither report file needs to be present to read the retained decisions.
    saved = saved.rename(work / 'moved.json')
    altered.unlink()
    archive_outcomes = work / 'outcomes-backup'
    saved_receipt = cli('backup', '--into', archive_outcomes)
    book = work / 'outcomes-restored'
    assert cli('restore', '--from', archive_outcomes) == saved_receipt
    before = file_hashes(book)
    assert verify(saved, '--outcomes')['outcomes'] == expected
    links = ds('list-inbox', '--status', 'all', *finding)
    assert [row['item_id'] for row in links['items']] == [item['item_id'] for item in (old, unrelated, same, cross)]
    assert not ds('list-inbox', '--status', 'all', *finding[:-1], '2')['items']
    # Review numbers are absolute. The first decision still appears after the second one closed the item.
    settled, accepted = links['items'][2:]
    ledger = history()
    assert ledger['items'] == [earlier, dismissed, history_item(settled, revised, 1, 2),
                               history_item(accepted, confirmed, 1)]
    assert ledger['summary'] == dict(items=4, open=0, unreviewed=0, reviews=7,
                                    outcomes=dict(unchanged=1, revise=1, inconclusive=1))
    report_filter = ('--report-sha256', original['sha256'])
    assert not history(*report_filter, '--outcome', 'revise')['items']  # Filters must match one decision.
    assert history('--status', 'resolved', '--outcome', 'inconclusive')['items'] == [
        history_item(settled, revised, 1)]
    assert history('--outcome', 'revise')['items'] == [history_item(settled, revised, 2)]
    skipped = history(*report_filter, '--limit', '2')
    assert skipped['scanned'] == 2 and skipped['next_after'] and skipped['items'] == []
    remainder = history(*report_filter, '--after', skipped['next_after'])
    assert remainder['scanned'] == 2 and remainder['next_after'] is None
    assert remainder['items'] == [history_item(settled, revised, 1), history_item(accepted, confirmed, 1)]
    assert remainder['summary'] == dict(items=2, open=0, unreviewed=0, reviews=2,
                                       outcomes=dict(unchanged=1, revise=0, inconclusive=1))
    readable_history = ds('inbox-history', '--text', *report_filter)
    for expected_text in [owner, original['sha256'], 'reviewer (human)', 'finding delay@1', 'observation memo',
                          'monthly/checks', 'feb -> mar', '1 unchanged | 0 revise | 1 inconclusive']:
        assert expected_text in readable_history
    for hidden in ['Private review note', 'control text', 'Timing confirmed', followup['sha256']]:
        assert hidden not in readable_history
    with mcp_client(binary, book, dict(os.environ)) as request:
        continued = dict(report_sha256=original['sha256'], after=skipped['next_after'])
        for args, page in [({}, ledger), (continued, remainder)]:
            reply = request('tools/call', dict(name='inbox_history', arguments=args))
            assert reply['result']['structuredContent'] == page
        for invalid in [dict(limit=9), dict(after=cursor), dict(target='finding'), dict(file=str(saved))]:
            bad = request('tools/call', dict(name='inbox_history', arguments=invalid))
            assert 'error' in bad or bad['result']['isError']
        params = dict(target='finding', target_id='delay', target_revision=1, status='all')
        reply = request('tools/call', dict(name='list_inbox', arguments=params))
        assert reply['result']['structuredContent'] == links
        for item in (revised, confirmed):
            key = item['item_id']
            assert ds('inbox-item', key) == item
            reply = request('tools/call', dict(name='inbox_item', arguments=dict(item_id=key)))
            assert reply['result']['structuredContent'] == item
    assert file_hashes(book) == before

    # An identically named hypothesis is a different research record.
    book = work / 'hypothesis'
    assert cli('restore', '--from', backup) == receipt
    other = export(*hypothesis, output=altered)
    decided = review(same, 'resolved', *outcome_args(altered, other['sha256'], 'revise'))
    assert verify(altered, '--outcomes')['outcomes'] == [recorded(decided, other, 'revise'), outcome_row(cross)]
    assert verify(saved, '--outcomes')['outcomes'] == [outcome_row(decided, 'stale'), outcome_row(cross)]
    assert [row['item_id'] for row in ds('list-inbox', '--status', 'all', *hypothesis)['items']] == [
        old['item_id'], same['item_id']]
    # A later review by a different actor must not inherit the first reviewer's outcome.
    ds('review-inbox-item', same['item_id'], '--expect-revision-id', decided['revision_id'],
       '--author', 'sam', '--role', 'human', '--note', 'Separate review', '--status', 'investigating', *finding)
    assert not history('--author', 'sam', '--outcome', 'revise')['items']
    assert not history('--author', 'sam', *hypothesis)['items']
    row, = history('--author', 'sam', *finding)['items']
    assert row['review_count'] == 2 and [r['review_number'] for r in row['reviews']] == [2]
    if previous:
        executable, book = previous, work / 'rollback'
        assert cli('restore', '--from', archive) == receipt6
        assert queue('--limit', '8') == full
        assert (file_hashes(baseline), file_hashes(archive)) == baseline_hashes
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                report_bytes_verified=True, report_replay_after_closure=True, rehashed_tampering_rejected=True,
                deleted_history_rejected=True, report_matches_restored_mcp=True,
                guarded_outcome_retry_verified=True, outcomes_per_current_item_verified=True,
                historical_outcomes_preserved=True, outcome_links_match_restored_mcp=True,
                inbox_history_verified=True, history_filters_and_paging_verified=True,
                history_matches_restored_mcp=True, history_rejects_damaged_evidence=True,
                grouped_decisions=len(full['items']), reasons_per_decision=2, replayed_example_pairs=2,
                repeated_citation_grouped=True, guarded_triage_verified=True, cursor_isolation_verified=True,
                closed_during_pagination=True, empty_page_continued=True, restored_mcp_matches_cli=True,
                reads_preserved_files=True, damaged_originals_rejected=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--beta6', type=Path, help='create and recover the queue using the published Beta 6 ZIP')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if args.binary:
        if args.archive or (args.target and not args.beta6):
            parser.error('use --binary PATH alone or with TARGET --beta6 PREVIOUS')
    elif not (args.target and args.archive):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    if args.beta6 and not args.target:
        parser.error('--beta6 requires TARGET')
    with package_workspace('tinybrain-reassessment-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        previous = published_binary(args.target, args.beta6, work, BETA6) if args.beta6 else None
        report = exercise(binary, work, previous)
        if previous:
            hashes = scenario_hashes(BETA6)
            report.update(format='tinybrain.beta6-upgrade.v1', target=args.target, baseline=BETA6,
                          beta6_upgrade_and_rollback=True, previous_zip_sha256=digest(args.beta6),
                          candidate_binary_sha256=report.pop('binary_sha256'),
                          candidate_zip_sha256=digest(args.archive) if args.archive else None,
                          scenario_sha256=hashes, rehearsal_sha256=hashes['rehearse-reassessment.py'])
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed reassessment, portable reports, guarded outcomes, inbox history, paging and restored MCP replay.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
