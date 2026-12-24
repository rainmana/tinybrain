"""Restore a published Beta 3 notebook, add a local dataset and rehearse rollback."""
import argparse
import base64
import json
import os
from pathlib import Path

from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import BETA3, scenario_hashes
from upgrade_notebook import compare, extend, seed, sha, tool
from upgrade_packages import ROOT, digest, file_hashes, package_workspace, published_binary, read, run, unpack


SAMPLE = ROOT / 'tests/kev/sample.json'


def seed_batch(binary, source, owner):
    bodies = [b'Index card.\r\n', bytes(range(256)) * 128]
    items = [dict(id=f'card-{n}', source='Fieldbook', content_base64=base64.b64encode(data).decode())
             for n, data in enumerate(bodies)]
    env = dict(os.environ, TINYBRAIN_SST_COMPRESSION='zstd')
    with mcp_client(binary, source, env, allow_write=True, expected_version=BETA3) as req:
        result = tool(req, 'store_observations', observations=items)
        assert result['engagement_id'] == owner and len(result['observations']) == len(items)
        assert all(row['created'] for row in result['observations'])
    ids = [item['id'] for item in reversed(items)]
    batch = read(binary, '--data-dir', source, 'observation', 'get-batch', *ids)
    assert batch['engagement_id'] == owner
    for row, item, body in zip(batch['observations'], reversed(items), reversed(bodies), strict=True):
        assert row['observation_id'] == item['id'] and row['source'] == item['source']
        assert row['content_base64'] == item['content_base64'] and row['sha256'] == sha(body)
    return ids, batch


def upgrade(old, new, root):
    source, saved, working = (root / name for name in ('source', 'beta3-backup', 'working'))
    owner = read(old, '--data-dir', source, 'init')['engagement_id']
    state = seed(old, source, BETA3)
    updated = extend(old, source, state, BETA3)
    ids, batch = seed_batch(old, source, owner)

    def restore(binary, backup, expected, destination):
        receipt = read(binary, 'verify-backup', backup, '--storage')
        assert receipt.pop('storage')['total_bytes'] == sum(p.stat().st_size for p in backup.rglob('*') if p.is_file())
        assert receipt == expected
        assert read(binary, '--data-dir', destination, 'restore', '--from', backup) == expected
        assert file_hashes(destination) == file_hashes(backup / 'payload')

    def verify(binary, version, directory, catalog=None):
        before = file_hashes(directory)
        compare(binary, directory, owner, {}, state, version=version, updated=updated)
        assert read(binary, '--data-dir', directory, 'observation', 'get-batch', *ids) == batch
        with mcp_client(binary, directory, os.environ.copy(), expected_version=version) as req:
            assert tool(req, 'read_artifacts', ids=ids) == batch
            if catalog is not None:
                assert tool(req, 'search_kev', snapshot_id='sample') == catalog
        if catalog is not None:
            assert run(binary, '--data-dir', directory, 'artifact', 'get', 'sample') == SAMPLE.read_bytes()
            assert read(binary, '--data-dir', directory, 'kev', 'search', 'sample') == catalog
        assert file_hashes(directory) == before

    original = file_hashes(source)
    baseline = read(old, '--data-dir', source, 'backup', '--into', saved)
    assert baseline['engagement_id'] == owner and baseline['format'] == 'tinybrain.backup.v3'
    assert file_hashes(saved / 'payload') == original
    initial_backup = file_hashes(saved)
    offline = source.rename(root / 'offline-source')
    restore(new, saved, baseline, working)
    verify(new, VERSION, working)

    # Make the first dataset write only on the recovered copy.
    args = ['--data-dir', working]
    pin = digest(SAMPLE)
    input_file = root / 'catalog.json'
    input_file.write_bytes(SAMPLE.read_bytes())
    receipt = read(new, *args, 'kev', 'import', 'sample', '--file', input_file,
                   '--source', 'CISA KEV three-record test subset', '--sha256', pin)
    input_file.unlink()
    assert receipt['created'] and receipt['snapshot']['sha256'] == pin
    catalog = read(new, *args, 'kev', 'search', 'sample')
    assert catalog['snapshot'] == receipt['snapshot'] and catalog['snapshot']['engagement_id'] == owner
    assert catalog['records'] == sorted(json.loads(SAMPLE.read_bytes())['vulnerabilities'], key=lambda r: r['cveID'])
    assert catalog['next_after'] is None
    portable, restored = root / 'candidate-backup', root / 'restored'
    latest = read(new, *args, 'backup', '--into', portable)
    assert latest['engagement_id'] == owner and latest['format'] == baseline['format']
    assert file_hashes(portable / 'payload') == file_hashes(working)
    working.rename(root / 'offline-working')
    restore(new, portable, latest, restored)
    verify(new, VERSION, restored, catalog)

    # Roll back with the retained Beta 3 backup, never the extended notebook.
    rollback = root / 'rollback'
    restore(old, saved, baseline, rollback)
    verify(old, BETA3, rollback)
    assert file_hashes(rollback) == file_hashes(offline) == original
    assert file_hashes(saved) == initial_backup
    return dict(backup_format=baseline['format'], batch_originals=len(ids), dataset_sha256=pin,
                report_and_text_reproduced=True, read_files_unchanged=True, backup_unchanged=True,
                restored_mcp_matches_cli=True, rollback_verified=True)


def main():
    if not __debug__:
        raise SystemExit('Enable Python assertions for upgrade checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--built-binary', action='store_true', help='test a local candidate executable')
    parser.add_argument('--receipt', type=Path, help='save the upgrade checks for release assembly')
    args = parser.parse_args()
    with package_workspace('tinybrain-beta3-') as root:
        if args.built_binary:
            old = published_binary(args.target, args.previous, root, BETA3)
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, root, BETA3)
        result = upgrade(old, new, root)
        if args.receipt:
            evidence = dict(format='tinybrain.beta3-upgrade.v1', target=args.target, baseline=BETA3,
                            version=VERSION, previous_zip_sha256=digest(args.previous),
                            candidate_binary_sha256=digest(new),
                            candidate_zip_sha256=None if args.built_binary else digest(args.candidate),
                            scenario_sha256=scenario_hashes(BETA3), **result)
            args.receipt.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
    print(f'{args.target} verified Beta 3 upgrade, batch originals, restored KEV search and rollback.')


if __name__ == '__main__':
    main()
