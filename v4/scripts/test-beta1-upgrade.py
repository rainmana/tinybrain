"""Exercise the published beta.1 notebook, backup upgrade and rollback paths."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import zipfile

from mcp_test_client import VERSION
from upgrade_packages import FIXTURES, digest, file_hashes, package_workspace, published_binary, read, run, unpack
from upgrade_evidence import BETA1, scenario_hashes
from upgrade_notebook import compare, extend, seed


def denied(binary, *args, reason):
    p = subprocess.run([binary, *args], capture_output=True, timeout=60)
    assert p.returncode and not p.stdout and reason in p.stderr, (args, p.stderr)


def import_attachments(old, work, live):
    """Mix an authentic historical file import with new beta.1 records."""
    source = work / 'source'
    with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as fixture:
        fixture.extractall(source)
    db = source / 'data.db'
    prior = file_hashes(source)
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
        collection, = conn.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()
        files = {}
        for key, cover, pages in conn.execute('SELECT id, cover, pages FROM memory_entries'):
            for field, names in [('cover', [cover] if cover else []), ('pages', json.loads(pages))]:
                for name in names:
                    files[key, field, name] = (source / 'storage' / collection / key / name).read_bytes()
    assert len(files) == 3
    for command in ('import-sessions', 'import-entries'):
        read(old, 'migration', command, db, '--into', live)
    assert file_hashes(source) == prior
    source.rename(work / 'offline')
    return files


def rehearse(old, new, work, mixed):
    work.mkdir()
    live, backup, restored = (work / name for name in ('live', 'beta1-backup', 'restored'))
    if mixed:
        files = import_attachments(old, work, live)
    else:
        read(old, '--data-dir', live, 'init')
        files = {}
    saved = seed(old, live, BETA1)
    original = read(old, '--data-dir', live, 'backup', '--into', backup)
    owner = original['engagement_id']
    assert original['format'] == ('tinybrain.backup.v2' if mixed else 'tinybrain.backup.v1')
    before = file_hashes(backup)
    assert read(new, 'verify-backup', backup) == original
    assert read(new, '--data-dir', restored, 'restore', '--from', backup) == original
    for directory in (live, restored):
        compare(new, directory, owner, files, saved, version=VERSION)
        updated = extend(new, directory, saved, VERSION)
        compare(new, directory, owner, files, saved, version=VERSION, updated=updated)
        denied(old, '--data-dir', directory, 'doctor', reason=b'unsupported')
        blocked = work / 'downgraded'
        denied(old, '--data-dir', directory, 'backup', '--into', blocked, reason=b'unsupported')
        assert not blocked.exists()

    # Recover without either the previous live tree or the upgraded one.
    portable = work / 'candidate-backup'
    latest = read(new, '--data-dir', restored, 'backup', '--into', portable)
    assert latest['format'] == 'tinybrain.backup.v3' and latest['engagement_id'] == owner
    assert read(new, 'verify-backup', portable) == latest
    live.rename(work / 'offline-live')
    restored.rename(work / 'offline-restored')
    recovered = work / 'recovered'
    denied(old, '--data-dir', recovered, 'restore', '--from', portable, reason=b'unsupported')
    assert not recovered.exists()
    assert read(new, '--data-dir', recovered, 'restore', '--from', portable) == latest
    compare(new, recovered, owner, files, saved, version=VERSION, updated=updated)
    rollback = work / 'rollback'
    assert read(old, '--data-dir', rollback, 'restore', '--from', backup) == original
    compare(old, rollback, owner, files, saved, version=BETA1)
    assert file_hashes(backup) == before
    return dict(from_format=original['format'], to_format=latest['format'], attachments=len(files),
                live_and_restored_match=True, frozen_task_revision=1, latest_task_revision=2,
                report_and_text_reproduced=True, downgrade_rejected=True, rollback_verified=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--built-binary', action='store_true', help='use a local candidate executable')
    parser.add_argument('--receipt', required=True, type=Path)
    args = parser.parse_args()
    with package_workspace('tinybrain-beta1-') as root:
        if args.built_binary:
            old = published_binary(args.target, args.previous, root, BETA1)
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, root, BETA1)
        cases = [rehearse(old, new, root / layout, layout == 'mixed') for layout in ('native', 'mixed')]
        evidence = dict(format='tinybrain.beta1-upgrade.v1', target=args.target, baseline=BETA1, version=VERSION,
                        previous_zip_sha256=digest(args.previous), candidate_binary_sha256=digest(new),
                        candidate_zip_sha256=None if args.built_binary else digest(args.candidate),
                        scenario_sha256=scenario_hashes(BETA1), cases=cases)
        args.receipt.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
        print(f'{args.target} verified beta.1 live upgrade, backup upgrade, portable v3 restore and rollback.')
