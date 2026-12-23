"""Compare three pinned, local NIST CSF Reference Tool exports with TinyBrain offline."""
import argparse
from collections import Counter
import hashlib
import json
import os
import sys
from pathlib import Path

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, file_hashes, package_workspace, read, run


SOURCE = 'https://csrc.nist.gov/Projects/cybersecurity-framework/Filters#/csf/filters'
# The publisher generates compact JSON in the browser. No other filters or OLIRs selected.
EXPORTS = {
    'active': ('Active only', '4b36aa35df19197084b2d4e743de3cd4de08325820a6a9dbd6e45f494bc996c3'),
    'all': ('All', '05d501102c04929022b480f02cb71bae743a369d49987ef4263eb57f2ed91a2a'),
    'withdrawn': ('Withdrawn only', '6d51375b7334cb35e35c91c8002da8c430e0b8443782fed30b0f79b1d2cb2111'),
}


def index(raw, items):
    """Index each compact object from these exports, including repeated identifiers."""
    start, result = 0, {}
    for item in items:
        data = json.dumps(item, ensure_ascii=False, separators=(',', ':')).encode()
        offset = raw.index(data, start)
        start = offset + len(data)
        result[offset] = (item, dict(offset=offset, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
    return result


def consume(objects, cite, key):
    # No occurrence of a repeated party or withdrawal pointer may be counted twice.
    item, expected = objects.pop(cite['offset'])
    assert cite == dict(expected, id=key)
    return item


def check_row(row, key, ids, reasons, elements, projections):
    def element(cite, ident):
        item = consume(elements, cite, ident)
        assert item['element_identifier'] == ident
        return item

    def edge(cite, parent, child):
        rel = consume(projections, cite, child)
        assert rel['relationship_identifier'] == 'projection'
        assert (rel['source_element_identifier'], rel['dest_element_identifier']) == (parent, child)

    item = element(row['citation'], key)
    assert row['id'] == key and row['kind'] == item['element_type']
    assert row['text'] == item['text'] and row['title'] == item['title']
    if 'WR-' + key in reasons:
        reason = row['withdrawal']
        assert row['status'] == 'withdrawn' and reason['id'] == 'WR-' + key
        assert reason['text'] == element(reason['citation'], reason['id'])['text']
        edge(reason['projection'], key, reason['id'])
    else:
        assert row['status'] == 'active' and not row.get('withdrawal')
    for link in row['links']:
        dst = link['target']
        if link['relation'] == 'parent':
            edge(link['citation'], dst, key)
        elif link['relation'] == 'party':
            assert element(link['element_citation'], dst)['element_type'] == 'party'
            edge(link['citation'], key, dst)
        else:
            assert link['relation'] == 'withdrawal_reference' and link['target_present'] == (dst in ids)
            assert 'text' not in element(link['element_citation'], dst)
            edge(link['citation'], row['withdrawal']['id'], dst)


def check_export(cli, key, path):
    filters, pin = EXPORTS[key]
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pin, f'unexpected {key} export, check the filters and publisher revision'
    payload = json.loads(raw)['response']['elements']
    elements = index(raw, payload['elements'])
    projections = index(raw, payload['relationships'])
    ids = {i['element_identifier']: i['element_type'] for i in payload['elements']
           if 'text' in i and i['element_type'] not in ('party', 'withdraw_reason')}
    reasons = {i['element_identifier'] for i in payload['elements'] if i['element_type'] == 'withdraw_reason'}
    counts = Counter(ids.values())
    details = dict(functions=counts['function'], categories=counts['category'], subcategories=counts['subcategory'],
                   implementation_examples=counts['implementation_example'], withdrawn=len(reasons),
                   projections=len(projections), party_links=sum(i['element_type'] == 'party' for i in payload['elements']),
                   withdrawal_references=sum('text' not in i for i in payload['elements']),
                   missing_references=sum('text' not in i and i['element_identifier'] not in ids
                                          for i in payload['elements']))
    command = ('datasets', 'import-csf', key, '--file', path, '--source', SOURCE,
               '--filters', filters, '--sha256', pin)
    receipt = cli(*command)
    assert receipt['created'] and cli(*command) == dict(receipt, created=False)
    snapshot = receipt['snapshot']
    assert cli('datasets', 'verify', key)['snapshot'] == snapshot
    assert snapshot['sha256'] == pin and snapshot['bytes'] == len(raw)
    assert snapshot['parser'] == 'tinybrain.csf.v1' and snapshot['source'] == SOURCE
    assert snapshot['namespace'] == 'nist.csf' and snapshot['edition'] == '2.0'
    assert snapshot['filters'] == filters and snapshot['publisher_authenticated'] is False
    assert snapshot['csf'] == dict(details, document=payload['documents'][0])
    assert snapshot['count'] == len(ids)
    order, cursor = sorted(ids), []
    for start in range(0, len(order), 100):
        page = cli('datasets', 'search', key, '--limit', '100', *cursor)
        assert page['snapshot'] == snapshot
        for row, ident in zip(page['records'], order[start:start+100], strict=True):
            check_row(row, ident, ids, reasons, elements, projections)
        assert bool(page['next_after']) == (start + 100 < len(order))
        cursor = ['--after', page['next_after']]
    assert not elements and not projections, 'some original objects were not cited'
    return set(ids), dict(sha256=pin, filters=filters, bytes=len(raw), counts=details, checked_rows=len(ids),
                          checked_elements=len(payload['elements']), checked_projections=len(payload['relationships']))


def asvs_pair(cli, binary, book, work, csv, active):
    """An analyst can request that two real records be read together without claiming equivalence."""
    catalog, claims, mapping = (work / name for name in ['asvs.json', 'review.csv', 'review.json'])
    scripts = ROOT / 'scripts'
    conversion = read(sys.executable, scripts / 'convert-asvs.py', csv, catalog)
    assert conversion['records'] == 442 and conversion['source_sha256'] == digest(csv)
    assert digest(catalog) == conversion['catalog_sha256'] == 'adf215fcd83afa8de3d08f54d8e12b589a78d54c400d004cf1a338c237b18772'
    cli('artifact', 'put', 'asvs-original', '--file', csv, '--source', 'OWASP ASVS 5.0.0 English CSV',
        '--sha256', digest(csv))
    cli('datasets', 'import', 'asvs', '--file', catalog, '--source', 'Converted from asvs-original',
        '--sha256', digest(catalog))
    claims.write_bytes(b'id,source,relation,target,attribution,basis,effective_from,text\n'
                       b'test.1,V8.1.1,review_with,PR.AA-05,Synthetic example,analyst,2026-01-01T00:00:00Z,'
                       b'"Review these two passages together, without assuming coverage."\n')
    review = read(sys.executable, scripts / 'prepare-mapping.py', claims, mapping, '--binary', binary,
                  '--data-dir', book, '--namespace', 'demo.review', '--edition', '1', '--license', 'MIT',
                  '--from-snapshot', 'asvs', '--to-snapshot', 'active')
    assert review['from']['sha256'] == digest(catalog) and review['to']['sha256'] == digest(active)
    assert review['csv_sha256'] == digest(claims) and review['sha256'] == digest(mapping)
    cli('artifact', 'put', 'review-csv', '--file', claims, '--source', 'Synthetic analyst selection',
        '--sha256', review['csv_sha256'])
    cli('datasets', 'import-mapping', 'pair', '--file', mapping, '--source', 'Converted from review-csv',
        '--sha256', review['sha256'])
    query = ('datasets', 'lookup-mapping', 'pair', '--from-snapshot', 'asvs', '--to-snapshot', 'active')
    answer = cli(*query)
    assert answer['status'] == 'matched' and answer['next_after'] is None
    row, = answer['records']
    assert row['status'] == 'resolved' and row['claim']['basis'] == 'analyst'
    for side, path, field, key in [('source', catalog, 'id', 'V8.1.1'), ('target', active, 'element_identifier', 'PR.AA-05'),
                                    ('claim', mapping, 'id', 'test.1')]:
        cite = row[side]['citation']
        data = path.read_bytes()[cite['offset']:cite['offset'] + cite['bytes']]
        assert hashlib.sha256(data).hexdigest() == cite['sha256']
        assert json.loads(data)[field] == row[side]['id'] == cite['id'] == key
    assert cli(*query, '--source', 'V8.1.2')['status'] == 'unknown'
    originals = {'asvs-original': csv, 'asvs': catalog, 'review-csv': claims, 'pair': mapping}
    info = dict(**conversion, synthetic_analyst_claim=True, mapping_sha256=review['sha256'],
                csv_sha256=review['csv_sha256'], checked_citations=3, absent='unknown',
                converter_sha256=digest(scripts / 'convert-asvs.py'), helper_sha256=digest(scripts / 'prepare-mapping.py'))
    return originals, answer, info


def exercise(binary, paths, work, asvs_csv):
    book, backup, restored = work / 'live', work / 'backup', work / 'restored'

    def cli(*args):
        return read(binary, '--data-dir', book, *args)

    cli('init')
    exports, rows = {}, {}
    for key, path in paths.items():
        rows[key], exports[key] = check_export(cli, key, path)

    added = sorted(rows['all'] - rows['active'])
    assert len(added) == 91 and set(added) <= rows['withdrawn']
    retired = cli('datasets', 'search', 'all', '--csf-status', 'withdrawn', '--limit', '100')
    assert [row['id'] for row in retired['records']] == added and retired['next_after'] is None
    diff = cli('datasets', 'diff', 'active', 'all', '--limit', '100')
    assert diff['counts'] == dict(added=91, removed=0, changed=0, unchanged=497)
    assert diff['changes'] == [dict(id=key, change='added') for key in added] and diff['next_after'] is None
    limited = cli('datasets', 'diff', 'all', 'withdrawn')['counts']
    # The filtered file omits all 134 withdrawal references attached to 86 records.
    assert limited == dict(added=0, removed=483, changed=86, unchanged=19)
    cases = [('active', 'PR.AA-01'), ('all', 'ID.AM-06'), ('withdrawn', 'ID.AM-06')]
    samples = [cli('datasets', 'search', key, '--id', ident) for key, ident in cases]
    extra, pair, asvs = {}, None, None
    if asvs_csv:
        extra, pair, asvs = asvs_pair(cli, binary, book, work, asvs_csv, paths['active'])
    receipt = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    for key, path in (paths | extra).items():
        assert run(binary, '--data-dir', restored, 'artifact', 'get', key) == path.read_bytes()
    files = file_hashes(restored)
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def ask(tool, **kwargs):
            return request('tools/call', dict(name=tool, arguments=kwargs))['result']['structuredContent']

        for (key, ident), sample in zip(cases, samples, strict=True):
            assert [row['id'] for row in sample['records']] == [ident]
            assert ask('search_dataset', snapshot_id=key, id=ident) == sample
        assert ask('diff_datasets', before_id='active', after_id='all', limit=100) == diff
        if pair:
            assert ask('lookup_mapping', mapping_id='pair', from_snapshot='asvs', to_snapshot='active') == pair
    assert file_hashes(restored) == files
    return dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                csf_parser_sha256=digest(ROOT / 'src/datasets/csf.rs'), source=SOURCE,
                core_ids_sha256=digest(ROOT / 'src/datasets/csf-2.0-ids.txt'),
                asvs=asvs, document='CSF_2_0_0', exports=exports, active_to_all=diff['counts'], all_to_withdrawn=limited,
                restored_originals_match=True, restored_mcp_matches_cli=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    for name in EXPORTS:
        parser.add_argument('--' + name, type=Path, required=True, help='Pinned NIST export')
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--asvs-csv', type=Path, help='Also pair a pinned OWASP ASVS 5.0.0 record with a Core outcome')
    args = parser.parse_args()
    paths = {name: getattr(args, name) for name in EXPORTS}
    with package_workspace('tinybrain-csf-publisher-') as work:
        result = exercise(args.binary.absolute(), paths, work, args.asvs_csv)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as out:
            json.dump(result, out, indent=2, sort_keys=True)
            out.write('\n')
    print('Verified CSF publisher exports, citations, status filters, diffs and restored MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
