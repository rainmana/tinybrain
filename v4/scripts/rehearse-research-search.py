"""Check engagement-scoped research search, exact citations and restored read-only MCP results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, run


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(**document):
    text = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return sha((text + '\n').encode())


def exercise(binary, work):
    live, other, backup, restored = (work / name for name in ('live', 'other', 'backup', 'restored'))

    def cli(db, *args, body=None, reject=None):
        result = subprocess.run([binary, '--data-dir', db, *args], input=body, capture_output=True, timeout=60)
        if reject is not None:
            assert result.returncode == 1 and not result.stdout, (args, result.returncode)
            assert result.stderr.startswith(b'tinybrain: ') and reject in result.stderr, (args, result.stderr)
            return
        assert result.returncode == 0, (args, result.stderr)
        return json.loads(result.stdout)

    def research(db, command, params, reject=None):
        options = [part for key, value in params.items() for part in ('--' + key, str(value))]
        return cli(db, 'research', command, *options, reject=reject)

    def search(**params):
        return research(live, 'search', params)

    def verification(ref):
        return dict(format='tinybrain.research.verify.v1', engagement_id=owner, verified=True, research=ref)

    owner = cli(live, 'init')['engagement_id']
    assert cli(other, 'init')['engagement_id'] != owner

    # Distinct records share an ID across kinds. The human review disputes the model proposal.
    originals = dict(log=b'First build', change=b'Second build', sample=b'Build labels differ', plan=b'Plan')
    for name, data in originals.items():
        cli(live, 'artifact', 'put', name, '--source', 'Synthetic', body=data)
    actor = ('--author', 'sam', '--role', 'human')
    model = ('--author', 'model-a', '--role', 'model')
    for key, title, evidence in [('review', 'Build [QA]*', 'log'), ('control', 'Build QA', 'sample')]:
        cli(live, 'finding', 'open', key, '--title', title, '--asset', 'portal', *actor,
            '--confidence', 'high', '--evidence', evidence)
    cli(live, 'hypothesis', 'propose', 'review', '--claim', 'Both [QA]* labels match.', *model,
        '--stance', 'supports', '--confidence', 'low', '--note', 'Initial assumption', '--supports', 'review@1')
    cli(live, 'hypothesis', 'review', 'review', '--base', '1', *actor, '--stance', 'contradicts',
        '--confidence', 'high', '--note', 'Private comparison', '--contradicts', 'control@1')
    for name, hour in [('start', '10'), ('finish', '11')]:
        cli(live, 'timeline', 'record', name, '--at', f'2026-02-01T{hour}:00:00Z', '--basis', 'reported',
            *actor, '--note', 'Private event', '--evidence', 'plan')
    cli(live, 'report', 'create', 'review', '--title', 'Plan [QA]*', *actor, '--as-of', '2',
        '--event', 'start', '--event', 'finish')
    exported = run(binary, '--data-dir', live, 'report', 'export', 'review')
    cli(live, 'timeline', 'withdraw', 'finish', '--base', '1', *actor, '--note', 'Correction', '--evidence', 'plan')
    event = cli(live, 'finding', 'remediate', 'review', '--base', '1', *actor,
                '--note', 'Private patch', '--evidence', 'change')['event']
    history = cli(live, 'hypothesis', 'history', 'review')
    data = 'Private [QA]* résumé'.encode()
    for db in (live, other):
        cli(db, 'observation', 'put', 'review', '--source', 'Lab sheet', body=data)
    cli(live, 'observation', 'put', 'sample', '--source', 'Archive', body=b'\xff[QA]*')
    observation = cli(live, 'observation', 'show', 'review')
    assert observation['sha256'] == sha(data) and observation['bytes'] == len(data)
    pins = [
        dict(target='finding', id='review', revision=2,
             sha256=pin(format='tinybrain.finding.pin.v1', engagement_id=owner, finding_id='review', event=event)),
        dict(target='hypothesis', id='review', revision=2,
             sha256=pin(format='tinybrain.hypothesis.pin.v1', engagement_id=owner, hypothesis_id='review',
                        claim=history['claim'], review=history['reviews'][1])),
        dict(target='report', id='review', sha256=sha(exported)),
        dict(target='observation', id='review', sha256=pin(format='tinybrain.observation.pin.v1', **observation)),
    ]

    # Literal search covers four kinds. Ignore invalid UTF-8 bodies and omit private note text.
    before = file_hashes(live), file_hashes(other)
    query = dict(text='[qa]*')
    full = search(**query)
    rows = full['results']
    assert full == dict(format='tinybrain.research.search.v1', engagement_id=owner, scanned=6,
                        results=rows, next_after=None)
    assert [(r['kind'], r['id'], r['research']) for r in rows] == [(p['target'], 'review', p) for p in pins]
    assert 'Private' not in json.dumps(full)
    finding, claim, report, memo = rows
    assert finding['state'] == 'remediated' and finding['latest_revision'] == 2
    assert claim['sequence'] == 2 and claim['role'] == 'human' and claim['stance'] == 'contradicts'
    assert claim['supports'] == [] and claim['contradicts'] == [dict(finding_id='control', revision=1)]
    assert report['as_of'] == 2 and report['event_ids'] == ['finish', 'start']
    assert memo['sha256'] == sha(data) and memo['source'] == observation['source']
    assert search(text='review')['results'] == rows
    assert search(text='private')['results'] == [finding, claim, memo]
    assert search(text='initial assumption')['results'] == []
    assert search(text='finish')['results'] == [report]
    assert search(kind='observation', text='RÉSUMÉ')['results'] == [memo]
    assert [r['id'] for r in search(text='archive')['results']] == ['sample']
    by_actor = dict(**query, author='sam', role='human')
    selected = search(**by_actor)
    assert selected['results'] == rows[:3] and selected['scanned'] == 4
    assert not search(role='model')['results'] and not search(author='other')['results']

    # Restart between pages and cross kind boundaries even after an empty result.
    pages = []
    params = query
    for size in (1, 2, 3):
        params = dict(params, limit=size)
        page = search(**params)
        assert page['scanned'] == size
        pages.append((params, page))
        params = dict(**query, after=page['next_after'])
    first, middle, last = [page for _, page in pages]
    cursor = first['next_after']
    assert cursor and not first['results'] and middle['results'] == rows[:2]
    assert middle['next_after'] and last['results'] == rows[2:] and last['next_after'] is None
    for db, filters in [(other, query), (live, by_actor), (live, dict(**query, kind='finding')), (live, {})]:
        research(db, 'search', dict(**filters, after=cursor), reject=b'cursor does not match')
    for ref in pins:
        assert research(live, 'verify', ref) == verification(ref)
    research(other, 'verify', pins[3], reject=b'research digest mismatch')
    research(live, 'verify', dict(pins[1], sha256=pins[0]['sha256']), reject=b'research digest mismatch')
    assert before == (file_hashes(live), file_hashes(other))

    receipt = cli(live, 'backup', '--into', backup)
    cli(live, 'hypothesis', 'review', 'review', '--base', '2', *model, '--stance', 'uncertain',
        '--confidence', 'low', '--note', 'Further review', '--supports', 'review@2')
    current, = search(kind='hypothesis', role='model')['results']
    assert current['sequence'] == 3 and current['research'] != pins[1]
    assert research(live, 'verify', pins[1]) == verification(pins[1])
    live.rename(work / 'offline')
    assert cli(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    assert research(restored, 'search', query) == full
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def call(name, args):
            return request('tools/call', dict(name=name, arguments=args))

        tools = {t['name']: t for t in request('tools/list')['result']['tools']}
        for tool in ('search_research', 'verify_research'):
            assert tools[tool]['annotations']['readOnlyHint']
        for filters, page in [(query, full), (by_actor, selected), *pages]:
            assert call('search_research', filters)['result']['structuredContent'] == page
        for ref in pins:
            assert call('verify_research', ref)['result']['structuredContent'] == verification(ref)
        # Revisit both opinions from the saved reference. Search alone only shows the latest.
        replay = call('get_hypothesis_history', dict(hypothesis_id=claim['id']))['result']['structuredContent']
        assert replay == history
        assert [(r['role'], r['stance']) for r in replay['reviews']] == [
            ('model', 'supports'), ('human', 'contradicts')]
        for opinion in replay['reviews']:
            citation, = opinion['citations']
            assert citation['direction'] == opinion['stance']
            args = dict(finding_id=citation['finding_id'], revision=citation['revision'])
            decision = call('verify_finding', args)['result']['structuredContent']['event']
            assert decision['evidence_id'] == citation['evidence_id']
            assert decision['evidence_sha256'] == citation['evidence_sha256'] == sha(originals[decision['evidence_id']])
        for name, args in [('search_research', dict(data_dir=str(other))),
                           ('search_research', dict(after=cursor)),
                           ('verify_research', dict(pins[2], revision=1)),
                           ('verify_research', dict(pins[3], revision=1)),
                           ('verify_research', dict(pins[3], sha256=sha(data)))]:
            reply = call(name, args)
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before

    # The damaged original can be cited indirectly or by a late hit. No partial page is safe.
    for key, ref in zip(('change', 'sample', 'plan'), pins[:3]):
        original = originals[key]
        path = restored / 'originals-v1' / sha(original)
        assert path.read_bytes() == original
        path.write_bytes(original.swapcase())
        research(restored, 'search', query, reject=b'integrity mismatch')
        research(restored, 'verify', ref, reject=b'integrity mismatch')
        assert research(restored, 'search', dict(**query, kind='observation'))['results'] == [memo]
        path.write_bytes(original)
    assert research(restored, 'search', query) == full and file_hashes(restored) == before
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                kinds=[p['target'] for p in pins], pins_checked=len(pins), historical_review_verified=True,
                opposing_citations_replayed=True,
                empty_page_continued=True, foreign_cursor_rejected=True, restored_mcp_matches_cli=True,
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
    with package_workspace('tinybrain-research-search-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed research search, exact citations, isolation, paging and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
