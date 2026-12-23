"""Rehearse offline CSF imports and pinned control mappings with synthetic data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, read, run


FIXTURES = ROOT / 'tests/csf'
CORE = FIXTURES / 'core-1.json'
UPDATED = FIXTURES / 'core-2.json'
CONTROLS = FIXTURES / 'controls.json'
MAPPING = FIXTURES / 'mapping.json'
CSV = FIXTURES / 'claims.csv'
PREPARE = ROOT / 'scripts/prepare-mapping.py'


def citation(raw, ident, item, start=0):
    # Each object occupies a compact line. Repeated party labels must cite
    # their own occurrence, even though they have identical bytes.
    encoded = json.dumps(item, ensure_ascii=False, separators=(',', ':')).encode()
    return dict(id=ident, offset=raw.index(encoded, start), bytes=len(encoded), sha256=hashlib.sha256(encoded).hexdigest())


def check_core(result, path):
    raw = path.read_bytes()
    payload = json.loads(raw)['response']['elements']
    snapshot = result['snapshot']
    assert snapshot['parser'] == 'tinybrain.csf.v1'
    assert snapshot['namespace'] == 'nist.csf' and snapshot['edition'] == '2.0'
    details = snapshot['csf']
    assert snapshot['filters'] == 'Active only' and details['withdrawn'] == 0
    assert details['functions'] == details['categories'] == details['implementation_examples'] == 1
    assert details['subcategories'] == details['party_links'] == 2 and details['projections'] == 6
    rows = {row['id']: row for row in result['records']}
    assert len(rows) == snapshot['count'] == 5
    links = {key: [] for key in rows}
    markers = iter(item for item in payload['elements'] if item['element_type'] == 'party')
    start = 0
    for rel in payload['relationships']:
        parent, child = rel['source_element_identifier'], rel['dest_element_identifier']
        edge = citation(raw, child, rel)
        if child == 'first':
            marker = citation(raw, child, next(markers), start)
            start = marker['offset'] + marker['bytes']
            links[parent].append(dict(relation='party', target=child, citation=edge, element_citation=marker))
        else:
            links[child].append(dict(relation='parent', target=parent, citation=edge))
    assert next(markers, None) is None
    for item in payload['elements']:
        if item['element_type'] == 'party':
            continue
        key = item['element_identifier']
        row = rows[key]
        assert row['kind'] == item['element_type']
        assert row['text'] == item['text'] and row['title'] == item['title']
        assert row['citation'] == citation(raw, key, item)
        assert row['links'] == sorted(links[key], key=lambda link: link['target'])
        assert row['status'] == 'active'
    return rows


def check_claims(result, claims, path, outcomes):
    raw = path.read_bytes()
    original = json.loads(raw)
    assert result['status'] == 'matched' and result['next_after'] is None
    assert result['mapping'] == claims['snapshot']
    assert result['mapping']['parser'] == 'tinybrain.mapping.v1'
    for side in ('from', 'to'):
        assert result['mapping']['mapping'][side] == original[side]
        assert all(result[side][key] == value for key, value in original[side].items())
    controls = CONTROLS.read_bytes()
    sources = {r['id']: dict(r, citation=citation(controls, r['id'], r)) for r in json.loads(controls)['records']}
    records = result['records']
    assert [r['claim'] for r in records] == claims['records']
    assert [r['status'] for r in records] == ['resolved', 'unresolved', 'unresolved']
    for row, item in zip(records, sorted(original['records'], key=lambda r: r['id']), strict=True):
        claim = row['claim']
        assert all(claim[key] == value for key, value in item.items())
        assert claim['citation'] == citation(raw, item['id'], item)
        assert row['source'] == sources.get(item['source'])
        assert row['target'] == outcomes.get(item['target'])


def check_csv(binary, notebook, work):
    output = work / 'prepared mapping.json'
    before = file_hashes(notebook)

    def prepare(source, dest, target='csf.1', *, reject=False):
        command = [sys.executable, PREPARE, source, dest, '--binary', binary, '--data-dir', notebook,
                   '--from-snapshot', 'controls.1', '--to-snapshot', target, '--namespace', 'demo.mapping',
                   '--edition', '1', '--license', 'MIT']
        result = subprocess.run(command, capture_output=True, timeout=120)
        if reject:
            assert result.returncode > 0 and not result.stdout
            assert b'Traceback' not in result.stderr and b'Sample reviewer' not in result.stderr
            return None
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    review = prepare(CSV, output)
    expected = json.loads(MAPPING.read_bytes())
    assert json.loads(output.read_bytes()) == expected
    assert review['format'] == 'tinybrain.prepare-mapping.v1' and review['count'] == 3
    assert review['csv_sha256'] == digest(CSV) and review['sha256'] == digest(output)
    assert all(review[key] == expected[key] for key in ('from', 'to'))
    prepare(CSV, output, 'csf.2', reject=True)
    assert digest(output) == review['sha256']
    prepare(CSV, notebook / 'draft.json', reject=True)
    invalid = work / 'invalid.json'
    prepare(CSV, invalid, 'mapping.1', reject=True)
    assert not invalid.exists()
    broken = work / 'invalid.csv'
    data = CSV.read_bytes()
    for bad in (data.replace(b'basis', b'other'), data.replace(b'm.1', b'm.2'),
                data.replace(b'analyst', b'implied'), data + b'bad,row\n'):
        broken.write_bytes(bad)
        prepare(broken, invalid, reject=True)
        assert not invalid.exists()
    assert file_hashes(notebook) == before
    return dict(csv_sha256=review['csv_sha256'], output_sha256=review['sha256'], count=review['count'],
                helper_sha256=digest(PREPARE), notebook_unchanged=True)


def exercise(binary, work):
    notebook = work / 'notebook'

    def cli(*args):
        return read(binary, '--data-dir', notebook, *args)

    def reject(*args):
        failed = subprocess.run([binary, '--data-dir', notebook, *args], capture_output=True, timeout=60)
        assert failed.returncode > 0 and not failed.stdout

    # Preserve all claim bytes and offsets so only the new pin affects the diff.
    revision = MAPPING.read_bytes().replace(b'"edition": "1"', b'"edition": "2"', 1)
    updated_mapping = work / 'mapping-2.json'
    updated_mapping.write_bytes(revision.replace(digest(CORE).encode(), digest(UPDATED).encode(), 1))
    inputs = {
        'csf.1': (CORE, 'import-csf', '--filters', 'Active only'),
        'csf.2': (UPDATED, 'import-csf', '--filters', 'Active only'),
        'controls.1': (CONTROLS, 'import'),
        'mapping.1': (MAPPING, 'import-mapping'),
        'mapping.2': (updated_mapping, 'import-mapping'),
    }
    commands, dry = {}, {}
    for key, (path, action, *flags) in inputs.items():
        commands[key] = ('datasets', action, key, '--source', 'Synthetic MIT fixture', '--file', path, *flags)
        dry[key] = cli(*commands[key], '--dry-run')
        assert dry[key]['dry_run'] and dry[key]['sha256'] == digest(path)
    assert not notebook.exists()
    cli('init')
    empty = file_hashes(notebook)
    reject(*commands['csf.1'], '--sha256', digest(UPDATED))
    broken = work / 'broken.json'
    broken.write_bytes(CORE.read_bytes().replace(
        b'"dest_element_identifier":"PR.AA"', b'"dest_element_identifier":"ID.AM"'))
    reject('datasets', 'import-csf', 'invalid', '--file', broken, '--source', 'Synthetic',
           '--filters', 'Active only', '--sha256', digest(broken))
    assert file_hashes(notebook) == empty

    catalog = {}
    for key, command in commands.items():
        publish = (*command, '--sha256', dry[key]['sha256'])
        receipt = cli(*publish)
        assert receipt['created'] and cli(*publish) == dict(receipt, created=False)
        snapshot = receipt['snapshot']
        assert snapshot['publisher_authenticated'] is False and snapshot['source'] == 'Synthetic MIT fixture'
        assert snapshot['sha256'] == dry[key]['sha256'] and snapshot['bytes'] == dry[key]['bytes']
        assert all(snapshot[k] == v for k, v in dry[key]['metadata'].items())
        assert cli('datasets', 'verify', key)['snapshot'] == snapshot
        catalog[key] = cli('datasets', 'search', key)
        assert catalog[key]['snapshot'] == snapshot and catalog[key]['next_after'] is None

    csv_review = check_csv(binary, notebook, work)
    before = check_core(catalog['csf.1'], CORE)
    after = check_core(catalog['csf.2'], UPDATED)
    assert before['PR.AA-02']['citation']['offset'] != after['PR.AA-02']['citation']['offset']
    diff = cli('datasets', 'diff', 'csf.1', 'csf.2')
    assert diff['counts'] == dict(added=0, removed=0, changed=1, unchanged=4)
    assert diff['changes'] == [dict(id='PR.AA-01', change='changed')]
    children = cli('datasets', 'search', 'csf.1', '--relation', 'parent', '--target', 'PR.AA')
    assert children['records'] == [before['PR.AA-01'], before['PR.AA-02']]
    outcomes = ('datasets', 'search', 'csf.1', '--kind', 'subcategory')
    active = cli(*outcomes, '--csf-status', 'active', '--limit', '1')
    assert active['records'] == children['records'][:1] and active['next_after']
    reject(*outcomes, '--after', active['next_after'])
    rest = cli(*outcomes, '--csf-status', 'active', '--after', active['next_after'])
    assert rest['records'] == children['records'][1:] and rest['next_after'] is None

    lookup = ('datasets', 'lookup-mapping', 'mapping.1', '--from-snapshot', 'controls.1', '--to-snapshot')
    query = (*lookup, 'csf.1')
    joined = cli(*query)
    check_claims(joined, catalog['mapping.1'], MAPPING, before)
    assert joined['from'] == catalog['controls.1']['snapshot'] and joined['to'] == catalog['csf.1']['snapshot']
    reject(*lookup, 'csf.2')  # Same namespace and edition, different bytes.
    updated = cli('datasets', 'lookup-mapping', 'mapping.2', '--from-snapshot', 'controls.1', '--to-snapshot', 'csf.2')
    check_claims(updated, catalog['mapping.2'], updated_mapping, after)
    assert updated['mapping']['edition'] == '2' and updated['to'] == catalog['csf.2']['snapshot']
    assert catalog['mapping.1']['records'] == catalog['mapping.2']['records']
    mapping_diff = cli('datasets', 'diff', 'mapping.1', 'mapping.2')
    assert mapping_diff['mapping_pins_changed'] is True
    assert mapping_diff['counts'] == dict(added=0, removed=0, changed=3, unchanged=0)
    missing = cli(*query, '--unresolved-only')
    assert missing['records'] == joined['records'][1:]
    # A plain link in the control catalog is not an attributed mapping claim.
    absent = cli(*query, '--source', 'AC.3', '--target', 'PR.AA-02')
    assert absent['status'] == 'unknown' and not absent['records'] and absent['next_after'] is None
    direct = cli(*query, '--source', 'AC.1', '--relation', 'supports', '--target', 'PR.AA-01')
    assert direct['records'] == joined['records'][:1]
    page = cli(*query, '--limit', '1')
    assert page['records'] == direct['records'] and page['next_after']
    reject(*query, '--after', page['next_after'], '--unresolved-only')
    tail = cli(*query, '--after', page['next_after'])
    assert tail['records'] == missing['records'] and tail['next_after'] is None

    backup, restored = work / 'backup', work / 'restored'
    receipt = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    for key, (path, *_) in inputs.items():
        assert run(binary, '--data-dir', restored, 'artifact', 'get', key) == path.read_bytes()
    files = file_hashes(restored)
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def ask(tool, **kwargs):
            reply = request('tools/call', dict(name=tool, arguments=kwargs))['result']
            assert not reply.get('isError'), reply
            return reply['structuredContent']

        assert ask('diff_datasets', before_id='csf.1', after_id='csf.2') == diff
        assert ask('search_dataset', snapshot_id='csf.1', relation='parent', target='PR.AA') == children
        filters = dict(snapshot_id='csf.1', kind='subcategory', csf_status='active')
        assert ask('search_dataset', **filters, limit=1) == active
        assert ask('search_dataset', **filters, after=active['next_after']) == rest
        assert ask('diff_datasets', before_id='mapping.1', after_id='mapping.2') == mapping_diff
        pins = dict(mapping_id='mapping.1', from_snapshot='controls.1', to_snapshot='csf.1')
        assert ask('lookup_mapping', **pins) == joined
        assert ask('lookup_mapping', **dict(pins, mapping_id='mapping.2', to_snapshot='csf.2')) == updated
        assert ask('lookup_mapping', **pins, unresolved_only=True) == missing
        assert ask('lookup_mapping', **pins, after=page['next_after']) == tail
        assert ask('lookup_mapping', **pins, source='AC.3', target='PR.AA-02') == absent
        wrong = dict(pins, to_snapshot='csf.2')
        assert request('tools/call', dict(name='lookup_mapping', arguments=wrong))['result']['isError']
    assert file_hashes(restored) == files

    return dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                csf_parser_sha256=digest(ROOT / 'src/datasets/csf.rs'),
                core_ids_sha256=digest(ROOT / 'src/datasets/csf-2.0-ids.txt'),
                citations_sha256=digest(ROOT / 'src/datasets/citations.rs'),
                query_sha256=digest(ROOT / 'src/datasets/query.rs'),
                mapping_sha256=digest(ROOT / 'src/datasets/mapping.rs'), synthetic=True, csv_review=csv_review,
                fixtures={path.name: digest(path) for path, *_ in inputs.values() if path.parent == FIXTURES},
                generated_mapping_sha256=digest(updated_mapping), mapping_diff=mapping_diff['counts'],
                mapping_pins_changed=mapping_diff['mapping_pins_changed'],
                core_citations=len(before) + len(after), mapping_citations=len(joined['records']) + len(updated['records']),
                projection_citations=12, party_citations=4,
                control_citations=len({r['source']['id'] for r in joined['records'] if r['source']}),
                diff=diff['counts'], unresolved=len(missing['records']), absent=absent['status'],
                pin_mismatch_rejected=True, restored_originals_match=True, restored_mcp_matches_cli=True)


def scale(binary, work):
    """Page through the maximum edition in the opposite order to the input."""
    notebook, path = work / 'notebook', work / 'scale.json'
    data = json.loads(MAPPING.read_bytes())
    present, absent = data['records'][1:]
    data['records'] = [dict(present if i % 2 == 0 else absent, id=f'r{i:05d}')
                       for i in range(10_000, -1, -1)]

    def command():
        path.write_bytes(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode())
        return [binary, '--data-dir', notebook, 'datasets', 'import-mapping', 'scale', '--file', path,
                '--source', 'Synthetic scale check', '--sha256', digest(path)]

    before = file_hashes(notebook)
    rejected = subprocess.run(command(), capture_output=True, timeout=60)
    assert rejected.returncode > 0 and b'more than 10000 mapping claims' in rejected.stderr
    assert file_hashes(notebook) == before
    data['records'].pop(0)
    assert read(*command())['snapshot']['count'] == 10_000
    raw = path.read_bytes()
    cursor = []
    for start in range(0, 10_000, 100):
        page = read(binary, '--data-dir', notebook, 'datasets', 'lookup-mapping', 'scale',
                    '--from-snapshot', 'controls.1', '--to-snapshot', 'csf.1', '--limit', '100', *cursor)
        assert page['status'] == 'matched'
        for i, row in zip(range(start, start + 100), page['records'], strict=True):
            claim = row['claim']
            assert claim['id'] == f'r{i:05d}' and row['source']['id'] == 'AC.1'
            cite = claim['citation']
            segment = raw[cite['offset']:cite['offset'] + cite['bytes']]
            assert json.loads(segment) == data['records'][-i-1]
            assert hashlib.sha256(segment).hexdigest() == cite['sha256']
            if i % 2:
                assert row['status'] == 'unresolved' and row['target'] is None
            else:
                assert row['status'] == 'resolved' and row['target']['id'] == 'PR.AA-01'
        assert (page['next_after'] is None) == (start == 9900)
        cursor = ['--after', page['next_after']]
    return dict(mapping_sha256=digest(path), pages=100, checked_citations=10_000,
                over_limit_rejected=True, resolved=5000, unresolved=5000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--scale', action='store_true', help='also check 10,000 synthetic claims and citations')
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-csf-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
        if args.scale:
            report['scale'] = scale(binary, work)
    if args.receipt:
        args.receipt.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print('Passed offline CSF comparison, pinned mappings, restored originals and MCP reads.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
