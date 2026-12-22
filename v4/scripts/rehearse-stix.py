"""Check an imported MITRE ATT&CK STIX 2.1 edition with one version per ID, offline and read-only."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from mcp_test_client import VERSION, mcp_client


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def original(directory, snapshot):
    sha = snapshot['sha256']
    assert re.fullmatch('[0-9a-f]{64}', sha) and 0 < snapshot['bytes'] <= 64 * 1024 * 1024
    path = directory / 'originals-v1' / sha
    assert not path.parent.is_symlink() and not path.is_symlink() and path.is_file()
    with path.open('rb') as stream:
        data = stream.read(snapshot['bytes'] + 1)
    assert len(data) == snapshot['bytes'] and hashlib.sha256(data).hexdigest() == sha
    return data


def references(value):
    """Include repeated occurrences and references nested inside extensions."""
    if isinstance(value, list):
        for item in value:
            yield from references(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key.endswith('_ref'):
                yield key, item
            elif key.endswith('_refs'):
                for target in item:
                    yield key, target
            else:
                yield from references(item)


def reference(data, snapshot):
    """Derive UTF-8 offsets from JSONDecoder character boundaries, encoding each object once."""
    def unique(items):
        fields = dict(items)
        assert len(items) == len(fields)
        return fields

    text = data.decode('utf-8')
    decode = json.JSONDecoder(object_pairs_hook=unique).raw_decode
    space = re.compile(r'[ \r\n\t]*').match
    fields, rows = {}, {}
    pos = space(text).end()
    assert text[pos] == '{'
    while True:
        key, pos = decode(text, space(text, pos + 1).end())
        pos = space(text, pos).end()
        assert text[pos] == ':' and key not in fields
        pos = space(text, pos + 1).end()
        if key != 'objects':
            fields[key], pos = decode(text, pos)
        else:
            fields[key] = True
            assert text[pos] == '['
            offset = len(text[:pos].encode())
            while True:
                start = space(text, pos + 1).end()
                offset += start - pos  # A delimiter and JSON whitespace are ASCII.
                obj, end = decode(text, start)
                raw = text[start:end].encode()
                assert data[offset:offset + len(raw)] == raw
                ident = obj['id']
                assert ident not in rows and obj['spec_version'] == '2.1'
                obj['citation'] = dict(id=ident, offset=offset, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                rows[ident] = obj
                pos = space(text, end).end()
                offset += len(raw) + pos - end
                if text[pos] == ']':
                    pos += 1
                    break
                assert text[pos] == ','
        pos = space(text, pos).end()
        if text[pos] == '}':
            break
        assert text[pos] == ','
    meta = snapshot['stix']
    assert space(text, pos + 1).end() == len(text)
    assert fields['type'] == 'bundle' and fields['id'] == meta['bundle_id']
    assert len(rows) == snapshot['count'] == meta['objects'] > 0
    collection, = [obj for obj in rows.values() if obj['type'] == 'x-mitre-collection']
    assert collection['x_mitre_version'] == snapshot['edition']
    for member in collection['x_mitre_contents']:
        assert rows[member['object_ref']]['modified'] == member['object_modified']
    present = Counter(target in rows for _, target in references(list(rows.values())))
    assert meta['references'] == present.total() and meta['unresolved_references'] == present[False]
    assert meta['revoked'] == sum(o.get('revoked', False) for o in rows.values())
    assert meta['deprecated'] == sum(o.get('x_mitre_deprecated', False) for o in rows.values())
    return rows


def check(row, obj, rows):
    assert row['kind'] == obj['type'] and row['citation'] == obj['citation']
    for key in ('name', 'modified', 'source_ref', 'target_ref', 'relationship_type'):
        assert row.get(key) == obj.get(key)
    for key in ('object_marking_refs', 'granular_markings'):
        assert row.get(key, []) == obj.get(key, [])
    for key in ('revoked', 'x_mitre_deprecated'):
        assert row[key] is obj.get(key, False)
    assert row.get('external_references', []) == [
        {k: ref[k] for k in ('source_name', 'external_id') if k in ref}
        for ref in obj.get('external_references', [])]
    # Collection membership is verified separately. The two endpoints of a
    # relationship form one typed link, distinct from ordinary reference links.
    expected = Counter((key, target, target in rows) for key, target in references(obj)
                       if key not in ('object_ref', 'source_ref', 'target_ref'))
    assert expected == Counter((l['relation'], l['target'], l['target_present'])
                               for l in row['links'] if 'source' not in l)
    typed = [link for link in row['links'] if 'source' in link]
    if obj['type'] == 'relationship':
        source, target = obj['source_ref'], obj['target_ref']
        relation, = typed
        assert relation['relation'] == obj['relationship_type']
        assert relation['source'] == source and relation['target'] == target
        assert relation['source_present'] is (source in rows) and relation['target_present'] is (target in rows)
    else:
        assert not typed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--snapshot-id', required=True)
    parser.add_argument('--before-id', help='earlier edition of the same ATT&CK domain to compare')
    opts = parser.parse_args()
    binary, selected = opts.binary.absolute(), opts.snapshot_id

    def cli(*cmd):
        return json.loads(subprocess.check_output([binary, '--data-dir', opts.data_dir, 'datasets', *cmd],
                                                  stdin=subprocess.DEVNULL))

    def pages(*args):
        cursor = []
        while True:
            page = cli(*args, '--limit', '100', *cursor)
            yield page
            if page['next_after'] is None:
                return
            assert len(page['changes' if args[0] == 'diff' else 'records']) == 100
            cursor = ['--after', page['next_after']]

    def edition(key):
        snapshot = cli('verify', key)['snapshot']
        assert snapshot['snapshot_id'] == key and snapshot['parser'] == 'tinybrain.stix.v1'
        return snapshot, reference(original(opts.data_dir, snapshot), snapshot)

    snapshot, rows = edition(selected)
    meta = snapshot['stix']
    ids, seen, first = sorted(rows), 0, None
    for number, page in enumerate(pages('search', selected), 1):
        first = first or page
        assert page['snapshot'] == snapshot and 0 < len(page['records']) <= 100
        for row in page['records']:
            assert row['id'] == ids[seen]
            check(row, rows[row['id']], rows)
            seen += 1
        if number % 25 == 0:
            print(f'Checked {seen} of {len(ids)} STIX objects', file=sys.stderr, flush=True)
    assert seen == len(ids)
    missing = [key for key in ids if any(target not in rows for _, target in references(rows[key]))]
    unresolved = list(pages('search', selected, '--unresolved-only'))
    assert [r['id'] for page in unresolved for r in page['records']] == missing

    external = [(key, ref['external_id']) for key, obj in rows.items()
                for ref in obj.get('external_references', []) if 'external_id' in ref]
    sample = next(value for key, value in external if rows[key]['type'] == 'attack-pattern')
    filtered = cli('search', selected, '--external-id', sample, '--limit', '100')
    assert filtered['snapshot'] == snapshot and filtered['next_after'] is None
    assert [row['id'] for row in filtered['records']] == sorted({k for k, value in external if value == sample})
    with mcp_client(binary, opts.data_dir, dict(os.environ)) as request:
        def search(**filters):
            args = dict(snapshot_id=selected, limit=100, **filters)
            result = request('tools/call', dict(name='search_dataset', arguments=args), timeout=120)
            return result['result']['structuredContent']

        assert search() == first and search(external_id=sample) == filtered
        assert search(unresolved_only=True) == unresolved[0]

    citations = [(k, c['offset'], c['bytes'], c['sha256']) for k in ids for c in [rows[k]['citation']]]
    encoded = json.dumps(citations, separators=(',', ':')).encode()
    relations = Counter(o['relationship_type'] for o in rows.values() if o['type'] == 'relationship')
    report = dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                  stix_sha256=snapshot['sha256'], edition=snapshot['edition'], pages=number, records=seen,
                  checked_citations=seen, citations_sha256=hashlib.sha256(encoded).hexdigest(),
                  kinds=Counter(o['type'] for o in rows.values()), revoked=meta['revoked'], deprecated=meta['deprecated'],
                  marked=sum(bool(o.get('object_marking_refs')) for o in rows.values()), external_ids=len(external),
                  records_with_unresolved_links=len(missing), references=meta['references'],
                  unresolved_references=meta['unresolved_references'],
                  relationships=relations.total(), relations=relations,
                  cli_mcp_first_page_equal=True, external_id_checked=True)

    if opts.before_id:
        prior, old = edition(opts.before_id)
        changes = {k: 'removed' for k in old.keys() - rows.keys()}
        changes.update({k: 'added' for k in rows.keys() - old.keys()})
        common = rows.keys() & old.keys()
        changes.update({k: 'changed' for k in common if old[k]['citation']['sha256'] != rows[k]['citation']['sha256']})
        counts = Counter(changes.values())
        counts['unchanged'] = len(common) - counts['changed']
        actual = []
        for page in pages('diff', opts.before_id, selected):
            assert page['before'] == prior and page['after'] == snapshot and Counter(page['counts']) == counts
            actual.extend(page['changes'])
            assert len(actual) <= len(changes)
        assert actual == [dict(id=k, change=changes[k]) for k in sorted(changes)]
        report.update(before_sha256=prior['sha256'], before_edition=prior['edition'], diff=page['counts'],
                      before_references=prior['stix']['references'],
                      before_unresolved_references=prior['stix']['unresolved_references'])
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
