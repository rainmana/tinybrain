"""Offline acceptance for local feeds and CVE lookups, using synthetic records only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from mcp_test_client import mcp_client
from upgrade_packages import file_hashes


def record(key, description):
    return dict(id=key, sourceIdentifier='catalog@example.invalid', vulnStatus='Analyzed',
                published='2026-01-02T00:00:00.000', lastModified='2026-01-09T00:00:00.000',
                descriptions=[dict(lang='en', value=description)], weaknesses=[], metrics={}, references=[])


def envelope(records, timestamp='2026-01-10T00:00:00.1234567'):
    data = dict(format='NVD_CVE', version='2.0', startIndex=0, timestamp=timestamp,
                resultsPerPage=len(records), totalResults=len(records),
                vulnerabilities=[dict(cve=r) for r in records])
    return json.dumps(data, separators=(',', ':')).encode()


def verify_feeds(binary, root, env, call, parsed):
    db, source = root/'feeds', root/'synthetic-nvd.json'
    backup, restored = root/'feed-backup', root/'feed-restored'
    origin = 'Synthetic catalog fixture'
    authority = 'catalog@example.invalid'
    stamp = '2026-01-10T00:00:00.1234567'
    vector = 'CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:L/I:N/A:N'
    score = dict(version='3.1', vectorString=vector, baseScore=3.3, baseSeverity='LOW')
    ids = [f'CVE-2099-{700000+i}' for i in range(513)]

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
    call(db, 'datasets', 'search-across', '--snapshot-id', 'feed', '--text', 'review', failure='')
    call(db, 'datasets', 'trace', '--snapshot-id', 'feed', '--start-snapshot', 'feed', '--id', ids[-1], failure='')
    call(db, 'datasets', 'preview-nvd', '--base', '0', '--annual', '2099=feed', failure='')
    with mcp_client(binary, db, env, allow_write=True) as request:
        tools = request('tools/list')['result']['tools']
        names = {t['name'] for t in tools if 'dataset' in t['name'] or 'nvd' in t['name'] or t['name'] == 'lookup_cve'}
        assert names == {'search_dataset', 'search_datasets', 'trace_datasets', 'list_datasets', 'diff_datasets',
                         'lookup_nvd', 'nvd_status', 'lookup_cve', 'preview_nvd'}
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
    call(restored, 'datasets', 'preview-nvd', '--base', '0', '--annual', '2099=feed', failure='')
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
    verify_nvd_sets(binary, root, env, call, parsed)
    verify_nvd_helper(binary, root, env, parsed)
    verify_stix(binary, root, env, call, parsed)


def verify_stix(binary, root, env, call, parsed):
    """Keep versions, markings and explicit references scoped to the selected bundle."""
    db, source = root/'stix', root/'synthetic-stix.json'
    created = '2026-01-01T00:00:00.000Z'

    def key(kind, number):
        return f'{kind}--00000000-0000-4000-8000-{number:012d}'

    def bundle(number, *objects):
        return json.dumps(dict(type='bundle', id=key('bundle', number), objects=objects),
                          ensure_ascii=False).encode()

    mark = dict(type='marking-definition', spec_version='2.1', id=key('marking-definition', 1),
                created=created, definition_type='statement', definition=dict(statement='Internal'))
    item = dict(type='x-review', spec_version='2.1', id=key('x-review', 2), created=created, modified=created,
                name='First Δ', x_details=dict(label='Original'), object_marking_refs=[mark['id']],
                granular_markings=[dict(marking_ref=key('marking-definition', 3), selectors=['name'])],
                external_references=[dict(source_name='local', external_id='R.1')])
    revoked = dict(item, name='Withdrawn', modified='2026-01-02T00:00:00.000Z', revoked=True)
    target = dict(type='x-review', spec_version='2.1', id=key('x-review', 4), created=created, modified=created,
                  name='Archive', x_mitre_deprecated=True)
    relation = dict(type='relationship', spec_version='2.1', id=key('relationship', 5), created=created,
                    modified=created, relationship_type='related-to', source_ref=item['id'], target_ref=target['id'])
    old = bundle(6, relation, item, mark)
    # Latest first, references before definitions. Moving the relationship must not count as an edit.
    new = bundle(7, revoked, relation, target, mark, item)

    def args(edition):
        return ('datasets', 'import-stix', edition, '--file', source, '--source', 'Synthetic STIX',
                '--namespace', 'local', '--edition', edition, '--license', 'Internal')

    # A synthetic collection exercises --attack without bundling publisher data.
    collection = dict(type='x-mitre-collection', spec_version='2.1', created=created, modified=created,
                      id='x-mitre-collection--90c00720-636b-4485-b342-8751d232bf09', x_mitre_version='1.0',
                      x_mitre_contents=[dict(object_ref=item['id'], object_modified=created)])
    attack = ('datasets', 'import-stix', 'demo', '--file', source, '--source', 'Test', '--attack', '--dry-run')
    source.write_bytes(bundle(8, collection, item, mark))
    metadata = parsed(db, *attack)['metadata']
    assert metadata['namespace'] == 'mitre.attack.ics' and metadata['edition'] == '1.0'
    assert metadata['stix']['collection']['members'] == 1 and 'MITRE Corporation' in metadata['license']
    call(db, *attack, '--license', 'Internal', failure='')
    source.write_bytes(bundle(8, collection, revoked, mark))
    call(db, *attack, failure='')

    source.write_bytes(old)
    dry = parsed(db, *args('stix.1'), '--dry-run')
    assert not db.exists() and dry['metadata']['count'] == 3
    parsed(db, 'init')
    before = file_hashes(db)
    call(db, *args('stix.1'), '--sha256', '0'*64, failure='')
    for bad in [old.replace(b'"label"', b'"label":1,"la\\u0062el"'), bundle(6, item, item),
                old.replace(b'"2.1"', b'"2.0"', 1), old[:-1]]:
        source.write_bytes(bad)
        call(db, *args('stix.1'), '--sha256', hashlib.sha256(bad).hexdigest(), failure='')
    assert file_hashes(db) == before

    def ingest(name, data, count):
        source.write_bytes(data)
        command = (*args(name), '--sha256', hashlib.sha256(data).hexdigest())
        result = parsed(db, *command)
        snap = result['snapshot']
        assert result['created'] and snap['parser'] == 'tinybrain.stix.v1' and snap['count'] == count
        assert parsed(db, *command) == dict(result, created=False)
        assert parsed(db, 'datasets', 'verify', name)['snapshot'] == snap
        return snap

    first = ingest('stix.1', old, 3)
    assert first['sha256'] == dry['sha256'] and first['stix']['unresolved_references'] == 2
    snap = ingest('stix.2', new, 4)
    source.unlink()
    assert call(db, 'artifact', 'get', 'stix.2') == new
    meta = snap['stix']
    assert meta['bundle_id'] == key('bundle', 7) and meta['objects'] == 5
    # The endpoint is now present. The missing granular mark is cited in both versions.
    assert meta['revoked'] == meta['deprecated'] == 1 and meta['unresolved_references'] == 2
    listed = parsed(db, 'datasets', 'list')['snapshots']
    assert listed[-1] == {k: v for k, v in snap.items() if k != 'stix'}

    query = ('datasets', 'search')
    filters = ('--relation', 'related-to', '--source-ref', item['id'], '--target', target['id'])
    edges = parsed(db, *query, 'stix.1', *filters)
    edge, = edges['records']
    link, = [r for r in edge['links'] if r['relation'] == 'related-to']
    assert link['source'] == item['id'] and link['target'] == target['id']
    assert link['source_present'] is True and link['target_present'] is False
    assert parsed(db, *query, 'stix.1', *filters, '--unresolved-only') == edges
    assert not parsed(db, *query, 'stix.2', *filters, '--unresolved-only')['records']
    assert not parsed(db, *query, 'stix.1', '--source-ref', target['id'])['records']
    search = (*query, 'stix.2')
    updated, = parsed(db, *search, *filters)['records']
    assert any(r['relation'] == 'related-to' and r['target_present'] for r in updated['links'])
    found = parsed(db, *search, '--external-id', 'R.1')
    row, = found['records']
    missing = parsed(db, *search, '--unresolved-only')
    assert missing['records'] == [row]
    assert not parsed(db, *search, '--unresolved-only', '--target', mark['id'])['records']
    prior, = row['previous_versions']
    assert row['revoked'] and not prior['revoked'] and row['id'] == item['id']
    for actual, expected in [(row, revoked), (prior, item)]:
        for field in ('modified', 'name', 'object_marking_refs', 'granular_markings'):
            assert actual[field] == expected[field]
        ref = actual['citation']
        block = new[ref['offset']:ref['offset'] + ref['bytes']]
        assert block == json.dumps(expected, ensure_ascii=False).encode()
        assert ref['id'] == item['id'] and hashlib.sha256(block).hexdigest() == ref['sha256']
    diff = parsed(db, 'datasets', 'diff', 'stix.1', 'stix.2')
    assert diff['counts'] == dict(added=1, removed=0, changed=1, unchanged=2)
    page = parsed(db, *search, '--kind', 'x-review', '--limit', '1')
    assert page['records'] == [row] and page['next_after']
    call(db, *search, '--kind', 'x-review', '--after', page['next_after'], '--external-id', 'R.1', failure='')
    call(db, *search, '--kind', 'x-review', '--after', page['next_after'], '--unresolved-only', failure='')
    backup, restored = root/'stix-backup', root/'stix-restored'
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    with mcp_client(binary, restored, env) as request:
        def read(name, **kwargs):
            return request('tools/call', dict(name=name, arguments=kwargs))['result']['structuredContent']

        assert read('diff_datasets', before_id='stix.1', after_id='stix.2') == diff
        assert read('search_dataset', snapshot_id='stix.1', relation='related-to',
                    source_ref=item['id'], target=target['id']) == edges
        assert read('search_dataset', snapshot_id='stix.2', external_id='R.1') == found
        assert read('search_dataset', snapshot_id='stix.2', unresolved_only=True) == missing
        last = read('search_dataset', snapshot_id='stix.2', kind='x-review', after=page['next_after'])
        archived, = last['records']
        assert archived['id'] == target['id'] and archived['x_mitre_deprecated'] and last['next_after'] is None
    assert file_hashes(restored) == before
    (restored/'originals-v1'/snap['sha256']).write_bytes(new.replace(b'Original', b'Modified'))
    call(restored, *search, '--id', relation['id'], failure='')


def verify_nvd_sets(binary, root, env, call, parsed):
    db, source = root/'nvd-sets', root/'synthetic-window.json'
    backup, restored = root/'nvd-sets-backup', root/'nvd-sets-restored'
    parsed(db, 'init')
    status, pin, lookup, preview = [('datasets', name) for name in
                                    ('nvd-status', 'pin-nvd', 'lookup-nvd', 'preview-nvd')]
    empty = parsed(db, *status)
    assert empty['revision'] == 0 and empty['set_id'] is None and empty['annual'] == empty['modified'] == []
    originals = {}

    def load(key, day, *rows):
        raw = envelope(rows, f'2026-01-{day}T00:00:00.000')
        source.write_bytes(raw)
        saved = parsed(db, 'datasets', 'import-nvd', key, '--file', source,
                       '--source', 'Synthetic NVD set', '--sha256', hashlib.sha256(raw).hexdigest())
        assert saved['complete'] and saved['snapshot']['count'] == len(rows)
        originals[key] = raw
        return raw

    early, a, b, c = 'CVE-1999-970000', 'CVE-2025-970001', 'CVE-2025-970002', 'CVE-2025-970003'
    changed = '2026-01-10T12:00:00.000'

    def claim(role, *targets):
        return dict(source=role.lower() + '@example.invalid', type=role,
                    description=[dict(lang='en', value=target) for target in targets])

    load('early', 10, record(early, 'Historical entry'))
    load('annual', 10, record(a, 'Original'), record(b, 'Current'),
         dict(record(c, 'Prior opinion'), weaknesses=[claim('Primary', 'CWE-20', 'CWE-22')]))
    first_opinion = dict(record(c, 'First opinion'), lastModified=changed,
                         weaknesses=[claim('Primary', 'CWE-20', 'NVD-CWE-noinfo'), claim('Secondary', 'CWE-20')])
    first = load('first', 11, dict(record(a, 'Withdrawn entry'), vulnStatus='Rejected', lastModified=changed),
                 first_opinion)
    load('second', 12, dict(record(b, 'Stale'), lastModified='2026-01-08T00:00:00.000'),
         dict(record(c, 'Different opinion'), lastModified=changed, weaknesses=[claim('Primary', 'CWE-79')]))
    load('resolved', 22, record(a, 'Original'), record(b, 'Current'), first_opinion)
    load('refresh', 23, record('CVE-2025-970004', 'Added entry'),
         dict(record(a, 'Fresh annual entry'), lastModified='2026-01-22T00:00:00.000'))
    source.unlink()

    initial = (*pin, '--base', '0', '--annual', '2002=early', '--annual', '2025=annual')
    call(db, *pin, '--base', '0', '--annual', '2002=annual', failure='')
    call(db, *pin, '--base', '1', '--annual', '2025=annual', failure='')
    call(db, *initial, '--expected-engagement', '00000000-0000-0000-0000-000000000000', failure='')
    assert parsed(db, *status) == empty
    no_sources = parsed(db, 'datasets', 'lookup-cve', c)
    assert no_sources['nvd']['outcome'] == no_sources['kev']['outcome'] == 'unavailable'
    assert no_sources['cwe_links'] == []
    # A pin with no sources must still be bound to its own engagement.
    other = root/'unrelated-cve'
    parsed(other, 'init')
    call(other, 'datasets', 'lookup-cve', c, '--pin', no_sources['pin'], failure='')
    created = parsed(db, *initial)
    assert created['created'] and created['revision'] == 1
    assert [(r['year'], r['snapshot_id']) for r in created['annual']] == [(2002, 'early'), (2025, 'annual')]
    assert not parsed(db, *initial)['created']
    historical = parsed(db, *lookup, early)
    assert historical['year_covered'] and historical['outcome'] == 'found'
    missing = parsed(db, *lookup, 'CVE-2025-979999')
    assert missing['year_covered'] and missing['outcome'] == 'not_found' and not missing['matches']
    absent = parsed(db, *lookup, 'CVE-2024-979999')
    assert not absent['year_covered'] and absent['outcome'] == 'year_not_covered' and not absent['matches']

    first_window = ('--modified', 'first', '--modified-at', '2026-01-11T00:00:00-05:00')
    second_window = ('--modified', 'second', '--modified-at', '2026-01-12T00:00:00-05:00')
    call(db, *pin, '--base', '1', '--modified', 'first', failure='')
    call(db, *pin, '--base', '1', '--base-set-id', '0'*64, *first_window, failure='')
    update = parsed(db, *pin, '--base', '1', *first_window)
    assert update['created'] and update['revision'] == 2
    assert parsed(db, *pin, '--base', '1', *first_window) == dict(update, created=False)
    call(db, *pin, '--base', '1', *second_window, failure='')
    # A stale incoming row cannot replace the newer annual record for b.
    proposed = parsed(db, *preview, '--base', '2', *second_window)
    assert proposed['totals'] == dict(added=0, removed=0, newer=0, older=0, conflicting=1, resolved=0, unchanged=3)
    tied, = proposed['changes']
    assert tied['cve'] == c and tied['change'] == 'conflicting'
    assert [r['snapshot_id'] for r in tied['before']] == ['first']
    assert {r['snapshot_id'] for r in tied['after']} == {'first', 'second'}
    current = parsed(db, *pin, '--base', '2', *second_window)
    assert current['revision'] == 3 and [r['snapshot_id'] for r in current['modified']] == ['first', 'second']
    noop = parsed(db, *preview, '--base', '3', *second_window)
    assert not noop['would_publish'] and not noop['changes'] and noop['totals']['unchanged'] == 4
    assert noop['next_after'] is None and noop['unreconciled'] is None
    call(db, *pin, '--base', '3', '--modified', 'refresh', '--modified-at', '2026-01-23T00:00:00-05:00', failure='')
    pinned = ('--set-id', current['set_id'])

    # Omission from a subsequent window cannot erase an earlier rejection.
    rejected = parsed(db, *lookup, a)
    assert rejected['outcome'] == 'found' and rejected['set_id'] == current['set_id']
    latest, older = rejected['matches']
    assert latest['snapshot_id'] == 'first' and latest['latest'] and not older['latest']
    assert latest['record']['vuln_status'] == 'Rejected' and older['record']['vuln_status'] == 'Analyzed'
    ref = latest['citation']
    block = first[ref['offset']:ref['offset'] + ref['bytes']]
    assert hashlib.sha256(block).hexdigest() == ref['sha256'] and json.loads(block)['cve']['id'] == a
    # Record timestamps outrank envelope timestamps. Conflicting ties remain visible.
    ordered = parsed(db, *lookup, b)
    assert ordered['outcome'] == 'found' and [m['snapshot_id'] for m in ordered['matches']] == ['annual', 'second']
    assert [m['latest'] for m in ordered['matches']] == [True, False]
    conflict = parsed(db, *lookup, c)
    assert conflict['outcome'] == 'conflict'
    assert {m['snapshot_id'] for m in conflict['matches'] if m['latest']} == {'first', 'second'}

    refresh = ('--annual', '2002=early', '--annual', '2025=refresh')
    call(db, *pin, '--base', '3', *refresh, failure='')
    call(db, *pin, '--base', '3', '--annual', '2025=refresh', '--rebase', failure='')
    review = verify_nvd_preview(binary, root, env, call, parsed, db, current, originals)
    guarded = (*refresh, '--rebase', '--review-id', review['review_id'])
    fresh = parsed(db, *pin, '--base', '3', *guarded)
    assert fresh['review_id'] == review['review_id'] and fresh['unreconciled'] == review['unreconciled']
    assert fresh['annual'] == review['annual'] and fresh['modified'] == review['modified']
    assert parsed(db, *pin, '--base', '3', *guarded) == dict(fresh, created=False)
    # A receipt binds the starting set even when the proposed files are unchanged.
    call(db, *pin, '--base', '4', *guarded, failure='')
    assert fresh['unreconciled'] == dict(missing=2, older=0, conflicting=0)
    assert fresh['revision'] == 4 and fresh['set_id'] != current['set_id'] and fresh['modified'] == []
    assert parsed(db, *lookup, a)['matches'][0]['snapshot_id'] == 'refresh'
    assert parsed(db, *lookup, a, *pinned) == rejected
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    prior = parsed(restored, *status, *pinned)
    assert prior['revision'] == 3 and prior['modified'] == current['modified']
    assert parsed(restored, *lookup, c, *pinned) == conflict
    assert parsed(restored, 'datasets', 'lookup-cve', c, '--pin', no_sources['pin']) == no_sources
    with mcp_client(binary, restored, env) as request:
        for name, args, expected in [
            ('nvd_status', dict(set_id=current['set_id']), prior),
            ('lookup_nvd', dict(cve=a, set_id=current['set_id']), rejected),
        ]:
            reply = request('tools/call', dict(name=name, arguments=args))
            assert reply['result']['structuredContent'] == expected
            reply = request('tools/call', dict(name=name, arguments=dict(args, data_dir=str(db))))
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before
    verify_cve_lookup(binary, root, env, call, parsed, db, restored, conflict, rejected)


def verify_nvd_preview(binary, root, env, call, parsed, db, current, originals):
    """Check the effective answers on both sides, then continue the review on a restored reader."""
    flags = ('--base', '3', '--annual', '2002=early', '--rebase')
    proposal = ('datasets', 'preview-nvd', *flags, '--annual', '2025=refresh')
    before = file_hashes(db)
    page = parsed(db, *proposal, '--limit', '1')
    assert page['format'] == 'tinybrain.nvd-preview.v1' and page['would_publish']
    assert page['engagement_id'] == current['engagement_id'] and page['base_set_id'] == current['set_id']
    assert page['base'] == 3 and len(page['review_id']) == 64 and page['next_after']
    assert page['totals'] == dict(added=1, removed=2, newer=1, older=0, conflicting=0, resolved=0, unchanged=1)
    assert page['unreconciled'] == dict(missing=2, older=0, conflicting=0)
    rest = parsed(db, *proposal, '--after', page['next_after'], '--limit', '3')
    assert rest == dict(page, changes=rest['changes'], next_after=None)
    changes = page['changes'] + rest['changes']
    assert len(page['changes']) == 1
    assert [row['cve'] for row in changes] == [f'CVE-2025-97000{i}' for i in range(1, 5)]
    assert [row['change'] for row in changes] == ['newer', 'removed', 'removed', 'added']
    assert [{hit['snapshot_id'] for hit in row['before']} for row in changes] == [
        {'first'}, {'annual'}, {'first', 'second'}, set()]
    assert [[hit['snapshot_id'] for hit in row['after']] for row in changes] == [['refresh'], [], [], ['refresh']]
    for row in changes:
        for hit in row['before'] + row['after']:
            data, ref = originals[hit['snapshot_id']], hit['citation']
            raw = data[ref['offset']:ref['offset'] + ref['bytes']]
            assert len(raw) == ref['bytes'] and hashlib.sha256(raw).hexdigest() == ref['sha256']
            cve = json.loads(raw)['cve']
            source = page['sources'][hit['snapshot_id']]
            assert source['sha256'] == hashlib.sha256(data).hexdigest() and source['bytes'] == len(data)
            assert source['source'] == 'Synthetic NVD set' and source['acquired_unix_ms'] > 0
            assert row['cve'] == ref['id'] == cve['id']
            assert hit['vuln_status'] == cve['vulnStatus'] and hit['last_modified'] == cve['lastModified']

    alternate = (*flags, '--annual', '2025=resolved')
    different = parsed(db, 'datasets', 'preview-nvd', *alternate)
    assert different['review_id'] != page['review_id']
    assert [r['change'] for r in different['changes']] == ['older', 'resolved']
    call(db, 'datasets', 'preview-nvd', *alternate, '--after', page['next_after'], failure='')
    assert file_hashes(db) == before
    call(db, 'datasets', 'pin-nvd', *alternate, '--review-id', page['review_id'], failure='')
    assert parsed(db, 'datasets', 'nvd-status')['set_id'] == current['set_id']

    backup, restored = root/'preview-backup', root/'preview-restored'
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    with mcp_client(binary, restored, env) as request:
        def check(**options):
            args = dict(base=3, annual=['2002=early', '2025=refresh'], rebase=True, limit=1)
            return request('tools/call', dict(name='preview_nvd', arguments=dict(args, **options)))

        assert check()['result']['structuredContent'] == page
        assert check(limit=3, after=page['next_after'])['result']['structuredContent'] == rest
        for bad in [dict(data_dir=str(db)), dict(limit=0), dict(limit=101), dict(after='bad'), dict(base=2),
                    dict(base_set_id='0'*64), dict(rebase=False),
                    dict(modified='first', modified_at='2026-01-13T00:00:00Z')]:
            reply = check(**bad)
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before

    # Identical IDs and bytes on two branches can have distinct attribution.
    data = envelope([record('CVE-2025-970006', 'Later edition')], '2026-02-01T00:00:00Z')
    source = root/'later-edition.json'
    source.write_bytes(data)
    selection = (*flags, '--annual', '2025=later')
    previews = []
    for notebook, label in ((db, 'Original branch'), (restored, 'Restored branch')):
        parsed(notebook, 'datasets', 'import-nvd', 'later', '--file', source, '--source', label,
               '--sha256', hashlib.sha256(data).hexdigest())
        reviewed = parsed(notebook, 'datasets', 'preview-nvd', *selection)
        assert reviewed['sources']['later']['source'] == label
        previews.append(reviewed)
    first, second = previews
    assert first['changes'] == second['changes'] and first['review_id'] != second['review_id']
    call(restored, 'datasets', 'pin-nvd', *selection, '--review-id', first['review_id'], failure='')

    # A replaced annual snapshot still supplies the before-side citations.
    # Corruption outside the requested page must also block guarded publication.
    old = originals['annual']
    damaged = old.replace(b'Original', b'Modified', 1)
    assert damaged != old and len(damaged) == len(old)
    (restored/'originals-v1'/hashlib.sha256(old).hexdigest()).write_bytes(damaged)
    call(restored, *proposal, '--limit', '1', failure='')
    call(restored, 'datasets', 'pin-nvd', *selection, '--review-id', second['review_id'], failure='')
    assert parsed(restored, 'datasets', 'nvd-status')['set_id'] == current['set_id']
    return page


def verify_cve_lookup(binary, root, env, call, parsed, db, branch, conflict, rejected):
    """Compare two independent sources, including a divergent restore with the same acquisition ID."""
    key = conflict['cve']
    query = ('datasets', 'lookup-cve', key)
    selection = ('--set-id', conflict['set_id'])
    nvd_only = parsed(db, *query, *selection)
    assert nvd_only['nvd'] == conflict and nvd_only['kev']['outcome'] == 'unavailable'
    source = root/'synthetic-kev.json'
    row = dict(cveID=key, vendorProject='Example', product='Widget', vulnerabilityName='Fixture',
               dateAdded='2026-01-10', dueDate='2026-01-31', shortDescription='Literal CWE-999 text',
               requiredAction='Keep this string as data', cwes=['CWE-8', 'CWE-20', 'CWE-20'])
    other = dict(row, cveID='CVE-2026-970004', shortDescription='Δ {"vulnerabilities": []}', cwes=[])
    catalog = dict(catalogVersion='1', dateReleased='2026-01-10T15:00:00Z', count=2, vulnerabilities=[other, row])
    original = json.dumps(catalog, ensure_ascii=False, indent=2).encode()
    changed = json.dumps(dict(catalog, catalogVersion='2', count=1, vulnerabilities=[other])).encode()

    def add(target, name, raw):
        source.write_bytes(raw)
        manifest = parsed(target, 'kev', 'import', name, '--file', source, '--source', 'Synthetic KEV',
                          '--sha256', hashlib.sha256(raw).hexdigest())['snapshot']
        source.unlink()
        return manifest

    snapshot = add(db, 'kev.1', original)
    current = parsed(db, *query)
    assert current['nvd']['outcome'] == 'not_found' and current['kev']['outcome'] == 'found'
    joined = parsed(db, *query, *selection)
    assert joined['format'] == 'tinybrain.cve-evidence.v1' and joined['cve'] == key
    assert joined['engagement_id'] == snapshot['engagement_id'] and joined['nvd'] == conflict
    kev = joined['kev']
    assert kev['snapshot'] == snapshot and kev['record'] == row
    ref = kev['citation']
    block = original[ref['offset']:ref['offset'] + ref['bytes']]
    assert ref['id'] == key and hashlib.sha256(block).hexdigest() == ref['sha256']
    assert json.loads(block) == row and block.startswith(b'{') and block.endswith(b'}')
    # Both tied records, each party's duplicate claims and older evidence remain distinct.
    assert joined['cwe_links'] == [
        dict(relation='references_cwe', target='CWE-20', kev=['/kev/record/cwes/1', '/kev/record/cwes/2'],
             nvd_latest=['/nvd/matches/1/record/weaknesses/0', '/nvd/matches/1/record/weaknesses/1'],
             nvd_history=['/nvd/matches/2/record/weaknesses/0']),
        dict(relation='references_cwe', target='CWE-22', kev=[], nvd_latest=[],
             nvd_history=['/nvd/matches/2/record/weaknesses/1']),
        dict(relation='references_cwe', target='CWE-79', kev=[],
             nvd_latest=['/nvd/matches/0/record/weaknesses/0'], nvd_history=[]),
        dict(relation='references_cwe', target='CWE-8', kev=['/kev/record/cwes/0'], nvd_latest=[], nvd_history=[]),
    ]
    first_window = conflict['matches'][1]
    assert first_window['snapshot_id'] == 'first'
    assert [w['type'] for w in first_window['record']['weaknesses']] == ['Primary', 'Secondary']
    raw = call(db, 'artifact', 'get', first_window['snapshot_id'])
    ref = first_window['citation']
    block = raw[ref['offset']:ref['offset'] + ref['bytes']]
    assert hashlib.sha256(block).hexdigest() == ref['sha256'] and json.loads(block)['cve']['id'] == key

    replay = ('--pin', joined['pin'])
    add(branch, 'kev.1', changed)
    call(branch, *query, *replay, failure='')
    add(db, 'kev.2', changed)
    call(db, *query, failure='')
    assert parsed(db, *query, *selection, '--kev-snapshot-id', 'kev.1') == joined
    backup, restored = root/'joined-backup', root/'joined-restored'
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    assert parsed(restored, *query, *replay) == joined
    with mcp_client(binary, restored, env) as request:
        def lookup(cve=key, **args):
            return request('tools/call', dict(name='lookup_cve', arguments=dict(cve=cve, **args)))

        for result in [nvd_only, current, joined]:
            assert lookup(pin=result['pin'])['result']['structuredContent'] == result
        assert lookup(kev_snapshot_id='kev.1', set_id=conflict['set_id'])['result']['structuredContent'] == joined
        missing = lookup(kev_snapshot_id='kev.2')['result']['structuredContent']['kev']
        assert missing['outcome'] == 'not_found' and missing['record'] is None and missing['citation'] is None
        assert missing['snapshot']['snapshot_id'] == 'kev.2'
        withdrawn = lookup(rejected['cve'], pin=joined['pin'])['result']['structuredContent']
        assert withdrawn['nvd'] == rejected and withdrawn['kev']['outcome'] == 'not_found'
        uncovered = lookup(other['cveID'], pin=joined['pin'])['result']['structuredContent']
        assert uncovered['nvd']['outcome'] == 'year_not_covered' and uncovered['kev']['record'] == other
        assert uncovered['cwe_links'] == []
        for args in [{}, dict(kev_snapshot_id='annual'), dict(kev_snapshot_id='missing'),
                     dict(kev_snapshot_id='kev.1', set_id='0'*64), dict(pin='bad'),
                     dict(pin=joined['pin'], kev_snapshot_id='kev.1'), dict(pin=joined['pin'], set_id=conflict['set_id']),
                     dict(pin=joined['pin'], data_dir=str(db)), dict(cve=key.lower(), kev_snapshot_id='kev.1')]:
            reply = lookup(**args)
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before
    verify_cwe_editions(binary, root, env, call, parsed, db, restored, joined)
    # Fail the entire read for damage outside the KEV match or within a selected NVD range.
    (restored/'originals-v1'/snapshot['sha256']).write_bytes(original.replace(b'970004', b'970005'))
    call(restored, *query, *replay, failure='')
    (db/'originals-v1'/first_window['sha256']).write_bytes(raw.replace(b'First opinion', b'Other opinion'))
    call(db, *query, *replay, failure='')


def verify_cwe_editions(binary, root, env, call, parsed, db, branch, joined):
    """Only explicit claims resolve, and only against the chosen local edition."""
    source, absent = root/'synthetic-cwe.xml', root/'cwe-unopened'

    def weakness(number, title, status='Draft', extra=''):
        return (f'<Weakness ID="{number}" Name="{title}" Status="{status}" Abstraction="Base" Structure="Simple">'
                f'<Description>Definition {number}</Description>{extra}</Weakness>')

    relation = ('<Related_Weaknesses><Related_Weakness Nature="ChildOf" CWE_ID="999" '
                'View_ID="1000" Ordinal="Primary"/></Related_Weaknesses>'
                '<Mapping_Notes><Usage>Allowed</Usage></Mapping_Notes>')
    linked = weakness(20, 'Input &amp; Δ', extra=relation)
    old = ('<Weakness_Catalog xmlns="http://cwe.mitre.org/cwe-7" Name="CWE" Version="4.21" Date="2026-10-28">'
           f'<Weaknesses>{linked}{weakness(22, "Retired", "Deprecated")}{weakness(999, "Parent")}</Weaknesses>'
           '<Categories><Category ID="8" Name="Collection" Status="Draft">'
           '<Summary>Group summary</Summary></Category></Categories>'
           '<Views><View ID="1000" Name="Hierarchy" Type="Graph" Status="Draft">'
           '<Objective>View objective</Objective></View></Views></Weakness_Catalog>').encode()
    new = (old.replace(b'cwe-7', b'cwe-8').replace(b'4.21', b'5.1').replace(b'2026-10-28', b'2026-12-16')
           .replace(b'Categories', b'Groupings').replace(b'Category', b'Grouping')
           .replace(linked.encode(), (weakness(79, 'Added') + weakness(20, 'Revised', extra=relation)).encode()))

    def args(name, label='Synthetic CWE'):
        return 'datasets', 'import-cwe', name, '--file', source, '--source', label

    digest = hashlib.sha256(old).hexdigest()
    source.write_bytes(old)
    dry = parsed(absent, *args('cwe.1'), '--dry-run')
    assert dry['sha256'] == digest and dry['metadata']['count'] == 5 and not absent.exists()
    before = file_hashes(db)
    call(db, *args('cwe.1'), '--sha256', '0'*64, failure='')
    for bad in [old[:-1], b'<!DOCTYPE Weakness_Catalog>' + old, old.replace(b'cwe-7', b'cwe-0'),
                old.replace(b'ID="8"', b'ID="20"')]:
        source.write_bytes(bad)
        call(db, *args('cwe.1'), '--sha256', hashlib.sha256(bad).hexdigest(), failure='')
    assert file_hashes(db) == before

    source.write_bytes(old)
    imported = parsed(db, *args('cwe.1'), '--sha256', digest)
    snap = imported['snapshot']
    assert imported['created'] and snap['namespace'] == 'mitre.cwe' and snap['edition'] == '4.21'
    assert snap['parser'] == 'tinybrain.cwe.v1' and snap['sha256'] == digest and snap['count'] == 5
    assert parsed(db, *args('cwe.1'), '--sha256', digest) == dict(imported, created=False)
    parsed(branch, *args('cwe.1', 'Other acquisition'), '--sha256', digest)
    source.write_bytes(new)
    parsed(db, *args('cwe.2'), '--sha256', hashlib.sha256(new).hexdigest())
    source.unlink()
    assert call(db, 'artifact', 'get', 'cwe.1') == old
    assert parsed(db, 'datasets', 'verify', 'cwe.1')['snapshot'] == snap
    listed, = [s for s in parsed(db, 'datasets', 'list', '--limit', '100')['snapshots']
               if s['snapshot_id'] == 'cwe.1']
    assert listed == {k: v for k, v in snap.items() if k != 'cwe'}
    search = ('datasets', 'search', 'cwe.1')
    matches = parsed(db, *search, '--relation', 'ChildOf', '--target', 'CWE-999')
    row, = matches['records']
    assert row['id'] == 'CWE-20' and row['kind'] == 'weakness' and row['name'] == 'Input & Δ'
    assert row['mapping_usage'] == 'Allowed' and row['status'] == 'Draft' and 'Definition 20' in row['text']
    link, = row['links']
    assert link['view_id'] == 'CWE-1000' and link['ordinal'] == 'Primary'
    ref = row['citation']
    block = old[ref['offset']:ref['offset'] + ref['bytes']]
    assert ref['id'] == row['id'] and hashlib.sha256(block).hexdigest() == ref['sha256'] and block == linked.encode()
    assert parsed(db, *search, '--id', 'CWE-20')['records'] == [row]
    assert parsed(db, *search, '--kind', 'view')['records'][0]['id'] == 'CWE-1000'
    # Two records changed. Moving the other three XML elements leaves their bytes intact.
    diff = parsed(db, 'datasets', 'diff', 'cwe.1', 'cwe.2')
    assert diff['counts'] == dict(added=1, changed=2, unchanged=3, removed=0)

    query = ('datasets', 'lookup-cve', joined['cve'])
    chosen = ('--set-id', joined['nvd']['set_id'], '--kev-snapshot-id', 'kev.1')
    assert parsed(db, *query, *chosen) == parsed(db, *query, '--pin', joined['pin']) == joined
    for bad in ['annual', 'kev.1', 'missing']:
        call(db, *query, *chosen, '--cwe-snapshot-id', bad, failure='')
    answer = parsed(db, *query, *chosen, '--cwe-snapshot-id', 'cwe.1')
    assert answer['format'] == 'tinybrain.cve-evidence.v2' and answer['cwe_snapshot'] == snap
    assert answer['nvd'] == joined['nvd'] and answer['kev'] == joined['kev']
    resolutions = {}
    for claim, enriched in zip(joined['cwe_links'], answer['cwe_links'], strict=True):
        resolution = resolutions[claim['target']] = enriched['resolution']
        assert enriched == dict(claim, resolution=resolution)
    assert resolutions['CWE-20'] == dict(outcome='found', record=row)
    assert resolutions['CWE-22']['outcome'] == 'deprecated'
    assert resolutions['CWE-22']['record']['status'] == 'Deprecated'
    assert resolutions['CWE-79'] == dict(outcome='unknown', record=None)
    assert resolutions['CWE-8']['record']['kind'] == 'category' and 'CWE-999' not in resolutions
    later = parsed(db, *query, *chosen, '--cwe-snapshot-id', 'cwe.2')
    updated = {r['target']: r['resolution'] for r in later['cwe_links']}
    assert updated['CWE-8']['record']['kind'] == 'grouping' and updated['CWE-79']['outcome'] == 'found'
    assert updated['CWE-20']['record']['name'] == 'Revised' and answer['pin'] != later['pin']
    replay = ('--pin', answer['pin'])
    assert parsed(branch, *query, *chosen, '--cwe-snapshot-id', 'cwe.1')['cwe_links'] == answer['cwe_links']
    call(branch, *query, *replay, failure='')
    call(db, *query, *replay, '--cwe-snapshot-id', 'cwe.2', failure='')

    # The shared CVE string cannot join these editions directly. Only the
    # explicit references to the selected CWE record connect them at hop two.
    trace = ('datasets', 'trace', '--snapshot-id', 'first', '--snapshot-id', 'kev.1', '--snapshot-id', 'cwe.1',
             '--start-snapshot', 'first', '--id', joined['cve'], '--depth', '2')
    traced = parsed(db, *trace)
    assert [(e['depth'], e['via'], e['claim']['snapshot_id'], e['link_index'], e['target']['id'])
            for e in traced['edges']] == [
        (1, 'outgoing', 'first', 0, 'CWE-20'),
        (2, 'incoming', 'kev.1', 1, 'CWE-20'),
        (2, 'incoming', 'kev.1', 2, 'CWE-20'),
        (2, 'outgoing', 'cwe.1', 0, 'CWE-999'),
    ]
    first, kev1, kev2, parent = traced['edges']
    assert first['claim']['citation'] == joined['nvd']['matches'][1]['citation']
    assert kev1['claim']['citation'] == kev2['claim']['citation'] == joined['kev']['citation']
    assert all(e['target']['citation'] == row['citation'] for e in (first, kev1, kev2))
    assert parent['link'] == link and parent['source']['citation'] == row['citation']
    call(db, *trace, '--snapshot-id', 'cwe.2', failure='')

    backup, restored = root/'cwe-backup', root/'cwe-restored'
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    assert parsed(restored, *query, *replay) == answer
    with mcp_client(binary, restored, env) as request:
        def read(name, **kwargs):
            return request('tools/call', dict(name=name, arguments=kwargs))['result']['structuredContent']

        assert read('search_dataset', snapshot_id='cwe.1', relation='ChildOf', target='CWE-999') == matches
        assert read('trace_datasets', **traced['pin']) == traced
        assert read('diff_datasets', before_id='cwe.1', after_id='cwe.2') == diff
        assert read('lookup_cve', cve=joined['cve'], set_id=joined['nvd']['set_id'],
                    kev_snapshot_id='kev.1', cwe_snapshot_id='cwe.1') == answer
        for expected in (joined, answer, later):
            assert read('lookup_cve', cve=joined['cve'], pin=expected['pin']) == expected
        for bad in [dict(cwe_snapshot_id='cwe.2'), dict(data_dir=str(db))]:
            args = dict(cve=joined['cve'], pin=answer['pin'], **bad)
            reply = request('tools/call', dict(name='lookup_cve', arguments=args))
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before
    (restored/'originals-v1'/digest).write_bytes(old.replace(b'View objective', b'View corrupted'))
    call(restored, *query, *replay, failure='')
    assert parsed(restored, *query, '--pin', joined['pin']) == joined


def verify_nvd_helper(binary, root, env, parsed):
    """Exercise the real helper/binary contract, including reuse of a #64-style import."""
    db, files = root / 'nvd-helper', root / 'staged annual'
    files.mkdir()
    parsed(db, 'init')
    key = 'CVE-2024-888888'

    def stage(name, day, description):
        stamp = f'2026-02-{day}T12:00:00'
        row = dict(record(key, description), lastModified=stamp)
        raw = envelope([row], stamp)
        prefix = 'nvdcve-2.0-' + name
        (files / (prefix + '.json')).write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        (files / (prefix + '.meta')).write_text(
            f'lastModifiedDate:{stamp}-05:00\nsize:{len(raw)}\ngzSize:100\nzipSize:100\nsha256:{digest}\n',
            encoding='ascii')

    def run(*flags, failure=False):
        command = [sys.executable, Path(__file__).with_name('nvd-feed.py'), files, *flags,
                   '--binary', binary, '--data-dir', db]
        process = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=120)
        summary = json.loads(process.stdout)
        assert process.returncode == (1 if failure else 0) and summary['complete'] == (not failure), summary
        return summary

    stage('2024', '10', 'Annual')
    year = ('--year', '2024')
    assert run(*year)['imported'] == 1
    (files / 'nvdcve-2.0-2024.json').unlink()
    before = file_hashes(db)
    assert run(*year, '--check')['changed'] == 1 and before == file_hashes(db)
    baseline = run(*year, '--sync')
    assert baseline['created'] and baseline['reused'] == 1
    stage('modified', '11', 'Amended')
    staged = run('--modified', '--preview')
    assert staged['imported'] == 1 and staged['before'] == staged['after'] == baseline['after']
    assert staged['preview']['totals']['newer'] == 1
    updated = run('--modified', '--sync', '--review-id', staged['preview']['review_id'])
    assert updated['reused'] == 1 and updated['review_id'] == staged['preview']['review_id']
    assert updated['created'] and updated['after']['revision'] == 2
    stale = run('--modified', '--sync', '--review-id', staged['preview']['review_id'], failure=True)
    assert stale['before'] == stale['after'] == updated['after']
    retry = run('--modified', '--sync')
    assert not retry['created'] and retry['after'] == updated['after']
    assert run(*year, '--check')['rebase_required']
    review = run(*year, '--preview')
    assert review['before'] == review['after'] == updated['after'] and review['preview']['totals']['older'] == 1
    refreshed = run(*year, '--sync', '--rebase', '--review-id', review['preview']['review_id'])
    assert refreshed['after']['unreconciled'] == dict(older=1, missing=0, conflicting=0)
    old = parsed(db, 'datasets', 'lookup-nvd', key, '--set-id', updated['after']['set_id'])
    assert old['matches'][0]['record']['text'] == 'Amended'
