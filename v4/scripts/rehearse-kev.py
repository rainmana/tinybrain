"""Compare every record of a pinned local KEV file with CLI and restored MCP pages."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from mcp_test_client import mcp_client
from upgrade_packages import digest, file_hashes, read, run

SOURCE = ('https://github.com/cisagov/kev-data/blob/'
          'b1ef00331a9d0310564b42d15796615e02b73a28/known_exploited_vulnerabilities.json')
SHA256 = '995789d1d2691cf7b98643f2a1bf927ad3aeb4bc507d8ffbdd6b7907c1268bd1'


def interrupt_import(binary, live, command):
    # Optional timing exercise on a disposable notebook. Catch the interval
    # between original publication and the commit of its acquisition record.
    with subprocess.Popen([binary, '--data-dir', live, *command], stdout=subprocess.DEVNULL) as child:
        try:
            deadline = time.monotonic() + 30
            blob = live / 'originals-v1' / SHA256
            while not blob.exists():
                if child.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('Could not observe original publication')
                time.sleep(.001)
        finally:
            child.kill()
            child.wait(timeout=30)
    state = read(binary, '--data-dir', live, 'artifact', 'reconcile')
    assert state['orphans'] == [SHA256] and not state['clean'], 'Missed the pre-commit interval'
    result = subprocess.run([binary, '--data-dir', live, 'kev', 'verify', 'edition'],
                            capture_output=True, timeout=30)
    assert result.returncode and not result.stdout and b'snapshot not found' in result.stderr


def rehearse(binary, catalog, root, interrupt):
    live, restored, backup = root / 'live', root / 'restored', root / 'backup'
    local = root / 'catalog.json'
    with catalog.open('rb') as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    local.write_bytes(raw)
    assert digest(local) == SHA256, 'Expected the complete pinned CISA edition from ' + SOURCE
    original = json.loads(raw)
    rows = sorted(original['vulnerabilities'], key=lambda row: row['cveID'])
    assert len(rows) == len({row['cveID'] for row in rows}) == original['count'] == 1861

    def cli(*args):
        return read(binary, '--data-dir', live, *args)

    owner = cli('init')['engagement_id']
    command = ('kev', 'import', 'edition', '--file', local, '--sha256', SHA256, '--source', SOURCE)
    if interrupt:
        interrupt_import(binary, live, command)
    receipt = cli(*command)
    snapshot = receipt['snapshot']
    assert receipt['created'] and snapshot['engagement_id'] == owner and snapshot['source'] == SOURCE
    assert snapshot['sha256'] == SHA256 and snapshot['bytes'] == len(raw)
    assert snapshot['catalog_version'] == original['catalogVersion'] and snapshot['count'] == len(rows)
    assert snapshot['date_released'] == original['dateReleased']
    assert cli(*command) == dict(receipt, created=False) and cli('artifact', 'reconcile')['clean']
    local.unlink()
    saved = cli('backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == saved
    before = [file_hashes(home) for home in (live, restored)]
    assert run(binary, '--data-dir', restored, 'artifact', 'get', 'edition') == raw
    assert cli('kev', 'verify', 'edition') == {'snapshot': snapshot}
    pages, records = [], []
    after = None
    with mcp_client(binary, restored, os.environ.copy()) as request:
        while True:
            assert len(pages) < 20, 'Unexpected continuation'
            limit = (100, 97, 99)[len(pages) % 3]
            args = dict(snapshot_id='edition', limit=limit)
            if after is not None:
                args['after'] = after
            page = cli('kev', 'search', 'edition', '--limit', str(limit),
                       *(['--after', after] if after is not None else []))
            result = request('tools/call', dict(name='search_kev', arguments=args))['result']
            assert result['structuredContent'] == page and page['snapshot'] == snapshot
            assert page['records'] == rows[len(records):len(records) + limit]
            records.extend(page['records'])
            pages.append(len(page['records']))
            after = page['next_after']
            if after is None:
                break
    assert records == rows
    for row in (rows[0], rows[len(rows) // 2], rows[-1]):
        assert cli('kev', 'search', 'edition', '--cve', row['cveID'])['records'] == [row]
    assert cli('kev', 'search', 'edition', '--cve', 'CVE-2000-0000')['records'] == []
    assert [file_hashes(home) for home in (live, restored)] == before
    return dict(format='tinybrain.kev-rehearsal.v1', binary_sha256=digest(binary),
                rehearsal_sha256=digest(Path(__file__)), source=SOURCE, sha256=SHA256,
                records=len(records), pages=pages, cwe_references=sum(len(r['cwes']) for r in records),
                interrupted_before_commit=interrupt, restored_read_only=True, all_fields_exact=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('KEV rehearsal requires Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('catalog', type=Path, help='local copy of ' + SOURCE)
    parser.add_argument('--interrupt', action='store_true',
                        help='also interrupt the first import on Linux before its commit')
    args = parser.parse_args()
    if args.interrupt and sys.platform != 'linux':
        parser.error('--interrupt requires Linux')
    with tempfile.TemporaryDirectory(prefix='tinybrain-kev-') as tmp:
        print(json.dumps(rehearse(args.binary.resolve(), args.catalog, Path(tmp), args.interrupt), indent=2))
