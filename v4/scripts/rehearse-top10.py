"""Verify offline OWASP Top 10 imports and CWE lookups using fictional Markdown and XML."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, read, run


PARSER = 'tinybrain.owasp-top10.v1'
FILES = [
    'A01_2025-Broken_Access_Control.md',
    'A02_2025-Security_Misconfiguration.md',
    'A03_2025-Software_Supply_Chain_Failures.md',
    'A04_2025-Cryptographic_Failures.md',
    'A05_2025-Injection.md',
    'A06_2025-Insecure_Design.md',
    'A07_2025-Authentication_Failures.md',
    'A08_2025-Software_or_Data_Integrity_Failures.md',
    'A09_2025-Security_Logging_and_Alerting_Failures.md',
    'A10_2025-Mishandling_of_Exceptional_Conditions.md',
]
SOURCE = 'Synthetic review'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def citation(key, raw, offset):
    return dict(id=key, offset=offset, bytes=len(raw), sha256=sha(raw))


def edition(directory, commit, revised=False):
    """Build the expected byte stream and citations independently of the CLI."""
    directory.mkdir()
    bundle = f'{PARSER} {commit}\n'.encode()
    rows = []
    for i, name in enumerate(FILES, 1):
        key = f'A{i:02}:2025'
        title = f'Café review {i}'
        eol = '\r\n' if i % 2 else '\n'
        space = '  ' if i == 1 else ' '
        separator = '\t' if i == 10 else ' '

        def bullet(n):
            return f'* [CWE-{n}{separator}Sample {n}](https://cwe.mitre.org/data/definitions/{n}.html)'

        # A link in the references section alone must never create a mapping.
        numbers = [20, 77 if revised else 99] if i == 1 else [18 + i]
        lines = [f'#{space}{key} {title} ![icon](../assets/sample.png)', '', '## Score table.', '',
                 f'<table><tr><td>CWEs Mapped</td></tr><tr><td>{len(numbers)}</td></tr></table>', '',
                 '## References.', bullet(77), '', '## List of Mapped CWEs', '']
        if revised and i == 1:
            lines.insert(1, 'Revised edition.')
        raw = eol.join(lines + [bullet(n) for n in numbers]).encode()
        if i != 10:
            raw += eol.encode()
        (directory / name).write_bytes(raw)
        bundle += f'{len(raw)} {name}\n'.encode()
        row = dict(id=key, kind='category', text=title, path=f'2025/docs/en/{name}',
                   citation=citation(key, raw, len(bundle)), links=[])
        for n in numbers:
            link = bullet(n).encode()
            target = f'CWE-{n}'
            row['links'].append(dict(relation='maps_to_cwe', target=target, label=f'Sample {n}',
                                     citation=citation(target, link, len(bundle) + raw.rindex(link))))
        rows.append(row)
        bundle += raw
    return bundle, rows


def definitions(path):
    entries = {f'CWE-{n}': (f'<Weakness ID="{n}" Name="Local {n}" Status="Draft" '
                            'Abstraction="Base" Structure="Simple">'
                            f'<Description>Definition {n}</Description></Weakness>').encode()
               for n in [*range(20, 29), 77]}
    raw = (b'<Weakness_Catalog xmlns="http://cwe.mitre.org/cwe-8" Name="CWE" Version="5.1" '
           b'Date="2026-12-16"><Weaknesses>' + b''.join(entries.values()) +
           b'</Weaknesses></Weakness_Catalog>')
    path.write_bytes(raw)
    return {key: citation(key, entry, raw.index(entry)) for key, entry in entries.items()}


def analyst_mapping(binary, book, work, cli, reject, target):
    controls = ROOT / 'tests/csf/controls.json'
    cli('datasets', 'import', 'controls', '--source', SOURCE, '--file', controls, '--sha256', digest(controls))
    source, mapping = work / 'review.csv', work / 'review.json'
    source.write_bytes(b'id,source,relation,target,attribution,basis,effective_from,text\n'
                       b'claim.1,AC.1,review_with,A01:2025,Demo,analyst,2026-01-01T00:00:00Z,Review together.\n')
    receipt = read(sys.executable, ROOT / 'scripts/prepare-mapping.py', source, mapping, '--binary', binary,
                   '--data-dir', book, '--from-snapshot', 'controls', '--to-snapshot', 'top.1',
                   '--namespace', 'demo.review', '--edition', '1', '--license', 'MIT')
    assert receipt['sha256'] == digest(mapping) and receipt['csv_sha256'] == digest(source)
    cli('datasets', 'import-mapping', 'review', '--source', SOURCE, '--file', mapping, '--sha256', receipt['sha256'])
    args = ('datasets', 'lookup-mapping', 'review', '--from-snapshot', 'controls', '--to-snapshot')
    result = cli(*args, 'top.1')
    row, = result['records']
    assert row['source']['id'] == 'AC.1' and row['target'] == target
    assert row['status'] == 'resolved' and row['claim']['basis'] == 'analyst'
    reject(*args, 'top.2')
    return result


def exercise(binary, work):
    book, directory, xml = work / 'book', work / 'first edition', work / 'sample.xml'
    commit = 'a' * 40
    original, rows = edition(directory, commit)
    updated, later = edition(work / 'revision', 'b' * 40, revised=True)
    expected_definitions = definitions(xml)

    def cli(*args):
        return read(binary, '--data-dir', book, *args)

    def reject(*args):
        result = subprocess.run([binary, '--data-dir', book, *args], capture_output=True, timeout=60)
        assert result.returncode > 0 and not result.stdout

    first = ('datasets', 'import-top10', 'top.1', '--source', SOURCE, '--directory', directory, '--commit', commit)
    final = directory / FILES[-1]
    moved = final.rename(work / 'missing.md')
    reject(*first, '--dry-run')
    moved.rename(final)
    dry = cli(*first, '--dry-run')
    assert dry['dry_run'] and dry['parser'] == PARSER and dry['sha256'] == sha(original)
    assert dry['bytes'] == len(original) and not book.exists()
    cli('init')
    empty = file_hashes(book)
    reject(*first, '--sha256', sha(updated))
    bundle = work / 'edition.bundle'
    second = ('datasets', 'import-top10', 'top.2', '--source', SOURCE, '--file', bundle)
    # The frame length is correct, but a whole bullet is missing from the list.
    full = (directory / FILES[0]).read_bytes()
    short = full.rsplit(b'* [CWE-99', 1)[0]
    truncated = original.replace(f'{len(full)} {FILES[0]}\n'.encode() + full,
                                 f'{len(short)} {FILES[0]}\n'.encode() + short)
    assert truncated != original
    for bad in (truncated, original[:-1], original + b'!', original.replace(b'/99.html', b'/98.html')):
        bundle.write_bytes(bad)
        reject(*second, '--sha256', sha(bad))
    assert file_hashes(book) == empty

    publish = (*first, '--sha256', dry['sha256'])
    receipt = cli(*publish)
    assert receipt['created'] and cli(*publish) == dict(receipt, created=False)
    snap = receipt['snapshot']
    assert snap['sha256'] == sha(original) and snap['source'] == SOURCE and not snap['publisher_authenticated']
    assert snap['namespace'] == 'owasp.top10.en' and snap['edition'] == '2025' and snap['count'] == 10
    assert all(snap[k] == v for k, v in dry['metadata'].items())
    details = snap['top10']
    assert details['commit'] == commit and details['language'] == 'en'
    assert details['mappings'] == 11 and details['distinct_cwes'] == 10
    assert cli('datasets', 'verify', 'top.1')['snapshot'] == snap
    assert run(binary, '--data-dir', book, 'artifact', 'get', 'top.1') == original

    # Import a second bundle with one changed category. Later offsets move.
    bundle.write_bytes(updated)
    assert cli(*second, '--sha256', sha(updated))['created']
    assert cli('datasets', 'search', 'top.1')['records'] == rows
    assert cli('datasets', 'search', 'top.2')['records'] == later
    assert rows[1]['citation']['offset'] != later[1]['citation']['offset']
    diff = cli('datasets', 'diff', 'top.1', 'top.2')
    assert diff['counts'] == dict(added=0, removed=0, changed=1, unchanged=9)
    assert diff['changes'] == [dict(id='A01:2025', change='changed')]
    reverse = cli('datasets', 'search', 'top.1', '--relation', 'maps_to_cwe', '--target', 'CWE-20')
    assert reverse['records'] == rows[:2]
    assert not cli('datasets', 'search', 'top.1', '--target', 'CWE-77')['records']

    cwe = cli('datasets', 'import-cwe', 'xml', '--file', xml, '--source', SOURCE, '--sha256', digest(xml))
    definitions_by_id = {r['id']: r for r in cli('datasets', 'search', 'xml')['records']}
    assert {k: v['citation'] for k, v in definitions_by_id.items()} == expected_definitions
    lookup = ('datasets', 'lookup-top10', 'top.1', '--cwe-snapshot-id')
    reject(*lookup, 'top.2')
    reject('datasets', 'lookup-top10', 'xml', '--cwe-snapshot-id', 'xml')
    query = (*lookup, 'xml')
    joined = cli(*query)
    assert joined['snapshot'] == snap and joined['cwe_snapshot'] == cwe['snapshot']
    assert joined['status'] == 'matched' and joined['next_after'] is None
    expected = []
    for row in rows:
        category = {key: row[key] for key in ('id', 'text', 'path', 'citation')}
        for link in row['links']:
            entry = definitions_by_id.get(link['target'])
            expected.append(dict(category=category, link=link, definition=entry,
                                 status='resolved' if entry else 'unresolved'))
    assert joined['records'] == expected
    missing = cli(*query, '--unresolved-only')
    assert missing['records'] == [expected[1]] and missing['status'] == 'matched'
    absent = cli(*query, '--cwe', 'CWE-77')
    assert absent['status'] == 'unknown' and absent['records'] == [] and absent['next_after'] is None
    direct = cli(*query, '--category', 'A01:2025', '--cwe', 'CWE-20')
    assert direct['records'] == expected[:1]
    page = cli(*query, '--limit', '1')
    assert page['records'] == expected[:1] and page['next_after']
    reject(*query, '--after', page['next_after'], '--unresolved-only')
    newer = ('datasets', 'lookup-top10', 'top.2', '--cwe-snapshot-id', 'xml')
    reject(*newer, '--after', page['next_after'])
    # Only the final section in the revision names the previously unlinked CWE.
    added, = cli(*newer, '--cwe', 'CWE-77')['records']
    assert added['link'] == later[0]['links'][1] and added['definition'] == definitions_by_id['CWE-77']
    rest = cli(*query, '--after', page['next_after'])
    assert rest['records'] == expected[1:] and rest['next_after'] is None
    review = analyst_mapping(binary, book, work, cli, reject, rows[0])

    # The two publishers and the reviewer each supply distinct evidence.
    trace = cli('datasets', 'trace', '--snapshot-id', 'controls', '--snapshot-id', 'review',
                '--snapshot-id', 'top.1', '--snapshot-id', 'xml', '--start-snapshot', 'controls',
                '--id', 'AC.1', '--depth', '2', '--direction', 'outgoing')
    assertion, resolved, gap = trace['edges']
    assert assertion['claim']['citation'] == review['records'][0]['claim']['citation']
    assert assertion['target']['citation'] == resolved['claim']['citation'] == rows[0]['citation']
    assert [resolved['link'], gap['link']] == rows[0]['links']
    assert resolved['target']['citation'] == expected_definitions['CWE-20']
    assert gap['target'] == dict(id='CWE-99', snapshot_id='xml', present=False)

    backup, restored = work / 'backup', work / 'restored'
    saved = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == saved
    for key, data in [('top.1', original), ('top.2', updated), ('xml', xml.read_bytes())]:
        assert run(binary, '--data-dir', restored, 'artifact', 'get', key) == data
    files = file_hashes(restored)
    with mcp_client(binary, restored, dict(os.environ)) as request:
        def ask(tool, **kwargs):
            result = request('tools/call', dict(name=tool, arguments=kwargs))['result']
            assert not result.get('isError'), result
            return result['structuredContent']

        assert ask('trace_datasets', **trace['pin']) == trace
        assert ask('diff_datasets', before_id='top.1', after_id='top.2') == diff
        assert ask('search_dataset', snapshot_id='top.1', relation='maps_to_cwe', target='CWE-20') == reverse
        pins = dict(snapshot_id='top.1', cwe_snapshot_id='xml')
        assert ask('lookup_top10', **pins) == joined
        assert ask('lookup_top10', **pins, category='A01:2025', cwe='CWE-20') == direct
        assert ask('lookup_top10', **pins, unresolved_only=True) == missing
        assert ask('lookup_top10', **pins, cwe='CWE-77') == absent
        assert ask('lookup_top10', **pins, after=page['next_after']) == rest
        assert ask('lookup_mapping', mapping_id='review', from_snapshot='controls', to_snapshot='top.1') == review
    assert file_hashes(restored) == files

    return dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                top10_parser_sha256=digest(ROOT / 'src/datasets/top10.rs'), cwe_sha256=digest(xml),
                original_sha256=sha(original), revision_sha256=sha(updated), diff=diff['counts'],
                category_citations=len(rows) + len(later), mapping_citations=2 * len(expected),
                definition_citations=len(expected_definitions), resolved=len(expected) - len(missing['records']),
                unresolved=len(missing['records']), absent=absent['status'], rejected_inputs_preserved_files=True,
                analyst_mapping_sha256=review['mapping']['sha256'], revision_mismatch_rejected=True,
                restored_originals_match=True, restored_mcp_matches_cli=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-top10-') as work:
        binary = args.binary.absolute() if args.binary else extract_binary(args.archive, work / 'bin', args.target, VERSION)
        report = exercise(binary, work)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed offline Top 10 imports, cited CWE mappings, category diffs and restored MCP lookups.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
