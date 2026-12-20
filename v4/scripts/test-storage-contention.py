"""Race two packaged MCP writers and verify live and final backups with Beta 2."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import filecmp
import hashlib
import json
from math import ceil
import os
from pathlib import Path
import subprocess
import time

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, file_hashes, package_workspace, published_binary, read, run, unpack

BASELINE = '4.0.0-beta.2'
BATCH = 8
BUSY = 'engagement is busy; retry after the current operation completes'


def body(index):
    return index.to_bytes(8, 'big') + hashlib.shake_256(str(index).encode()).digest(248) + bytes(512)


def batch(number):
    return [dict(id=f'item-{i}', source='fixture', content_base64=base64.b64encode(body(i)).decode())
            for i in range(number * BATCH, (number + 1) * BATCH)]


def call(client, name, **arguments):
    # Only retry explicit lock contention. A timeout might follow a commit.
    deadline = time.monotonic() + 30
    while True:
        reply = client('tools/call', dict(name=name, arguments=arguments), timeout=60)['result']
        result = reply['structuredContent']
        if not reply.get('isError'):
            return result
        message = result['error']
        if name == 'update_task_progress':
            expected = arguments['base_revision'] + 1
            if message == f'revision conflict: current revision is {expected}':
                return None
        assert message == BUSY and time.monotonic() < deadline, message
        time.sleep(0.05)


def timed_write(client, name, **arguments):
    # Include time spent waiting on the notebook lock, but exclude pool scheduling.
    start = time.monotonic_ns()
    result = call(client, name, **arguments)
    return result, time.monotonic_ns() - start


def latency(samples):
    ordered = sorted(samples)
    return dict(count=len(ordered), p50=ordered[ceil(len(ordered) * .50) - 1],
                p95=ordered[ceil(len(ordered) * .95) - 1], maximum=ordered[-1])


def check_rows(result, owner, indices, *, writing=False):
    assert result['engagement_id'] == owner
    for row, i in zip(result['observations'], indices, strict=True):
        assert row['engagement_id'] == owner and row['observation_id'] == f'item-{i}'
        assert row['source'] == 'fixture' and row['bytes'] == len(body(i))
        assert row['sha256'] == hashlib.sha256(body(i)).hexdigest()
        if not writing:
            assert base64.b64decode(row['content_base64'], validate=True) == body(i)


def fetch(client, owner, indices):
    result = call(client, 'read_artifacts', ids=[f'item-{i}' for i in indices])
    check_rows(result, owner, indices)


def backup(binary, live, destination):
    deadline = time.monotonic() + 30
    while True:
        result = subprocess.run([binary, '--data-dir', live, 'backup', '--into', destination],
                                capture_output=True, timeout=120)
        if result.returncode == 0:
            return json.loads(result.stdout)
        assert result.returncode == 1 and not result.stdout and not destination.exists()
        assert BUSY.encode() in result.stderr and time.monotonic() < deadline, result.stderr
        time.sleep(0.05)


def history(client, task, winners):
    rows = []
    while True:
        page = call(client, 'get_task_progress_history', task_id=task, after=len(rows))
        assert page['latest_revision'] == len(winners)
        rows.extend(page['revisions'])
        if page['next_after'] is None:
            break
        assert page['revisions'] and page['next_after'] == len(rows) < len(winners)
    for number, (row, note) in enumerate(zip(rows, winners, strict=True), 1):
        i = number * BATCH - 1
        assert row['number'] == number and row['progress']['notes'] == note
        assert row['evidence'] == dict(observation_id=f'item-{i}', sha256=hashlib.sha256(body(i)).hexdigest())
    return rows


def measure_tables(restored, hashes, storage):
    # Equal contents do not imply that either file can be removed. Each name
    # can have its own references in the engine.
    first = {}
    files = size = duplicate_bytes = 0
    tables = Path('engagement/compacted')
    for path, checksum in hashes.items():
        if path.parent != tables:
            continue
        table = restored / path
        length = table.stat().st_size
        size += length
        files += 1
        if checksum in first:
            assert filecmp.cmp(first[checksum], table, shallow=False)
            duplicate_bytes += length
        else:
            first[checksum] = table
    assert storage['components'].get('compacted', dict(files=0, bytes=0)) == dict(files=files, bytes=size)
    return dict(backup_bytes=storage['total_bytes'], payload_files=len(hashes),
                table_files=files, table_bytes=size,
                duplicate_tables=files - len(first), duplicate_bytes=duplicate_bytes)


def verify_restore(old, new, saved, receipt, task, winners, live_history, expected_batches):
    restored = saved.with_suffix('.restored')
    details = read(new, 'verify-backup', saved, '--storage')
    storage = details.pop('storage')
    assert details == read(old, 'verify-backup', saved) == receipt
    assert read(old, '--data-dir', restored, 'restore', '--from', saved) == receipt
    before = file_hashes(restored)
    sizes = measure_tables(restored, before, storage)
    state = read(new, '--data-dir', restored, 'doctor')
    owner = receipt['engagement_id']
    assert state['engagement_id'] == owner
    count = state['counts']['observations']
    assert count == state['counts']['artifacts'] and count in [n * BATCH for n in expected_batches]
    with mcp_client(new, restored, os.environ.copy()) as reader:
        for start in range(0, count, 32):
            fetch(reader, owner, range(start, min(start + 32, count)))
        assert history(reader, task, winners) == live_history
    assert file_hashes(restored) == before

    # Beta 2 can add reader checkpoints. It must leave all existing files intact.
    with mcp_client(old, restored, os.environ.copy(), expected_version=BASELINE) as reader:
        assert history(reader, task, winners) == live_history
    after = file_hashes(restored)
    assert before.items() <= after.items()
    assert all(p.parent == Path('engagement/manifest') and p.suffix == '.manifest'
               for p in after.keys() - before.keys())
    print(f'{saved.name} restored {count} originals and {len(winners)} revisions. '
          f'Beta 2 added {len(after) - len(before)} reader manifests.', flush=True)
    print(f'{saved.name} storage in bytes and files: {sizes}', flush=True)
    return dict(observations=count, revisions=len(winners), **sizes)


def race_edit(pool, writers, task, number):
    jobs = {}
    for i, writer in enumerate(writers):
        note = f'writer-{i}-{number}'
        jobs[note] = pool.submit(timed_write, writer, 'update_task_progress', task_id=task, stage='review',
                                 status='in_progress', base_revision=number, notes=note,
                                 observation_id=f'item-{(number + 1) * BATCH - 1}')
    winners = []
    for note, job in jobs.items():
        result, elapsed = job.result()
        if result is not None:
            assert result['revision'] == number + 1
            winners.append((note, elapsed))
    assert len(winners) == 1, winners
    return winners[0]


def exercise(old, new, root, rounds):
    live, midpoint, final = (root / name for name in ('live', 'midpoint', 'final'))
    owner = read(old, '--data-dir', live, 'init')['engagement_id']
    session = read(new, '--data-dir', live, 'session', 'create', '--name', 'Storage', '--task-type', 'general')
    middle = rounds // 2
    winners = []
    batch_times, edit_times = [], []
    compressed_batches = 0
    with ExitStack() as stack:
        writers = [stack.enter_context(mcp_client(new, live, dict(os.environ, TINYBRAIN_SST_COMPRESSION=codec),
                                                  allow_write=True, kill_after_calls=True))
                   for codec in ('none', 'zstd')]
        reader = stack.enter_context(mcp_client(new, live, os.environ.copy()))
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=3))
        task = call(writers[0], 'create_task_progress', session_id=session['session_id'], task_name='Test',
                    stage='start', status='pending')['task_progress_id']
        for n in range(rounds):
            # The snapshot can include this whole batch or none of it. Neither
            # writer gets the next task edit until the snapshot has finished.
            saves = [pool.submit(timed_write, writer, 'store_observations', observations=batch(n)) for writer in writers]
            if n == middle:
                snapshot = pool.submit(backup, new, live, midpoint)
            if n:
                fetch(reader, owner, range((n - 1) * BATCH, n * BATCH))
            flags = []
            for index, job in enumerate(saves):
                result, elapsed = job.result()
                check_rows(result, owner, range(n * BATCH, (n + 1) * BATCH), writing=True)
                flags.append([row['created'] for row in result['observations']])
                if all(flags[-1]):
                    batch_times.append(elapsed)
                    compressed_batches += int(index == 1)
            assert sorted(flags) == [[False] * BATCH, [True] * BATCH], flags
            if n == middle:
                mid_receipt = snapshot.result()
                assert mid_receipt['engagement_id'] == owner

            note, elapsed = race_edit(pool, writers, task, n)
            winners.append(note)
            edit_times.append(elapsed)
            if (n + 1) % 100 == 0:
                print(f'Completed {n + 1} rounds.', flush=True)
        live_history = history(reader, task, winners)

    # Both writers were killed after their replies. Restore with the source offline.
    final_receipt = backup(new, live, final)
    assert final_receipt['engagement_id'] == owner
    live.rename(root / 'offline')
    return dict(
        created_batch_ns=latency(batch_times), committed_edit_ns=latency(edit_times),
        zstd_batches=compressed_batches, zstd_edits=sum(note.startswith('writer-1-') for note in winners),
        midpoint=verify_restore(old, new, midpoint, mid_receipt, task, winners[:middle],
                                live_history[:middle], (middle, middle + 1)),
        final=verify_restore(old, new, final, final_receipt, task, winners, live_history, (rounds,)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--rounds', type=int, default=4, help='pairs of batch submissions and competing edits')
    parser.add_argument('--built-binary', action='store_true', help='use a local executable for the candidate')
    parser.add_argument('--receipt', type=Path, help='write the completed measurements to a new JSON file')
    args = parser.parse_args()
    if not __debug__ or args.rounds < 2:
        parser.error('requires Python assertions and at least two rounds')
    if args.receipt and args.receipt.exists():
        parser.error('receipt already exists')
    with package_workspace('tinybrain-contention-') as work:
        if args.built_binary:
            old = published_binary(args.target, args.previous, work, BASELINE)
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, work, BASELINE)
        measurements = exercise(old, new, work, args.rounds)
        report = dict(format='tinybrain.storage-contention.v1', version=VERSION, target=args.target,
                      previous_zip_sha256=digest(args.previous), candidate_binary_sha256=digest(new),
                      script_sha256=digest(Path(__file__)), rounds=args.rounds, **measurements)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
    print(f'{args.target} verified {args.rounds} batch races and stale revision conflicts.')
