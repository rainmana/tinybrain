"""Read-only rehearsal of dropping the active NVD windows against the same annual files."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_hit(directory, sources, key, hit):
    citation = hit['citation']
    source = sources[hit['snapshot_id']]
    with (directory / 'originals-v1' / source['sha256']).open('rb') as stream:
        stream.seek(citation['offset'])
        raw = stream.read(citation['bytes'])
    assert len(raw) == citation['bytes'] and hashlib.sha256(raw).hexdigest() == citation['sha256']
    row = json.loads(raw)['cve']
    assert row['id'] == key == citation['id']
    assert row['lastModified'] == hit['last_modified'] and row['vulnStatus'] == hit['vuln_status']
    at = datetime.fromisoformat(row['lastModified'])
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    opts = parser.parse_args()
    binary = opts.binary.absolute()

    def cli(*cmd):
        return json.loads(subprocess.check_output([binary, '--data-dir', opts.data_dir, 'datasets', *cmd],
                                                  stdin=subprocess.DEVNULL))

    base = cli('nvd-status')
    assert base['annual'] and base['modified'], 'start with annual files and at least one modified feed'
    members = base['annual'] + base['modified']
    annual = [f"{m['year']}={m['snapshot_id']}" for m in base['annual']]
    args = dict(base=base['revision'], base_set_id=base['set_id'], annual=annual, rebase=True, limit=100)
    flags = ['preview-nvd', '--base', str(args['base']), '--base-set-id', args['base_set_id'],
             '--rebase', '--limit', str(args['limit'])]
    for flag in annual:
        flags.extend(['--annual', flag])
    first = page = cli(*flags)
    assert first['base_set_id'] == base['set_id'] and first['base'] == base['revision']
    assert first['annual'] == base['annual'] and not first['modified'] and first['would_publish']
    sources = first['sources']
    assert set(sources) == {m['snapshot_id'] for m in members}
    for member in members:
        source = sources[member['snapshot_id']]
        assert all(member[k] == source[k] for k in ('sha256', 'bytes', 'edition'))

    changes, samples = {}, {}
    pages = citations = 0
    last = ''
    while True:
        pages += 1
        assert page == dict(first, changes=page['changes'], next_after=page['next_after'])
        assert len(page['changes']) <= args['limit']
        for row in page['changes']:
            key, kind = row['cve'], row['change']
            assert key > last and row['before']
            last = key
            times = {}
            for side in ('before', 'after'):
                times[side] = {check_hit(opts.data_dir, sources, key, h) for h in row[side]}
                citations += len(row[side])
            # An unchanged annual baseline can lose records, expose an older
            # version, or retain one of the records that previously tied.
            assert len(times['before']) == 1
            if kind == 'removed':
                assert row['after'] == []
            else:
                assert len(row['after']) == 1
                assert row['after'][0]['snapshot_id'] in {m['snapshot_id'] for m in base['annual']}
                if kind == 'older':
                    assert max(times['after']) < max(times['before'])
                else:
                    assert kind == 'resolved' and times['after'] == times['before']
                    assert row['after'][0] in row['before']
            changes[key] = dict(change=kind, **{side: [h['citation']['sha256'] for h in row[side]]
                                                for side in ('before', 'after')})
            samples.setdefault(kind, row)
        if page['next_after'] is None:
            break
        assert len(page['changes']) == args['limit']
        page = cli(*flags, '--after', page['next_after'])

    counts = Counter(item['change'] for item in changes.values())
    totals = first['totals']
    assert all(counts[k] == n for k, n in totals.items() if k != 'unchanged')
    assert sum(totals.values()) == sum(m['count'] for m in base['annual']) + counts['removed']
    for sample in samples.values():
        result = cli('lookup-nvd', sample['cve'])
        assert result['set_id'] == base['set_id']
        latest = [(h['snapshot_id'], h['citation']) for h in result['matches'] if h['latest']]
        assert latest == [(h['snapshot_id'], h['citation']) for h in sample['before']]

    with mcp_client(binary, opts.data_dir, dict(os.environ)) as request:
        reply = request('tools/call', dict(name='preview_nvd', arguments=args), timeout=180)
        assert reply['result']['structuredContent'] == first
    assert cli('nvd-status') == base

    # Fingerprint the changed IDs and both sides' row digests for comparison
    # with an independent scan. Omit notebook identity, paths and record text.
    encoded = json.dumps(changes, sort_keys=True, separators=(',', ':')).encode()
    print(json.dumps(dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                          annual_sha256=[m['sha256'] for m in base['annual']],
                          modified_sha256=[m['sha256'] for m in base['modified']],
                          annual_records=sum(m['count'] for m in base['annual']),
                          modified_records=sum(m['count'] for m in base['modified']),
                          totals=totals, unreconciled=first['unreconciled'], pages=pages,
                          changed_ids=len(changes), checked_citations=citations,
                          changes_sha256=hashlib.sha256(encoded).hexdigest(),
                          cli_mcp_first_page_equal=True, selection_unchanged=True), indent=2))


if __name__ == '__main__':
    main()
