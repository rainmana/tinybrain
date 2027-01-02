"""Rotate three fixed compaction targets on copies of one synthetic Linux notebook."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
import runpy
import sys
import tempfile
import time

from mcp_test_client import VERSION
from storage_evidence import positive, require
from upgrade_packages import digest, file_hashes

HERE = Path(__file__).resolve().parent
study = runpy.run_path(str(HERE / 'benchmark-sustained.py'))
checker = study['checker']
capacity = study['capacity']
search = study['search']
SIZES = (512, 256, 128)
DRIVERS = ('benchmark-table-sizes.py', 'build-table-writers', 'benchmark-sustained.py', 'check-capacity.py')
# Each size runs once per round and once in each position.
ORDER = [size for i in range(len(SIZES)) for size in SIZES[i:] + SIZES[:i]]


def store_hashes():
    source = (HERE.parent / 'src/store.rs').read_bytes()
    line = b'worker.max_sst_size = 512 * 1024;'
    require(source.count(line) == 1, 'Expected one production table target')
    return {str(k): hashlib.sha256(source.replace(line, f'worker.max_sst_size = {k} * 1024;'.encode())).hexdigest()
            for k in SIZES}


def inputs(args):
    writers = {str(k): digest(args.writers / f'writer-{k}') for k in SIZES}
    expected = ''.join(f'{h}  writer-{k}\n' for k, h in writers.items())
    require(len(set(writers.values())) == len(SIZES)
            and (args.writers / 'SHA256SUMS').read_text() == expected, 'Check the three writer builds')
    stores = store_hashes()
    require((args.writers / 'store-digests').read_text().splitlines() == list(stores.values()),
            'Rebuild the table writers from this source')
    return dict(**capacity['inputs'](args), writers_sha256=writers, store_sha256=stores,
                jobs_probe_sha256=digest(args.jobs_probe),
                jobs_source_sha256=digest(HERE.parent / 'examples/compaction_jobs.rs'),
                seed_log_sha256=digest(args.seed / 'results.jsonl'),
                study_sha256={name: digest(HERE / name) for name in DRIVERS})


def exercise(args):
    sources = inputs(args)
    first, codec, files, tree = study['prepare_seed'](args)
    trials = []
    for i, size in enumerate(ORDER):
        print(f'Trial {i + 1} of {len(ORDER)}, {size} KiB', file=sys.stderr, flush=True)
        with tempfile.TemporaryDirectory() as work:
            writer = args.writers / f'writer-{size}'
            started = time.monotonic_ns()
            trial = study['measure'](args, Path(work), files, first, size, writer, VERSION)
            trial['elapsed_ns'] = time.monotonic_ns() - started
            trials.append(trial)
            print(f"Stored in {trial['store_elapsed_ns'] / 1e9:.2f} s, "
                  f"restored {trial['snapshot']['payload_files']} files", file=sys.stderr, flush=True)
    require(file_hashes(args.seed / 'live') == files and inputs(args) == sources, 'Seed or build changed')
    return dict(format='tinybrain.table-sizes.v1', version=VERSION, host=search['host_info'](),
                seed_records=first, seed_files_sha256=tree, corpus=args.corpus, sst_compression=codec,
                batch_size=study['BATCH'], batches=args.batches, samples=args.samples,
                os_cache_flushed=False, trials=trials, **sources)


def validate(report):
    trials = report['trials']
    for name in ('writers_sha256', 'store_sha256'):
        hashes = report[name]
        require(set(hashes) == set(map(str, SIZES)) and len(set(hashes.values())) == len(SIZES),
                'Missing or repeated writer inputs')
    require(set(report['study_sha256']) == set(DRIVERS) and report['scripts_sha256'],
            'Missing benchmark scripts')
    digests = [report[f'{name}_sha256'] for name in
               ('seed_log', 'seed_files', 'binary', 'probe', 'probe_source', 'jobs_probe', 'jobs_source')]
    for group in ('writers', 'store', 'study', 'scripts'):
        digests.extend(report[f'{group}_sha256'].values())
    require(all(re.fullmatch('[0-9a-f]{64}', h) for h in digests), 'Malformed input hash')
    require(report['format'] == 'tinybrain.table-sizes.v1' and report['batch_size'] == study['BATCH']
            and report['os_cache_flushed'] is False and report['corpus'] in ('padded', 'identifiers')
            and report['sst_compression'] in ('none', 'zstd')
            and [t['writer'] for t in trials] == ORDER, 'Missing or reordered trials')
    first, batches, samples = report['seed_records'], report['batches'], report['samples']
    require(all(map(positive, (first, batches, samples))) and first <= 1_000_256
            and batches <= 31_250 and samples <= 1000, 'Invalid workload')
    stop = first + batches * report['batch_size']
    selected = capacity['indices'](stop, samples)

    def checksum(indices):
        h = hashlib.sha256()
        for i in indices:
            h.update(search['observation'](i, report['corpus'])[2])
        return h.hexdigest()

    added, sampled = checksum(range(first, stop)), checksum(selected)
    for trial in trials:
        times = checker['timings'](trial['store_requests'], batches)
        require(positive(trial['elapsed_ns']) and positive(trial['store_elapsed_ns'])
                and math.isfinite(trial['writer_user_seconds'] + trial['writer_system_seconds'])
                and trial['store_elapsed_ns'] >= sum(times) and trial['added_sha256'] == added
                and trial['writer_user_seconds'] > 0 and trial['writer_system_seconds'] >= 0,
                'Inconsistent writes')
        snapshot, jobs = trial['snapshot'], trial['jobs']
        checker['check_snapshot'](snapshot, None, selected, sampled, len(selected),
                                  trial['elapsed_ns'] - trial['store_elapsed_ns'])
        records = snapshot['backup_storage']['components']['compactions']
        require((jobs['records'], jobs['bytes']) == (records['files'], records['bytes'])
                and 0 <= jobs['outputs_reused'] <= jobs['outputs_resumed'] <= jobs['outputs_saved']
                and sum(jobs['jobs_by_distinct_running_workers'].values()) == jobs['jobs_seen']
                and 0 <= jobs['pending_at_end'] <= jobs['jobs_seen'] and jobs['observed_failed'] == 0, 'Inconsistent compaction records or failed job')


def summarize(report):
    print('KiB   Store s   CPU s   p95 ms   Active   Engine manifests MiB   Backup MiB   Files   Pending')
    for t in report['trials']:
        s = t['snapshot']
        b = s['backup_storage']
        cpu = t['writer_user_seconds'] + t['writer_system_seconds']
        p95 = t['store_requests'].get('p95_ns')
        latency = f'{p95 / 1e6:.1f}' if p95 else '-'
        print(f"{t['writer']:3} {t['store_elapsed_ns']/1e9:9.2f} {cpu:7.2f} {latency:>8} "
              f"{s['tables']['active']['files']:8} {b['components']['manifest']['bytes']/2**20:22.2f} "
              f"{b['total_bytes']/2**20:12.2f} {s['payload_files']:7} {t['jobs']['pending_at_end']:9}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser('check', help='validate and summarize a saved report')
    check.add_argument('report', type=Path)
    run = commands.add_parser('run', help='use only trusted test executables and a synthetic seed')
    for name in ('binary', 'table-probe', 'jobs-probe', 'writers', 'seed'):
        run.add_argument('--' + name, type=Path, required=True)
    run.add_argument('--batches', type=int, default=256)
    run.add_argument('--samples', type=int, default=100)
    args = parser.parse_args()
    if not __debug__:
        parser.error('enable Python assertions')
    if args.command == 'check':
        data = json.loads(args.report.read_bytes())
        validate(data)
        summarize(data)
    else:
        if sys.platform != 'linux' or not (1 <= args.batches <= 31_250 and 1 <= args.samples <= 1000):
            parser.error('run on Linux with 1..31250 batches and 1..1000 samples')
        # Execute the exact files we hash, even for a path such as ./tinybrain.
        args.binary = args.binary.resolve(strict=True)
        args.table_probe = args.table_probe.resolve(strict=True)
        args.jobs_probe = args.jobs_probe.resolve(strict=True)
        args.writers = args.writers.resolve(strict=True)
        data = exercise(args)
        validate(data)
        print(json.dumps(data))
