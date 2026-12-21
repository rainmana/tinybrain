"""Cross-check a complete nvd-feed.py import against the staged annual files, offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from mcp_test_client import VERSION, mcp_client


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def verify_page(source, page):
    """Compare each cited range and the attributed metrics to the source independently."""
    with source.open('rb') as stream:
        for record, reference in zip(page['records'], page['citations'], strict=True):
            stream.seek(reference['offset'])
            raw = stream.read(reference['bytes'])
            assert len(raw) == reference['bytes']
            assert hashlib.sha256(raw).hexdigest() == reference['sha256']
            cve = json.loads(raw)['cve']
            assert reference['id'] == record['id'] == cve['id']
            assert record['vuln_status'] == cve.get('vulnStatus')
            assert record['last_modified'] == cve['lastModified']
            scores = []
            for family in ('V2', 'V30', 'V31', 'V40'):
                for metric in cve.get('metrics', {}).get('cvssMetric' + family, []):
                    data = metric['cvssData']
                    severity = (metric if family == 'V2' else data).get('baseSeverity')
                    scores.append(dict(source=metric['source'], type=metric['type'], version=data['version'],
                                       vector=data['vectorString'], base_score=data['baseScore'],
                                       base_severity=severity))
            assert record['cvss'] == scores
            targets = {d['value'] for w in cve.get('weaknesses', []) for d in w['description']
                       if re.fullmatch('CWE-[0-9]+', d['value'])}
            assert record['links'] == [dict(relation='references_cwe', target=t) for t in sorted(targets)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='annual JSON and META directory')
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    args = parser.parse_args()
    report = json.load(sys.stdin)
    assert report['complete'] and report['requested'] == report['imported'] == len(report['feeds']) > 0
    assert len({feed['year'] for feed in report['feeds']}) == report['imported']

    def cli(*command):
        return json.loads(subprocess.check_output([args.binary.absolute(), '--data-dir', args.data_dir,
                                                  'datasets', *command], stdin=subprocess.DEVNULL))

    pages = {}
    annual = []
    for feed in report['feeds']:
        year = feed['year']
        assert type(year) is int and 2002 <= year <= 9999
        source = args.directory / f'nvdcve-2.0-{year}.json'
        meta = source.with_suffix('.meta')
        assert digest(meta) == feed['meta_sha256']
        fields = dict(line.split(':', 1) for line in meta.read_text(encoding='ascii').splitlines())
        assert int(fields['size']) == feed['bytes'] == source.stat().st_size
        assert fields['sha256'].lower() == feed['sha256'] == digest(source)
        key = feed['snapshot_id']
        assert key == f"nvd-{year}-{feed['sha256']}"
        snap = cli('verify', key)['snapshot']
        assert snap['parser'] == 'tinybrain.nvd-cve.v1' and snap['snapshot_id'] == key
        assert all(snap[k] == feed[k] for k in ('bytes', 'edition', 'sha256', 'source'))
        assert snap['count'] == feed['records']
        page = cli('search', key, '--limit', '10')
        assert page['snapshot'] == snap and len(page['records']) == min(10, snap['count'])
        verify_page(source, page)
        pages[key] = page
        annual.append({k: feed[k] for k in ('year', 'edition', 'records', 'bytes', 'sha256', 'meta_sha256')})

    with mcp_client(args.binary.absolute(), args.data_dir, dict(os.environ)) as request:
        for key, page in pages.items():
            arguments = dict(snapshot_id=key, limit=10)
            reply = request('tools/call', dict(name='search_dataset', arguments=arguments), timeout=120)
            assert reply['result']['structuredContent'] == page

    assert sum(item['records'] for item in annual) == report['records']
    print(json.dumps(dict(version=VERSION, binary_sha256=digest(args.binary),
                          rehearsal_sha256=digest(Path(__file__)),
                          helper_sha256=digest(Path(__file__).with_name('nvd-feed.py')),
                          verified_files=len(annual), records=report['records'],
                          original_bytes=sum(item['bytes'] for item in annual),
                          cli_mcp_citations_checked=sum(len(p['records']) for p in pages.values()),
                          annual=annual), indent=2))


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Rehearsal requires Python assertions')
    main()
