"""Upgrade a published Beta 2 backup and check rollback with mixed compression."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, file_hashes, package_workspace, published_binary, read, run, unpack
from upgrade_evidence import BETA2, scenario_hashes
from upgrade_notebook import NOTE, compare, extend, seed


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

    def compare_originals(binary, version, directory):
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

    compare_originals(old, BETA2, live)
    put(old, live, 'rollback', b'quartzrollback', 'none')
    before = file_hashes(live)
    compare_originals(new, VERSION, live)
    saved = read(new, '--data-dir', live, 'backup', '--into', backup)
    assert file_hashes(live) == before == file_hashes(backup / 'payload')
    detailed = read(new, 'verify-backup', backup, '--storage')
    usage = detailed.pop('storage')
    assert detailed == saved and read(old, 'verify-backup', backup) == saved
    assert usage['total_bytes'] == sum(p.stat().st_size for p in backup.rglob('*') if p.is_file())
    assert read(old, '--data-dir', restored, 'restore', '--from', backup) == saved
    live.rename(root / 'offline')
    compare_originals(old, BETA2, restored)
    put(new, restored, 'after-restore', b'quartzafterrestore', 'zstd')
    compare_originals(old, BETA2, restored)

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


def upgrade(old, new, root):
    source, backup, copy, rollback = (root / name for name in ('source', 'saved', 'copy', 'rollback'))
    paths = ['--data-dir', source]
    owner = read(old, *paths, 'init')['engagement_id']
    saved = seed(old, source, BETA2)
    updated = extend(old, source, saved, BETA2)
    original = read(old, *paths, 'backup', '--into', backup)
    assert original['engagement_id'] == owner and original['format'] == 'tinybrain.backup.v3'
    source.rename(root / 'offline-source')
    before = file_hashes(backup)
    assert read(old, 'verify-backup', backup) == original
    verified = read(new, 'verify-backup', backup, '--storage')
    assert verified.pop('storage')['total_bytes'] == sum(p.stat().st_size for p in backup.rglob('*') if p.is_file())
    assert verified == original
    assert read(new, '--data-dir', copy, 'restore', '--from', backup) == original
    files = file_hashes(backup / 'payload')
    assert file_hashes(copy) == files
    compare(new, copy, owner, {}, saved, version=VERSION, updated=updated)
    assert file_hashes(copy) == files

    # Change only the working copy. Confirm the old backup stays independent.
    data = b'Additional page.\x00'
    receipt = subprocess.check_output(
        [new, '--data-dir', copy, 'observation', 'put', 'extra', '--source', 'Fieldbook'],
        input=data, env=dict(os.environ, TINYBRAIN_SST_COMPRESSION='zstd'), timeout=60)
    assert json.loads(receipt)['created']
    batch = read(new, '--data-dir', copy, 'observation', 'get-batch', 'extra', 'note')
    assert batch['engagement_id'] == owner
    assert [row['observation_id'] for row in batch['observations']] == ['extra', 'note']
    assert [base64.b64decode(row['content_base64'], validate=True) for row in batch['observations']] == [data, NOTE]
    compare(new, copy, owner, {}, saved, version=VERSION, updated=updated)
    copy.rename(root / 'offline-copy')
    assert read(old, '--data-dir', rollback, 'restore', '--from', backup) == original
    compare(old, rollback, owner, {}, saved, version=BETA2, updated=updated)
    assert read(old, '--data-dir', rollback, 'doctor')['counts']['observations'] == 1
    assert file_hashes(backup) == before
    return dict(backup_format=original['format'], report_and_text_reproduced=True,
                read_files_unchanged=True, backup_unchanged=True, rollback_verified=True)


def main():
    if not __debug__:
        raise SystemExit('Enable Python assertions for storage checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--built-binary', action='store_true', help='test a local candidate executable')
    parser.add_argument('--receipt', type=Path, help='save the upgrade checks for release assembly')
    args = parser.parse_args()
    with package_workspace('tinybrain-beta2-storage-') as root:
        if args.built_binary:
            old = published_binary(args.target, args.previous, root, BETA2)
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, root, BETA2)
        count = check(old, new, root)
        result = upgrade(old, new, root)
        if args.receipt:
            evidence = dict(format='tinybrain.beta2-upgrade.v1', target=args.target, baseline=BETA2,
                            version=VERSION, previous_zip_sha256=digest(args.previous),
                            candidate_binary_sha256=digest(new),
                            candidate_zip_sha256=None if args.built_binary else digest(args.candidate),
                            scenario_sha256=scenario_hashes(BETA2), mixed_originals=count, **result)
            args.receipt.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
    print(f'{args.target} verified Beta 2 backup upgrade, pinned report and rollback.')
    print(f'{args.target} checked {count} mixed originals with Beta 2 across reopen, restore and another write.')


if __name__ == '__main__':
    main()
