"""Check a pinned search across synthetic local datasets, then replay it after restore."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, read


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


def exercise(binary, work):
    sources, citations, review, link = fixtures()
    book, other, path = work / 'live', work / 'other', work / 'input copy'
    keys = list(sources)

    def cli(root, *args):
        return read(binary, '--data-dir', root, *args)

    def search(root=book, ids=keys, *, reject=False, **filters):
        args = ['datasets', 'search-across']
        for key in ids:
            args.extend(['--snapshot-id', key])
        for key, value in filters.items():
            args.extend(['--' + key.replace('_', '-'), str(value)])
        if not reject:
            return cli(root, *args)
        failed = subprocess.run([binary, '--data-dir', root, *args], capture_output=True, timeout=60)
        assert failed.returncode > 0 and not failed.stdout, filters

    def load(root, key, args, raw):
        path.write_bytes(raw)
        result = cli(root, *args, key, '--file', path, '--source', 'Synthetic', '--sha256', sha(raw))
        path.unlink()
        return result

    owner = cli(book, 'init')['engagement_id']
    for key, (args, raw) in sources.items():
        assert load(book, key, args, raw)['created']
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
    assert search(ids=keys + extras[:2], id='CWE-20')['total_matches'] == 9
    for args in [{}, dict(id=' '), dict(text='é' * 129), dict(id='x', text='y'), dict(text='x', limit=0),
                 dict(id='CWE-20', limit=101), dict(id='CWE-20', after=token + 'x'), dict(text='CWE-20', after=token),
                 dict(id='CWE-20', expect_search_id='0' * 64), dict(text='CWE-20', expect_search_id=search_id),
                 dict(id='CWE-20', after=token, ids=keys[::-1]), dict(id='CWE-20', ids=keys + extras),
                 dict(id='CWE-20', ids=['policy'] * 2), dict(id='CWE-20', ids=['policy', 'missing']),
                 dict(id='CWE-20', ids=['policy', 'paused'], limit=1)]:
        search(reject=True, **args)
    single = search(ids=['policy'], id='CWE-20', limit=1)
    assert single['next_after']
    search(other, ['policy'], reject=True, id='CWE-20', after=single['next_after'])
    search(other, ['policy'], reject=True, id='CWE-20', expect_search_id=single['pin']['expect_search_id'])
    assert file_hashes(book) == before

    backup, restored = work / 'backup', work / 'restored'
    saved = cli(book, 'backup', '--into', backup)
    book.rename(work / 'offline')
    assert cli(restored, 'restore', '--from', backup) == saved
    before = file_hashes(restored)
    assert search(restored, id='CWE-20', after=token, limit=3, expect_search_id=search_id) == tail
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
    assert file_hashes(restored) == before

    # The first page is already full before the last snapshot. Verify its bytes anyway.
    raw = sources['feed'][1]
    (restored / 'originals-v1' / sha(raw)).write_bytes(raw.replace(b'prose', b'other'))
    search(restored, reject=True, id='CWE-20', limit=1)
    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                sources={key: sha(raw) for key, (_, raw) in sources.items()}, citations_checked=len(citations),
                id_hits=whole['total_matches'], text_hits=text['total_matches'], restored_mcp_matches_cli=True,
                restored_pin_replayed=True, changed_query_rejected=True, cross_engagement_cursor_rejected=True,
                damaged_feed_rejected=True, reads_preserved_files=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-across-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed cross-dataset citations, pagination, integrity checks and restored MCP searches.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
