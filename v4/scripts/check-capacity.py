"""Validate a complete synthetic capacity run and summarize backup headroom."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

from storage_evidence import check_backup, positive, require

capacity = runpy.run_path(str(Path(__file__).with_name('benchmark-capacity.py')))
search = capacity['search']


def timings(report, count):
    values = report['samples_ns']
    require(len(values) == count and all(map(positive, values)) and report == search['summary'](values),
            'Missing or inconsistent timing samples')
    return values


def check_snapshot(row, previous, selected, expected, count, elapsed):
    require(row['originals_checked'] == count and row['checked_sha256'] == expected
            and row['restored_files_unchanged'] is True, 'Missing restored originals or changed files')
    phases = [row[k] for k in ('backup_ns', 'verify_ns', 'restore_ns', 'read_ns')]
    require(all(map(positive, phases)),
            'Missing backup, restore or read timings')
    storage = row['backup_storage']
    check_backup(storage, row['payload_files'])
    tables = row['tables']
    for group in ['active', 'checkpoint_only', 'other'] + (['added', 'disappeared'] if previous else []):
        part = tables[group]
        require(all(type(part[k]) is int and part[k] >= 0 for k in ('files', 'bytes'))
                and bool(part['files']) == bool(part['bytes']), 'Invalid table inventory')
    capacity['validate_tables'](tables, storage, previous)
    retained = storage['components']['compacted']
    if previous:
        before = previous['components']['compacted']
        require(all(tables['added'][k] <= retained[k] and tables['disappeared'][k] <= before[k]
                    for k in ('files', 'bytes')), 'Table turnover exceeds inventory')
    require(0 <= tables['checkpoint_manifests'] <= tables['checkpoints']
            and 0 <= row['duplicate_tables'] < retained['files']
            and bool(row['duplicate_tables']) == bool(row['duplicate_bytes'])
            and 0 <= row['duplicate_bytes'] <= retained['bytes'], 'Inconsistent table counts')
    queries = row['searches']
    n = len(selected)
    require(queries['indices'] == selected and queries['queries'] == n
            and queries['fresh_first_on_even_pairs'] is True and queries['reused_warmups'] == 1,
            'Unexpected search coverage')
    launch = timings(queries['fresh_before_request'], n)
    fresh = timings(queries['fresh_request'], n)
    total = timings(queries['fresh_through_reply'], n)
    reused = timings(queries['reused_request'], n)
    require(sum(phases) + sum(total) + sum(reused) <= elapsed, 'Snapshot timings exceed elapsed time')
    require(total == [a + b for a, b in zip(launch, fresh)], 'Inconsistent launch times')


def validate(rows, inputs=None):
    require(len(rows) >= 4 and rows[0]['event'] == 'start' and rows[-1]['event'] == 'complete',
            'Incomplete capacity run')
    header, finish = rows[0], rows[-1]
    stops = header['milestones']
    idle = header['after_idle_seconds']
    require(header['format'] == 'tinybrain.capacity.v1' and header['corpus'] in ('padded', 'identifiers')
            and header['batch_size'] == capacity['BATCH'] and header['bytes_per_record'] == 256
            and header['sst_compression'] in ('none', 'zstd') and header['os_cache_flushed'] is False
            and stops and all(positive(n) for n in stops) and stops == sorted(set(stops)) and stops[-1] <= 1_000_000
            and positive(header['samples']) and header['samples'] <= 1000 and type(idle) is int and idle >= 0,
            'Unexpected workload')
    if inputs is not None:
        require(header['version'] == capacity['VERSION'] and all(header[k] == v for k, v in inputs.items()),
                'Capacity run covers a different build or script')
    last = stops[-1]
    if idle:
        stops = stops + [last + capacity['AFTER_IDLE']]
    require(len(rows) == 2 * len(stops) + 2, 'Missing or additional events')
    first = elapsed = 0
    previous = None
    corpus = hashlib.sha256()

    def body(i):
        return search['observation'](i, header['corpus'])[2]

    for number, stop in enumerate(stops):
        write, snapshot = rows[1 + 2 * number:3 + 2 * number]
        require(write['event'] == 'written' and snapshot['event'] == 'snapshot'
                and write['records'] == snapshot['records'] == stop, 'Unexpected milestone order')
        times = timings(write['store_requests'], (stop - first + header['batch_size'] - 1) // header['batch_size'])
        require(elapsed <= write['start_ns'] < write['closed_ns'] < snapshot['elapsed_ns']
                and sum(times) <= write['store_elapsed_ns'] <= write['closed_ns'] - write['start_ns'],
                'Unexpected write timings')
        if first == last:
            require(write['start_ns'] - rows[2 * number - 1]['closed_ns'] >= idle * 1_000_000_000,
                    'Insufficient time after last write')
        for i in range(first, stop):
            corpus.update(body(i))
        require(write['corpus_sha256'] == corpus.hexdigest(), 'Unexpected original corpus')
        selected = capacity['indices'](stop, header['samples'])
        expected = corpus.hexdigest() if stop == last else hashlib.sha256(b''.join(map(body, selected))).hexdigest()
        check_snapshot(snapshot, previous, selected, expected, stop if stop == last else len(selected),
                       snapshot['elapsed_ns'] - write['closed_ns'])
        first, elapsed, previous = stop, snapshot['elapsed_ns'], snapshot['backup_storage']
    require(finish['records'] == stops[-1] and finish['elapsed_ns'] >= elapsed
            and positive(finish['peak_child_rss_kib']), 'Incomplete final measurement')


def main():
    if not __debug__:
        raise SystemExit('Enable Python assertions for capacity checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--binary', type=Path, help='also check executable, probe and script hashes')
    parser.add_argument('--table-probe', type=Path)
    args = parser.parse_args()
    if bool(args.binary) != bool(args.table_probe):
        parser.error('provide --binary and --table-probe together')
    with args.results.open(encoding='utf-8') as f:
        rows = [json.loads(line) for line in f]
    validate(rows, capacity['inputs'](args) if args.binary else None)
    print('Records   Backup MiB     Files   Files left   Manifest bytes left    Active   Checkpoint only    Other')
    for row in rows[2:-1:2]:
        s, t = row['backup_storage'], row['tables']
        print(f"{row['records']:7}   {s['total_bytes']/2**20:10.2f}   {row['payload_files']:7}   "
              f"{s['remaining_files']:10}   {s['remaining_manifest_bytes']:19}   {t['active']['files']:7}   "
              f"{t['checkpoint_only']['files']:15}   {t['other']['files']:6}")


if __name__ == '__main__':
    main()
