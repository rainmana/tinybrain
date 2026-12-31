"""Exercise both inclusive backup limits on Linux using only disposable files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from mcp_test_client import VERSION
from upgrade_packages import digest, read, run

FILES = 50_000
MANIFEST = 16 * 1024 * 1024
EMPTY = hashlib.sha256(b'').hexdigest()
NOTE = b'quartzboundaries\n'


def fill(live, seed_count, seed_bytes):
    # The seed has a non-empty files map. Each additional ASCII key adds its
    # relative path, a digest and one more comma, including at the end.
    count = FILES - seed_count
    overhead = len(b'    "": "",\n') + len(EMPTY)
    width, extra = divmod(MANIFEST - seed_bytes, count)
    prefix = 'engagement/capacity-fixture/'
    for i in range(count):
        # Keep the directory enumeration queue far below the file limit.
        folder = f'{prefix}{i // 1000:03}/'
        if i % 1000 == 0:
            (live / folder).mkdir(parents=True)
        size = width + (i < extra) - overhead - len(folder)
        assert 5 <= size < 255
        name = folder + f'{i:05}'.ljust(size, 'x')
        (live / name).touch(exist_ok=False)
    return name


def bulk(binary, *command):
    return json.loads(subprocess.check_output([binary, *command], timeout=900))


def rejected(binary, backup, destination, manifest, *, too_many_files):
    # Write a consistent manifest for the modified disposable payload. Each
    # case exceeds only one limit. Use the same payload as a backup source.
    raw = json.dumps(manifest, indent=2).encode()
    (backup / 'manifest.json').write_bytes(raw)
    count = len(manifest['files'])
    if too_many_files:
        assert count == FILES + 1 and len(raw) < MANIFEST
        create_error = read_error = b'backup file limit exceeded'
    else:
        assert count == FILES and len(raw) == MANIFEST + 1
        create_error, read_error = b'backup manifest exceeds supported size', b'oversized backup manifest'
    for command, error in [
        (['--data-dir', backup / 'payload', 'backup', '--into', destination], create_error),
        (['verify-backup', backup, '--storage'], read_error),
        (['--data-dir', destination, 'restore', '--from', backup], read_error),
    ]:
        result = subprocess.run([binary, *command], capture_output=True, timeout=900)
        assert result.returncode != 0 and not result.stdout and error in result.stderr, result.stderr
        assert not destination.exists() and not any(destination.parent.glob('.tinybrain-copy-*'))
    return dict(files=count, manifest_bytes=len(raw), backup=create_error.decode(),
                verify_backup=read_error.decode(), restore=read_error.decode(), unpublished=True)


def exercise(binary, root):
    live, seed, backup, invalid = (root / name for name in ('live', 'seed', 'backup', 'rejected'))
    owner = read(binary, '--data-dir', live, 'init')['engagement_id']
    put = subprocess.check_output([binary, '--data-dir', live, 'observation', 'put', 'one', '--source', 'fixture'],
                                  input=NOTE, timeout=60)
    assert json.loads(put)['sha256'] == hashlib.sha256(NOTE).hexdigest()
    seed_count = read(binary, '--data-dir', live, 'backup', '--into', seed)['files']
    name = fill(live, seed_count, (seed / 'manifest.json').stat().st_size)
    saved = bulk(binary, '--data-dir', live, 'backup', '--into', backup)
    assert saved['engagement_id'] == owner and saved['files'] == FILES
    live.rename(root / 'offline')
    raw = (backup / 'manifest.json').read_bytes()
    manifest = json.loads(raw)
    assert len(raw) == MANIFEST and len(manifest['files']) == FILES
    assert raw == json.dumps(manifest, indent=2).encode()
    details = bulk(binary, 'verify-backup', backup, '--storage')
    storage = details.pop('storage')
    assert details == saved and storage['manifest_bytes'] == len(raw)
    assert storage['remaining_files'] == storage['remaining_manifest_bytes'] == 0
    # Verification hashes files. Independently open the restored graph and index.
    with tempfile.TemporaryDirectory(dir=root) as work:
        args = ('--data-dir', Path(work) / 'restored')
        assert bulk(binary, *args, 'restore', '--from', backup) == saved
        assert run(binary, *args, 'observation', 'get', 'one') == NOTE
        hits = read(binary, *args, 'search', NOTE.decode().strip())['hits']
        assert [(h['key'], h['source']) for h in hits] == [('one', 'fixture')]

    # Only mutate files generated in this run, never paths read from the manifest.
    payload = backup / 'payload'
    longer = name + 'x'
    (payload / name).rename(payload / longer)
    files = manifest['files']
    files[longer] = files.pop(name)
    over_bytes = rejected(binary, backup, invalid, manifest, too_many_files=False)
    short, extra = (str(Path(name).with_name(key)) for key in ('short', 'extra'))
    (payload / longer).rename(payload / short)
    files[short] = files.pop(longer)
    (payload / extra).touch(exist_ok=False)
    files[extra] = EMPTY
    over_files = rejected(binary, backup, invalid, manifest, too_many_files=True)
    return dict(backup_format=saved['format'], files=saved['files'], filler_files=FILES - seed_count,
                storage=storage, original_sha256=hashlib.sha256(NOTE).hexdigest(),
                restored_original=True, search_verified=True, over_bytes=over_bytes, over_files=over_files)


def main():
    if not __debug__ or sys.platform != 'linux':
        raise SystemExit('Run on Linux with Python assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path, help='trusted executable built from this checkout')
    binary = parser.parse_args().binary.resolve(strict=True)
    os.environ.pop('TINYBRAIN_SST_COMPRESSION', None)
    os.umask(0o077)  # A disposable payload also serves as an engagement for over-limit creates.
    sha = digest(binary)
    assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
    with tempfile.TemporaryDirectory(prefix='tinybrain-backup-limits-') as work:
        result = exercise(binary, Path(work).resolve())
    assert digest(binary) == sha
    print(json.dumps(dict(format='tinybrain.backup-limits.v1', synthetic=True, version=VERSION,
                          machine=platform.machine(), kernel=platform.release(), binary_sha256=sha,
                          script_sha256=digest(Path(__file__)), **result), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
