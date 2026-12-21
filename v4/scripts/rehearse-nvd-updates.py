"""Read-only comparison of a pinned NVD baseline and its first modified feed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from mcp_test_client import VERSION, mcp_client


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--set-id', help='first modified update, defaults to the current set')
    opts = parser.parse_args()
    binary = opts.binary.absolute()

    def cli(*cmd):
        return json.loads(subprocess.check_output([binary, '--data-dir', opts.data_dir, 'datasets', *cmd],
                                                  stdin=subprocess.DEVNULL))

    after = cli('nvd-status', *(['--set-id', opts.set_id] if opts.set_id else []))
    assert len(after['modified']) == 1 and after['previous_set_id']
    before = cli('nvd-status', '--set-id', after['previous_set_id'])
    assert not before['modified'] and before['annual'] == after['annual']
    assert before['revision'] + 1 == after['revision'] and before['engagement_id'] == after['engagement_id']
    window, = after['modified']
    cases = []
    for member in [*before['annual'], window]:
        key = member['snapshot_id']
        snapshot = cli('verify', key)['snapshot']
        assert all(member[k] == snapshot[k] for k in ('sha256', 'count', 'edition', 'bytes', 'snapshot_id'))
        page = cli('search', key, '--limit', '1' if member['year'] else '5')
        assert page['snapshot'] == snapshot and page['records']
        for row, citation in zip(page['records'], page['citations'], strict=True):
            cve = row['id']
            selected = before if member['year'] else after
            answer = cli('lookup-nvd', cve, '--set-id', selected['set_id'])
            assert answer['set_id'] == selected['set_id'] and answer['cve'] == cve
            assert answer['matches'][0]['latest'] and answer['outcome'] in ('found', 'conflict')
            match, = [m for m in answer['matches'] if m['snapshot_id'] == key]
            assert match['record'] == row and match['citation'] == citation
            cases.append(answer)

    # Open an independent MCP reader only after completing the CLI calls.
    with mcp_client(binary, opts.data_dir, dict(os.environ)) as request:
        def read(name, **args):
            reply = request('tools/call', dict(name=name, arguments=args), timeout=120)
            return reply['result']['structuredContent']

        for state in (before, after):
            assert read('nvd_status', set_id=state['set_id']) == state
        for case in cases:
            assert read('lookup_nvd', cve=case['cve'], set_id=case['set_id']) == case

    # Exclude local paths, engagement IDs and record text from the receipt.
    print(json.dumps(dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                          helper_sha256=digest(Path(__file__).with_name('nvd-feed.py')),
                          annual_years=[m['year'] for m in before['annual']],
                          annual_sha256=[m['sha256'] for m in before['annual']],
                          annual_records=sum(m['count'] for m in before['annual']),
                          modified_records=window['count'], modified_sha256=window['sha256'],
                          modified_meta_time=window['last_modified'], modified_edition=window['edition'],
                          verified_snapshots=len(before['annual']) + 1, cli_mcp_lookups=len(cases),
                          historical_pin_reproduced=True), indent=2))


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Rehearsal requires Python assertions')
    main()
