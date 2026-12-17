"""Time recovery near table creation in disposable Linux notebooks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from mcp_test_client import VERSION
from upgrade_packages import digest, file_hashes, read, run


def write(binary, live, owner, key, body, watch=False):
    """Optionally interrupt a short-lived writer when two new table names appear."""
    tables = live / 'engagement' / 'compacted'
    before = set(tables.glob('*.sst')) if watch else None
    requested = False
    started = time.monotonic_ns()
    with subprocess.Popen([binary, '--data-dir', live, 'observation', 'put', key,
                           '--source', 'journal'], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            process.stdin.write(body)
            process.stdin.close()
            process.stdin = None
            while watch and process.poll() is None:
                if len(set(tables.glob('*.sst')) - before) >= 2:
                    requested = True
                    process.kill()
                    break
                if time.monotonic_ns() - started > 90_000_000_000:
                    raise TimeoutError('Timed out waiting for the writer')
                time.sleep(0.002)
            out, err = process.communicate(timeout=90)
        finally:
            if process.poll() is None:
                process.kill()
    elapsed = time.monotonic_ns() - started
    killed = process.returncode == -signal.SIGKILL and requested
    if not killed and process.returncode:
        raise RuntimeError(err.decode(errors='replace'))
    receipt = None
    if out or not killed:
        receipt = json.loads(out)
        assert type(receipt['created']) is bool
        assert receipt == dict(engagement_id=owner, observation_id=key, source='journal',
                               sha256=hashlib.sha256(body).hexdigest(), bytes=len(body),
                               created=receipt['created'])
    return killed, receipt, elapsed


def inspect_interruption(binary, live, owner, key, expected):
    """Check the crashed notebook before a retry can recover or change it."""
    started = time.monotonic_ns()
    before = file_hashes(live)
    state = read(binary, '--data-dir', live, 'doctor')
    assert state['engagement_id'] == owner
    count = state['counts']['observations']
    assert count in (len(expected) - 1, len(expected))
    assert state['counts']['artifacts'] == count
    visible = count == len(expected)
    if visible:
        assert run(binary, '--data-dir', live, 'observation', 'get', key) == expected[key]
    assert before and file_hashes(live) == before
    return dict(visible_before_retry=visible, files_checked=len(before),
                inspection_ns=time.monotonic_ns() - started)


def exercise(binary, root, stops, inspect_before_retry):
    live, backup, restored = (root / name for name in ('live', 'backup', 'restored'))
    owner = read(binary, '--data-dir', live, 'init')['engagement_id']
    trials = []
    expected = {}
    for index in range(8 * stops):
        key = f'record-{index}'
        body = f'Synthetic record {index}\n'.encode()
        expected[key] = body
        killed, original, _ = write(binary, live, owner, key, body, watch=True)
        if not killed:
            assert original['created']
            continue
        inspection = {}
        if inspect_before_retry:
            inspection = inspect_interruption(binary, live, owner, key, expected)
            if original:
                assert inspection['visible_before_retry']
        _, retry, retry_ns = write(binary, live, owner, key, body)
        if original:
            assert original['created']
        if original or inspection.get('visible_before_retry'):
            assert not retry['created']
        key = f'after-{index}'
        expected[key] = f'Next original {index}'.encode()
        _, following, next_write_ns = write(binary, live, owner, key, expected[key])
        assert following['created']
        trials.append(dict(index=index, reply_seen=bool(original), retry_created=retry['created'],
                           retry_ns=retry_ns, next_write_ns=next_write_ns, **inspection))
        if len(trials) == stops:
            break

    receipt = read(binary, '--data-dir', live, 'backup', '--into', backup)
    verified = read(binary, 'verify-backup', backup, '--storage')
    storage = verified.pop('storage')
    assert verified == receipt
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    live.rename(root / 'offline')
    state = read(binary, '--data-dir', restored, 'doctor')
    assert state['engagement_id'] == owner
    assert state['counts'] == dict(observations=len(expected), artifacts=len(expected))
    for key, body in expected.items():
        assert run(binary, '--data-dir', restored, 'observation', 'get', key) == body
    if len(trials) != stops:
        raise RuntimeError(f'Only caught {len(trials)} of {stops} requested stops. Repeat on a quieter host.')
    return dict(trials=trials, restored=len(expected), storage=storage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--sst-compression', choices=('none', 'zstd'), default='none')
    parser.add_argument('--stops', type=int, default=12)
    parser.add_argument('--inspect-before-retry', action='store_true',
                        help='verify read-only access after each stop, adding a delay before retry')
    args = parser.parse_args()
    if not sys.platform.startswith('linux') or not __debug__:
        parser.error('use Linux and Python with assertions enabled')
    if not 1 <= args.stops <= 100:
        parser.error('require 1 to 100 stops')
    binary = args.binary.resolve(strict=True)
    os.environ['TINYBRAIN_SST_COMPRESSION'] = args.sst_compression
    assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
    before = digest(binary)
    with tempfile.TemporaryDirectory(prefix='tinybrain-compaction-') as work:
        result = exercise(binary, Path(work), args.stops, args.inspect_before_retry)
    assert digest(binary) == before
    print(json.dumps(dict(format='tinybrain.compaction-rehearsal.v1', version=VERSION,
                          binary_sha256=before, script_sha256=digest(Path(__file__)),
                          codec=args.sst_compression, **result)))


if __name__ == '__main__':
    main()
