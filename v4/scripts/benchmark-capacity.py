"""Grow one synthetic Linux notebook, checking backup capacity and table turnover."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time

from mcp_test_client import VERSION, mcp_client
from storage_evidence import check_backup
from upgrade_packages import digest, file_hashes, read, run

HERE = Path(__file__).resolve().parent
search = runpy.run_path(str(HERE / 'benchmark-search.py'))
inventory = runpy.run_path(str(HERE / 'rehearse-ingestion.py'))['inventory']
measure_tables = runpy.run_path(str(HERE / 'test-storage-contention.py'))['measure_tables']
BATCH = 32
AFTER_IDLE = 8 * BATCH


def indices(records, samples):
    count = min(records, samples)
    return [i * (records - 1) // max(1, count - 1) for i in range(count)]


def validate_tables(tables, storage, previous):
    empty = dict(files=0, bytes=0)
    current = storage['components'].get('compacted', empty)
    for key in ('files', 'bytes'):
        assert sum(tables[name][key] for name in ('active', 'checkpoint_only', 'other')) == current[key]
        if previous is not None:
            before = previous['components'].get('compacted', empty)
            assert before[key] + tables['added'][key] - tables['disappeared'][key] == current[key]


def timed_command(binary, *args):
    # Publishing thousands of synced files can take longer than the small
    # upgrade fixtures. Leave the normal CLI and package test timeouts alone.
    started = time.monotonic_ns()
    result = subprocess.check_output([binary, *args], timeout=900)
    return json.loads(result), time.monotonic_ns() - started


def snapshot(args, root, owner, count, corpus, previous, full):
    binary = args.binary
    live, offline = args.output / 'live', args.output / 'offline'
    backup, restored = root / 'backup', root / 'restored'
    saved, backup_ns = timed_command(binary, '--data-dir', live, 'backup', '--into', backup)
    assert saved['engagement_id'] == owner
    live.rename(offline)
    try:
        verified, verify_ns = timed_command(binary, 'verify-backup', backup, '--storage')
        storage = verified.pop('storage')
        assert verified == saved and storage['total_bytes'] == search['tree_bytes'](backup)
        assert storage['manifest_bytes'] == (backup / 'manifest.json').stat().st_size
        check_backup(storage, saved['files'])
        receipt, restore_ns = timed_command(binary, '--data-dir', restored, 'restore', '--from', backup)
        assert receipt == saved
        hashes = file_hashes(restored)
        manifest = json.loads((backup / 'manifest.json').read_bytes())['files']
        assert len(hashes) == saved['files'] and hashes == {Path(k): v for k, v in manifest.items()}
        assert hashes == file_hashes(offline)
        state = read(binary, '--data-dir', restored, 'doctor')
        assert state['engagement_id'] == owner
        assert state['counts'] == dict(observations=count, artifacts=count)
        old_storage, old_tables = previous if previous is not None else (None, None)
        tables, current = inventory(args.table_probe, restored, storage, old_tables)
        validate_tables(tables, storage, old_storage)
        duplicates = measure_tables(restored, hashes, storage)
        selection = indices(count, args.samples)
        checked = range(count) if full else selection
        started = time.monotonic_ns()
        with mcp_client(binary, restored, os.environ.copy()) as reader:
            actual = search['verify_originals'](reader, owner, count, args.corpus, indices=checked)
        read_ns = time.monotonic_ns() - started
        expected = corpus if full else hashlib.sha256(b''.join(
            search['observation'](i, args.corpus)[2] for i in selection)).hexdigest()
        assert actual == expected
        searches = search['compare'](binary, restored, count, len(selection))
        assert searches['indices'] == selection
        assert file_hashes(restored) == hashes
        result = dict(backup_ns=backup_ns, verify_ns=verify_ns, restore_ns=restore_ns,
                      backup_storage=storage, payload_files=len(hashes), tables=tables,
                      duplicate_tables=duplicates['duplicate_tables'], duplicate_bytes=duplicates['duplicate_bytes'],
                      read_ns=read_ns, originals_checked=len(checked), checked_sha256=actual,
                      restored_files_unchanged=True, searches=searches)
        return result, (storage, current)
    finally:
        offline.rename(live)


def inputs(args):
    scripts = ('benchmark-capacity.py', 'benchmark-search.py', 'benchmark-notebook.py', 'rehearse-ingestion.py',
               'test-storage-contention.py', 'mcp_test_client.py', 'upgrade_packages.py', 'storage_evidence.py',
               'upgrade_evidence.py')
    return dict(binary_sha256=digest(args.binary), probe_sha256=digest(args.table_probe),
                probe_source_sha256=digest(HERE.parent / 'examples/active_tables.rs'),
                scripts_sha256={s: digest(HERE / s) for s in scripts})


def exercise(args, emit):
    import resource

    sources = inputs(args)
    assert run(args.binary, '--version').decode().strip() == f'tinybrain {VERSION}'
    emit(dict(event='start', format='tinybrain.capacity.v1', version=VERSION, host=search['host_info'](),
              milestones=args.milestones, samples=args.samples, batch_size=BATCH, bytes_per_record=256,
              corpus=args.corpus, sst_compression=args.sst_compression, os_cache_flushed=False,
              after_idle_seconds=args.after_idle_seconds, **sources))
    live = args.output / 'live'
    owner = read(args.binary, '--data-dir', live, 'init')['engagement_id']
    corpus = hashlib.sha256()
    previous, first = None, 0
    started = time.monotonic_ns()
    last = args.milestones[-1]
    stops = args.milestones + ([last + AFTER_IDLE] if args.after_idle_seconds else [])
    for stop in stops:
        if first == last:
            # Time spent restoring and checking the last milestone also counts
            # toward the minimum interval without writes to the live notebook.
            delay = args.after_idle_seconds - (time.monotonic_ns() - closed) / 1e9
            if delay > 0:
                time.sleep(delay)
        writing = time.monotonic_ns()
        print(f'Writing {first + 1} through {stop}', file=sys.stderr, flush=True)
        with mcp_client(args.binary, live, os.environ.copy(), allow_write=True) as client:
            writes = search['populate'](client, owner, stop, BATCH, args.corpus, first=first, corpus=corpus)
        closed = time.monotonic_ns()
        emit(dict(event='written', records=stop, start_ns=writing - started, closed_ns=closed - started, **writes))
        print(f'Checking backup and restore at {stop}', file=sys.stderr, flush=True)
        with tempfile.TemporaryDirectory(dir=args.output) as scratch:
            report, previous = snapshot(args, Path(scratch), owner, stop, writes['corpus_sha256'],
                                        previous, full=stop == last)
        emit(dict(event='snapshot', records=stop, elapsed_ns=time.monotonic_ns() - started, **report))
        first = stop
    assert sources == inputs(args)
    emit(dict(event='complete', records=first, elapsed_ns=time.monotonic_ns() - started,
              peak_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))


def main():
    if not __debug__ or sys.platform != 'linux':
        raise SystemExit('Run on Linux with Python assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path, help='trusted executable built from this checkout')
    parser.add_argument('--table-probe', type=Path, required=True, help='matching active_tables executable')
    parser.add_argument('--output', type=Path, required=True, help='new private directory for notebook and results')
    parser.add_argument('--milestones', type=int, nargs='+', default=[10000, 25000, 50000, 75000, 100000])
    parser.add_argument('--samples', type=int, default=100, help='originals and paired searches per restore')
    parser.add_argument('--corpus', choices=('padded', 'identifiers'), default='padded')
    parser.add_argument('--sst-compression', choices=('none', 'zstd'), default='zstd')
    parser.add_argument('--after-idle-seconds', type=int, default=0,
                        help='if positive, append eight batches after at least this many seconds and repeat the checks')
    args = parser.parse_args()
    if not (0 < args.milestones[0] and args.milestones == sorted(set(args.milestones))
            and args.milestones[-1] <= 1_000_000 and 1 <= args.samples <= 1000 and args.after_idle_seconds >= 0):
        parser.error('use increasing milestones in 1..1000000, 1..1000 samples and a nonnegative idle interval')
    args.binary = args.binary.resolve(strict=True)
    args.table_probe = args.table_probe.resolve(strict=True)
    if not all(p.is_file() and os.access(p, os.X_OK) for p in (args.binary, args.table_probe)):
        parser.error('binary and table probe must be executable')
    os.environ['TINYBRAIN_SST_COMPRESSION'] = args.sst_compression
    args.output.mkdir(mode=0o700)
    with (args.output / 'results.jsonl').open('x', encoding='utf-8') as output:
        exercise(args, lambda row: print(json.dumps(row), file=output, flush=True))


if __name__ == '__main__':
    main()
