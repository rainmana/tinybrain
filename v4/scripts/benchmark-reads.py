"""Compare verified MCP reads on two restores of the same synthetic notebook."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, file_hashes, read, run


def inventory(directory):
    manifests = directory / 'engagement' / 'manifest'
    return {p.name: p.stat().st_size for p in manifests.glob('*.manifest')}


def measure(binary, directory, owner, expected, batch_size):
    keys = list(reversed(expected))
    samples = []
    # Hash outside the timers. Include startup and shutdown in the full
    # notebook check while keeping per-request manifest counts comparable.
    original = file_hashes(directory)
    with mcp_client(binary, directory, os.environ.copy()) as request:
        # Exclude the server's initial identity check in both cases.
        before = inventory(directory)
        for start in range(0, len(keys), batch_size):
            group = keys[start:start + batch_size]
            single = batch_size == 1
            tool = 'read_artifact' if single else 'read_artifacts'
            arguments = dict(id=group[0]) if single else dict(ids=group)
            begin = time.monotonic_ns()
            response = request('tools/call', dict(name=tool, arguments=arguments))['result']
            samples.append(time.monotonic_ns() - begin)
            assert not response.get('isError'), response
            result = response['structuredContent']
            assert result['engagement_id'] == owner
            rows = [result] if single else result['observations']
            for key, row in zip(group, rows, strict=True):
                assert row['engagement_id'] == owner and row['observation_id'] == key
                assert row['source'] == 'Field notes' and row['bytes'] == len(expected[key])
                assert row['sha256'] == hashlib.sha256(expected[key]).hexdigest()
                assert base64.b64decode(row['content_base64'], validate=True) == expected[key]
        after = inventory(directory)
    assert before and after
    added = after.keys() - before.keys()
    return dict(batch_size=batch_size, calls=len(samples), verified=len(keys),
                files_unchanged=(file_hashes(directory) == original),
                added_manifests=len(added), added_bytes=sum(after[k] for k in added),
                removed_manifests=len(before.keys() - after.keys()),
                request_total_ns=sum(samples), samples_ns=samples)


def compare(binary, root, records, size):
    source, backup = root / 'live', root / 'backup'
    owner = read(binary, '--data-dir', source, 'init')['engagement_id']
    expected = {f'note-{n}': f'Field note {n}\n'.encode().ljust(256) for n in range(records)}
    keys = list(expected)
    for start in range(0, records, 32):
        items = [dict(id=key, source='Field notes', content_base64=base64.b64encode(expected[key]).decode())
                 for key in keys[start:start + 32]]
        data = json.dumps(dict(observations=items)).encode()
        result = subprocess.run([binary, '--data-dir', source, 'observation', 'put-batch'],
                                input=data, capture_output=True, check=True, timeout=90)
        saved = json.loads(result.stdout)
        assert saved['engagement_id'] == owner
        assert [row['observation_id'] for row in saved['observations']] == [item['id'] for item in items]
        assert all(row['created'] for row in saved['observations'])
    receipt = read(binary, '--data-dir', source, 'backup', '--into', backup)
    assert read(binary, 'verify-backup', backup) == receipt
    source.rename(root / 'offline')
    results = []
    for batch in (1, size):
        path = root / f'restored-{batch}'
        assert read(binary, '--data-dir', path, 'restore', '--from', backup) == receipt
        results.append(measure(binary, path, owner, expected, batch))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--records', type=int, default=320)
    parser.add_argument('--batch-size', type=int, default=32)
    args = parser.parse_args()
    if not __debug__ or not 2 <= args.batch_size <= 32 or not args.batch_size <= args.records <= 4096:
        parser.error('enable assertions and use 2 to 32 per batch, at least one full batch and up to 4,096 records')
    binary = args.binary.resolve(strict=True)
    assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
    before = digest(binary)
    os.environ['TINYBRAIN_SST_COMPRESSION'] = 'none'
    with tempfile.TemporaryDirectory(prefix='tinybrain-reads-') as work:
        runs = compare(binary, Path(work), args.records, args.batch_size)
    assert digest(binary) == before
    print(json.dumps(dict(format='tinybrain.read-comparison.v1', version=VERSION,
                          binary_sha256=before, benchmark_sha256=digest(Path(__file__)),
                          records=args.records, bytes_per_record=256, runs=runs)))


if __name__ == '__main__':
    main()
