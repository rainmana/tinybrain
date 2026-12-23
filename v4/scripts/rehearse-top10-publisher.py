"""Check all OWASP Top 10:2025 category and CWE citations against two pinned local sources."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import runpy

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, file_hashes, package_workspace, read, run


COMMIT = '3a31f35346c3f4e90f350395124382fa53af2afe'
SOURCE = f'https://github.com/OWASP/Top10/tree/{COMMIT}/2025/docs/en'
PARSER = 'tinybrain.owasp-top10.v1'
CWE_XML = '80a5cc6afa1a8921a914cd7a36b46cdea8581f56ee634a948b20e9fa7ee84d8e'
CWE_READER = ROOT / 'scripts/rehearse-cwe.py'
FILES = {
    'A01_2025-Broken_Access_Control.md': 'd6ebc4e65422ff4fa32c310dec3c20ed6e804edfd2d06c7e5b8a802645f556ec',
    'A02_2025-Security_Misconfiguration.md': '0df66f6c3e23ee8234567b20de786bf579dac1561632dd532d64130bb2aa2d75',
    'A03_2025-Software_Supply_Chain_Failures.md': 'd4108c04991ef2f5ab1d8ef301b51cfeef0fea35c550665c3dcfba7aa346758e',
    'A04_2025-Cryptographic_Failures.md': '43d7da6637dc9d7ad7d9f7a017afc36123beb96c13d4e35d986f89bca341eaad',
    'A05_2025-Injection.md': 'd617676bd8d03ab656a481d97a3e8abd2a6241f22ea10326ad05120ba07494ec',
    'A06_2025-Insecure_Design.md': 'e2b2f572b43ed5a4a82d2b1207c067687c321ecc683893f6bd4c2d2d467e22e4',
    'A07_2025-Authentication_Failures.md': '9f98e0c8f055b0c87b67078ae9af4799a9f8caf0736a3fdcd66b1b092b1c60da',
    'A08_2025-Software_or_Data_Integrity_Failures.md': '3739748e2cb72c3935dbab9236ac5cb5061da39a1891362369af0c27102a26ca',
    'A09_2025-Security_Logging_and_Alerting_Failures.md': '87121126d307ea09dbf073b090609c861c9ded6dc654f73c5ea6436b9522e9c8',
    'A10_2025-Mishandling_of_Exceptional_Conditions.md': '1e05837530582feb3e96d84160cd2286d5ba93348fedca2d8f8fb35eecc27ac4',
}


def citation(key, offset, data):
    return dict(id=key, offset=offset, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def markdown(directory):
    """Construct the expected original and independently locate each explicit bullet by byte position."""
    bundle = bytearray(f'{PARSER} {COMMIT}\n'.encode())
    categories, pairs = {}, {}
    for index, (name, pin) in enumerate(FILES.items(), 1):
        path = directory / name
        assert path.is_file() and not path.is_symlink()
        with path.open('rb') as stream:
            raw = stream.read(4 * 1024**2 + 1)
        assert hashlib.sha256(raw).hexdigest() == pin, f'check pinned file {name}'
        bundle.extend(f'{len(raw)} {name}\n'.encode())
        offset = len(bundle)
        bundle.extend(raw)
        key = f'A{index:02}:2025'
        heading = raw.splitlines()[0].decode().split('![icon]')[0].split(maxsplit=2)
        assert heading[:2] == ['#', key]
        categories[key] = dict(id=key, text=heading[2].strip(), path='2025/docs/en/' + name,
                               citation=citation(key, offset, raw))
        before, listing = raw.split(b'## List of Mapped CWEs\n')
        score = re.search(rb'<tr>\s*<td>CWEs Mapped\s*</td>.*?</tr>\s*<tr>\s*<td>(\d+)\s*</td>', before, re.S)
        assert score
        pos = offset + len(raw) - len(listing)
        for line in listing.splitlines(keepends=True):
            bullet = line.rstrip(b'\r\n')
            if bullet:
                match = re.fullmatch(rb'\* \[(CWE-(\d+))\s+(.+)\]\(https://cwe\.mitre\.org/data/definitions/\2\.html\)', bullet)
                assert match
                target = match[1].decode()
                assert (key, target) not in pairs
                pairs[key, target] = dict(relation='maps_to_cwe', target=target, label=match[3].decode(),
                                          citation=citation(target, pos, bullet))
            pos += len(line)
        assert sum(cat == key for cat, _ in pairs) == int(score[1])
    assert len(pairs) == len({target for _, target in pairs}) == 249
    return bytes(bundle), categories, pairs


def check_lookup(cli, snapshot, cwe, categories, pairs, definitions):
    query = ('datasets', 'lookup-top10', 'top10', '--cwe-snapshot-id', 'cwe')
    cursor, order, pages = [], sorted(pairs), []
    for start in range(0, len(pairs), 100):
        page = cli(*query, '--limit', '100', *cursor)
        assert page['snapshot'] == snapshot and page['cwe_snapshot'] == cwe and page['status'] == 'matched'
        for (key, target), row in zip(order[start:start+100], page['records'], strict=True):
            assert row['category'] == categories[key] and row['link'] == pairs[key, target]
            expected = definitions.get(target)
            if expected is None:
                assert row['status'] == 'unresolved' and row['definition'] is None
            else:
                assert row['status'] == 'resolved'
                assert all(row['definition'].get(k) == v for k, v in expected.items())
                assert row['definition']['text'] == expected['name'] + '\n' + expected['description']
        assert bool(page['next_after']) == (start + 100 < len(pairs))
        cursor = ['--after', page['next_after']]
        pages.append(page)
    missing = {pair for pair in pairs if pair[1] not in definitions}
    unresolved = cli(*query, '--unresolved-only', '--limit', '100')
    assert unresolved['next_after'] is None
    assert unresolved['status'] == ('matched' if missing else 'unknown')
    assert {(row['category']['id'], row['link']['target']) for row in unresolved['records']} == missing

    # The label attached to CWE-447 matches MITRE's name for CWE-477. Never relabel or infer a second ID.
    link = pairs['A03:2025', 'CWE-447']
    assert link['label'] == definitions['CWE-477']['name'] != definitions['CWE-447']['name']
    absent = cli(*query, '--cwe', 'CWE-477')
    assert absent['status'] == 'unknown' and absent['records'] == [] and absent['next_after'] is None
    direct = cli(*query, '--cwe', 'CWE-1357')
    sample, = direct['records']
    assert direct['status'] == 'matched' and direct['next_after'] is None
    assert sample['status'] == 'resolved' and sample['definition']['id'] == 'CWE-1357'
    assert sample['category']['id'] == 'A03:2025' and sample['link'] == pairs['A03:2025', 'CWE-1357']
    return pages, absent, direct


def exercise(binary, directory, xml, work):
    book, backup, restored = work / 'live', work / 'backup', work / 'restored'
    assert xml.is_file() and not xml.is_symlink() and xml.stat().st_size <= 32 * 1024**2
    assert digest(xml) == CWE_XML, 'expected the pinned CWE 5.1 XML'
    bundle, categories, pairs = markdown(directory)
    pin = hashlib.sha256(bundle).hexdigest()

    def cli(*args):
        return read(binary, '--data-dir', book, *args)

    cli('init')
    command = ('datasets', 'import-top10', 'top10', '--directory', directory, '--commit', COMMIT,
               '--source', SOURCE, '--sha256', pin)
    receipt = cli(*command)
    assert receipt['created'] and cli(*command) == dict(receipt, created=False)
    snapshot = receipt['snapshot']
    assert snapshot['sha256'] == pin and snapshot['bytes'] == len(bundle) and snapshot['source'] == SOURCE
    assert snapshot['namespace'] == 'owasp.top10.en' and snapshot['edition'] == '2025'
    assert snapshot['parser'] == PARSER and snapshot['count'] == 10 and snapshot['publisher_authenticated'] is False
    details = snapshot['top10']
    assert details['commit'] == COMMIT and details['language'] == 'en'
    assert details['mappings'] == details['distinct_cwes'] == len(pairs)
    counts = Counter(k for k, _ in pairs)
    assert details['files'] == {k: dict(path=row['path'], citation=row['citation'], mappings=counts[k])
                                for k, row in categories.items()}
    assert cli('datasets', 'verify', 'top10')['snapshot'] == snapshot
    results = cli('datasets', 'search', 'top10')
    assert results['snapshot'] == snapshot and results['next_after'] is None
    assert [row['id'] for row in results['records']] == list(categories)
    for row in results['records']:
        key = row['id']
        assert row['kind'] == 'category' and all(row[k] == v for k, v in categories[key].items())
        assert row['links'] == [link for (cat, _), link in pairs.items() if cat == key]

    cwe = cli('datasets', 'import-cwe', 'cwe', '--file', xml, '--source', 'MITRE CWE 5.1',
              '--sha256', CWE_XML)['snapshot']
    assert cwe['sha256'] == CWE_XML and cwe['edition'] == '5.1' and cwe['parser'] == 'tinybrain.cwe.v1'
    # Reuse the separate Expat reader for exact element spans, fields, mapping usage and relationships.
    definitions = runpy.run_path(str(CWE_READER))['reference'](book, cwe)
    pages, absent, direct = check_lookup(cli, snapshot, cwe, categories, pairs, definitions)
    receipt = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    assert run(binary, '--data-dir', restored, 'artifact', 'get', 'top10') == bundle
    assert hashlib.sha256(run(binary, '--data-dir', restored, 'artifact', 'get', 'cwe')).hexdigest() == CWE_XML
    files = file_hashes(restored)
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def lookup(**kwargs):
            args = dict(snapshot_id='top10', cwe_snapshot_id='cwe', **kwargs)
            return request('tools/call', dict(name='lookup_top10', arguments=args), timeout=120)['result']['structuredContent']

        cursor = {}
        for page in pages:
            assert lookup(limit=100, **cursor) == page
            cursor = dict(after=page['next_after'])
        assert lookup(cwe='CWE-477') == absent and lookup(cwe='CWE-1357') == direct
    assert file_hashes(restored) == files

    resolved = [definitions[t] for _, t in pairs if t in definitions]
    return dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                top10_parser_sha256=digest(ROOT / 'src/datasets/top10.rs'), cwe_reader_sha256=digest(CWE_READER),
                source=SOURCE, commit=COMMIT, files=FILES, bytes=len(bundle), sha256=pin, pages=len(pages),
                checked_categories=len(categories), checked_pairs=len(pairs), per_category=counts,
                cwe_sha256=CWE_XML, cwe_edition=cwe['edition'], checked_definitions=len(resolved),
                unresolved=len(pairs) - len(resolved), kinds=Counter(row['kind'] for row in resolved),
                statuses=Counter(row['status'] for row in resolved),
                mapping_usage=Counter(row.get('mapping_usage') or 'unspecified' for row in resolved),
                differing_labels=sum(link['label'] != definitions[t]['name']
                                     for (_, t), link in pairs.items() if t in definitions),
                cwe_477=absent['status'], cwe_1357=direct['records'][0]['status'],
                restored_originals_match=True, restored_mcp_matches_cli=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--directory', type=Path, required=True, help='Pinned 2025/docs/en directory')
    parser.add_argument('--cwe-xml', type=Path, required=True, help='Pinned uncompressed CWE 5.1 XML')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    with package_workspace('tinybrain-top10-publisher-') as work:
        result = exercise(args.binary.absolute(), args.directory, args.cwe_xml, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as out:
            json.dump(result, out, indent=2, sort_keys=True)
            out.write('\n')
    print('Verified all Top 10 category and CWE citations, XML definitions and restored MCP results.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
