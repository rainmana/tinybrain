"""Interrupt native original publication in disposable Linux notebooks.

Exercise the CLI through real filesystem calls on a running host. These
failures leave the OS and page cache intact and cannot simulate power loss.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys

from mcp_test_client import VERSION
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, read, run


ORIGINAL = bytes(range(256)) * 529  # Two full copy buffers and a partial one.
CHANGED = ORIGINAL[:-1] + b'!'
SHA = hashlib.sha256(ORIGINAL).hexdigest()
FIRST = ('artifact', 'put', 'first', '--source', 'fixture')
SECOND = ('artifact', 'put', 'second', '--source', 'separate acquisition')
EXPECTED = ('--sha256', SHA)
BOUNDARIES = {
    'root-sync': ('fsync', '.'),
    'stage-create': ('openat', 'originals-v1/.incoming'),
    'stage-write': ('write', 'originals-v1/.incoming'),
    'stage-sync': ('fsync', 'originals-v1/.incoming'),
    'rename': ('renameat2', 'originals-v1/.incoming'),
    'originals-sync': ('fsync', 'originals-v1'),
    'wal-sync': ('fsync', 'engagement/wal'),
    'receipt': ('write', None),
}


def trace(root, boundary, fault):
    syscall, relative = BOUNDARIES[boundary]
    path = root / 'live' / relative if relative else root / 'stdout'
    action = 'signal=SIGKILL' if fault == 'SIGKILL' else 'error=ENOSPC'
    prefix = ['strace', '-f', '-qq', '--kill-on-exit', '-s', '256', '-o', root / 'trace',
              '-e', f'trace={syscall}', '-e', f'inject={syscall}:{action}', '-P', path]
    if syscall in ('openat', 'renameat2'):
        # These syscalls use the literal path via the locked directory fd.
        # Match the aliases too, without depending on a particular fd number.
        for fd in range(3, 64):
            prefix.extend(['-P', f'/proc/self/fd/{fd}/{relative}'])
    return prefix


def interrupt(root, command, body, boundary, fault):
    with (root / 'stdout').open('xb') as output:
        proc = subprocess.run([*trace(root, boundary, fault), *command], input=body,
                              stdout=output, stderr=subprocess.PIPE, timeout=60)
    assert not (root / 'stdout').stat().st_size, proc
    events = (root / 'trace').read_text()
    syscall = BOUNDARIES[boundary][0]
    assert f'{syscall}(' in events, events
    if fault == 'SIGKILL':
        assert proc.returncode == -signal.SIGKILL and 'killed by SIGKILL' in events, (proc, events)
    else:
        assert proc.returncode > 0 and 'ENOSPC' in events and '(INJECTED)' in events, (proc, events)
    if boundary == 'stage-create':
        assert 'originals-v1/.incoming' in events and 'O_CREAT' in events and 'O_EXCL' in events, events
    if boundary == 'rename':
        assert 'originals-v1/.incoming' in events and f'originals-v1/{SHA}' in events, events
    if boundary == 'receipt':
        assert 'write(1,' in events and 'artifact_id' in events and 'acquired_unix_ms' in events, events


def without_staging(root, command, body):
    # The stage-create trial is the positive control for this exact filter.
    prefix = trace(root, 'stage-create', 'ENOSPC')
    output = subprocess.check_output([*prefix, *command], input=body, timeout=60)
    events = (root / 'trace').read_text()
    assert 'openat(' not in events, events
    return json.loads(output)


def refused(command, message, body=b''):
    result = subprocess.run(command, input=body, capture_output=True, timeout=60)
    assert result.returncode > 0 and not result.stdout and message in result.stderr, result


def check_receipt(record, owner, args):
    _, _, key, _, source = args
    assert record == dict(format='tinybrain.artifact.v1', engagement_id=owner, artifact_id=key,
                          source=source, sha256=SHA, bytes=len(ORIGINAL),
                          acquired_unix_ms=record['acquired_unix_ms']), record
    assert isinstance(record['acquired_unix_ms'], int) and record['acquired_unix_ms'] > 0


def check_corrupt_orphan(binary, root, owner):
    damaged = root / 'damaged'
    shutil.copytree(root / 'live', damaged)
    (damaged / 'originals-v1' / SHA).write_bytes(CHANGED)
    before = file_hashes(damaged)
    cli = [binary, '--data-dir', damaged]
    refused([*cli, *FIRST, *EXPECTED], b'integrity mismatch', ORIGINAL)
    refused([*cli, 'artifact', 'verify', 'first'], b'artifact not found')
    report = read(*cli, 'artifact', 'reconcile')
    assert report == dict(engagement_id=owner, clean=False, missing=[], staged=False,
                          corrupt=[SHA], orphans=[SHA], verified_blobs=0), report
    refused([*cli, 'backup', '--into', root / 'bad-backup'], b'SHA-256 mismatch')
    assert not (root / 'bad-backup').exists() and file_hashes(damaged) == before


def inspect(binary, root, owner, boundary, fault):
    live = root / 'live'
    cli = [binary, '--data-dir', live]
    before = file_hashes(live)
    doctor = read(*cli, 'doctor')
    visible = doctor['counts'].get('native_artifacts', 0)
    assert doctor['engagement_id'] == owner and visible in (0, 1), doctor
    assert doctor['schema'] == ('2' if visible else '1'), doctor
    # The engine may have made an unacknowledged graph write visible.
    if boundary == 'wal-sync':
        state = 'committed' if visible else 'orphan'
    elif boundary == 'receipt':
        state = 'committed'
    elif boundary == 'originals-sync':
        state = 'orphan'
    elif boundary == 'stage-sync' and fault == 'SIGKILL':
        state = 'staged'
    else:
        state = 'clean'
    assert visible == (state == 'committed'), doctor
    pending = state in ('staged', 'orphan')
    report = read(*cli, 'artifact', 'reconcile')
    assert report == dict(engagement_id=owner, clean=not pending, missing=[], corrupt=[],
                          staged=state == 'staged', orphans=[SHA] if state == 'orphan' else [],
                          verified_blobs=visible), report
    blobs = live / 'originals-v1'
    if state == 'clean':
        assert not blobs.exists() and before == file_hashes(root.parent / 'seed')
    else:
        assert file_hashes(blobs) == {Path('.incoming' if state == 'staged' else SHA): SHA}
    prior = None
    if visible:
        prior = read(*cli, 'artifact', 'verify', 'first')
        check_receipt(prior, owner, FIRST)
        assert run(*cli, 'artifact', 'get', 'first') == ORIGINAL
    else:
        refused([*cli, 'artifact', 'verify', 'first'], b'artifact not found')
    snapshot = root / 'before-retry'
    if pending:
        error = b'unexpected artifact file' if state == 'staged' else b'unreferenced native artifact'
        refused([*cli, 'backup', '--into', snapshot], error)
        assert not snapshot.exists()
    else:
        assert read(*cli, 'backup', '--into', snapshot)['engagement_id'] == owner
        assert file_hashes(snapshot / 'payload') == before
    assert before == file_hashes(live)
    return state, prior


def exercise(binary, seed, owner, boundary, fault):
    root = seed.parent / f'{boundary}-{fault}'
    live, backup, restored = (root / name for name in ('live', 'backup', 'restored'))
    shutil.copytree(seed, live)
    source = root / 'fixture.bin'
    source.write_bytes(ORIGINAL)
    use_file = fault == 'SIGKILL'
    cli = [binary, '--data-dir', live]
    command = [*cli, *FIRST, *EXPECTED]
    if use_file:
        command.extend(['--file', source])
    body = b'' if use_file else ORIGINAL
    interrupt(root, command, body, boundary, fault)
    state, prior = inspect(binary, root, owner, boundary, fault)
    if boundary == 'originals-sync' and fault == 'ENOSPC':
        check_corrupt_orphan(binary, root, owner)
    before = file_hashes(live)
    if state == 'orphan':
        refused([*cli, *FIRST, *EXPECTED], b'expected SHA-256', CHANGED)
        assert file_hashes(live) == before
    reuse = state in ('orphan', 'committed')
    if reuse:
        first = without_staging(root, command, body)
    else:
        first = json.loads(subprocess.check_output(command, input=body, timeout=60))
    assert first.pop('created') is (prior is None)
    check_receipt(first, owner, FIRST)
    if prior:
        assert first == prior and file_hashes(live) == before

    # No expected hash on replay. The incoming bytes still have to match.
    before = file_hashes(live)
    replay = [*cli, *FIRST] if use_file else [*cli, *FIRST, '--file', source]
    assert without_staging(root, replay, ORIGINAL if use_file else b'') == dict(first, created=False)
    refused([*cli, 'artifact', 'verify', 'second'], b'artifact not found')
    refused([*cli, *FIRST[:-1], 'other'], b'different evidence', ORIGINAL)
    refused([*cli, *FIRST], b'different evidence', CHANGED)
    refused([*cli, *FIRST, '--sha256', '0' * 64], b'expected SHA-256', ORIGINAL)
    assert file_hashes(live) == before

    second = without_staging(root, [*cli, *SECOND, *EXPECTED, '--file', source], b'')
    assert second.pop('created') is True
    check_receipt(second, owner, SECOND)
    assert file_hashes(live / 'originals-v1') == {Path(SHA): SHA}
    hashes = file_hashes(live)
    saved = read(*cli, 'backup', '--into', backup)
    assert saved['engagement_id'] == owner and saved['format'] == 'tinybrain.backup.v3'
    assert hashes == file_hashes(backup / 'payload') == file_hashes(live)
    live.rename(root / 'offline')
    source.unlink()
    assert read(binary, 'verify-backup', backup) == saved
    cli = [binary, '--data-dir', restored]
    assert read(*cli, 'restore', '--from', backup) == saved
    assert file_hashes(restored) == hashes
    assert read(*cli, 'doctor')['counts']['native_artifacts'] == 2
    for receipt in (first, second):
        assert read(*cli, 'artifact', 'verify', receipt['artifact_id']) == receipt
        assert run(*cli, 'artifact', 'get', receipt['artifact_id']) == ORIGINAL
    report = read(*cli, 'artifact', 'reconcile')
    assert report['clean'] and report['verified_blobs'] == 1 and file_hashes(restored) == hashes
    return dict(boundary=boundary, fault=fault, input='file' if use_file else 'stdin', before_retry=state,
                backup_refused=state in ('staged', 'orphan'), retry_created=prior is None,
                retry_without_staging=reuse, replay_without_staging=True, read_files_unchanged=True,
                replay_files_unchanged=True, conflicts_refused=True, backup_files_rehashed=len(hashes),
                restored_acquisitions=2, verified_blobs=report['verified_blobs'])


def large_stream(binary, root):
    # Measure before strace and the fault trials. Linux reports the largest
    # single child high-water mark, including startup and engine overhead.
    import resource

    cli = [binary, '--data-dir', root / 'large']
    owner = read(*cli, 'init')['engagement_id']
    size = 128 * 1024 * 1024
    source = root / 'zeros'
    with source.open('xb') as stream:
        stream.truncate(size)
    sha = digest(source)
    receipt = read(*cli, *FIRST, '--file', source)
    assert receipt.pop('created') is True and receipt['engagement_id'] == owner
    assert receipt['sha256'] == sha and receipt['bytes'] == size
    with source.open('rb') as stream:
        replay = subprocess.check_output([*cli, *FIRST], stdin=stream, timeout=120)
    assert json.loads(replay) == dict(receipt, created=False)
    assert read(*cli, 'artifact', 'verify', 'first') == receipt
    recovered = root / 'recovered'
    with recovered.open('xb') as output:
        subprocess.run([*cli, 'artifact', 'get', 'first'], stdout=output, check=True, timeout=120)
    assert recovered.stat().st_size == size and digest(recovered) == sha
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    assert 0 < peak * 1024 < size, peak
    return dict(bytes=size, sha256=sha, peak_child_rss_kib=peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--target', help='extract a candidate ZIP for this target instead of using a binary')
    parser.add_argument('--receipt', type=Path, help='write results to a new JSON file')
    parser.add_argument('--sst-compression', choices=('none', 'zstd'), default='none')
    args = parser.parse_args()
    if args.target is not None and args.target != f'{platform.machine()}-unknown-linux-gnu':
        parser.error('--target must match the host Linux architecture')
    if not sys.platform.startswith('linux') or not __debug__:
        parser.error('requires Linux and Python assertions')
    os.environ['TINYBRAIN_SST_COMPRESSION'] = args.sst_compression
    sources = ('test-original-publication.py', 'mcp_test_client.py', 'upgrade_packages.py')
    scripts_sha256 = {name: digest(Path(__file__).with_name(name)) for name in sources}
    archive_sha = digest(args.candidate) if args.target else None
    with package_workspace('tinybrain-publication-') as root:
        binary = args.candidate.resolve(strict=True)
        if args.target:
            binary = extract_binary(binary, root / 'package', args.target, VERSION)
        assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
        sha = digest(binary)
        large = large_stream(binary, root)
        seed = root / 'seed'
        owner = read(binary, '--data-dir', seed, 'init')['engagement_id']
        trials = []
        for boundary in BOUNDARIES:
            trials.append(exercise(binary, seed, owner, boundary, 'ENOSPC'))
            if boundary in ('stage-sync', 'originals-sync', 'wal-sync', 'receipt'):
                trials.append(exercise(binary, seed, owner, boundary, 'SIGKILL'))
        assert digest(binary) == sha
        if args.target:
            assert digest(args.candidate) == archive_sha
        report = dict(format='tinybrain.original-publication.v1', version=VERSION, synthetic=True,
                      kernel=platform.release(), machine=platform.machine(), target=args.target,
                      strace=run('strace', '-V').decode().splitlines()[0], binary_sha256=sha,
                      candidate_zip_sha256=archive_sha, scripts_sha256=scripts_sha256,
                      sst_compression=args.sst_compression, original_bytes=len(ORIGINAL),
                      original_sha256=SHA, corrupt_orphan_refused=True, large_stream=large, trials=trials)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed native publication failures, reconciliation, exact retries, deduplication and restore.')


if __name__ == '__main__':
    main()
