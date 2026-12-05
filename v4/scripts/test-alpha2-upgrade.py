"""Extend alpha.2 engagements and backups with the original snapshots and task progress."""
import argparse
from contextlib import closing
import gzip
from pathlib import Path
import sqlite3
import tempfile
import zipfile

from upgrade_packages import FIXTURES, digest, read, run, unpack


def drive_upgrade(old, new, directory, pocketbase):
    source_dir = directory / 'source'
    source_dir.mkdir(parents=True)
    source = source_dir / 'data.db'
    if pocketbase:
        with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as fixture:
            fixture.extractall(source_dir)
    else:
        source.write_bytes(gzip.decompress((FIXTURES / 'baf594f-v3-task-progress.sqlite.gz').read_bytes()))
    originals = {p.relative_to(source_dir): digest(p) for p in source_dir.rglob('*') if p.is_file()}
    source_hash = originals[Path('data.db')]
    live, backup, restored = directory / 'live', directory / 'backup', directory / 'restored'
    identity = read(old, 'migration', 'import-sessions', source, '--into', live)['engagement_id']
    read(old, 'migration', 'import-entries', source, '--into', live)
    read(old, 'migration', 'import-relationships', source, '--into', live)
    saved = read(old, '--data-dir', live, 'backup', '--into', backup)
    assert saved['format'] == ('tinybrain.backup.v2' if pocketbase else 'tinybrain.backup.v1')
    assert read(new, '--data-dir', restored, 'restore', '--from', backup)['engagement_id'] == identity

    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.row_factory = sqlite3.Row
        snapshots = [dict(row) for row in db.execute('SELECT * FROM context_snapshots')]
        tasks = [dict(row) for row in db.execute('SELECT * FROM task_progress')]
        entries = [row['id'] for row in db.execute('SELECT id FROM memory_entries')]
        if pocketbase:
            collection = db.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()[0]
    assert len(snapshots) == len(tasks) == (1 if pocketbase else 2)
    old_entries = {key: read(old, '--data-dir', live, 'memory-entry', 'show', key) for key in entries}
    for dest in (live, restored):
        for command, rows, noun in [('import-context-snapshots', snapshots, 'snapshots'),
                                    ('import-task-progress', tasks, 'tasks')]:
            args = ('migration', command, source, '--into', dest)
            first = read(new, *args)
            assert first['engagement_id'] == identity and first['source_sha256'] == source_hash
            assert first['new_' + noun] == first['verified_' + noun] == len(rows)
            again = read(new, *args)
            assert again['new_' + noun] == 0 and again['already_committed'] == len(rows)
    assert originals == {p.relative_to(source_dir): digest(p) for p in source_dir.rglob('*') if p.is_file()}

    archived = directory / 'archived-source'
    source_dir.rename(archived)
    for dest in (live, restored):
        for command, rows, id_field in [('context-snapshot', snapshots, 'context_snapshot_id'),
                                        ('task-progress', tasks, 'task_progress_id')]:
            for row in rows:
                shown = read(new, '--data-dir', dest, command, 'show', row['id'])
                assert shown == {
                    'engagement_id': identity, id_field: row['id'], 'session_id': row['session_id'],
                    'source_sha256': source_hash, 'legacy_fields': row,
                }
        for key, original in old_entries.items():
            current = read(new, '--data-dir', dest, 'memory-entry', 'show', key)
            assert current.pop('source_assessments')['attribution']['source_sha256'] == source_hash
            assert current == original
            for attachment in original.get('attachments', []):
                name = attachment['name']
                blob = run(new, '--data-dir', dest, 'memory-entry', 'get-file', key, attachment['field'], name)
                assert blob == (archived / 'storage' / collection / key / name).read_bytes()


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-alpha2-upgrade-') as temporary:
        work = Path(temporary).resolve()
        old, new = unpack(args.target, args.previous, args.candidate, work, '4.0.0-alpha.2')
        drive_upgrade(old, new, work / 'sqlite', pocketbase=False)
        drive_upgrade(old, new, work / 'pocketbase', pocketbase=True)
        print(f'{args.target} passed both alpha.2 upgrade paths for SQLite and PocketBase, including backed-up files.')
