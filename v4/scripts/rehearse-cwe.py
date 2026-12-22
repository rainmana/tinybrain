"""Read-only comparison of local CWE XML, native pages, byte citations and optional CVE resolutions."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.parsers import expat

from mcp_test_client import VERSION, mcp_client


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def original(directory, snapshot):
    sha = snapshot['sha256']
    assert re.fullmatch('[0-9a-f]{64}', sha) and 0 < snapshot['bytes'] <= 32 * 1024 * 1024
    path = directory / 'originals-v1' / sha
    assert not path.parent.is_symlink() and not path.is_symlink() and path.is_file()
    with path.open('rb') as stream:
        data = stream.read(snapshot['bytes'] + 1)
    assert len(data) == snapshot['bytes'] and hashlib.sha256(data).hexdigest() == sha
    return data


def reference(directory, snapshot):
    """Use Expat's independent byte positions for the exact element, including both tags."""
    data = original(directory, snapshot)
    ns = snapshot['cwe']['xml_namespace']
    assert ns in ('http://cwe.mitre.org/cwe-7', 'http://cwe.mitre.org/cwe-8')
    fields = {'Weaknesses': ('Weakness', 'Description'), 'Categories': ('Category', 'Summary'),
              'Groupings': ('Grouping', 'Summary'), 'Views': ('View', 'Objective')}
    stack, text, rows, row = [], [], {}, {}
    parser = expat.ParserCreate('UTF-8', '|')

    def reject(*args):
        raise ValueError('unexpected DTD or external entity')

    def start(key, attrs):
        uri, _, local = key.partition('|')
        assert uri == ns or (uri == 'http://www.w3.org/1999/xhtml' and len(stack) >= 4)
        tag = local if uri == ns else None
        stack.append(tag)
        if len(stack) == 1:
            assert key == ns + '|Weakness_Catalog' and attrs['Name'] == 'CWE'
            assert attrs['Version'] == snapshot['edition'] and attrs['Date'] == snapshot['cwe']['date']
        if len(stack) == 3 and stack[1] in fields:
            assert tag == fields[stack[1]][0]
            row.update(id='CWE-' + attrs['ID'], kind=tag.lower(), name=attrs['Name'],
                       status=attrs['Status'], mapping_usage=None, links=[], offset=parser.CurrentByteIndex)
            row.update((a.lower(), attrs[a]) for a in ('Structure', 'Abstraction', 'Type') if a in attrs)
        if stack[-1] is None:
            chars(' ')
        if row and len(stack) == 5 and stack[3] in ('Related_Weaknesses', 'Relationships', 'Members'):
            link = dict(relation=attrs['Nature'] if tag == 'Related_Weakness' else tag, target='CWE-' + attrs['CWE_ID'],
                        view_id='CWE-' + attrs['View_ID'])
            for attr, prefix in [('Ordinal', ''), ('Chain_ID', 'CWE-')]:
                if attr in attrs:
                    link[attr.lower()] = prefix + attrs[attr]
            row['links'].append(link)

    def chars(value):
        if row and len(stack) >= 4 and (stack[3] == fields[stack[1]][1] or stack[3:] == ['Mapping_Notes', 'Usage']):
            text.append(value)

    def end(key):
        if stack[-1] is None:
            chars(' ')
        if row:
            if stack[3:] == [fields[stack[1]][1]] or stack[3:] == ['Mapping_Notes', 'Usage']:
                field = 'description' if len(stack) == 4 else 'mapping_usage'
                row[field] = ' '.join(''.join(text).split())
                text.clear()
            if len(stack) == 3:
                entry, offset = row['id'], row.pop('offset')
                assert entry not in rows and data[parser.CurrentByteIndex:parser.CurrentByteIndex+2] == b'</'
                raw = data[offset:data.index(b'>', parser.CurrentByteIndex) + 1]
                row['citation'] = dict(id=entry, offset=offset, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                rows[entry] = row.copy()
                row.clear()
        stack.pop()

    parser.StartDoctypeDeclHandler = parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, chars
    parser.Parse(data, True)
    assert len(rows) == snapshot['count'] > 0
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--cwe-snapshot-id', required=True)
    parser.add_argument('--before-id', help='optional earlier CWE edition for a full diff')
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--cve', help='also check one CVE resolution and both source pins')
    scope.add_argument('--all-kev', action='store_true', help='check every CVE in the chosen KEV edition')
    parser.add_argument('--kev-snapshot-id')
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=1,
                        help='concurrent read-only MCP processes for --all-kev (default 1)')
    opts = parser.parse_args()
    if opts.workers != 1 and not opts.all_kev:
        parser.error('--workers requires --all-kev')
    if opts.all_kev and not opts.kev_snapshot_id:
        parser.error('--all-kev requires --kev-snapshot-id')
    if opts.kev_snapshot_id and not (opts.cve or opts.all_kev):
        parser.error('--kev-snapshot-id requires --cve or --all-kev')
    binary, selected = opts.binary.absolute(), opts.cwe_snapshot_id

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
        assert snapshot['snapshot_id'] == key and snapshot['parser'] == 'tinybrain.cwe.v1'
        assert snapshot['namespace'] == 'mitre.cwe'
        return snapshot, reference(opts.data_dir, snapshot)

    snapshot, expected = edition(selected)
    rows, first = {}, None
    for number, page in enumerate(pages('search', selected), 1):
        first = first or page
        assert page['snapshot'] == snapshot and 0 < len(page['records']) <= 100
        for row in page['records']:
            key = row['id']
            assert key not in rows and all(row.get(k) == v for k, v in expected[key].items())
            rows[key] = row
    assert list(rows) == sorted(expected)
    kinds = Counter(row['kind'] for row in rows.values())
    statuses = Counter(row['status'] for row in rows.values())
    assert kinds == Counter(snapshot['cwe']['counts']) and statuses['Deprecated'] == snapshot['cwe']['deprecated']
    report = dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                  cwe_sha256=snapshot['sha256'], edition=snapshot['edition'], pages=number, records=len(rows),
                  kinds=kinds, statuses=statuses, checked_citations=len(rows),
                  relations=Counter(link['relation'] for row in rows.values() for link in row['links']))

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
        report.update(before_sha256=prior['sha256'], before_edition=prior['edition'], diff=page['counts'])

    keys = [opts.cve] if opts.cve else []
    if opts.all_kev:
        source = cli('verify', opts.kev_snapshot_id)['snapshot']
        assert source['parser'] == 'tinybrain.kev.v1'
        kev = json.loads(original(opts.data_dir, source))
        keys = sorted(r['cveID'] for r in kev['vulnerabilities'])
        assert len(set(keys)) == len(keys) == kev['count'] > 0
    if keys:
        selector = ['--kev-snapshot-id', opts.kev_snapshot_id] if opts.kev_snapshot_id else []
        args = ['lookup-cve', keys[0], *selector]
        plain, joined = cli(*args), cli(*args, '--cwe-snapshot-id', selected)
        if joined['nvd'].get('set_id'):
            state = cli('nvd-status', '--set-id', joined['nvd']['set_id'])
            report['nvd_sha256'] = [m['sha256'] for m in state['annual'] + state['modified']]
        if joined['kev']['snapshot']:
            report['kev_sha256'] = joined['kev']['snapshot']['sha256']
        if opts.all_kev:
            assert joined['kev']['snapshot']['sha256'] == source['sha256']

    def check_partition(index):
        pairs = {}
        batch = keys[index::opts.workers]
        with mcp_client(binary, opts.data_dir, dict(os.environ)) as request:
            def read(name, **args):
                result = request('tools/call', dict(name=name, arguments=args), timeout=120)
                return result['result']['structuredContent']

            assert read('search_dataset', snapshot_id=selected, limit=100) == first
            for i, key in enumerate(batch, 1):
                original_answer, enriched = (read('lookup_cve', cve=key, pin=r['pin']) for r in (plain, joined))
                if key == keys[0]:
                    assert original_answer == plain and enriched == joined
                assert original_answer['format'] == 'tinybrain.cve-evidence.v1' and 'cwe_snapshot' not in original_answer
                assert enriched['format'] == 'tinybrain.cve-evidence.v2' and enriched['cwe_snapshot'] == snapshot
                assert enriched['pin'] == joined['pin'] and original_answer['pin'] == plain['pin']
                assert all(enriched[k] == original_answer[k] for k in ('nvd', 'kev', 'engagement_id', 'cve'))
                assert enriched['cve'] == key
                pairs[key] = {}
                for claim, link in zip(original_answer['cwe_links'], enriched['cwe_links'], strict=True):
                    target = claim['target']
                    assert target not in pairs[key]
                    row = rows.get(target)
                    outcome = 'unknown' if row is None else 'deprecated' if row['status'] == 'Deprecated' else 'found'
                    assert link == dict(claim, resolution=dict(record=row, outcome=outcome))
                    pairs[key][target] = [outcome, row['citation']['sha256'] if row else None]
                if opts.all_kev and (i % 100 == 0 or i == len(batch)):
                    print(f'Reader {index + 1} checked {i} of {len(batch)} CVEs', file=sys.stderr, flush=True)
        return pairs

    with ThreadPoolExecutor(max_workers=opts.workers) as pool:
        parts = pool.map(check_partition, range(opts.workers))
        pairs = {k: claims for part in parts for k, claims in part.items()}
    if keys:
        assert set(pairs) == set(keys)
        outcomes, usage = Counter(), Counter()
        for claims in pairs.values():
            for target, (outcome, _) in claims.items():
                outcomes[outcome] += 1
                if target in rows:
                    usage[rows[target].get('mapping_usage', 'unspecified')] += 1
        encoded = json.dumps(pairs, sort_keys=True, separators=(',', ':')).encode()
        report.update(cves=len(keys), resolutions=outcomes, usage=usage,
                      referenced_ids=len({k for p in pairs.values() for k in p}),
                      resolutions_sha256=hashlib.sha256(encoded).hexdigest())
    print(json.dumps(dict(report, cli_mcp_first_page_equal=True, cve_pins_checked=2 if keys else 0), indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
