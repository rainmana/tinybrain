"""Check finding search and historical verification against retained decisions and originals."""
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


def pin(owner, key, event):
    document = dict(format='tinybrain.finding.pin.v1', engagement_id=owner, finding_id=key, event=event)
    text = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return dict(target='finding', id=key, revision=event['revision'], sha256=sha((text + '\n').encode()))


def exercise(binary, work):
    live, backup, restored, other = (work / name for name in ('live', 'backup', 'restored', 'other'))

    def cli(db, *args, body=None, reject=None):
        result = subprocess.run([binary, '--data-dir', db, *args], input=body, capture_output=True, timeout=60)
        if reject is not None:
            assert result.returncode == 1 and not result.stdout, (args, result.returncode)
            assert result.stderr.startswith(b'tinybrain: ') and reject in result.stderr, (args, result.stderr)
            return
        assert result.returncode == 0, (args, result.stderr)
        return json.loads(result.stdout)

    def search(db, *args, reject=None):
        return cli(db, 'finding', 'search', *args, reject=reject)

    def open_finding(db, key, asset, title, confidence, evidence, *args):
        return cli(db, 'finding', 'open', key, '--author', 'alex', '--role', 'model', '--asset', asset,
                   '--title', title, '--confidence', confidence, '--evidence', evidence, *args)['event']

    def decide(action, base, actor, note, *args):
        return cli(live, 'finding', action, 'zulu', '--base', str(base), '--author', actor,
                   '--note', note, *args)['event']

    def summary(event):
        assert event['evidence_sha256'] == sha(originals[event['evidence_id']])
        return {key: event[key] for key in ('revision', 'author', 'role', 'recorded_unix_ms',
                                           'evidence_id', 'evidence_sha256')}

    def row(key, state, latest):
        first = openings[key]
        return dict(finding_id=key, asset=first['asset'], title=first['title'], location=first['location'],
                    confidence=first['confidence'], state=state, latest_revision=latest['revision'],
                    opening=summary(first), latest=summary(latest), research=pin(owner, key, latest))

    def verification(event):
        return dict(format='tinybrain.finding.verify.v1', engagement_id=owner, verified=True,
                    research=pin(owner, 'zulu', event), event=event)

    owner = cli(live, 'init')['engagement_id']
    foreign = cli(other, 'init')['engagement_id']
    assert foreign != owner and search(live)['findings'] == []
    originals = dict(log=b'Original record', patch=b'Patch note', failed=b'Field missing',
                     passed=b'Field present', sample=b'Example')
    for key, data in originals.items():
        cli(live, 'artifact', 'put', key, '--source', 'Synthetic', body=data)
    cli(other, 'artifact', 'put', 'log', '--source', 'Synthetic', body=b'Other record')
    same = ('zulu', 'Portal', 'Review [A]*', 'high', 'log', '--location', 'Guide.md:20')
    open_finding(other, *same)

    # Insert IDs out of order and give the near matches the same title or a similar asset.
    openings = dict(zulu=open_finding(live, *same),
                    echo=open_finding(live, 'echo', 'Portal', 'Review [A]*', 'low', 'sample'),
                    alpha=open_finding(live, 'alpha', 'portal', 'Review A', 'high', 'sample'),
                    mike=open_finding(live, 'mike', 'Portal-old', 'Review A', 'high', 'sample'))
    initial = openings['zulu']
    assert search(live, '--state', 'open')['findings'] == [row(k, 'open', openings[k]) for k in sorted(openings)]
    patch = decide('remediate', 1, 'dev', 'Private patch note', '--evidence', 'patch')
    assert search(live, '--state', 'remediated')['findings'] == [row('zulu', 'remediated', patch)]
    failed = decide('retest', 2, 'qa', 'Missing field', '--evidence', 'failed', '--outcome', 'failed')
    assert search(live, '--state', 'retest-failed')['findings'] == [row('zulu', 'retest-failed', failed)]
    decide('remediate', 3, 'dev', 'Second attempt', '--evidence', 'patch')
    passed = decide('retest', 4, 'qa', 'Private retest note', '--evidence', 'passed', '--outcome', 'passed')
    hit, = search(live, '--state', 'retest-passed')['findings']
    assert hit == row('zulu', 'retest-passed', passed)
    assert not search(live, '--state', 'closed')['findings']
    saved = hit['research']
    verify = ('finding', 'verify', saved['id'], '--revision', str(saved['revision']), '--expect-sha256', saved['sha256'])
    closed = decide('close', 5, 'sam', 'Private final decision')
    assert cli(live, *verify) == verification(passed)
    assert cli(live, 'finding', 'verify', 'zulu', '--revision', '6') == verification(closed)
    assert not search(live, '--state', 'retest-passed')['findings']
    assert not search(live, '--text', 'Private retest note')['findings']

    expected = [row(k, 'open', openings[k]) for k in ('alpha', 'echo', 'mike')] + [row('zulu', 'closed', closed)]
    original_files = file_hashes(live), file_hashes(other)
    full = search(live)
    assert full == dict(format='tinybrain.finding.search.v1', engagement_id=owner, scanned=4,
                        findings=expected, next_after=None)
    assert 'Private' not in json.dumps(full)
    assert search(live, '--text', '[a]*')['findings'] == [expected[1], expected[3]]
    assert search(live, '--text', 'GUIDE.MD')['findings'] == [expected[3]]
    assert search(live, '--author', 'qa')['findings'] == []
    assert search(live, '--confidence', 'low')['findings'] == [expected[1]]
    assert search(live, '--asset', 'Unknown')['findings'] == []
    timestamp = closed['recorded_unix_ms']
    exact = ('--author', 'sam', '--text', 'FINAL', '--confidence', 'high', '--state', 'closed')
    recent = search(live, *exact, '--since-ms', str(timestamp), '--before-ms', str(timestamp + 1))
    assert recent['findings'] == [expected[3]]
    assert not search(live, *exact, '--before-ms', str(timestamp))['findings']
    assert not search(live, *exact, '--since-ms', str(timestamp + 1))['findings']

    # Vary page size and restart between each request. Empty filtered pages still advance.
    first = search(live, '--asset', 'Portal', '--limit', '1')
    cursor = first['next_after']
    assert cursor and first['scanned'] == 1 and not first['findings']
    second = search(live, '--asset', 'Portal', '--after', cursor, '--limit', '2')
    assert second['scanned'] == 2 and second['findings'] == [expected[1]] and second['next_after']
    last = search(live, '--asset', 'Portal', '--after', second['next_after'])
    assert last['scanned'] == 1 and last['findings'] == [expected[3]] and last['next_after'] is None
    for args, error in [
        (('--asset', 'portal', '--after', cursor), b'cursor does not match'),
        (('--asset', 'Portal', '--after', cursor[:-1]), b'cursor does not match'),
        (('--since-ms', '2', '--before-ms', '1'), b'since-ms must precede'),
        (('--text', '  '), b'must contain'),
        (('--limit', '0'), b'limit must be'),
        (('--limit', '21'), b'limit must be'),
    ]:
        search(live, *args, reject=error)
    search(other, '--asset', 'Portal', '--after', cursor, reject=b'cursor does not match')
    foreign_row, = search(other)['findings']
    assert foreign_row['research'] == pin(foreign, 'zulu', cli(other, 'finding', 'history', 'zulu')['events'][0])
    cli(other, 'finding', 'verify', 'zulu', '--revision', '1', '--expect-sha256',
        pin(owner, 'zulu', initial)['sha256'], reject=b'research digest mismatch')
    cli(live, *verify[:-1], '0' * 64, reject=b'research digest mismatch')
    cli(live, 'finding', 'verify', 'zulu', '--revision', '7', reject=b'finding revision not found')
    assert original_files == (file_hashes(live), file_hashes(other))

    receipt = cli(live, 'backup', '--into', backup)
    live.rename(work / 'offline')
    assert cli(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    assert search(restored) == full and cli(restored, *verify) == verification(passed)
    verification_args = dict(finding_id=saved['id'], revision=saved['revision'], expect_sha256=saved['sha256'])
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def call(tool, args):
            return request('tools/call', dict(name=tool, arguments=args))

        tools = {t['name']: t for t in request('tools/list')['result']['tools']}
        for tool in ('search_findings', 'verify_finding'):
            assert tools[tool]['annotations']['readOnlyHint']
        for filters, page in [({}, full), (dict(asset='Portal', limit=1), first),
                              (dict(asset='Portal', limit=2, after=cursor), second),
                              (dict(asset='Portal', after=second['next_after']), last),
                              (dict(author='sam', text='FINAL', confidence='high', state='closed',
                                    since_ms=timestamp, before_ms=timestamp + 1), recent)]:
            assert call('search_findings', filters)['result']['structuredContent'] == page
        assert call('verify_finding', verification_args)['result']['structuredContent'] == verification(passed)
        for tool, args in [('search_findings', dict(data_dir=str(other))),
                           ('search_findings', dict(asset='Portal', state='open', after=cursor)),
                           ('verify_finding', dict(verification_args, expect_sha256='0' * 64))]:
            reply = call(tool, args)
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before

    # A late bad result must fail the entire page, even if earlier matches are intact.
    for key in ('log', 'passed'):
        data = originals[key]
        path = restored / 'originals-v1' / sha(data)
        assert path.read_bytes() == data
        path.write_bytes(data.swapcase())
        search(restored, reject=b'integrity mismatch')
        assert search(restored, '--state', 'open')['findings'] == expected[:3]
        if key == 'passed':
            cli(restored, *verify, reject=b'integrity mismatch')
        path.write_bytes(data)
    assert search(restored) == full and file_hashes(restored) == before
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                findings=len(expected), lifecycle_states=5, historical_revision=saved['revision'],
                research_digest_verified=True, temporal_boundaries_verified=True, empty_page_continued=True,
                foreign_cursor_rejected=True, reads_preserved_files=True, restored_mcp_matches_cli=True,
                damaged_originals_rejected=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-finding-search-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed finding search, lifecycle filters, historical verification, paging and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
