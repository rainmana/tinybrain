"""Inject local I/O errors in a disposable notebook on Linux."""
import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import extract_binary, file_hashes, read, run


AREAS = {
    'manifest': 'the manifest',
    'wal': 'the write-ahead log',
    'compactions': 'compaction metadata',
    'compacted': 'a storage table',
}
ORIGINAL = b'original before failure'
BODY = b'possible commit without a receipt'


def trace(log, path, syscall, error):
    command = ['strace', '-f', '-qq', '--kill-on-exit', '-o', log,
               '-e', f'trace={syscall}', '-e', f'inject={syscall}:error={error}']
    if path is not None:
        assert path.exists()
        command.extend(['-P', path])
    return command


def put(binary, live, key, body):
    output = subprocess.check_output([binary, '--data-dir', live, 'observation', 'put',
                                      key, '--source', 'fixture'], input=body, timeout=30)
    return json.loads(output)['created']


def check_reader(binary, root, live):
    log = root / 'reader.log'
    latest = max((live / 'engagement/manifest').glob('*.manifest'))
    before = file_hashes(live)
    proc = subprocess.run([*trace(log, latest, 'openat', 'EIO'), binary, '--data-dir', live, 'doctor'],
                          capture_output=True, timeout=30)
    assert proc.returncode > 0 and not proc.stdout, proc
    assert b'local storage error reading the manifest' in proc.stderr and bytes(root) not in proc.stderr
    assert log.read_text().count('INJECTED') == 3
    assert file_hashes(live) == before


def check_writer(binary, root, seed, case):
    live = root / case
    shutil.copytree(seed, live)
    log = root / f'{case}.log'
    if case == 'staging':
        # Fail the first file sync, before publishing the new manifest.
        component = 'manifest'
        prefix = trace(log, None, 'fsync', 'ENOSPC')
    else:
        # Restrict the error to a directory sync, after file publication.
        component = 'wal' if case == 'mcp' else case
        prefix = trace(log, live / 'engagement' / component, 'fsync', 'ENOSPC' if case == 'mcp' else 'EIO')
    if case == 'mcp':
        with mcp_client(binary, live, os.environ.copy(), allow_write=True, command_prefix=prefix) as request:
            args = dict(id='pending', source='fixture', content_base64=base64.b64encode(BODY).decode())
            reply = request('tools/call', dict(name='store_observation', arguments=args))['result']
            assert reply['isError'] and set(reply['structuredContent']) == {'error'}, reply
            message = reply['structuredContent']['error']
            # The session should still be able to read after the writer closed.
            reply = request('tools/call', dict(name='read_artifact', arguments=dict(id='prior')))['result']
            assert base64.b64decode(reply['structuredContent']['content_base64']) == ORIGINAL
    else:
        proc = subprocess.run([*prefix, binary, '--data-dir', live, 'observation', 'put',
                               'pending', '--source', 'fixture'], input=BODY, capture_output=True, timeout=30)
        assert proc.returncode > 0 and not proc.stdout, proc
        message = proc.stderr.decode()

    assert 'INJECTED' in log.read_text()
    assert f'local storage error writing {AREAS[component]}' in message, message
    assert 'may already be visible' in message and str(root) not in message, message
    if case == 'staging':
        assert file_hashes(live) == file_hashes(seed)
    # A failed directory sync can occur after publication. Discover the
    # outcome before retry and check that the retry never duplicates a record.
    count = read(binary, '--data-dir', live, 'doctor')['counts']['observations']
    assert count in (1, 2)
    if count == 2:
        assert run(binary, '--data-dir', live, 'observation', 'get', 'pending') == BODY
    assert put(binary, live, 'pending', BODY) is (count == 1)
    assert put(binary, live, 'next', b'after recovery')
    backup, restored = root / f'{case}-backup', root / f'{case}-restored'
    receipt = read(binary, '--data-dir', live, 'backup', '--into', backup)
    assert read(binary, 'verify-backup', backup) == receipt
    live.rename(root / f'{case}-offline')
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    assert read(binary, '--data-dir', restored, 'doctor')['counts']['observations'] == 3
    for key, body in [('prior', ORIGINAL), ('pending', BODY), ('next', b'after recovery')]:
        assert run(binary, '--data-dir', restored, 'observation', 'get', key) == body
    print(f'{case}: retry and restore passed, pending record visible before retry = {count == 2}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--target', help='extract the candidate ZIP for this target instead of using a binary')
    args = parser.parse_args()
    if not sys.platform.startswith('linux') or not __debug__:
        parser.error('requires Linux and Python assertions')
    with tempfile.TemporaryDirectory(prefix='tinybrain-storage-') as work:
        root = Path(work)
        binary = args.candidate.resolve(strict=True)
        if args.target:
            binary = extract_binary(binary, root / 'package', args.target, VERSION)
        assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
        seed = root / 'seed'
        read(binary, '--data-dir', seed, 'init')
        assert put(binary, seed, 'prior', ORIGINAL)
        check_reader(binary, root, seed)
        for case in ['staging', *AREAS, 'mcp']:
            check_writer(binary, root, seed, case)


if __name__ == '__main__':
    main()
