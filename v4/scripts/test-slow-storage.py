"""Delay WAL syncs, then interrupt the next batch in disposable Linux notebooks.

This checks acknowledged bytes after process loss on a running host. The OS
and its page cache stay alive throughout the exercise.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import time

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, read, run


DELAY_MS = 100
ACKNOWLEDGED = range(4)
PENDING = range(4, 8)
FOLLOWING = 8
ALL = range(FOLLOWING + 1)


def original(index):
    return f'slowquartz{index:04}\n'.encode()


def item(index):
    return dict(id=f'note-{index}', source='fixture', content_base64=base64.b64encode(original(index)).decode())


def metadata(owner, index):
    body = original(index)
    return dict(engagement_id=owner, observation_id=f'note-{index}', source='fixture',
                bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def batch(owner, indices, created):
    rows = [dict(metadata(owner, i), created=created) for i in indices]
    return dict(engagement_id=owner, observations=rows)


def call(client, name, **arguments):
    reply = client('tools/call', dict(name=name, arguments=arguments), timeout=60)['result']
    assert not reply.get('isError'), reply
    return reply['structuredContent']


def trace(log, directory, injection):
    assert directory.is_dir()
    return ['strace', '-f', '-qq', '--kill-on-exit', '-o', log, '-e', 'trace=fsync',
            '-P', directory, '-e', f'inject=fsync:{injection}']


def seed_notebook(binary, seed):
    owner = read(binary, '--data-dir', seed, 'init')['engagement_id']
    log = seed.parent / 'delayed.log'
    prefix = trace(log, seed / 'engagement/wal', f'delay_enter={DELAY_MS}ms')
    samples = []
    with mcp_client(binary, seed, os.environ.copy(), allow_write=True, command_prefix=prefix) as client:
        for indices in (ACKNOWLEDGED[:1], ACKNOWLEDGED[1:]):
            before = log.read_text().count('= 0 (DELAYED)')
            start = time.monotonic_ns()
            if len(indices) == 1:
                reply = call(client, 'store_observation', **item(indices[0]))
                assert reply == dict(metadata(owner, indices[0]), created=True)
            else:
                reply = call(client, 'store_observations', observations=[item(i) for i in indices])
                assert reply == batch(owner, indices, True)
            elapsed = time.monotonic_ns() - start
            # Count completed syncs in this call, excluding startup and shutdown.
            completed = log.read_text().count('= 0 (DELAYED)') - before
            assert completed > 0 and elapsed >= DELAY_MS * 1_000_000, 'Missing delayed WAL directory sync'
            samples.append(dict(acknowledged=len(indices), delayed_syncs=completed, elapsed_ns=elapsed))
    return owner, samples


def verify_originals(binary, live, owner, allowed_counts):
    before = file_hashes(live)
    state = read(binary, '--data-dir', live, 'doctor')
    assert state['engagement_id'] == owner
    count = state['counts']['observations']
    assert count in allowed_counts and state['counts']['artifacts'] == count, state
    with mcp_client(binary, live, os.environ.copy()) as reader:
        result = call(reader, 'read_artifacts', ids=[item(i)['id'] for i in range(count)])
        assert result['engagement_id'] == owner
        for row, i in zip(result['observations'], range(count), strict=True):
            assert metadata(owner, i).items() <= row.items()
            assert base64.b64decode(row['content_base64'], validate=True) == original(i)
        # A missing batch must also be absent from the index.
        for i in ALL:
            hits = call(reader, 'search_observations', query=original(i).decode().strip())['hits']
            expected = [(item(i)['id'], 'fixture')] if i < count else []
            assert [(hit['key'], hit['source']) for hit in hits] == expected, hits
    assert before and file_hashes(live) == before
    return count


def exercise(binary, seed, owner, component):
    root = seed.parent / component
    live, backup, restored = (root / name for name in ('live', 'backup', 'restored'))
    shutil.copytree(seed, live)
    assert file_hashes(live) == file_hashes(seed)
    log = root / 'interruption.log'
    prefix = trace(log, live / 'engagement' / component, 'signal=SIGKILL')
    command = [binary, '--data-dir', live, 'observation', 'put-batch']
    body = json.dumps(dict(observations=[item(i) for i in PENDING])).encode()
    interrupted = subprocess.run([*prefix, *command], input=body, capture_output=True, timeout=60)
    assert interrupted.returncode == -signal.SIGKILL and not interrupted.stdout, interrupted
    events = log.read_text()
    assert 'fsync(' in events and 'killed by SIGKILL' in events, events

    # No receipt. Inspect before any writer can change the outcome. Either the
    # entire pending batch or none of it may be visible alongside the seed.
    count = verify_originals(binary, live, owner, (len(ACKNOWLEDGED), len(ACKNOWLEDGED) + len(PENDING)))
    visible = count > len(ACKNOWLEDGED)
    if visible:
        original_files = file_hashes(live)
    retry = subprocess.check_output(command, input=body, timeout=60)
    assert json.loads(retry) == batch(owner, PENDING, not visible)
    if visible:
        assert file_hashes(live) == original_files
    fresh = subprocess.check_output([binary, '--data-dir', live, 'observation', 'put', item(FOLLOWING)['id'],
                                     '--source', 'fixture'], input=original(FOLLOWING), timeout=60)
    assert json.loads(fresh) == dict(metadata(owner, FOLLOWING), created=True)

    # Replaying every original must neither duplicate it nor grow the WAL.
    hashes = file_hashes(live)
    replay = json.dumps(dict(observations=[item(i) for i in ALL])).encode()
    assert json.loads(subprocess.check_output(command, input=replay, timeout=60)) == batch(owner, ALL, False)
    assert file_hashes(live) == hashes
    saved = read(binary, '--data-dir', live, 'backup', '--into', backup)
    assert saved['engagement_id'] == owner and read(binary, 'verify-backup', backup) == saved
    assert hashes == file_hashes(backup / 'payload') == file_hashes(live)
    live.rename(root / 'offline')
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == saved
    assert file_hashes(restored) == hashes
    restored_count = verify_originals(binary, restored, owner, (len(ALL),))
    return dict(interrupted_directory=component, before_retry=count, pending_visible=visible,
                retry_created=not visible, replay_files_unchanged=True, backup_files_rehashed=len(hashes),
                restored_originals=restored_count, search_verified=True, read_files_unchanged=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--target', help='extract a candidate ZIP for this target instead of using a binary')
    parser.add_argument('--receipt', type=Path, help='write results to a new JSON file')
    parser.add_argument('--sst-compression', choices=('none', 'zstd'), default='none',
                        help='compression for new SSTs (default: none)')
    args = parser.parse_args()
    if args.target is not None and args.target != f'{platform.machine()}-unknown-linux-gnu':
        parser.error('--target must match the host Linux architecture')
    if not sys.platform.startswith('linux') or not __debug__:
        parser.error('requires Linux and Python assertions')
    os.environ['TINYBRAIN_SST_COMPRESSION'] = args.sst_compression
    sources = ('test-slow-storage.py', 'mcp_test_client.py', 'upgrade_packages.py')
    scripts_sha256 = {name: digest(Path(__file__).with_name(name)) for name in sources}
    archive_sha = digest(args.candidate) if args.target else None
    with package_workspace('tinybrain-slow-') as root:
        binary = args.candidate.resolve(strict=True)
        if args.target:
            binary = extract_binary(binary, root / 'package', args.target, VERSION)
        assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
        sha = digest(binary)
        seed = root / 'seed'
        owner, samples = seed_notebook(binary, seed)
        trials = [exercise(binary, seed, owner, component) for component in ('wal', 'compacted')]
        assert digest(binary) == sha
        if args.target:
            assert digest(args.candidate) == archive_sha
        report = dict(format='tinybrain.slow-storage.v1', version=VERSION, synthetic=True,
                      kernel=platform.release(), machine=platform.machine(), target=args.target,
                      strace=run('strace', '-V').decode().splitlines()[0], binary_sha256=sha,
                      candidate_zip_sha256=archive_sha, scripts_sha256=scripts_sha256,
                      wal_delay_ms=DELAY_MS, sst_compression=args.sst_compression, writes=samples, trials=trials)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed delayed WAL sync, interrupted batches, exact retries, backup, restore and search.')


if __name__ == '__main__':
    main()
