"""Compare the same searches in new and reused MCP processes on a synthetic restore."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import sys
import tempfile
import time

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, extract_binary, file_hashes, read, run

NOTEBOOK = Path(__file__).with_name('benchmark-notebook.py')
notebook = runpy.run_path(str(NOTEBOOK))
sample, summary, tree_bytes = notebook['sample'], notebook['summary'], notebook['tree_bytes']


def call(client, name, **arguments):
    params = dict(name=name, arguments=arguments)
    start = time.perf_counter_ns()
    reply = client('tools/call', params, timeout=60)
    end = time.perf_counter_ns()
    result = reply['result']
    assert not result.get('isError'), result
    return result['structuredContent'], start, end


def observation(i, corpus):
    key, token, padded = sample(i)
    if corpus == 'padded':
        return key, token, padded
    # Keep the search term and byte count identical, but give the index twelve
    # more distinct words per record instead of a long run of spaces.
    assert corpus == 'identifiers'
    words = hashlib.shake_256(key.encode()).hexdigest(96)
    body = padded.rstrip(b' ') + ' '.join(words[j:j+16] for j in range(0, len(words), 16)).encode()
    assert len(body) <= len(padded)
    return key, token, body.ljust(len(padded))


def populate(client, owner, records, batch_size, corpus_name, *, first=0, corpus=None):
    if corpus is None:
        corpus = hashlib.sha256()
    timings = []
    started = time.perf_counter_ns()
    for offset in range(first, records, batch_size):
        items, expected = [], []
        for i in range(offset, min(offset + batch_size, records)):
            key, _, body = observation(i, corpus_name)
            corpus.update(body)
            items.append(dict(id=key, source='fieldbook', content_base64=base64.b64encode(body).decode()))
            expected.append(dict(engagement_id=owner, observation_id=key, source='fieldbook', created=True,
                                 bytes=len(body), sha256=hashlib.sha256(body).hexdigest()))
        result, start, end = call(client, 'store_observations', observations=items)
        assert result == dict(engagement_id=owner, observations=expected)
        timings.append(end - start)
    elapsed = time.perf_counter_ns() - started
    return dict(corpus_sha256=corpus.hexdigest(), store_elapsed_ns=elapsed, store_requests=summary(timings))


def verify_originals(client, owner, records, corpus_name, *, indices=None):
    actual = hashlib.sha256()
    if indices is None:
        indices = range(records)
    for offset in range(0, len(indices), 32):
        group = [observation(i, corpus_name) for i in indices[offset:offset + 32]]
        result, _, _ = call(client, 'read_artifacts', ids=[key for key, _, _ in group])
        assert result['engagement_id'] == owner
        for row, (key, _, expected) in zip(result['observations'], group, strict=True):
            body = base64.b64decode(row['content_base64'], validate=True)
            assert row['engagement_id'] == owner and row['observation_id'] == key
            assert row['source'] == 'fieldbook' and row['bytes'] == len(expected)
            assert body == expected and row['sha256'] == hashlib.sha256(expected).hexdigest()
            actual.update(body)
    return actual.hexdigest()


def search(client, key, token):
    result, start, end = call(client, 'search_observations', query=token)
    assert [(hit['key'], hit['source']) for hit in result['hits']] == [(key, 'fieldbook')]
    return result, start, end


def compare(binary, restored, records, queries):
    # Only one outstanding request. Alternate which server sees a term first.
    # The filesystem cache stays intact across processes.
    env = os.environ.copy()
    indices = [i * (records - 1) // max(1, queries - 1) for i in range(queries)]
    startup, fresh, total, reused = [], [], [], []
    with mcp_client(binary, restored, env) as reader:
        search(reader, *sample(0)[:2])  # Exclude a single warmup on the reused process.
        for pair, index in enumerate(indices):
            key, token, _ = sample(index)
            if pair % 2:
                warm, begin, finish = search(reader, key, token)
            launch = time.perf_counter_ns()
            with mcp_client(binary, restored, env) as new:
                first, start, end = search(new, key, token)
            if pair % 2 == 0:
                warm, begin, finish = search(reader, key, token)
            assert first == warm
            startup.append(start - launch)
            fresh.append(end - start)
            total.append(end - launch)
            reused.append(finish - begin)
    return dict(queries=queries, indices=indices, fresh_first_on_even_pairs=True, reused_warmups=1,
                fresh_before_request=summary(startup), fresh_request=summary(fresh),
                fresh_through_reply=summary(total), reused_request=summary(reused))


def inspect_tables(probe, restored, storage):
    script = Path(__file__).with_name('rehearse-ingestion.py')
    source = script.resolve().parents[1] / 'examples/active_tables.rs'
    inputs = dict(probe_sha256=probe, probe_source_sha256=source, inventory_script_sha256=script)
    hashes = {key: digest(path) for key, path in inputs.items()}
    inventory = runpy.run_path(str(script))['inventory']
    tables, _ = inventory(probe, restored, storage, previous=None)
    assert 0 <= tables['checkpoint_manifests'] <= tables['checkpoints']
    compacted = storage['components'].get('compacted', dict(files=0, bytes=0))
    for key in ('files', 'bytes'):
        assert sum(tables[group][key] for group in ('active', 'checkpoint_only', 'other')) == compacted[key]
    assert hashes == {key: digest(path) for key, path in inputs.items()}
    return dict(tables=tables, **hashes)


def exercise(binary, root, records, queries, batch_size, probe, corpus):
    import resource

    live, backup, restored = (root / name for name in ('live', 'backup', 'restored'))
    owner = read(binary, '--data-dir', live, 'init')['engagement_id']
    with mcp_client(binary, live, os.environ.copy(), allow_write=True) as writer:
        writes = populate(writer, owner, records, batch_size, corpus)
    started = time.perf_counter_ns()
    saved = read(binary, '--data-dir', live, 'backup', '--into', backup)
    backup_ns = time.perf_counter_ns() - started
    assert saved['engagement_id'] == owner
    live.rename(root / 'offline')
    verified = read(binary, 'verify-backup', backup, '--storage')
    storage = verified.pop('storage')
    assert verified == saved and storage['total_bytes'] == tree_bytes(backup)
    started = time.perf_counter_ns()
    receipt = read(binary, '--data-dir', restored, 'restore', '--from', backup)
    restore_ns = time.perf_counter_ns() - started
    assert receipt == saved
    before = file_hashes(restored)
    manifest = json.loads((backup / 'manifest.json').read_bytes())['files']
    assert len(before) == saved['files'] and before == {Path(name): sha for name, sha in manifest.items()}
    state = read(binary, '--data-dir', restored, 'doctor')
    assert state['engagement_id'] == owner and state['counts'] == dict(observations=records, artifacts=records)
    with mcp_client(binary, restored, os.environ.copy()) as reader:
        restored_sha = verify_originals(reader, owner, records, corpus)
    assert restored_sha == writes['corpus_sha256']
    searches = compare(binary, restored, records, queries)
    # Keep the optional manifest decoder out of timing and peak RSS measurements.
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    inventory = inspect_tables(probe, restored, storage) if probe else {}
    assert file_hashes(restored) == before
    return dict(peak_child_rss_kib=peak, records=records, bytes_per_record=256, batch_size=batch_size, **writes,
                backup_ns=backup_ns, restore_ns=restore_ns, backup_storage=storage,
                restored_files=len(before), restored_corpus_sha256=restored_sha,
                restored_files_unchanged=True, searches=searches, **inventory)


def host_info():
    cpu = next((line.partition(':')[2].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                if line.startswith('model name')), None)
    host = dict(system=platform.system(), kernel=platform.release(), machine=platform.machine(),
                cpu=cpu, allowed_cpus=len(os.sched_getaffinity(0)), python=platform.python_version())
    for name in ('cpu.max', 'memory.max'):
        limit = Path('/sys/fs/cgroup') / name
        if limit.is_file():
            host[name] = limit.read_text().strip()
    return host


def main():
    if not __debug__ or sys.platform != 'linux':
        raise SystemExit('Run on Linux with Python assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path, help='trusted binary or, with --target, a verified native ZIP')
    parser.add_argument('--target', help='Linux target triple in the ZIP')
    parser.add_argument('--records', type=int, default=1000)
    parser.add_argument('--queries', type=int, default=100, help='paired searches across the insertion order')
    parser.add_argument('--batch-size', type=int, default=32, help='records per store_observations call')
    parser.add_argument('--sst-compression', choices=('none', 'zstd'), default='none',
                        help='compression for new SSTs (default: none)')
    parser.add_argument('--corpus', choices=('padded', 'identifiers'), default='padded',
                        help='pad each text record with spaces or twelve synthetic identifiers')
    parser.add_argument('--table-probe', type=Path, metavar='PATH',
                        help='inventory restored SSTs using the trusted active_tables example from this checkout')
    args = parser.parse_args()
    if not 1 <= args.queries <= args.records <= 1_000_000 or not 1 <= args.batch_size <= 32:
        parser.error('require 1 <= queries <= records <= 1000000 and 1 <= batch-size <= 32')
    if args.target is not None and args.target != f'{platform.machine()}-unknown-linux-gnu':
        parser.error('--target must match the host Linux architecture')
    probe = args.table_probe.resolve() if args.table_probe else None
    if probe and not (probe.is_file() and os.access(probe, os.X_OK)):
        parser.error('--table-probe must be an executable file')
    sources = ('benchmark-search.py', 'benchmark-notebook.py', 'mcp_test_client.py', 'upgrade_packages.py')
    scripts_sha256 = {name: digest(Path(__file__).with_name(name)) for name in sources}
    build = args.build.resolve(strict=True)
    archive_sha = digest(build) if args.target else None
    os.environ['TINYBRAIN_SST_COMPRESSION'] = args.sst_compression
    with tempfile.TemporaryDirectory(prefix='tinybrain-search-benchmark-') as work:
        root = Path(work)
        if args.target:
            binary = extract_binary(build, root / 'bin', args.target, VERSION)
        else:
            binary = build
            assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
        sha = digest(binary)
        result = exercise(binary, root, args.records, args.queries, args.batch_size, probe, args.corpus)
        assert digest(binary) == sha
        if args.target:
            assert digest(build) == archive_sha
    print(json.dumps(dict(format='tinybrain.search-benchmark.v1', version=VERSION, host=host_info(),
                          target=args.target, candidate_zip_sha256=archive_sha,
                          binary_sha256=sha, scripts_sha256=scripts_sha256,
                          concurrent_requests=1, os_cache_flushed=False, corpus=args.corpus,
                          sst_compression=args.sst_compression,
                          **result)))


if __name__ == '__main__':
    main()
