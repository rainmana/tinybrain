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


def compare(cli, db, target, before, after, *, pair=None, reject=None):
    guards = [] if pair is None else [
        '--expect-before-sha256', pair['before']['sha256'], '--expect-after-sha256', pair['after']['sha256']]
    return cli(db, 'research', 'compare', '--target', target, '--id', 'review',
               '--before', str(before), '--after', str(after), *guards, reject=reject)


def check_decisions(cli, db, owner, pairs):
    """Match each side against history independently of the search results."""
    comparisons = {}
    for target, pair in pairs.items():
        history = cli(db, target, 'history', 'review')
        records = history['events' if target == 'finding' else 'reviews']
        result = compare(cli, db, target, 2, 3, pair=pair)
        assert result['format'] == 'tinybrain.research.compare.v1' and result['engagement_id'] == owner
        assert result['target'] == target and result['id'] == 'review'
        for side, record in zip(('before', 'after'), records[1:3], strict=True):
            assert result[side] == dict(research=pair[side], decision=record)
        assert {'author', 'note'} <= set(result['changed_fields'])
        if target == 'finding':
            assert {'action', 'evidence_id'} <= set(result['changed_fields'])
            assert 'confidence' not in result['changed_fields']
        else:
            assert result['claim'] == history['claim'] and result['stance_relation'] == 'uncertainty_changed'
            assert {'stance', 'confidence', 'role'} <= set(result['changed_fields'])
            # Two different references share an acquisition, two others share a finding ID.
            removed, first, third = result['citations']
            assert [(c['finding_id'], c['revision'], c['change'], c['before'], c['after'])
                    for c in result['citations']] == [
                ('control', 1, 'removed', 'contradicts', None),
                ('review', 1, 'added', None, 'supports'), ('review', 3, 'added', None, 'supports')]
            assert removed['evidence_id'] == third['evidence_id'] == 'sample'
            assert removed['evidence_sha256'] == third['evidence_sha256'] != first['evidence_sha256']
        bad = dict(pair, after=dict(pair['after'], sha256='0' * 64))
        compare(cli, db, target, 2, 3, pair=bad, reject=b'research digest mismatch')
        comparisons[target] = result
    assert compare(cli, db, 'hypothesis', 1, 2)['stance_relation'] == 'opposed'
    assert compare(cli, db, 'finding', 1, 3)['before']['decision']['confidence'] == 'high'
    compare(cli, db, 'hypothesis', 2, 4, reject=b'review not found')
    compare(cli, db, 'finding', 3, 2, reject=b'increasing positive revisions')
    return comparisons


def check_saved(binary, work, cli, db, other, pins, originals):
    """Take an immutable baseline, change membership, and check both sides after restore."""
    def command(action, *args, **options):
        return cli(db, 'research', action, *args, **options)

    def save(name, *args, **options):
        return command('save-search', '--name', name, *args, **options)

    def verify(pin):
        args = ['--target', pin['target'], '--id', pin['id'], '--sha256', pin['sha256']]
        if 'revision' in pin:
            args += ['--revision', str(pin['revision'])]
        assert command('verify', *args)['research'] == pin

    query = ('--text', '[qa]*')
    base = save('all', *query)
    assert base['created'] and base['scanned'] == 6 and base['matched'] == 4
    saved_id = base['saved_id']
    guard = ('--expect-saved-id', saved_id)
    original = command('show-search', 'all', *guard)
    assert original['results'] == pins and original['next_after'] is None
    assert command('diff-search', 'all')['counts'] == dict(added=0, changed=0, removed=0, unchanged=4)
    assert save('human', *query, '--role', 'human')['matched'] == 3
    assert save('reviewers', '--kind', 'hypothesis', '--role', 'human')['matched'] == 1
    save('all', '--author', 'sam', reject=b'already exists')
    command('show-search', 'all', '--expect-saved-id', '0' * 64, reject=b'ID mismatch')
    other_base = cli(other, 'research', 'save-search', '--name', 'all', *query)
    assert other_base['saved_id'] != saved_id
    cli(other, 'research', 'diff-search', 'all', *guard, reject=b'ID mismatch')

    # The first internal page can be completely empty after filtering.
    for i in range(21):
        cli(db, 'observation', 'put', f'z-{i:02}', '--source', 'Synthetic',
            body=b'End marker' if i == 20 else b'Ordinary entry')
    late = save('late', '--kind', 'observation', '--text', 'end marker')
    assert late['scanned'] == 23 and late['matched'] == 1
    assert command('show-search', 'late')['results'][0]['id'] == 'z-20'
    with mcp_client(binary, db, dict(os.environ), allow_write=True) as write:
        args = dict(name='new', text='not present yet')
        answer = write('tools/call', dict(name='save_research_search', arguments=args))
        saved = answer['result']['structuredContent']
        assert saved['created'] and saved['matched'] == 0

    # One new matching finding, two new revisions, and a review leaving the human filter.
    cli(db, 'artifact', 'put', 'other-change', '--source', 'Synthetic', body=b'Separate change')
    cli(db, 'finding', 'remediate', 'control', '--base', '1', '--author', 'sam',
        '--evidence', 'other-change', '--note', 'Private [QA]*')
    cli(db, 'finding', 'retest', 'review', '--base', '2', '--author', 'tester',
        '--evidence', 'sample', '--outcome', 'passed', '--note', 'Private retest')
    cli(db, 'hypothesis', 'review', 'review', '--base', '2', '--author', 'model-b',
        '--role', 'model', '--stance', 'uncertain', '--confidence', 'low',
        '--note', 'Private follow-up', '--supports', 'review@3', '--supports', 'review@1')
    assert save('all', *query) == dict(base, created=False)
    assert command('show-search', 'all', *guard) == original
    first = command('diff-search', 'all', *guard, '--limit', '1')
    assert first['counts'] == dict(added=1, changed=2, removed=0, unchanged=2)
    cli(db, 'observation', 'put', 'later', '--source', 'Synthetic', body=b'[qa]* not present yet')
    command('diff-search', 'all', '--after', first['next_after'], reject=b'cursor does not match')
    assert command('diff-search', 'new')['counts']['added'] == 1

    before = file_hashes(db)
    diff = command('diff-search', 'all', *guard)
    assert diff['counts'] == dict(added=2, changed=2, removed=0, unchanged=2)
    assert diff['baseline_matches'] == 4 and diff['current_matches'] == 6
    assert diff['comparison_id'] != first['comparison_id'] and 'Private' not in json.dumps(diff)
    rows = diff['changes']
    assert [(r['change'], r['kind'], r['id']) for r in rows] == [
        ('added', 'finding', 'control'), ('changed', 'finding', 'review'),
        ('changed', 'hypothesis', 'review'), ('added', 'observation', 'later')]
    assert rows[1]['before'] == pins[0] and rows[2]['before'] == pins[1]
    assert rows[0]['before'] is None and rows[3]['before'] is None
    pairs = {r['kind']: dict(before=r['before'], after=r['after']) for r in rows if r['change'] == 'changed'}
    comparisons = check_decisions(cli, db, diff['engagement_id'], pairs)
    for row in rows:
        verify(row['after'])
    human = command('diff-search', 'human')
    assert human['counts'] == dict(added=1, changed=1, removed=1, unchanged=1)
    assert human['changes'][-1] == dict(change='removed', kind='hypothesis',
                                        id='review', before=pins[1], after=None)
    page = command('diff-search', 'all', '--limit', '2')
    saved_page = command('show-search', 'all', '--limit', '1')
    command('diff-search', 'all', '--after', saved_page['next_after'], reject=b'cursor does not match')
    names = command('list-searches', '--limit', '2')
    assert [r['name'] for r in names['searches']] == ['all', 'human']
    assert command('list-searches', '--after', names['next_after'])['searches'][0]['name'] == 'late'
    assert file_hashes(db) == before

    archive, copy = work / 'saved-backup', work / 'saved-copy'
    backup = cli(db, 'backup', '--into', archive)
    assert cli(copy, 'restore', '--from', archive) == backup
    before = file_hashes(copy)
    with mcp_client(binary, copy, dict(os.environ)) as request:
        def call(tool, **args):
            return request('tools/call', dict(name=tool, arguments=args))['result']['structuredContent']

        tools = {t['name']: t for t in request('tools/list')['result']['tools']}
        assert 'save_research_search' not in tools
        for name in ('list_research_searches', 'get_research_search', 'diff_research_search', 'compare_research'):
            assert tools[name]['annotations']['readOnlyHint']
        for target, pair in pairs.items():
            assert call('compare_research', **pair) == comparisons[target]
        left, right = pairs['hypothesis']['before'], pairs['hypothesis']['after']
        for args in [dict(before=left), dict(before=right, after=left), dict(before=left, after=left),
                     dict(before=pins[0], after=right), dict(before=pins[2], after=pins[3]),
                     dict(before=left, after=dict(right, id='control')),
                     dict(before=dict(left, sha256='0' * 64), after=right),
                     dict(before=left, after=dict(right, data_dir=str(other))),
                     dict(before=left, after=right, engagement_id='foreign')]:
            reply = request('tools/call', dict(name='compare_research', arguments=args))
            assert 'error' in reply or reply['result']['isError']
            assert 'Private' not in json.dumps(reply)
        assert call('list_research_searches', limit=2) == names
        assert call('get_research_search', name='all', expect_saved_id=saved_id) == original
        assert call('get_research_search', name='all', after=saved_page['next_after'])['results'] == pins[1:]
        assert call('diff_research_search', name='all', expect_saved_id=saved_id) == diff
        last = call('diff_research_search', name='all', after=page['next_after'], limit=3)
        assert last['next_after'] is None and last['comparison_id'] == diff['comparison_id']
        assert page['changes'] + last['changes'] == rows
        for tool, args in [('save_research_search', dict(name='denied')),
                           ('diff_research_search', dict(name='all', data_dir=str(other))),
                           ('get_research_search', dict(name='all', expect_saved_id='0' * 64))]:
            response = request('tools/call', dict(name=tool, arguments=args))
            assert 'error' in response or response['result']['isError']
    assert file_hashes(copy) == before
    # Only the historical finding revision cites this file. The live result still verifies.
    old = originals['change']
    path = copy / 'originals-v1' / sha(old)
    path.write_bytes(old.swapcase())
    assert cli(copy, 'research', 'search', *query)['results']
    compare(cli, copy, 'finding', 2, 3, pair=pairs['finding'], reject=b'integrity mismatch')
    cli(copy, 'research', 'diff-search', 'all', '--limit', '1', reject=b'integrity mismatch')
    cli(copy, 'research', 'show-search', 'all', reject=b'integrity mismatch')
    path.write_bytes(old)
    assert file_hashes(copy) == before
    # A filtered departure is still a citation. Losing it must fail the comparison.
    path = copy / 'originals-v1' / sha(originals['sample'])
    path.write_bytes(originals['sample'].swapcase())
    compare(cli, copy, 'finding', 2, 3, pair=pairs['finding'], reject=b'integrity mismatch')
    compare(cli, copy, 'hypothesis', 1, 2, reject=b'integrity mismatch')
    assert not cli(copy, 'research', 'search', '--kind', 'hypothesis', '--role', 'human')['results']
    cli(copy, 'research', 'diff-search', 'reviewers', reject=b'integrity mismatch')
    path.write_bytes(originals['sample'])
    assert file_hashes(copy) == before
    # A failure partway through capture cannot publish a partial selection.
    path = copy / 'originals-v1' / sha(originals['plan'])
    path.write_bytes(originals['plan'].swapcase())
    cli(copy, 'research', 'save-search', '--name', 'partial', *query, reject=b'integrity mismatch')
    path.write_bytes(originals['plan'])
    cli(copy, 'research', 'show-search', 'partial', reject=b'not found')

    # An overall judgment can stand even when the same exact citation changes sides.
    cli(copy, 'hypothesis', 'review', 'review', '--base', '3', '--author', 'model-b',
        '--role', 'model', '--stance', 'uncertain', '--confidence', 'low', '--note', 'Reinterpreted',
        '--supports', 'review@1', '--contradicts', 'review@3')
    later = compare(cli, copy, 'hypothesis', 3, 4)
    assert later['stance_relation'] == 'unchanged' and 'stance' not in later['changed_fields']
    assert [(c['revision'], c['change'], c['before'], c['after']) for c in later['citations']] == [
        (1, 'unchanged', 'supports', 'supports'), (3, 'reversed', 'supports', 'contradicts')]
    assert compare(cli, copy, 'hypothesis', 2, 3, pair=pairs['hypothesis']) == comparisons['hypothesis']
    args = ('--data-dir', copy, 'research', 'compare', '--target', 'hypothesis',
            '--id', 'review', '--before', '3', '--after', '4', '--markdown')
    before = file_hashes(copy)
    table = run(binary, *args).decode()
    assert '| review@3 | supports | contradicts | reversed | sample |' in table
    assert '| **Reason** | Private follow-up | Reinterpreted |' in table
    for side in ('before', 'after'):
        digest = later[side]['research']['sha256']
        assert digest in table
        partial = subprocess.run([binary, *args, f'--expect-{side}-sha256', digest], capture_output=True, timeout=60)
        assert partial.returncode == 2 and not partial.stdout
    cli(copy, *args[2:], '--expect-before-sha256', '0' * 64,
        '--expect-after-sha256', later['after']['research']['sha256'], reject=b'research digest mismatch')
    assert file_hashes(copy) == before


def check_source_impact(binary, work, cli, research, db, checked, history, finding, original):
    """Start with two editions and work back to the exact decisions behind each citation."""
    by_record = {row['source']['record']['id']: row for row in checked.values()}
    a, c = by_record['A'], by_record['C']
    jan, feb = a['source']['snapshot'], a['comparison']['snapshot']
    pair = dict(snapshot_id='jan', against='feb', expect_snapshot_sha256=jan['sha256'],
                expect_against_sha256=feb['sha256'])

    def impact(book, args, reject=None):
        return research(book, 'source-impact', {k.replace('_', '-'): v for k, v in args.items()}, reject=reject)

    empty = impact(db, dict(snapshot_id='feb', against='jan'))
    assert not empty['impacts'] and empty['summary']['citations'] == 0 and empty['next_after'] is None
    impact(db, dict(snapshot_id='jan', against='jan'), reject=b'distinct')
    impact(db, dict(snapshot_id='foreign', against='jan'), reject=b'incompatible source')
    impact(db, dict(snapshot_id='jan', against='foreign'), reject=b'incompatible source')
    impact(db, dict(pair, expect_snapshot_sha256=feb['sha256']), reject=b'mismatch')
    impact(db, dict(pair, expect_against_sha256=jan['sha256']), reject=b'mismatch')

    # Record B contradicts the hypothesis but cannot create disagreement over A.
    stale = impact(db, dict(pair, limit=1))
    assert stale['next_after'] and not stale['impacts'][0]['decisions'][0]['opposed']
    args = {'snapshot-id': 'jan', 'record-id': 'A', 'author': 'model-a', 'role': 'model',
            'relation': 'contradicts', 'note': 'Private contrary interpretation'}
    contrary = research(db, 'cite-source', {**a['research'], **args})
    impact(db, dict(pair, after=stale['next_after']), reject=b'cursor')
    impact(db, dict(pair, expect_impact_id=stale['impact_id']), reject=b'mismatch')
    linked = research(db, 'cite-source', {**finding, **args})

    # A citation attached only to February follows B across its move in the reverse comparison.
    research(db, 'cite-source', {**finding, **args, 'snapshot-id': 'feb', 'record-id': 'B'})
    moved = impact(db, dict(snapshot_id='feb', against='jan'))
    assert moved['summary'] == dict(citations=1, records=1, changed=0, unchanged=1, absent=0, affected_decisions=0)
    assert not moved['impacts'] and moved['next_after'] is None

    # The finding and hypothesis share an ID and revision, but only one has opposing citations.
    report = impact(db, pair)
    assert report['snapshot'] == jan and report['against'] == feb and report['engagement_id'] == a['engagement_id']
    assert report['summary'] == dict(citations=5, records=3, changed=1, unchanged=1, absent=1, affected_decisions=2)
    assert report['next_after'] is None and 'Private' not in json.dumps(report)
    changed, absent = report['impacts']
    for row, reference in [(changed, a), (absent, c)]:
        assert row['record_id'] == reference['source']['record']['id']
        assert row['status'] == reference['comparison']['status']
        assert row['before'] == reference['source']['record'] and row['after'] == reference['comparison']['record']

    def check_group(group, opposed, *citations):
        assert group['research'] == citations[0]['research'] and group['opposed'] is opposed
        fields = ('citation_id', 'author', 'role', 'relation', 'recorded_unix_ms')
        expected = [{name: item[name] for name in fields} for item in citations]
        assert len(group['citations']) == len(expected) and all(item in group['citations'] for item in expected)

    assert len(changed['decisions']) == 2
    groups = {item['research']['target']: item for item in changed['decisions']}
    check_group(groups['hypothesis'], True, a, contrary)
    check_group(groups['finding'], False, linked)
    only, = absent['decisions']
    check_group(only, False, c)
    guarded = dict(pair, expect_impact_id=report['impact_id'], limit=1)
    first = impact(db, guarded)
    assert first['next_after'] and first == dict(report, impacts=[changed], next_after=first['next_after'])
    resume = dict(guarded, after=first['next_after'], limit=20)
    last = impact(db, resume)
    assert last == dict(report, impacts=[absent])
    stix = dict(snapshot_id='full', against='recent')
    impact(db, dict(stix, after=first['next_after']), reject=b'cursor')
    versions = impact(db, stix)
    item, = versions['impacts']
    assert item['status'] == 'changed' and item['before'] == history['source']['record']
    assert item['after'] == history['comparison']['record']

    archive, copy = work / 'impact-backup', work / 'impact-copy'
    receipt = cli(db, 'backup', '--into', archive)
    assert cli(copy, 'restore', '--from', archive) == receipt
    before = file_hashes(copy)
    with mcp_client(binary, copy, dict(os.environ)) as request:
        tool = 'research_source_impact'
        tools = {t['name']: t for t in request('tools/list')['result']['tools']}
        assert tools[tool]['annotations']['readOnlyHint']
        for query, expected in [(guarded, first), (resume, last), (stix, versions)]:
            reply = request('tools/call', dict(name=tool, arguments=query))
            assert reply['result']['structuredContent'] == expected
        for query in [dict(pair, data_dir=str(db)), dict(pair, after=stale['next_after'])]:
            reply = request('tools/call', dict(name=tool, arguments=query))
            assert 'error' in reply or reply['result']['isError']
            assert 'Private' not in json.dumps(reply)
    # The finding is cited on the first page only. Its damaged original invalidates even the last page.
    path = copy / 'originals-v1' / sha(original)
    assert path.read_bytes() == original
    path.write_bytes(original.swapcase())
    impact(copy, resume, reject=b'integrity mismatch')
    path.write_bytes(original)
    for edition in (jan, feb):
        path = copy / 'originals-v1' / edition['sha256']
        data = path.read_bytes()
        path.write_bytes(data.swapcase())
        impact(copy, resume, reject=b'integrity mismatch')
        path.write_bytes(data)
    assert impact(copy, resume) == last and file_hashes(copy) == before

    # A new statement about an unchanged record still changes the coverage.
    research(copy, 'cite-source', {**finding, **args, 'record-id': 'B', 'relation': 'context'})
    impact(copy, guarded, reject=b'mismatch')
    impact(copy, dict(pair, after=first['next_after']), reject=b'cursor')
    updated = impact(copy, pair)
    assert updated['impacts'] == report['impacts'] and updated['summary'] == dict(report['summary'], citations=6)


def check_sources(binary, work, cli, research, db, other, pins, originals):
    """Cite an earlier review directly, without a saved dataset search or inbox."""
    finding, decision = pins[:2]
    sources = {}
    for name, namespace, keys in [('jan', 'policy', 'BAC'), ('feb', 'policy', 'AB'), ('foreign', 'other', 'AB')]:
        # Moving B changes its byte offset but preserves its content. A changes and C disappears.
        records = [dict(id=k, kind='control', text='Résumé ' + (name if k == 'A' else k)) for k in keys]
        raw = json.dumps(dict(format='tinybrain.catalog.v1', namespace=namespace, edition=name,
                              license='Internal', records=records), ensure_ascii=False).encode()
        sources[name] = raw
        path = work / 'policy.json'
        path.write_bytes(raw)
        cli(db, 'datasets', 'import', name, '--source', 'Policy', '--file', path, '--sha256', sha(raw))
        path.unlink()

    def verify_record(source, edition, key):
        data = sources[edition]
        snapshot, record = source['snapshot'], source['record']
        assert snapshot['snapshot_id'] == edition and snapshot['sha256'] == sha(data)
        citation = record['citation']
        start = citation['offset']
        raw = data[start:start + citation['bytes']]
        assert sha(raw) == citation['sha256'] and json.loads(raw)['id'] == record['id'] == key
        return citation

    links, checked = {}, {}
    for key, relation, status in [('A', 'supports', 'changed'), ('B', 'contradicts', 'unchanged'),
                                  ('C', 'context', 'absent')]:
        args = {**decision, 'snapshot-id': 'jan', 'record-id': key, 'author': 'sam', 'role': 'human',
                'relation': relation, 'note': 'Private source note', 'expect-snapshot-sha256': sha(sources['jan'])}
        if key == 'A':
            research(db, 'cite-source', dict(args, sha256=finding['sha256']), reject=b'research digest mismatch')
            research(db, 'cite-source', {**args, 'expect-snapshot-sha256': sha(sources['feb'])}, reject=b'mismatch')
        saved = research(db, 'cite-source', args)
        assert saved.pop('created') and saved['research'] == decision and saved['relation'] == relation
        assert saved['author'] == 'sam' and saved['role'] == 'human' and saved['note'] == args['note']
        assert research(db, 'cite-source', args) == dict(saved, created=False)
        cid = saved['citation_id']
        links[cid] = saved
        old = verify_record(saved['source'], 'jan', key)
        result = cli(db, 'research', 'check-source', cid, '--against', 'feb',
                     '--expect-against-sha256', sha(sources['feb']))
        checked[cid] = result
        assert result['source'] == saved['source'] and result['research'] == decision
        comparison = result['comparison']
        assert comparison['status'] == status
        if status == 'absent':
            assert comparison['record'] is None and comparison['snapshot']['sha256'] == sha(sources['feb'])
        else:
            new = verify_record(comparison, 'feb', key)
            assert old['offset'] != new['offset'] and (old['sha256'] == new['sha256']) == (status == 'unchanged')

    first = research(db, 'sources', dict(decision, limit=1))
    cursor = first['next_after']
    assert first['research'] == decision and cursor and len(first['sources']) == 1
    rest = research(db, 'sources', dict(decision, after=cursor, limit=2))
    rows = first['sources'] + rest['sources']
    assert rest['next_after'] is None and len(rows) == len(links) == 3
    assert {r['citation_id'] for r in rows} == links.keys() and all('note' not in r for r in rows)
    current, = research(db, 'search', dict(kind='hypothesis'))['results']
    assert current['research']['revision'] == 3 and not research(db, 'sources', current['research'])['sources']
    assert not research(db, 'sources', finding)['sources']
    research(db, 'sources', dict(finding, after=cursor), reject=b'cursor')
    research(db, 'sources', dict(decision, sha256=finding['sha256']), reject=b'research digest mismatch')
    cid = next(iter(links))
    cli(db, 'research', 'check-source', cid, '--against', 'foreign', reject=b'incompatible source')
    cli(db, 'research', 'check-source', cid, '--against', 'feb', '--expect-against-sha256', sha(sources['jan']),
        reject=b'mismatch')
    cli(other, 'research', 'check-source', cid, reject=b'citation not found')

    # A different decision with the same ID and revision can cite a streamed
    # feed. A paused feed must not be reported as a missing or removed record.
    feed = b''.join(json.dumps(dict(id=f'item:{n}', kind='control', text='Register')).encode() + b'\n'
                    for n in range(513))
    sources['register'] = feed
    path = work / 'controls.jsonl'
    path.write_bytes(feed)
    imported = cli(db, 'datasets', 'import-jsonl', 'register', '--file', path, '--sha256', sha(feed),
                   '--namespace', 'builds', '--license', 'Internal', '--source', 'Register',
                   '--edition', '01', '--max-batches', '1')
    path.unlink()
    assert not imported['complete']
    args = {**finding, 'snapshot-id': 'register', 'record-id': 'item:512', 'author': 'model-a',
            'role': 'model', 'relation': 'context', 'note': 'Review record'}
    research(db, 'cite-source', args, reject=b'incomplete')
    assert cli(db, 'datasets', 'resume', 'register')['complete']
    research(db, 'cite-source', {**args, 'record-id': 'item:513'}, reject=b'record not found')
    direct = research(db, 'cite-source', args)
    assert direct.pop('created') and direct['research'] == finding
    verify_record(direct['source'], 'register', 'item:512')
    assert research(db, 'cite-source', {**args, 'expect-snapshot-sha256': sha(feed)}) == dict(direct, created=False)
    rebuttal = research(db, 'cite-source', dict(args, role='human', author='sam', relation='contradicts'))
    assert rebuttal['created'] and rebuttal['citation_id'] != direct['citation_id']
    feed_page = research(db, 'sources', finding)
    assert {r['citation_id'] for r in feed_page['sources']} == {direct['citation_id'], rebuttal['citation_id']}
    assert all('note' not in r and r['research'] == finding for r in feed_page['sources'])
    assert research(db, 'sources', dict(decision, limit=1)) == first
    # The current STIX object is byte-identical, but one edition omits its
    # prior version. Compare the history and retain the object's markings.
    bundle = json.loads((Path(__file__).resolve().parents[1] / 'tests/stix/review.json').read_bytes())
    latest = bundle['objects'][-2]
    path = work / 'bundle.json'
    for name in ('full', 'recent'):
        if name == 'recent':
            del bundle['objects'][1]
        sources[name] = json.dumps(bundle).encode()
        path.write_bytes(sources[name])
        cli(db, 'datasets', 'import-stix', name, '--file', path, '--sha256', sha(sources[name]),
            '--source', 'Register', '--namespace', 'review', '--license', 'Internal', '--edition', name)
        path.unlink()
    annotated = research(db, 'cite-source', {**args, **current['research'], 'snapshot-id': 'full',
                                              'record-id': latest['id']})
    history = cli(db, 'research', 'check-source', annotated['citation_id'], '--against', 'recent')
    a, b = history['source'], history['comparison']
    assert b['status'] == 'changed'
    assert verify_record(a, 'full', latest['id'])['sha256'] == verify_record(b, 'recent', latest['id'])['sha256']
    assert a['record']['object_marking_refs'] == b['record']['object_marking_refs'] == latest['object_marking_refs']
    assert len(a['record']['previous_versions']) == 1 and not b['record'].get('previous_versions')
    assert research(db, 'sources', dict(decision, limit=1)) == first

    archive, copy = work / 'source-backup', work / 'source-copy'
    receipt = cli(db, 'backup', '--into', archive)
    assert cli(copy, 'restore', '--from', archive) == receipt
    before = file_hashes(copy)
    with mcp_client(binary, copy, dict(os.environ)) as request:
        def call(tool, **args):
            return request('tools/call', dict(name=tool, arguments=args))['result']['structuredContent']

        tools = {t['name']: t for t in request('tools/list')['result']['tools']}
        for name in ('list_research_sources', 'check_research_source'):
            assert tools[name]['annotations']['readOnlyHint']
        assert call('check_research_source', citation_id=annotated['citation_id'], against='recent') == history
        assert call('list_research_sources', **finding) == feed_page
        assert call('check_research_source', citation_id=direct['citation_id']) == direct
        assert call('list_research_sources', **decision, limit=1) == first
        assert call('list_research_sources', **decision, after=cursor, limit=2) == rest
        for key, expected in checked.items():
            assert call('check_research_source', citation_id=key, against='feb',
                        expect_against_sha256=sha(sources['feb'])) == expected
        for name, args in [('list_research_sources', dict(decision, data_dir=str(db))),
                           ('check_research_source', dict(citation_id=cid, against='foreign'))]:
            reply = request('tools/call', dict(name=name, arguments=args))
            assert 'error' in reply or reply['result']['isError']
            assert 'Private source note' not in json.dumps(reply)
    assert cli(copy, 'research', 'check-source', cid) == links[cid]
    for raw in (sources['jan'], sources['feb'], originals['sample']):
        path = copy / 'originals-v1' / sha(raw)
        assert path.read_bytes() == raw
        path.write_bytes(raw.swapcase())
        cli(copy, 'research', 'check-source', cid, '--against', 'feb', reject=b'integrity mismatch')
        cli(copy, 'research', 'source-impact', '--snapshot-id', 'jan', '--against', 'feb', reject=b'integrity mismatch')
        if raw in (sources['jan'], sources['feb']):
            # Even without any February citations, both snapshots must be readable.
            cli(copy, 'research', 'source-impact', '--snapshot-id', 'feb', '--against', 'jan',
                reject=b'integrity mismatch')
        path.write_bytes(raw)
    # Even damage outside the cited byte range must be detected.
    path = copy / 'originals-v1' / sha(feed)
    path.write_bytes(feed.replace(b'Register', b'register', 1))
    research(copy, 'sources', finding, reject=b'integrity mismatch')
    path.write_bytes(feed)
    assert file_hashes(copy) == before
    check_source_impact(binary, work, cli, research, db, checked, history, finding, originals['change'])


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
    check_saved(binary, work, cli, restored, other, pins, originals)
    check_sources(binary, work, cli, research, restored, other, pins, originals)
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                decision_sources_verified=True, source_editions_replayed=True, source_damage_rejected=True,
                source_paging_matches_restored_mcp=True, resumed_source_verified=True, stix_source_history_verified=True,
                source_impact_verified=True, impact_cursor_rejected=True, impact_restored_mcp_verified=True,
                decision_comparisons_verified=True, citation_reversal_verified=True, markdown_verified=True,
                historical_comparison_preserved=True, comparison_matches_restored_mcp=True,
                damaged_comparison_rejected=True,
                saved_search_verified=True, saved_changes_verified=True, baseline_survived_restore=True,
                stale_comparison_rejected=True, historical_damage_rejected=True, incomplete_save_rejected=True,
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
    print('Passed research search, saved searches, decision comparisons, source citations, source impact, '
          'paging and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
