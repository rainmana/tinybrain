"""Search and trace synthetic local datasets, then replay both queries after restore."""
import argparse
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import BETA4, scenario_hashes
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, published_binary, read, run


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode()


def fixtures():
    # Only explicit claims count. KEV extensions cannot supply links or citations.
    cve, cwe = 'CVE-2000-0001', 'CWE-20'
    kev = dict(cveID=cve, vendorProject='Example', product='Archive', vulnerabilityName='Demo',
               dateAdded='2026-01-01', dueDate='2026-02-01', shortDescription='Synthetic',
               requiredAction='Café review', cwes=[cwe], citation=dict(offset=999, bytes=1),
               links=[dict(relation='example', target='FORGED')])
    other = dict(kev, cveID='CVE-2000-0002', requiredAction='Other', cwes=[])
    when = '2026-01-01T00:00:00Z'
    claim = dict(source='example', type='Primary', description=[dict(lang='en', value=cwe)])
    nvd = dict(cve=dict(id=cve, published=when, lastModified=when, references=[], weaknesses=[claim],
                        descriptions=[dict(lang='en', value='Café review')]))
    rule = dict(id='M.7', kind='control', text='字' * 50 + 'Café' + '字' * 60, links=[dict(relation='see', target=cwe)])
    same = dict(rule, id=cwe)
    prose = dict(id='A.1', kind='note', text='Mentions CWE-20 only in prose')
    stream = encode(rule) + b'\r\n'
    term = 'Café'.encode()
    lines = b'CWE-20\r\n' + term + b'\r\n' + term
    bundle = json.loads((ROOT / 'tests/stix/review.json').read_bytes())
    latest, link = bundle['objects'][-2:]
    meta = ('--namespace', 'demo', '--edition', 'v1', '--license', 'Internal')
    sources = {
        'z.kev': (('kev', 'import'), encode(dict(catalogVersion='1', dateReleased=when,
                                                 count=2, vulnerabilities=[other, kev]))),
        'policy': (('datasets', 'import'), encode(dict(format='tinybrain.catalog.v1', namespace='demo',
                                                       edition='1', license='Internal', records=[rule, prose, same]))),
        'nvd': (('datasets', 'import-nvd'), encode(dict(format='NVD_CVE', version='2.0', timestamp=when,
                                                       startIndex=0, resultsPerPage=1, totalResults=1,
                                                       vulnerabilities=[nvd]))),
        'terms': (('datasets', 'import-lines', *meta, '--kind', 'term'), lines),
        'bundle': (('datasets', 'import-stix', *meta), encode(bundle)),
        'feed': (('datasets', 'import-jsonl', *meta), stream + encode(prose)),
    }
    # Compute offsets independently, including CRLF for JSONL but excluding it for literals.
    expected = {}
    for source, key, raw in [
        ('z.kev', cve, encode(kev)), ('policy', 'M.7', encode(rule)), ('policy', cwe, encode(same)),
        ('nvd', cve, encode(nvd)), ('feed', 'M.7', stream),
        ('bundle', latest['id'], encode(latest)), ('bundle', link['id'], encode(link)),
    ]:
        expected[source, key] = dict(id=key, offset=sources[source][1].index(raw), bytes=len(raw), sha256=sha(raw))
    for i, offset in enumerate((lines.index(term), lines.rindex(term)), 1):
        key = f'{sha(term)}.{i}'
        expected['terms', key] = dict(id=key, offset=offset, bytes=len(term), sha256=sha(term))
    return sources, expected, latest, link


def trace_checks(trace, other, owner, sources, citations, review, link):
    ids = ['controls', 'mapping', 'csf']
    query = dict(snapshot_ids=ids, start_snapshot='controls', id='AC.1', direction='outgoing', depth=3)
    result = trace(**query)
    assert result['engagement_id'] == owner
    assert [(s['snapshot_id'], s['sha256']) for s in result['snapshots']] == [(k, sha(sources[k][1])) for k in ids]
    pin = result['pin']
    digest = pin['expect_trace_id']
    assert len(digest) == 64 and pin == dict(query, expect_trace_id=digest)
    assert result['total_edges'] == 5 and result['next_after'] is None
    edges = result['edges']
    assert [(e['depth'], e['via'], e['claim']['id'], e['link']['relation'], e['target']['id']) for e in edges] == [
        (1, 'outgoing', 'm.1', 'supports', 'PR.AA-01'),
        (1, 'outgoing', 'm.2', 'supports', 'PR.AA-99'),
        (2, 'outgoing', 'PR.AA-01', 'parent', 'PR.AA'),
        (2, 'outgoing', 'PR.AA-01', 'party', 'first'),
        (3, 'outgoing', 'PR.AA', 'parent', 'PR'),
    ]
    direct, missing, category, party, function = edges
    assert direct['claim']['basis'] == 'analyst' and direct['claim']['attribution'] == 'Sample reviewer'
    assert direct['source']['id'] == 'AC.1' and direct['source']['citation'] == result['start']['citation']
    assert missing['target']['snapshot_id'] == 'csf' and missing['target']['present'] is False
    assert direct['target']['citation'] == category['source']['citation']
    assert category['target']['citation'] == function['source']['citation']

    # Check the exact original bytes for the control, claim, definition and
    # projection independently. The CSF party marker occurs twice in this file.
    def cited(snapshot, ref):
        raw = sources[snapshot][1]
        start = ref['offset']
        block = raw[start:start + ref['bytes']]
        assert sha(block) == ref['sha256'] and raw.index(block) == start
        return json.loads(block)

    assert cited('controls', result['start']['citation'])['id'] == 'AC.1'
    assert cited('mapping', direct['claim']['citation'])['id'] == 'm.1'
    assert cited('csf', direct['target']['citation'])['element_identifier'] == 'PR.AA-01'
    assert cited('csf', category['link']['citation'])['source_element_identifier'] == 'PR.AA'
    assert cited('csf', party['link']['element_citation'])['element_identifier'] == 'first'
    reverse = trace(snapshot_ids=ids, start_snapshot='csf', id='PR.AA-01', direction='incoming')
    assert [(e['via'], e['claim']['id'], e['source']['present']) for e in reverse['edges']] == [
        ('incoming', 'm.1', True), ('incoming', 'm.3', False), ('incoming', 'PR.AA-01.001', True)]
    # A control's ordinary local link cannot stand in for a mapping.
    local, = trace(**dict(query, id='AC.3'))['edges']
    assert local['target']['snapshot_id'] == 'controls' and not local['target']['present']

    page = trace(**query, limit=2)
    cursor = page['next_after']
    assert cursor and page == dict(result, edges=edges[:2], next_after=cursor)
    for changes in [dict(depth=0), dict(depth=4), dict(id='absent'), dict(start_snapshot='policy'),
                    dict(snapshot_ids=ids[:2]), dict(snapshot_ids=[*ids[:2], 'revised']),
                    dict(snapshot_ids=ids + ['alias']), dict(snapshot_ids=ids + ['paused']),
                    dict(after=cursor, direction='both'), dict(after=cursor, depth=2),
                    dict(after=cursor, snapshot_ids=ids[::-1]), dict(after=cursor + 'x'),
                    dict(expect_trace_id=digest, id='AC.3')]:
        trace(reject=True, **dict(query, **changes))

    # The self-loop and inbound reference are each visited once, even with
    # repeated IDs in other catalogs and a byte-identical copy of this one.
    seed = dict(start_snapshot='policy', id='CWE-20', depth=3)
    loop = trace(snapshot_ids=['policy', 'copy1', 'feed', 'nvd', 'z.kev'], **seed)
    assert [(e['via'], e['claim']['snapshot_id'], e['claim']['id']) for e in loop['edges']] == [
        ('outgoing', 'policy', 'CWE-20'), ('incoming', 'policy', 'M.7')]
    single = trace(snapshot_ids=['policy'], **seed, limit=1)
    assert single['next_after']
    trace(other, snapshot_ids=['policy'], **seed, after=single['next_after'], reject=True)
    trace(other, **single['pin'], reject=True)
    prose = trace(start_snapshot='feed', id='A.1')
    assert prose['total_edges'] == 0 and not prose['edges'] and prose['next_after'] is None
    streamed, = trace(start_snapshot='feed', id='M.7')['edges']
    assert streamed['claim']['citation'] == citations['feed', 'M.7']
    assert streamed['target']['snapshot_id'] == 'feed' and not streamed['target']['present']
    for key in ('z.kev', 'nvd'):
        cve = 'CVE-2000-0001'
        edge, = trace(snapshot_ids=[key, 'policy'], start_snapshot=key, id=cve)['edges']
        assert edge['claim']['citation'] == citations[key, cve] and edge['target']['id'] == 'CWE-20'
        assert edge['target']['snapshot_id'] is None and not edge['target']['present']
    stix = trace(snapshot_ids=['bundle'], start_snapshot='bundle', id=review['id'])
    relationship, marking = stix['edges']
    assert relationship['claim']['citation'] == citations['bundle', link['id']]
    assert relationship['source']['id'] == link['source_ref'] and relationship['source']['revoked']
    assert relationship['target']['id'] == link['target_ref'] and not relationship['target']['present']
    assert marking['link']['path'] == '/object_marking_refs/0'
    assert marking['target']['id'] == review['object_marking_refs'][0] and marking['target']['present']
    trace(snapshot_ids=['bundle'], start_snapshot='bundle', id='REVIEW-7', reject=True)
    return result, cursor, reverse, loop, stix


def exercise(binary, work, previous=None):
    sources, citations, review, link = fixtures()
    book, other, path = work / 'live', work / 'other', work / 'input copy'
    keys = list(sources)
    csf = ROOT / 'tests/csf'
    core = ('datasets', 'import-csf', '--filters', 'Active only')
    sources.update(controls=(('datasets', 'import'), (csf / 'controls.json').read_bytes()),
                   mapping=(('datasets', 'import-mapping'), (csf / 'mapping.json').read_bytes()),
                   csf=(core, (csf / 'core-1.json').read_bytes()),
                   revised=(core, (csf / 'core-2.json').read_bytes()))

    def cli(root, *args):
        return read(binary, '--data-dir', root, *args)

    def query(command, root=book, snapshot_ids=keys, *, reject=False, **filters):
        args = ['datasets', command]
        for key in snapshot_ids:
            args.extend(['--snapshot-id', key])
        for key, value in filters.items():
            args.extend(['--' + key.replace('_', '-'), str(value)])
        if not reject:
            return cli(root, *args)
        failed = subprocess.run([binary, '--data-dir', root, *args], capture_output=True, timeout=60)
        assert failed.returncode > 0 and not failed.stdout, filters

    search = partial(query, 'search-across')
    trace = partial(query, 'trace')

    def load(root, key, args, raw, writer=binary):
        path.write_bytes(raw)
        result = read(writer, '--data-dir', root, *args, key, '--file', path,
                      '--source', 'Synthetic', '--sha256', sha(raw))
        path.unlink()
        return result

    writer = previous or binary
    source = work / 'beta4' if previous else book
    owner = read(writer, '--data-dir', source, 'init')['engagement_id']
    for key, (args, raw) in sources.items():
        assert load(source, key, args, raw, writer)['created']
    if previous:
        # Work only on a restored copy. Check the old reader's answer before
        # adding any candidate-only data, and again on an independent rollback.
        lookup = ('datasets', 'lookup-mapping', 'mapping', '--from-snapshot', 'controls', '--to-snapshot', 'csf')
        baseline = read(previous, '--data-dir', source, *lookup)
        original = file_hashes(source)
        saved_beta4 = work / 'beta4-backup'
        receipt_beta4 = read(previous, '--data-dir', source, 'backup', '--into', saved_beta4)
        saved_files = file_hashes(saved_beta4)
        offline = source.rename(work / 'beta4-offline')
        assert cli(book, 'restore', '--from', saved_beta4) == receipt_beta4
        assert cli(book, *lookup) == baseline and file_hashes(book) == original
    load(book, 'alias', *sources['controls'])
    extras = ['copy1', 'copy2', 'copy3']
    for key in extras:
        load(book, key, *sources['policy'])
    pending = b''.join(encode(dict(id=str(i), kind='note', text='Pending')) + b'\n' for i in range(513))
    assert not load(book, 'paused', (*sources['feed'][0], '--max-batches', '1'), pending)['complete']
    assert cli(other, 'init')['engagement_id'] != owner
    load(other, 'policy', *sources['policy'])

    def check(page, counts):
        assert page['engagement_id'] == owner and page['total_matches'] == sum(counts)
        assert [(s['snapshot']['snapshot_id'], s['snapshot']['sha256'], s['matches']) for s in page['snapshots']] == [
            (key, sha(sources[key][1]), n) for key, n in zip(keys, counts, strict=True)]
        hits = [(r['snapshot_id'], r['id']) for r in page['records']]
        for pair, row in zip(hits, page['records']):
            assert row['citation'] == citations[pair], pair
        return hits

    before = file_hashes(book)
    whole = search(id='CWE-20')
    assert check(whole, [1, 2, 1, 0, 0, 1]) == [
        ('z.kev', 'CVE-2000-0001'), ('policy', 'CWE-20'), ('policy', 'M.7'), ('nvd', 'CVE-2000-0001'), ('feed', 'M.7')]
    assert [r['matched_by'] for r in whole['records']] == ['target', 'id', 'target', 'target', 'target']
    first = whole['records'][0]
    assert first['target'] == 'CWE-20' and first['relation'] == 'references_cwe'
    assert whole['next_after'] is None
    search_id = whole['pin']['expect_search_id']
    assert len(search_id) == 64 and set(search_id) <= set('0123456789abcdef')
    assert whole['pin'] == dict(snapshot_ids=keys, expect_search_id=search_id, id='CWE-20')
    text = search(text='cAFé')
    assert check(text, [1, 2, 1, 2, 0, 1]) == sorted(
        (pair for pair in citations if pair[0] != 'bundle'), key=lambda pair: (keys.index(pair[0]), pair[1]))
    assert text['pin']['text'] == 'cAFé' and text['pin']['expect_search_id'] != search_id
    assert text['records'][0]['matched_by'] == 'requiredAction'
    bound = 64 + len('Café'.encode()) + 96
    assert all('Café' in row['preview'] and len(row['preview'].encode()) <= bound for row in text['records'])
    absent = search(id='FORGED')
    assert not check(absent, [0] * len(keys)) and absent['next_after'] is None
    assert not search(text='Café*')['records'] and not search(id='cwe-20')['records']
    external = search(id='REVIEW-7')
    assert check(external, [0, 0, 0, 0, 1, 0]) == [('bundle', review['id'])]
    entry, = external['records']
    assert entry['matched_by'] == 'external_id' and entry['object_marking_refs'] == review['object_marking_refs']
    assert entry['revoked'] is True and entry['x_mitre_deprecated'] is False
    assert entry['modified'] == review['modified']
    relation = search(id=review['id'])
    assert check(relation, [0, 0, 0, 0, 2, 0]) == [('bundle', link['id']), ('bundle', review['id'])]
    source = relation['records'][0]
    assert source['matched_by'] == 'source' and source['relation'] == 'related-to'
    assert source['source'] == link['source_ref'] and source['target'] == link['target_ref']
    assert source['source_present'] is True and source['target_present'] is False

    page = search(id='CWE-20', limit=2)
    token = page['next_after']
    assert token and page['records'] == whole['records'][:2] and page['snapshots'] == whole['snapshots']
    assert page['pin'] == whole['pin']
    tail = search(id='CWE-20', after=token, limit=3, expect_search_id=search_id)
    assert tail == dict(whole, records=whole['records'][2:])
    assert search(snapshot_ids=keys + extras[:2], id='CWE-20')['total_matches'] == 9
    for args in [{}, dict(id=' '), dict(text='é' * 129), dict(id='x', text='y'), dict(text='x', limit=0),
                 dict(id='CWE-20', limit=101), dict(id='CWE-20', after=token + 'x'), dict(text='CWE-20', after=token),
                 dict(id='CWE-20', expect_search_id='0' * 64), dict(text='CWE-20', expect_search_id=search_id),
                 dict(id='CWE-20', after=token, snapshot_ids=keys[::-1]), dict(id='CWE-20', snapshot_ids=keys + extras),
                 dict(id='CWE-20', snapshot_ids=['policy'] * 2), dict(id='CWE-20', snapshot_ids=['policy', 'missing']),
                 dict(id='CWE-20', snapshot_ids=['policy', 'paused'], limit=1)]:
        search(reject=True, **args)
    single = search(snapshot_ids=['policy'], id='CWE-20', limit=1)
    assert single['next_after']
    search(other, ['policy'], reject=True, id='CWE-20', after=single['next_after'])
    search(other, ['policy'], reject=True, id='CWE-20', expect_search_id=single['pin']['expect_search_id'])
    traced, cursor, reverse, loop, stix = trace_checks(trace, other, owner, sources, citations, review, link)
    assert file_hashes(book) == before

    backup, restored = work / 'backup', work / 'restored'
    saved = cli(book, 'backup', '--into', backup)
    book.rename(work / 'offline')
    assert cli(restored, 'restore', '--from', backup) == saved
    before = file_hashes(restored)
    assert search(restored, id='CWE-20', after=token, limit=3, expect_search_id=search_id) == tail
    final = dict(traced, edges=traced['edges'][2:])
    assert trace(restored, **traced['pin'], after=cursor, limit=3) == final
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def ask(**args):
            return request('tools/call', dict(name='search_datasets', arguments=args))

        for expected in [whole, text, external, absent, relation]:
            assert ask(**expected['pin'])['result']['structuredContent'] == expected
        assert ask(**whole['pin'], after=token)['result']['structuredContent'] == tail
        for changes in [dict(snapshot_ids=[]), dict(data_dir=str(other)), dict(snapshot_ids=keys[:-1], after=token),
                        dict(id='CWE-21'), dict(expect_search_id='f' * 64)]:
            response = ask(**dict(whole['pin'], **changes))
            assert 'error' in response or response['result']['isError']

        def follow(**args):
            return request('tools/call', dict(name='trace_datasets', arguments=args))

        for expected in [traced, reverse, loop, stix]:
            assert follow(**expected['pin'])['result']['structuredContent'] == expected
        assert follow(**traced['pin'], after=cursor)['result']['structuredContent'] == final
        for changes in [dict(data_dir=str(other)), dict(depth=2), dict(direction='both'), dict(after=token)]:
            response = follow(**dict(traced['pin'], **changes))
            assert 'error' in response or response['result']['isError']
    assert file_hashes(restored) == before

    # The first page is already full before the last snapshot. Verify its bytes anyway.
    raw = sources['feed'][1]
    (restored / 'originals-v1' / sha(raw)).write_bytes(raw.replace(b'prose', b'other'))
    search(restored, reject=True, id='CWE-20', limit=1)
    trace(restored, reject=True, start_snapshot='policy', id='CWE-20', limit=1)
    if previous:
        rollback = work / 'rollback'
        assert read(previous, '--data-dir', rollback, 'restore', '--from', saved_beta4) == receipt_beta4
        assert read(previous, '--data-dir', rollback, *lookup) == baseline
        assert file_hashes(rollback) == file_hashes(offline) == original
        assert file_hashes(saved_beta4) == saved_files

    return dict(version=VERSION, synthetic=True, beta4_upgrade_and_rollback=bool(previous),
                binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                sources={key: sha(raw) for key, (_, raw) in sources.items()}, citations_checked=len(citations),
                id_hits=whole['total_matches'], text_hits=text['total_matches'], restored_mcp_matches_cli=True,
                trace_depth=traced['pin']['depth'], trace_edges=traced['total_edges'], trace_cursor_replayed=True,
                restored_pin_replayed=True, changed_query_rejected=True, cross_engagement_cursor_rejected=True,
                damaged_feed_rejected=True, reads_preserved_files=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--beta4', type=Path, help='seed with the published Beta 4 ZIP and verify rollback')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if args.binary:
        if args.archive or (args.target and not args.beta4):
            parser.error('use --binary PATH alone or with TARGET --beta4 PREVIOUS')
    elif not (args.target and args.archive):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    if args.beta4 and not args.target:
        parser.error('--beta4 requires TARGET')
    with package_workspace('tinybrain-across-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        if args.binary:
            assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
        old = published_binary(args.target, args.beta4, work, BETA4) if args.beta4 else None
        report = exercise(binary, work, old)
        if old:
            report.update(format='tinybrain.beta4-upgrade.v1', target=args.target, baseline=BETA4,
                          previous_zip_sha256=digest(args.beta4), candidate_binary_sha256=report.pop('binary_sha256'),
                          candidate_zip_sha256=digest(args.archive) if args.archive else None,
                          scenario_sha256=scenario_hashes(BETA4))
            print('Passed Beta 4 dataset upgrade and independent rollback.')
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed cross-dataset search, traversal, citations, pagination, integrity checks and restored MCP replay.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
