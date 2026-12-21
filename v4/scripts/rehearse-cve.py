"""Check local KEV rows, NVD byte citations and attributed CWE links through a pinned MCP reader."""
import argparse
from collections import Counter
from datetime import datetime, timezone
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
    assert re.fullmatch('[0-9a-f]{64}', sha)
    path = directory / 'originals-v1' / sha
    assert not path.parent.is_symlink() and not path.is_symlink() and path.is_file()
    assert path.stat().st_size == snapshot['bytes'] and digest(path) == sha
    return path


def cited(path, citation, cve):
    assert citation['id'] == cve and citation['offset'] >= 0 and 0 < citation['bytes'] <= 16 * 1024 * 1024
    with path.open('rb') as stream:
        stream.seek(citation['offset'])
        raw = stream.read(citation['bytes'])
    assert len(raw) == citation['bytes'] and hashlib.sha256(raw).hexdigest() == citation['sha256']
    return json.loads(raw)


def instant(stamp):
    # Python's datetime has microsecond precision. Compare any remaining
    # publisher digits up to the reader's nanosecond precision as well.
    at = datetime.fromisoformat(stamp.replace('z', 'Z'))
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    fraction = re.search(r'\.([0-9]+)', stamp)
    nanos = (fraction[1] if fraction else '')[:9].ljust(9, '0')
    return at.replace(microsecond=0), nanos


def check(answer, row, kev, files, counts, overlap):
    key = row['cveID']
    assert answer['format'] == 'tinybrain.cve-evidence.v1' and answer['cve'] == key
    listed = answer['kev']
    assert listed['outcome'] == 'found' and listed['record'] == row == cited(kev, listed['citation'], key)
    expected = {}

    def add(target, group, pointer):
        link = expected.setdefault(target, dict(target=target, relation='references_cwe',
                                                kev=[], nvd_latest=[], nvd_history=[]))
        link[group].append(pointer)

    for i, target in enumerate(row.get('cwes', [])):
        add(target, 'kev', f'/kev/record/cwes/{i}')
        counts['kev_claims'] += 1
    nvd = answer['nvd']
    counts[nvd['outcome']] += 1
    assert bool(nvd['matches']) == (nvd['outcome'] in ('found', 'conflict'))
    stamps = [instant(hit['record']['last_modified']) for hit in nvd['matches']]
    assert stamps == sorted(stamps, reverse=True)
    latest_hashes = set()
    for i, hit in enumerate(nvd['matches']):
        path = files[hit['snapshot_id']]
        assert hit['sha256'] == path.name
        raw = cited(path, hit['citation'], key)['cve']
        assert key == raw['id'] == hit['record']['id']
        assert raw.get('vulnStatus') == hit['record']['vuln_status']
        assert raw['lastModified'] == hit['record']['last_modified']
        assert hit['latest'] == (stamps[i] == stamps[0])
        if hit['latest']:
            latest_hashes.add(hit['citation']['sha256'])
        claims = [dict(source=w['source'], type=w['type'], target=d['value'])
                  for w in raw.get('weaknesses', []) for d in w['description']
                  if re.fullmatch('CWE-[0-9]+', d['value'])]
        assert claims == hit['record']['weaknesses']
        counts['nvd_citations'] += 1
        group = 'nvd_latest' if hit['latest'] else 'nvd_history'
        for j, claim in enumerate(claims):
            add(claim['target'], group, f'/nvd/matches/{i}/record/weaknesses/{j}')
            counts[group + '_claims'] += 1
    assert answer['cwe_links'] == [expected[t] for t in sorted(expected)]
    assert (len(latest_hashes) > 1) == (nvd['outcome'] == 'conflict')
    if nvd['matches']:
        nvd_ids = {key for key, link in expected.items() if link['nvd_latest']}
        kev_ids = set(row.get('cwes', []))
        if nvd_ids & kev_ids:
            overlap['shared'] += 1
        elif nvd_ids and kev_ids:
            overlap['different'] += 1
        elif nvd_ids:
            overlap['nvd_only'] += 1
        elif kev_ids:
            overlap['kev_only'] += 1
        else:
            overlap['neither'] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--kev-snapshot-id', required=True)
    parser.add_argument('--set-id', help='defaults to the active NVD set')
    parser.add_argument('--all', action='store_true', help='check every KEV ID instead of up to 20 samples')
    opts = parser.parse_args()
    binary = opts.binary.absolute()

    def cli(*args):
        return json.loads(subprocess.check_output([binary, '--data-dir', opts.data_dir, *args],
                                                  stdin=subprocess.DEVNULL))

    state = cli('datasets', 'nvd-status', *(['--set-id', opts.set_id] if opts.set_id else []))
    assert state['set_id'], 'Pin an NVD baseline first'
    snapshot = cli('kev', 'verify', '--', opts.kev_snapshot_id)['snapshot']
    assert snapshot['engagement_id'] == state['engagement_id']
    kev = original(opts.data_dir, snapshot)
    rows = sorted(json.loads(kev.read_bytes())['vulnerabilities'], key=lambda r: r['cveID'])
    assert len(rows) == snapshot['count'] > 0
    files = {m['snapshot_id']: original(opts.data_dir, m) for m in state['annual'] + state['modified']}

    # Check an evenly spaced sample through both interfaces. The MCP run
    # reuses the very first pin for every other ID, including omitted rows.
    sample = {}
    size = min(len(rows), 20)
    for i in range(size):
        key = rows[i * len(rows) // size]['cveID']
        sample[key] = cli('datasets', 'lookup-cve', key, '--kev-snapshot-id', opts.kev_snapshot_id,
                          '--set-id', state['set_id'])
    pin, = {answer['pin'] for answer in sample.values()}
    counts, overlap = Counter(), Counter()
    with mcp_client(binary, opts.data_dir, dict(os.environ)) as request:
        for row in rows:
            key = row['cveID']
            if not opts.all and key not in sample:
                continue
            reply = request('tools/call', dict(name='lookup_cve', arguments=dict(cve=key, pin=pin)), timeout=120)
            answer = reply['result']['structuredContent']
            assert answer['pin'] == pin and answer['nvd']['set_id'] == state['set_id']
            assert answer['kev']['snapshot'] == snapshot
            if key in sample:
                assert answer == sample[key]
            check(answer, row, kev, files, counts, overlap)
            counts['mcp_lookups'] += 1
            if counts['mcp_lookups'] % 100 == 0:
                print('Checked', counts['mcp_lookups'], 'KEV records', file=sys.stderr)

    # Keep notebook IDs, paths, pin contents, CVE IDs and source text private.
    print(json.dumps(dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                          kev_sha256=snapshot['sha256'], kev_records=len(rows),
                          annual_sha256=[m['sha256'] for m in state['annual']],
                          modified_sha256=[m['sha256'] for m in state['modified']],
                          latest_cwe_comparison=dict(sorted(overlap.items())),
                          cli_mcp_comparisons=len(sample), totals=dict(sorted(counts.items()))), indent=2))


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Rehearsal requires Python assertions')
    main()
