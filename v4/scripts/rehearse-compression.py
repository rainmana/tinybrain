"""Check the default compression change on a disposable copy of a Beta 8 notebook."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION
from upgrade_evidence import BETA8, scenario_hashes
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, published_binary, read, run

ORIGINAL = {'old': b'quartzprevious'}
DEFAULT = b'quartzdefault'.ljust(256 * 1024)
PLAIN = b'quartzplain'.ljust(len(DEFAULT))


def put(binary, directory, owner, key, body, **settings):
    receipt = subprocess.check_output(
        [binary, '--data-dir', directory, 'observation', 'put', key, '--source', 'fixture'],
        input=body, env=dict(os.environ, **settings), timeout=60)
    assert json.loads(receipt) == dict(engagement_id=owner, observation_id=key, source='fixture',
                                       created=True, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def restore(binary, backup, receipt, directory, pages):
    assert read(binary, 'verify-backup', backup) == receipt
    args = ('--data-dir', directory)
    assert read(binary, *args, 'restore', '--from', backup) == receipt
    files = file_hashes(backup / 'payload')
    assert file_hashes(directory) == files
    state = read(binary, *args, 'doctor')
    assert state['engagement_id'] == receipt['engagement_id']
    assert state['counts'] == dict(observations=len(pages), artifacts=len(pages))
    for key, body in pages.items():
        assert run(binary, *args, 'observation', 'get', key) == body
        hits = read(binary, *args, 'search', body.decode().strip())['hits']
        assert [(hit['key'], hit['source']) for hit in hits] == [(key, 'fixture')]
    assert file_hashes(directory) == files


def exercise(old, new, root):
    original, backup, working, mixed = (root / name for name in ('original', 'backup', 'working', 'mixed'))
    owner = read(old, '--data-dir', original, 'init')['engagement_id']
    put(old, original, owner, 'old', ORIGINAL['old'])
    saved = read(old, '--data-dir', original, 'backup', '--into', backup)
    assert saved['engagement_id'] == owner
    original.rename(root / 'offline')
    preserved = file_hashes(backup)
    restore(new, backup, saved, working, ORIGINAL)

    # Include all WAL and compacted tables, even the retained Beta 8 files.
    put(new, working, owner, 'default', DEFAULT)
    engine = working / 'engagement'
    compressed = sum(path.stat().st_size for path in engine.rglob('*.sst'))
    assert 0 < compressed < len(DEFAULT), 'unset compression did not shrink the repeated fixture'
    put(new, working, owner, 'plain', PLAIN, TINYBRAIN_SST_COMPRESSION='none')
    assert any(PLAIN in path.read_bytes() for path in engine.rglob('*.sst')), 'missing uncompressed fixture'
    snapshot = read(new, '--data-dir', working, 'backup', '--into', mixed)
    assert snapshot['engagement_id'] == owner
    working.rename(root / 'offline-working')

    # Test both readers on separate restores. Roll back from the untouched earlier backup.
    pages = dict(ORIGINAL, default=DEFAULT, plain=PLAIN)
    before = file_hashes(mixed)
    restore(new, mixed, snapshot, root / 'candidate', pages)
    restore(old, mixed, snapshot, root / 'beta8', pages)
    assert file_hashes(mixed) == before
    restore(old, backup, saved, root / 'rollback', ORIGINAL)
    assert file_hashes(backup) == preserved
    return dict(original_bytes_per_append=len(DEFAULT), sst_bytes_after_default=compressed,
                plain_bytes_verified=True, mixed_restore_verified=True, rollback_verified=True,
                originals_sha256={key: hashlib.sha256(body).hexdigest() for key, body in pages.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('archive', type=Path, nargs='?')
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--beta8', type=Path, required=True)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if bool(args.archive) == bool(args.binary):
        parser.error('provide TARGET ARCHIVE or TARGET --binary PATH')
    os.environ.pop('TINYBRAIN_SST_COMPRESSION', None)
    with package_workspace('tinybrain-compression-') as work:
        old = published_binary(args.target, args.beta8, work, BETA8)
        if args.binary:
            new = args.binary.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            new = extract_binary(args.archive, work / 'bin', args.target, VERSION)
        sha = digest(new)
        hashes = scenario_hashes(BETA8)
        checks = exercise(old, new, work)
        assert digest(new) == sha
        if args.receipt:
            result = dict(format='tinybrain.beta8-upgrade.v1', synthetic=True, target=args.target, baseline=BETA8,
                          version=VERSION, previous_zip_sha256=digest(args.beta8), previous_binary_sha256=digest(old),
                          candidate_binary_sha256=sha, candidate_zip_sha256=digest(args.archive) if args.archive else None,
                          scenario_sha256=hashes, **checks)
            with args.receipt.open('x', encoding='utf-8') as stream:
                json.dump(result, stream, indent=2, sort_keys=True)
                stream.write('\n')
    print('Passed Beta 8 upgrade, default compression, explicit none, mixed restore, search and rollback.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions for compression checks')
    main()
