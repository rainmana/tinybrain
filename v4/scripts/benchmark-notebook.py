"""Measure a trusted Linux build on new synthetic notebooks. No user data paths."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, read, run


def sample(i):
    key = f'sample-{i:07}'
    token = f'quartz{i:07}'
    body = f'Field observation {key} lot {token}\n'.encode()
    return key, token, body.ljust(256, b' ')


def summary(times):
    ordered = sorted(times)
    n = len(times)
    result = {'count': n, 'samples_ns': times}
    if n >= 100:
        for percentile in (50, 95, 99):
            result[f'p{percentile}_ns'] = ordered[(percentile * n + 99) // 100 - 1]
    return result


def tree_bytes(path):
    return sum(p.stat().st_size for p in path.rglob('*') if p.is_file())


def measure(binary, version, root, records, reads, retries, batch_size=1, records_per_second=None):
    live = root / 'live'
    owner = read(binary, '--data-dir', live, 'init')['engagement_id']
    times = {}

    def timed(label, fn, *args):
        start = time.perf_counter_ns()
        reply = fn(*args)
        elapsed = time.perf_counter_ns() - start
        if label:
            times.setdefault(label, []).append(elapsed)
        return reply

    def call(request, label, name, **arguments):
        reply = timed(label, request, 'tools/call', {'name': name, 'arguments': arguments})['result']
        assert not reply.get('isError'), reply
        return reply['structuredContent']

    corpus = hashlib.sha256()
    with mcp_client(binary, live, os.environ.copy(), allow_write=True, expected_version=version) as request:
        started = previous = time.perf_counter_ns()
        store_offsets = []
        for start in range(0, records, batch_size):
            items, expected = [], []
            for i in range(start, min(start + batch_size, records)):
                key, _, body = sample(i)
                corpus.update(body)
                items.append(dict(id=key, source='fieldbook', content_base64=base64.b64encode(body).decode()))
                expected.append(dict(engagement_id=owner, observation_id=key, source='fieldbook',
                                     sha256=hashlib.sha256(body).hexdigest(), bytes=len(body), created=True))
            # Model a producer filling one request at a time. A slow write can
            # delay the next send, but never leads to a catch-up burst.
            if records_per_second:
                due = previous + len(items) * 1_000_000_000 // records_per_second
                remaining = due - time.perf_counter_ns()
                if remaining > 0:
                    time.sleep(remaining / 1_000_000_000)
            previous = time.perf_counter_ns()
            store_offsets.append(previous - started)
            if batch_size == 1:
                reply = call(request, 'store', 'store_observation', **items[0])
                assert reply == expected[0]
            else:
                reply = call(request, 'store', 'store_observations', observations=items)
                assert reply == dict(engagement_id=owner, observations=expected)

        store_elapsed = time.perf_counter_ns() - started

    sizes = {'engagement': tree_bytes(live)}
    backup_inventory = []
    for i in range(3):
        backup, restored = root / f'backup-{i}', root / f'restored-{i}'
        saved = timed('backup', read, binary, '--data-dir', live, 'backup', '--into', backup)
        inventory = dict(files=saved['files'], manifest_bytes=(backup / 'manifest.json').stat().st_size)
        if version == VERSION:
            verified = read(binary, 'verify-backup', backup, '--storage')
            usage = verified.pop('storage')
            assert usage['manifest_bytes'] == inventory['manifest_bytes']
            assert usage['total_bytes'] == tree_bytes(backup)
            inventory['storage'] = usage
        else:
            verified = read(binary, 'verify-backup', backup)
        assert saved['engagement_id'] == owner and verified == saved
        assert timed('restore', read, binary, '--data-dir', restored, 'restore', '--from', backup) == saved
        backup_inventory.append(inventory)
    sizes.update(backup=tree_bytes(backup), restored=tree_bytes(restored))
    live.rename(root / 'offline')
    for _ in range(5):
        state = timed('fresh_process_doctor', read, binary, '--data-dir', restored, 'doctor')
        assert state['engagement_id'] == owner and state['counts'] == dict(observations=records, artifacts=records)

    with mcp_client(binary, restored, os.environ.copy(), expected_version=version) as request:
        # Warm up with the first item, then sample across the insertion order.
        for i in range(-1, reads):
            key, token, body = sample(max(i, 0) * (records - 1) // max(1, reads - 1))
            exact = call(request, 'read' if i >= 0 else None, 'read_artifact', id=key)
            assert exact['observation_id'] == key and exact['engagement_id'] == owner
            assert base64.b64decode(exact['content_base64'], validate=True) == body
            assert exact['sha256'] == hashlib.sha256(body).hexdigest()
            hits = call(request, 'search' if i >= 0 else None, 'search_observations', query=token)['hits']
            assert [(hit['key'], hit['source']) for hit in hits] == [(key, 'fieldbook')]
    if retries:
        with mcp_client(binary, restored, os.environ.copy(), allow_write=True, expected_version=version) as request:
            for i in range(-1, reads):
                key, _, body = sample(max(i, 0) * (records - 1) // max(1, reads - 1))
                result = call(request, 'retry' if i >= 0 else None, 'store_observation', id=key,
                              source='fieldbook', content_base64=base64.b64encode(body).decode())
                assert result == dict(engagement_id=owner, observation_id=key, source='fieldbook',
                                      sha256=hashlib.sha256(body).hexdigest(), bytes=len(body), created=False)
        assert read(binary, '--data-dir', restored, 'doctor') == state
    return dict(records=records, batch_size=batch_size, bytes_per_record=256,
                corpus_sha256=corpus.hexdigest(), records_per_second_limit=records_per_second,
                store_elapsed_ns=store_elapsed, store_request_offsets_ns=store_offsets,
                logical_bytes=sizes, backup_inventory=backup_inventory,
                operations={k: summary(v) for k, v in times.items()})


def main():
    if not __debug__ or sys.platform != 'linux':
        raise SystemExit('This exercise requires Linux with Python assertions enabled')
    import resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--expected-version', default=VERSION, help='CLI and MCP version, defaults to Cargo.toml')
    parser.add_argument('--records', type=int, default=1000)
    parser.add_argument('--reads', type=int, default=100)
    parser.add_argument('--batch-size', type=int, default=1,
                        help='observations per store request (1 to 32, defaults to the single-item tool)')
    parser.add_argument('--records-per-second', type=int,
                        help='pace input before each request, including the first (default unpaced)')
    parser.add_argument('--sst-compression', choices=('none', 'zstd'), default='none',
                        help='table compression for this run, overriding the inherited setting')
    parser.add_argument('--retries', action='store_true', help='also retry each sampled record on the restored copy')
    args = parser.parse_args()
    if not 1 <= args.reads <= args.records <= 1_000_000:
        parser.error('require 1 <= reads <= records <= 1000000')
    if not 1 <= args.batch_size <= 32:
        parser.error('require 1 <= batch-size <= 32')
    if args.records_per_second is not None and not 1 <= args.records_per_second <= 1_000_000:
        parser.error('require 1 <= records-per-second <= 1000000')
    if args.sst_compression != 'none' and args.expected_version != VERSION:
        parser.error('compression comparisons require a binary matching this checkout')
    os.environ['TINYBRAIN_SST_COMPRESSION'] = args.sst_compression
    binary = args.binary.resolve(strict=True)
    assert run(binary, '--version').decode().strip() == f'tinybrain {args.expected_version}'
    sha = digest(binary)
    with tempfile.TemporaryDirectory(prefix='tinybrain-benchmark-') as work:
        result = measure(binary, args.expected_version, Path(work), args.records, args.reads, args.retries,
                         args.batch_size, args.records_per_second)
    assert digest(binary) == sha
    cpu = next((s.partition(':')[2].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
                if s.startswith('model name')), None)
    host = dict(system=platform.system(), kernel=platform.release(), machine=platform.machine(),
                cpu=cpu, allowed_cpus=len(os.sched_getaffinity(0)), python=platform.python_version())
    for name in ('cpu.max', 'memory.max'):
        limit = Path('/sys/fs/cgroup') / name
        if limit.is_file():
            host[name] = limit.read_text().strip()
    print(json.dumps(dict(format='tinybrain.notebook-benchmark.v1', host=host, version=args.expected_version,
                          benchmark_sha256=digest(Path(__file__)), binary_sha256=sha, clients=1,
                          mcp_client_sha256=digest(Path(__file__).with_name('mcp_test_client.py')),
                          sst_compression=args.sst_compression, warmups_per_read_operation=1,
                          peak_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                          **result)))


if __name__ == '__main__':
    main()
