"""Check a native release ZIP against session imports and backups made by the published alpha.1."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import zipfile

from upgrade_packages import FIXTURES, digest, read, run, unpack

BASELINE = '4.0.0-alpha.1'


def upgrade(binary, source, engagement, identity):
    entries = read(binary, 'migration', 'import-entries', source, '--into', engagement)
    links = read(binary, 'migration', 'import-relationships', source, '--into', engagement)
    for receipt in (entries, links):
        assert receipt['engagement_id'] == identity and receipt['source_sha256'] == digest(source)
    assert entries['new_entries'] == entries['verified_entries'] == 2 and entries['verified_attachments'] == 3
    assert links['new_relationships'] == links['verified_relationships'] == 2
    assert links['cross_session_relationships'] == links['missing_target_endpoints'] == 1

    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        collection = db.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()[0]
        owners = dict(db.execute('SELECT id,session_id FROM memory_entries'))
        for entry, cover, pages in db.execute('SELECT id,cover,pages FROM memory_entries'):
            fields = ([('cover', cover)] if cover else []) + [('pages', name) for name in json.loads(pages)]
            shown = read(binary, '--data-dir', engagement, 'memory-entry', 'show', entry)
            assert shown['engagement_id'] == identity and shown['session_id'] == owners[entry]
            assert [(a['field'], a['name']) for a in shown.get('attachments', [])] == fields
            for field, name in fields:
                original = source.parent / 'storage' / collection / entry / name
                assert run(binary, '--data-dir', engagement, 'memory-entry', 'get-file', entry, field, name) == original.read_bytes()
        for link, left, right in db.execute('SELECT id,source_id,target_id FROM relationships'):
            shown = read(binary, '--data-dir', engagement, 'relationship', 'show', link)
            assert shown['engagement_id'] == identity and shown['relationship_id'] == link
            assert shown['source'] == {'entry_id': left, 'session_id': owners.get(left)}
            assert shown['target'] == {'entry_id': right, 'session_id': owners.get(right)}
            assert shown['missing_endpoints'] == [role for role, entry in [('source', left), ('target', right)] if entry not in owners]


def check(target, previous, candidate, work):
    old, new = unpack(target, previous, candidate, work, BASELINE)
    source_dir = work / 'pb_data'
    with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as fixture:
        fixture.extractall(source_dir)
    source = source_dir / 'data.db'
    originals = {p.relative_to(source_dir): digest(p) for p in source_dir.rglob('*') if p.is_file()}
    engagement, backup, restored = work / 'engagement', work / 'backup', work / 'restored'
    identity = read(old, 'migration', 'import-sessions', source, '--into', engagement)['engagement_id']
    assert read(old, '--data-dir', engagement, 'backup', '--into', backup)['format'] == 'tinybrain.backup.v1'
    assert read(new, '--data-dir', restored, 'restore', '--from', backup)['engagement_id'] == identity
    for destination in (engagement, restored):
        upgrade(new, source, destination, identity)
    assert originals == {p.relative_to(source_dir): digest(p) for p in source_dir.rglob('*') if p.is_file()}
    print(f'{target} upgraded an alpha.1 engagement and its v1 backup to the candidate. '
          'Entries, original attachment bytes, directed relationships and source preservation verified.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-alpha-upgrade-') as tmp:
        check(args.target, args.previous, args.candidate, Path(tmp).resolve())
