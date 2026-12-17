"""Check mixed uncompressed and Zstandard tables with the published Beta 2 reader."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import file_hashes, published_binary, read, run, unpack

BASELINE = '4.0.0-beta.2'


def check(old, new, root):
    live, backup, restored = (root / name for name in ('live', 'backup', 'restored'))
    owner = read(old, '--data-dir', live, 'init')['engagement_id']
    expected = {}

    def put(binary, path, key, body, codec):
        reply = subprocess.run(
            [binary, '--data-dir', path, 'observation', 'put', key, '--source', 'notebook'],
            input=body, capture_output=True, timeout=60, check=True,
            env=dict(os.environ, TINYBRAIN_SST_COMPRESSION=codec))
        assert json.loads(reply.stdout) == dict(engagement_id=owner, observation_id=key,
              source='notebook', sha256=hashlib.sha256(body).hexdigest(), bytes=len(body), created=True)
        expected[key] = body

    put(old, live, 'first', b'quartzfirst', 'none')
    # Use distinct short-lived writers to cross the engine's L0 file limit.
    for index in range(12):
        put(new, live, f'entry-{index}', f'quartzentry{index:03} '.encode().ljust(32768), 'zstd')
    put(new, live, 'binary', bytes(range(256)) * 4096, 'zstd')
    put(new, live, 'plain', b'quartzplain', 'none')

    def compare(binary, version, directory):
        state = read(binary, '--data-dir', directory, 'doctor')
        assert state['engagement_id'] == owner
        assert state['counts'] == dict(observations=len(expected), artifacts=len(expected))
        with mcp_client(binary, directory, os.environ.copy(), expected_version=version) as req:
            for key, body in expected.items():
                reply = req('tools/call', dict(name='read_artifact', arguments=dict(id=key)))
                item = reply['result']['structuredContent']
                assert item['engagement_id'] == owner and item['observation_id'] == key
                assert item['source'] == 'notebook' and item['sha256'] == hashlib.sha256(body).hexdigest()
                assert base64.b64decode(item['content_base64'], validate=True) == body
                if key != 'binary':
                    args = dict(query=body.decode().strip())
                    hits = req('tools/call', dict(name='search_observations', arguments=args))
                    assert [h['key'] for h in hits['result']['structuredContent']['hits']] == [key]

    compare(old, BASELINE, live)
    put(old, live, 'rollback', b'quartzrollback', 'none')
    before = file_hashes(live)
    compare(new, VERSION, live)
    saved = read(new, '--data-dir', live, 'backup', '--into', backup)
    assert file_hashes(live) == before == file_hashes(backup / 'payload')
    detailed = read(new, 'verify-backup', backup, '--storage')
    usage = detailed.pop('storage')
    assert detailed == saved and read(old, 'verify-backup', backup) == saved
    assert usage['total_bytes'] == sum(p.stat().st_size for p in backup.rglob('*') if p.is_file())
    assert read(old, '--data-dir', restored, 'restore', '--from', backup) == saved
    live.rename(root / 'offline')
    compare(old, BASELINE, restored)
    put(new, restored, 'after-restore', b'quartzafterrestore', 'zstd')
    compare(old, BASELINE, restored)

    # A private checkpoint must never mask damage to the latest disk version.
    # Corrupt only the disposable restore after both versions have checked it.
    latest = max((restored / 'engagement' / 'manifest').glob('*.manifest'))
    latest.write_bytes(b'invalid manifest')
    damaged = file_hashes(restored)
    rejected = root / 'rejected'
    for args in [('doctor',), ('observation', 'get', 'first'), ('backup', '--into', rejected)]:
        result = subprocess.run([new, '--data-dir', restored, *args], capture_output=True, timeout=60)
        assert result.returncode != 0 and not result.stdout and b'manifest' in result.stderr.lower()
        assert not rejected.exists() and file_hashes(restored) == damaged
    return len(expected)


def main():
    if not __debug__:
        raise SystemExit('Enable Python assertions for storage checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--built-binary', action='store_true', help='test a local candidate executable')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-beta2-storage-') as work:
        root = Path(work)
        if args.built_binary:
            old = published_binary(args.target, args.previous, root, BASELINE)
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, root, BASELINE)
        count = check(old, new, root)
    print(f'{args.target} checked {count} mixed originals with Beta 2 across reopen, restore and another write.')


if __name__ == '__main__':
    main()
