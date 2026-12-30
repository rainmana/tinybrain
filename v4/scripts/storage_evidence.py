"""Check the two Linux package rehearsals without imposing a performance budget."""
import json

from upgrade_evidence import script_hashes


# The deterministic 1,000-record fieldbook fixture in benchmark-notebook.py.
CORPUS = 'd2e7a4d0ea26473ada5905475793f048fff4c057699db5a59c37e7474f8aeb98'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive(value):
    return type(value) is int and value > 0


def samples(summary, count):
    values = summary['samples_ns']
    require(summary['count'] == len(values) == count and all(map(positive, values)),
            'Missing elapsed times')
    if count == 100:
        ordered = sorted(values)
        for p in (50, 95, 99):
            require(summary[f'p{p}_ns'] == ordered[p - 1], 'Inconsistent search percentile')
    return values


def check_interruptions(report):
    require(report['synthetic'] is True and report['wal_delay_ms'] == 100,
            'Expected a synthetic notebook with delayed WAL directory sync')
    require([w['acknowledged'] for w in report['writes']] == [1, 3], 'Missing acknowledged writes')
    for w in report['writes']:
        require(positive(w['delayed_syncs']) and w['elapsed_ns'] >= 100_000_000, 'No delayed sync')
    trials = report['trials']
    require([t['interrupted_directory'] for t in trials] == ['wal', 'compacted'],
            'Both interrupted batches are required')
    for t in trials:
        # A writer killed before replying leaves the whole batch present or absent.
        count = t['before_retry']
        require(count in (4, 8) and t['pending_visible'] is (count == 8)
                and t['retry_created'] is (count == 4), 'Inconsistent retry after interrupted batch')
        require(t['restored_originals'] == 9 and positive(t['backup_files_rehashed'])
                and t['read_files_unchanged'] is True and t['replay_files_unchanged'] is True
                and t['search_verified'] is True, 'Missing read, retry or restore checks')


def check_backup(storage, files):
    parts = storage.get('components', {}).values()
    require(parts and all(positive(part['files']) and part['bytes'] >= 0 for part in parts),
            'Missing backup components')
    manifest = storage['manifest_bytes']
    payload = storage['payload_bytes']
    require(positive(files) and positive(payload) and positive(manifest)
            and sum(p['files'] for p in parts) == files
            and sum(p['bytes'] for p in parts) == payload
            and payload + manifest == storage['total_bytes'], 'Inconsistent backup inventory')
    require(files <= 50_000 and storage['remaining_files'] == 50_000 - files
            and manifest <= 16 * 1024 * 1024
            and storage['remaining_manifest_bytes'] == 16 * 1024 * 1024 - manifest,
            'Inconsistent backup limits')


def check_search(report):
    require(report['corpus'] == 'padded' and report['records'] == 1000
            and report['batch_size'] == 32 and report['bytes_per_record'] == 256
            and report['corpus_sha256'] == report['restored_corpus_sha256'] == CORPUS
            and report['restored_files_unchanged'] is True, 'Unexpected search corpus or restore result')
    writes = samples(report['store_requests'], 32)
    require(report['store_elapsed_ns'] >= sum(writes) and positive(report['peak_child_rss_kib'])
            and positive(report['backup_ns']) and positive(report['restore_ns']),
            'Missing write, memory or backup measurements')
    check_backup(report['backup_storage'], report['restored_files'])
    searches = report['searches']
    require(report['os_cache_flushed'] is False and report['concurrent_requests'] == 1
            and searches['queries'] == 100 and searches['indices'] == [i * 999 // 99 for i in range(100)]
            and searches['fresh_first_on_even_pairs'] is True and searches['reused_warmups'] == 1,
            'Expected 100 paired searches on the same restored notebook')
    start = samples(searches['fresh_before_request'], 100)
    request = samples(searches['fresh_request'], 100)
    total = samples(searches['fresh_through_reply'], 100)
    samples(searches['reused_request'], 100)
    require(total == [a + b for a, b in zip(start, request)], 'Inconsistent fresh process timings')


def check_storage(directory, target, version, binary_hash, zip_hash):
    for name, scripts, check in (
            ('slow-storage', ('test-slow-storage.py',), check_interruptions),
            ('search-benchmark', ('benchmark-search.py', 'benchmark-notebook.py'), check_search)):
        data = json.loads((directory / f'{name}.json').read_bytes())
        expected = script_hashes((*scripts, 'mcp_test_client.py', 'upgrade_packages.py'))
        machine = data['machine'] if name == 'slow-storage' else data['host']['machine']
        require(data['format'] == f'tinybrain.{name}.v1' and data['version'] == version
                and target == data['target'] == f'{machine}-unknown-linux-gnu'
                and data['candidate_zip_sha256'] == zip_hash and data['binary_sha256'] == binary_hash
                and data['sst_compression'] == 'zstd' and data['scripts_sha256'] == expected,
                f'{name} covers a different package, architecture or test')
        check(data)
