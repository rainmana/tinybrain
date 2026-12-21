"""Offline acceptance for resumable local NVD imports, using synthetic records only."""
import hashlib
import json

from mcp_test_client import mcp_client
from upgrade_packages import file_hashes


def verify_feeds(binary, root, env, call, parsed):
    db, source = root/'feeds', root/'synthetic-nvd.json'
    backup, restored = root/'feed-backup', root/'feed-restored'
    origin = 'Synthetic catalog fixture'
    authority = 'catalog@example.invalid'
    stamp = '2026-01-10T00:00:00.1234567'
    vector = 'CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:L/I:N/A:N'
    score = dict(version='3.1', vectorString=vector, baseScore=3.3, baseSeverity='LOW')
    ids = [f'CVE-2099-{700000+i}' for i in range(513)]

    def record(key, description):
        return dict(id=key, sourceIdentifier=authority, vulnStatus='Analyzed',
                    published='2026-01-02T00:00:00.000', lastModified='2026-01-09T00:00:00.000',
                    descriptions=[dict(lang='en', value=description)], weaknesses=[], metrics={}, references=[])

    def envelope(records, timestamp=stamp):
        data = dict(format='NVD_CVE', version='2.0', startIndex=0, timestamp=timestamp,
                    resultsPerPage=len(records), totalResults=len(records),
                    vulnerabilities=[dict(cve=r) for r in records])
        return json.dumps(data, separators=(',', ':')).encode()

    # Put the first ID in the final batch to distinguish ID order from input order.
    records = [record(key, 'Synthetic review entry') for key in reversed(ids)]
    records[-1]['weaknesses'] = [
        dict(source=authority, type='Primary', description=[dict(lang='en', value='CWE-20')]),
        dict(source=authority, type='Secondary', description=[dict(lang='en', value='NVD-CWE-noinfo')]),
    ]
    records[-1]['metrics'] = dict(cvssMetricV31=[dict(source=authority, type='Primary', cvssData=score)])
    original = envelope(records)
    digest = hashlib.sha256(original).hexdigest()
    revised = envelope([record(ids[0], 'Revised entry'), records[-2]], '2026-01-11T00:00:00.000')

    def ingest(target, key, body, *flags, sha=None, failure=None):
        source.write_bytes(body)
        args = ('datasets', 'import-nvd', key, '--file', source, '--source', origin, *flags)
        if '--dry-run' not in flags:
            args += ('--sha256', sha or hashlib.sha256(body).hexdigest())
        if failure is not None:
            return call(target, *args, failure=failure)
        return parsed(target, *args)

    def check_citation(result, data, raw):
        ref, = result['citations']
        start = ref['offset']
        block = data[start:start + ref['bytes']]
        assert ref['id'] == result['records'][0]['id']
        assert hashlib.sha256(block).hexdigest() == ref['sha256'] and block == raw

    preview = ingest(db, 'feed', original, '--dry-run')
    meta = preview['metadata']
    assert preview['sha256'] == digest and meta['count'] == len(ids) and meta['edition'] == stamp
    assert not db.exists()
    parsed(db, 'init')
    before = file_hashes(db)
    ingest(db, 'feed', original, sha='0'*64, failure='SHA-256')
    assert file_hashes(db) == before
    pending = ingest(db, 'feed', original, '--max-batches', '1')
    assert pending['complete'] is False and pending['processed'] == 512
    ingest(db, 'feed', revised, failure='')
    source.unlink()
    status = ('datasets', 'status', 'feed')
    search = ('datasets', 'search', 'feed')
    assert call(db, 'artifact', 'get', 'feed') == original
    assert not parsed(db, 'datasets', 'list')['snapshots']
    call(db, *search, failure='')
    with mcp_client(binary, db, env, allow_write=True) as request:
        tools = request('tools/list')['result']['tools']
        names = {t['name'] for t in tools if 'dataset' in t['name'] or 'nvd' in t['name']}
        assert names == {'search_dataset', 'list_datasets', 'diff_datasets'}
        assert all(t['annotations']['readOnlyHint'] for t in tools if t['name'] in names)
        reply = request('tools/call', dict(name='search_dataset', arguments=dict(snapshot_id='feed')))
        assert reply['result']['isError']

    # The only source available to the restored engagement is its backed-up original.
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    progress = parsed(restored, *status)
    assert progress['complete'] is False and progress['processed'] == 512
    done = parsed(restored, 'datasets', 'resume', 'feed')
    snap = done['snapshot']
    assert done['complete'] is True and snap['snapshot_id'] == 'feed'
    assert snap['count'] == len(ids) and snap['sha256'] == digest and snap['edition'] == meta['edition']
    assert call(restored, 'artifact', 'get', 'feed') == original
    assert parsed(restored, 'datasets', 'verify', 'feed')['snapshot'] == snap
    progress = parsed(restored, *status)
    assert progress['complete'] is True and progress['processed'] == len(ids)
    assert parsed(db, *status)['complete'] is False
    retry = ingest(restored, 'feed', original)
    assert retry['complete'] and not retry['created'] and retry['snapshot'] == snap
    ingest(restored, 'feed', revised, failure='')

    found = []
    options = ()
    for offset in range(0, len(ids), 100):
        page = parsed(restored, *search, '--limit', '100', *options)
        found.extend(row['id'] for row in page['records'])
        assert bool(page['next_after']) == (offset + 100 < len(ids))
        options = ('--after', page['next_after'])
    assert found == ids
    linked = parsed(restored, *search, '--relation', 'references_cwe', '--target', 'CWE-20')
    check_citation(linked, original, json.dumps(dict(cve=records[-1]), separators=(',', ':')).encode())
    row, = linked['records']
    assert row['id'] == ids[0] and row['kind'] == 'cve' and row['vuln_status'] == 'Analyzed'
    assert row['source_identifier'] == authority and row['text'] == 'Synthetic review entry'
    assert row['weaknesses'] == [dict(source=authority, type='Primary', target='CWE-20')]
    assert row['links'] == [dict(relation='references_cwe', target='CWE-20')]
    assert row['cvss'] == [dict(source=authority, type='Primary', version='3.1', vector=vector,
                               base_score=3.3, base_severity='LOW')]
    assert parsed(restored, *search, '--id', ids[0])['records'] == [row]
    assert not parsed(restored, *search, '--target', 'CWE-999999')['records']
    with mcp_client(binary, restored, env) as request:
        args = dict(snapshot_id='feed', relation='references_cwe', target='CWE-20')
        reply = request('tools/call', dict(name='search_dataset', arguments=args))
        assert reply['result']['structuredContent'] == linked

    new = ingest(restored, 'next', revised)
    assert new['created'] and new['complete'] and new['snapshot']['count'] == 2
    delta = parsed(restored, 'datasets', 'diff', 'feed', 'next', '--limit', '1')
    assert delta['counts'] == dict(added=0, changed=1, unchanged=1, removed=511)
    assert delta['changes'] == [dict(id=ids[0], change='changed')] and delta['next_after']
    duplicate = envelope(records[:-1] + [records[0]])
    ingest(restored, 'duplicate', duplicate, failure='')
    call(restored, 'datasets', 'search', 'duplicate', failure='')
    listed = parsed(restored, 'datasets', 'list')['snapshots']
    assert [s['snapshot_id'] for s in listed] == ['feed', 'next']
    source.unlink()
    damaged = original.replace(b'Synthetic', b'Corrupted', 1)
    assert damaged != original and len(damaged) == len(original)
    for directory in (db, restored):
        (directory/'originals-v1'/digest).write_bytes(damaged)
    call(db, 'datasets', 'resume', 'feed', failure='')
    call(restored, 'datasets', 'verify', 'feed', failure='')
    call(restored, *search, '--id', ids[-1], failure='')

    # Custom vocabulary uses the same published index beyond both small
    # catalog limits. Change the encoding of the separators across batches.
    lines = b''.join(json.dumps(dict(id=f'item-{i:05}', kind='control', text='x' * 420,
                                     links=[dict(relation='part_of', target='policy:1')])).encode()
                     + (b'\r\n' if i < 512 else b'\n') for i in range(10001))
    assert len(lines) > 4 * 1024 * 1024
    source.write_bytes(lines)
    args = ('datasets', 'import-jsonl', 'policy', '--file', source, '--source', 'Internal handbook',
            '--namespace', 'policy', '--edition', 'January', '--license', 'Internal',
            '--sha256', hashlib.sha256(lines).hexdigest())
    page = parsed(restored, *args, '--max-batches', '1')
    assert page['processed'] == 512 and not page['complete']
    call(restored, *args, '--max-batches', '0', failure='')
    source.unlink()
    saved = parsed(restored, 'datasets', 'resume', 'policy')
    assert saved['processed'] == 10001 and saved['snapshot']['count'] == 10001
    result = parsed(restored, 'datasets', 'search', 'policy', '--id', 'item-10000',
                    '--relation', 'part_of', '--target', 'policy:1')
    assert result['records'] == [json.loads(lines.splitlines()[-1])]
    check_citation(result, lines, lines.splitlines(keepends=True)[-1])
    first = parsed(restored, 'datasets', 'search', 'policy', '--id', 'item-00000')
    check_citation(first, lines, lines.splitlines(keepends=True)[0])
    assert call(restored, 'artifact', 'get', 'policy') == lines
