"""Pace one packaged MCP writer, then check each snapshot with the source offline."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, file_hashes, package_workspace, read, run, unpack

BASELINE = '4.0.0-beta.2'
SECOND = 1_000_000_000


def sample(i):
    # A distinct binary prefix and a repeated tail. Both rates use identical data.
    return f'entry-{i}', hashlib.shake_256(str(i).encode()).digest(128) + bytes(128)


def call(client, name, **args):
    start = time.monotonic_ns()
    reply = client('tools/call', dict(name=name, arguments=args), timeout=60)['result']
    elapsed = time.monotonic_ns() - start
    assert not reply.get('isError'), reply
    return reply['structuredContent'], elapsed


def times(durations):
    ordered = sorted(durations)
    n = len(ordered)
    return dict(requests=n, total_ns=sum(ordered), p50_ns=ordered[(n - 1) // 2],
                p95_ns=ordered[(95 * n - 1) // 100], max_ns=ordered[-1])


def write_interval(client, owner, first, stop, batch, rate, corpus):
    started = previous = time.monotonic_ns()
    writes = []
    for start in range(first, stop, batch):
        items, expected = [], []
        for i in range(start, min(start + batch, stop)):
            key, data = sample(i)
            corpus.update(data)
            items.append(dict(id=key, source='paced', content_base64=base64.b64encode(data).decode()))
            expected.append(dict(engagement_id=owner, observation_id=key, source='paced',
                                 bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), created=True))

        # Charge for the first and partial batches too. Anchor each new deadline
        # to the last actual send so a slow response never triggers a burst.
        due = previous + (len(items) * SECOND + rate - 1) // rate
        while (remaining := due - time.monotonic_ns()) > 0:
            time.sleep(remaining / SECOND)
        previous = time.monotonic_ns()
        reply, elapsed = call(client, 'store_observations', observations=items)
        assert reply == dict(engagement_id=owner, observations=expected)
        writes.append(elapsed)
    duration = time.monotonic_ns() - started
    assert duration * rate >= (stop - first) * SECOND
    return dict(records=stop - first, elapsed_ns=duration, **times(writes))


def capture(binary, live, work, owner, args):
    snapshots = []
    corpus = hashlib.sha256()
    first = 0
    with mcp_client(binary, live, os.environ.copy(), allow_write=True) as client:
        for stop in args.milestones:
            writes = write_interval(client, owner, first, stop, args.batch_size, args.records_per_second, corpus)
            # No write is outstanding. Keep backup time outside the rate measurement.
            started = time.monotonic_ns()
            saved = read(binary, '--data-dir', live, 'backup', '--into', work / str(stop))
            elapsed = time.monotonic_ns() - started
            assert saved['engagement_id'] == owner
            snapshots.append((saved, dict(records=stop, corpus_sha256=corpus.hexdigest(),
                                          writes=writes, backup_ns=elapsed)))
            print(f'Backed up {stop} records in {saved["files"]} files.', file=sys.stderr, flush=True)
            first = stop
    return snapshots


def inventory(probe, restored, storage, previous):
    engine = restored / 'engagement'
    manifests = {int(p.stem): p for p in (engine / 'manifest').glob('*.manifest')}

    def decode(number):
        with manifests[number].open('rb') as stream:
            return json.loads(subprocess.check_output([probe], stdin=stream, timeout=60))

    # Follow the same direct references as SlateDB's read_referenced_manifests.
    # Historical manifests can list checkpoints the latest no longer holds.
    latest = max(manifests)
    current = decode(latest)
    active = set(current['tables'])
    references = set(current['checkpoints'])
    assert references <= manifests.keys(), 'missing checkpoint manifest in restore'
    protected = set()
    for number in sorted(references - {latest}):
        protected.update(decode(number)['tables'])
    protected -= active
    tables = {path.name: path.stat().st_size for path in (engine / 'compacted').glob('*.sst')}
    assert active <= tables.keys(), 'missing active table in restore'
    assert protected <= tables.keys(), 'missing checkpoint table in restore'
    assert storage['components'].get('compacted', dict(files=0, bytes=0)) == dict(
        files=len(tables), bytes=sum(tables.values()))

    def sizes(names, source):
        return dict(files=len(names), bytes=sum(source[name] for name in names))

    result = dict(active=sizes(active, tables), checkpoint_only=sizes(protected, tables),
                  other=sizes(tables.keys() - active - protected, tables),
                  checkpoints=len(current['checkpoints']), checkpoint_manifests=len(references))
    if previous is not None:
        result['added'] = sizes(tables.keys() - previous.keys(), tables)
        result['disappeared'] = sizes(previous.keys() - tables.keys(), previous)
    return result, tables


def verify_reads(binary, restored, owner, count):
    state = read(binary, '--data-dir', restored, 'doctor')
    assert state['engagement_id'] == owner
    assert state['counts'] == dict(artifacts=count, observations=count)
    reads = []
    with mcp_client(binary, restored, os.environ.copy()) as client:
        for start in range(0, count, 32):
            expected = [sample(i) for i in range(start, min(start + 32, count))]
            result, elapsed = call(client, 'read_artifacts', ids=[key for key, _ in expected])
            reads.append(elapsed)
            assert result['engagement_id'] == owner
            for row, (key, data) in zip(result['observations'], expected, strict=True):
                assert row['engagement_id'] == owner and row['observation_id'] == key
                assert row['source'] == 'paced' and row['bytes'] == len(data)
                assert base64.b64decode(row['content_base64'], validate=True) == data
                assert row['sha256'] == hashlib.sha256(data).hexdigest()
    return times(reads)


def exercise(old, new, probe, work, args):
    live = work / 'live'
    owner = read(old, '--data-dir', live, 'init')['engagement_id']
    snapshots = capture(new, live, work, owner, args)
    live.rename(work / 'offline')
    previous = None
    results = []
    for saved, result in snapshots:
        count = result['records']
        backup = work / str(count)
        verified = read(new, 'verify-backup', backup, '--storage')
        storage = verified.pop('storage')
        assert verified == saved == read(old, 'verify-backup', backup)
        # Bound scratch space to one restore at a time.
        with tempfile.TemporaryDirectory(dir=work) as stage:
            restored = Path(stage) / 'restored'
            started = time.monotonic_ns()
            receipt = read(new, '--data-dir', restored, 'restore', '--from', backup)
            result['restore_ns'] = time.monotonic_ns() - started
            assert receipt == saved
            before = file_hashes(restored)
            files = json.loads((backup / 'manifest.json').read_bytes())['files']
            assert len(before) == saved['files'] == len(files)
            assert before == {Path(name): checksum for name, checksum in files.items()}
            result.update(files=len(before), storage=storage)
            result['tables'], previous = inventory(probe, restored, storage, previous)
            result['reads'] = verify_reads(new, restored, owner, count)
            assert file_hashes(restored) == before
        results.append(result)
        print(f'Verified {count} restored originals.', file=sys.stderr, flush=True)

    # Beta 2 can add reader checkpoints even during restore. Every original
    # file must still match, and only new engine manifests are expected.
    rollback = work / 'rollback'
    assert read(old, '--data-dir', rollback, 'restore', '--from', backup) == saved
    after = file_hashes(rollback)
    assert before.items() <= after.items()
    added = after.keys() - before.keys()
    assert all(p.parent == Path('engagement/manifest') and p.suffix == '.manifest' for p in added)
    for i in (0, count - 1):
        key, data = sample(i)
        assert run(old, '--data-dir', rollback, 'observation', 'get', key) == data
    return dict(snapshots=results, beta2_restored_records=count, beta2_added_manifests=len(added))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('probe', type=Path, help='the active_tables example built from this checkout')
    parser.add_argument('--milestones', nargs='+', type=int, default=[65, 131])
    parser.add_argument('--records-per-second', type=int, default=64)
    parser.add_argument('--batch-size', type=int, default=16)
    args = parser.parse_args()
    if not __debug__:
        parser.error('enable Python assertions')
    if not 2 <= len(args.milestones) <= 32 or not all(
            a < b <= 1_000_000 for a, b in zip([0] + args.milestones, args.milestones)):
        parser.error('require 2 to 32 increasing milestones between 1 and 1000000')
    if not 1 <= args.batch_size <= 32 or not 1 <= args.records_per_second <= 1_000_000:
        parser.error('require 1 to 32 records per batch and 1 to 1000000 records per second')

    os.environ['TINYBRAIN_SST_COMPRESSION'] = 'none'
    probe = args.probe.resolve(strict=True)
    with package_workspace('tinybrain-paced-') as work:
        old, new = unpack(args.target, args.previous, args.candidate, work, BASELINE)
        report = dict(format='tinybrain.paced-ingestion.v1', target=args.target, version=VERSION,
                      previous_zip_sha256=digest(args.previous), candidate_zip_sha256=digest(args.candidate),
                      candidate_binary_sha256=digest(new), probe_sha256=digest(probe),
                      script_sha256=digest(Path(__file__)), batch_size=args.batch_size,
                      records_per_second_limit=args.records_per_second, sst_compression='none',
                      probe_source_sha256=digest(Path(__file__).resolve().parents[1] / 'examples/active_tables.rs'),
                      **exercise(old, new, probe, work, args))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
