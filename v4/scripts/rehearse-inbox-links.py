"""Verify exact research records linked to retained intelligence changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import BETA5, scenario_hashes
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, published_binary, read, run


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(**document):
    text = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return sha((text + '\n').encode())


def exercise(binary, work, previous=None):
    book, backup, restored = (work / name for name in ('live', 'backup', 'restored'))
    reader = previous or binary

    def cli(*args, body=None, reject=False):
        result = subprocess.run([reader, '--data-dir', book, *args], input=body, capture_output=True, timeout=60)
        if reject:
            assert result.returncode > 0 and not result.stdout, args
            return
        assert result.returncode == 0, (args, result.stderr)
        return json.loads(result.stdout)

    def ds(*args, **kwargs):
        return cli('datasets', *args, **kwargs)

    def review(item, *args, status='investigating', reject=False):
        return ds('review-inbox-item', item['item_id'], '--expect-revision-id', item['revision_id'],
                  '--author', 'sam', '--role', 'human', '--note', 'Check timing', '--status', status,
                  *args, reject=reject)

    owner = cli('init')['engagement_id']
    path = work / 'checklist.txt'
    for name, data in [('jan', b'Review backups\n'), ('feb', b'Review backups\nReview export times\n')]:
        path.write_bytes(data)
        ds('import-lines', name, '--file', path, '--source', 'Checklist', '--namespace', 'ops',
           '--edition', name, '--license', 'Internal', '--kind', 'task', '--sha256', sha(data))
    path.unlink()
    for word in ['review', 'export']:
        ds('save-search', '--name', word, 'search-across', '--snapshot-id', 'jan', '--text', word)
    state = ds('subscribe', 'ops', '--snapshot-id', 'jan', '--search', 'review', '--search', 'export', '--inbox')
    ds('refresh-subscription', 'ops', '--expect-state-id', state['state_id'], '--snapshot-id', 'feb')
    first, second = ds('list-inbox')['items']
    key = first['item_id']
    diff = ds('diff-inbox-item', key)
    assert diff['counts']['added'] == 1

    # Three different records deliberately share an ID. Each depends on a distinct original.
    originals = dict(log=b'Export at noon', clock=b'Clock checked', plan=b'Expected by 11:00')
    for name, data in originals.items():
        assert cli('artifact', 'put', name, '--source', 'Synthetic', body=data)['sha256'] == sha(data)
    actor = ('--author', 'qa', '--role', 'human')
    for name, evidence in [('delay', 'log'), ('offset', 'clock')]:
        cli('finding', 'open', name, '--asset', 'export', '--title', 'Time check', *actor,
            '--confidence', 'medium', '--evidence', evidence)
    opinion = (*actor, '--confidence', 'medium', '--note', 'Clock reviewed')
    cli('hypothesis', 'propose', 'delay', '--claim', 'Clock skew explains the delay.', *opinion,
        '--stance', 'uncertain', '--supports', 'offset@1')
    for name, hour in [('start', '10'), ('finish', '11')]:
        cli('timeline', 'record', name, '--at', f'2026-01-01T{hour}:00:00Z', '--basis', 'reported',
            *actor, '--note', name, '--evidence', 'plan')
    report = cli('report', 'create', 'delay', '--title', 'Plan', *actor, '--as-of', '2',
                 '--event', 'start', '--event', 'finish')
    event, = cli('finding', 'history', 'delay')['events']
    history = cli('hypothesis', 'history', 'delay')
    exported = run(reader, '--data-dir', book, 'report', 'export', 'delay')
    assert report['sha256'] == sha(exported)
    expected = [
        dict(target='finding', id='delay', revision=1,
             sha256=pin(format='tinybrain.finding.pin.v1', engagement_id=owner, finding_id='delay', event=event)),
        dict(target='hypothesis', id='delay', revision=1,
             sha256=pin(format='tinybrain.hypothesis.pin.v1', engagement_id=owner, hypothesis_id='delay',
                        claim=history['claim'], review=history['reviews'][0])),
        dict(target='report', id='delay', sha256=sha(exported)),
    ]

    seen = review(first)
    assert seen.pop('applied') and 'research' not in seen['reviews'][0]
    if previous:
        baseline = work / 'baseline'
        original = cli('backup', '--into', baseline)
        offline = book.rename(work / 'old')
        snapshots = file_hashes(offline), file_hashes(baseline)
        reader = binary
        assert cli('restore', '--from', baseline) == original
        assert ds('inbox-item', key) == seen and ds('diff-inbox-item', key) == diff
    assert review(first) == dict(seen, applied=False)

    finding = ('--target', 'finding', '--target-id', 'delay', '--target-revision', '1')
    hypothesis = ('--target', 'hypothesis', '--target-id', 'delay', '--target-revision', '1')
    timeline = ('--target', 'report', '--target-id', 'delay')
    for invalid in [finding[:-2], hypothesis[:-2], (*timeline, '--target-revision', '1'), ('--target-id', 'delay')]:
        review(seen, *invalid, reject=True)
        ds('list-inbox', *invalid, reject=True)
    review(seen, *finding[:-1], '2', reject=True)
    review(seen, *timeline[:-1], 'missing', reject=True)
    linked = review(seen, *finding)
    assert linked['applied'] and review(seen, *finding) == dict(linked, applied=False)
    review(seen, *hypothesis, reject=True)
    review(seen, reject=True)
    memo = cli('observation', 'put', 'memo', '--source', 'Reviewer', body=b'Clock offset checked')
    active = review(linked, *hypothesis, '--observation-id', 'memo')
    assert active['reviews'][-1]['observation'] == dict(observation_id='memo', sha256=memo['sha256'])
    closed = review(active, *timeline, status='resolved')
    assert closed.pop('applied') and [r['research'] for r in closed['reviews'][1:]] == expected
    review(seen, *finding, reject=True)
    sibling = review(second, *finding)
    repeated = review(sibling, *finding)
    assert repeated.pop('applied') and repeated['review_count'] == 2
    assert ds('inbox-item', key) == closed

    # Change every live head while keeping the historical pins and export stable.
    cli('finding', 'remediate', 'delay', '--base', '1', *actor, '--note', 'Updated', '--evidence', 'plan')
    cli('hypothesis', 'review', 'delay', '--base', '1', *opinion, '--stance', 'contradicts',
        '--contradicts', 'offset@1')
    cli('timeline', 'withdraw', 'finish', '--base', '1', *actor, '--note', 'Revised', '--evidence', 'plan')
    assert ds('inbox-item', key) == closed and ds('diff-inbox-item', key) == diff
    assert run(binary, '--data-dir', book, 'report', 'export', 'delay') == exported
    assert not ds('list-inbox', *timeline)['items']
    review(sibling, *finding[:-1], '2', reject=True)
    all_items = ds('list-inbox', '--status', 'all')['items']
    assert len(all_items) == 2
    assert ds('list-inbox', *finding)['items'] == all_items[1:]
    for args in [finding, hypothesis]:
        assert not ds('list-inbox', '--status', 'all', *args[:-1], '2')['items']
    page = ds('list-inbox', '--status', 'all', *finding, '--limit', '1')
    assert page['next_after'] and page['items'] == all_items[:1]
    rest = ds('list-inbox', '--status', 'all', *finding, '--after', page['next_after'])
    assert rest['items'] == all_items[1:] and rest['next_after'] is None

    receipt = cli('backup', '--into', backup)
    book.rename(work / 'offline')
    book = restored
    assert cli('restore', '--from', backup) == receipt
    before = file_hashes(book)
    assert ds('inbox-item', key) == closed and ds('diff-inbox-item', key) == diff
    with mcp_client(binary, book, dict(os.environ)) as request:
        for args, link in zip([finding, hypothesis, timeline], expected):
            params = dict(target=link['target'], target_id='delay', status='all')
            if 'revision' in link:
                params['target_revision'] = 1
            results = ds('list-inbox', '--status', 'all', *args)
            assert results['items'] == (all_items if args == finding else all_items[:1])
            reply = request('tools/call', dict(name='list_inbox', arguments=params))
            assert reply['result']['structuredContent'] == results
        for name, value in [('inbox_item', closed), ('diff_inbox_item', diff)]:
            reply = request('tools/call', dict(name=name, arguments=dict(item_id=key)))
            assert reply['result']['structuredContent'] == value
        bad = request('tools/call', dict(name='list_inbox', arguments=dict(target='finding', target_id='delay')))
        assert 'error' in bad or bad['result']['isError']
    assert file_hashes(book) == before

    for data, args in zip(originals.values(), [finding, hypothesis, timeline]):
        path = book / 'originals-v1' / sha(data)
        assert path.read_bytes() == data
        path.write_bytes(data.swapcase())
        ds('inbox-item', key, reject=True)
        ds('diff-inbox-item', key, reject=True)
        review(closed, reject=True)
        review(active, *timeline, status='resolved', reject=True)
        review(repeated, *args, reject=True)
        path.write_bytes(data)
        assert ds('inbox-item', key) == closed and ds('inbox-item', second['item_id']) == repeated
    ds('delete-inbox-item', key, '--expect-revision-id', closed['revision_id'])
    assert not ds('list-inbox', '--status', 'all', *hypothesis)['items']
    assert ds('list-inbox', '--status', 'all', *finding)['items'] == all_items[1:]
    assert run(binary, '--data-dir', book, 'report', 'export', 'delay') == exported
    if previous:
        rollback = work / 'rollback'
        assert read(previous, '--data-dir', rollback, 'restore', '--from', baseline) == original
        assert read(previous, '--data-dir', rollback, 'datasets', 'inbox-item', key) == seen
        assert snapshots == (file_hashes(offline), file_hashes(baseline))
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                beta5_upgrade_and_rollback=bool(previous),
                target_types=[link['target'] for link in expected], independently_checked_digests=len(expected),
                damaged_originals_rejected=len(originals), stale_link_rejected=True, exact_retry_verified=True,
                historical_pins_preserved=True, filtered_pagination_verified=True, reads_preserved_files=True,
                restored_mcp_matches_cli=True, deletion_preserved_report=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--beta5', type=Path, help='create the first review using a published Beta 5 ZIP')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if args.binary:
        if args.archive or (args.target and not args.beta5):
            parser.error('use --binary PATH alone or with TARGET --beta5 PREVIOUS')
    elif not (args.target and args.archive):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    if args.beta5 and not args.target:
        parser.error('--beta5 requires TARGET')
    with package_workspace('tinybrain-inbox-links-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        old = published_binary(args.target, args.beta5, work, BETA5) if args.beta5 else None
        report = exercise(binary, work, old)
        if old:
            report.update(format='tinybrain.beta5-upgrade.v1', target=args.target, baseline=BETA5,
                          previous_zip_sha256=digest(args.beta5), candidate_binary_sha256=report.pop('binary_sha256'),
                          candidate_zip_sha256=digest(args.archive) if args.archive else None,
                          scenario_sha256=scenario_hashes(BETA5))
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed verified inbox research links, reverse lookup, historical replay and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
