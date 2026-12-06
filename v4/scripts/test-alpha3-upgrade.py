"""List and retrieve alpha.3 imports using a packaged candidate's read-only MCP tools."""
import argparse
from contextlib import closing
import gzip
import os
from pathlib import Path
import sqlite3
import tempfile
import zipfile

from mcp_test_client import mcp_client
from upgrade_packages import FIXTURES, digest, read, run, unpack


def prepare_source(directory, pocketbase):
    directory.mkdir(parents=True)
    source = directory / 'data.db'
    if pocketbase:
        with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as fixture:
            fixture.extractall(directory)
    else:
        source.write_bytes(gzip.decompress((FIXTURES / 'baf594f-v3-task-progress.sqlite.gz').read_bytes()))
        # Add a second record to one session to exercise the returned offset and timestamp ties.
        with closing(sqlite3.connect(source)) as db:
            db.execute("""INSERT INTO context_snapshots(id, session_id, name, context_data, created_at)
                          SELECT 'extra-snapshot', session_id, 'Second sample', '{}', created_at
                          FROM context_snapshots ORDER BY id LIMIT 1""")
            db.execute("""INSERT INTO task_progress(id, session_id, task_name, stage, status, created_at)
                          SELECT 'extra-task', session_id, 'Second sample', 'review', 'blocked', created_at
                          FROM task_progress ORDER BY id LIMIT 1""")
            db.commit()
    return source


def verify_pages(request, table, args, expected, scope):
    for offset in range(max(1, len(expected))):
        reply = request('tools/call', {'name': 'list_' + table, 'arguments': args})['result']
        assert not reply.get('isError'), reply
        next_offset = offset + 1 if offset + 1 < len(expected) else None
        assert reply['structuredContent'] == {
            **scope, table: expected[offset:offset + 1], 'next_offset': next_offset}
        if next_offset is not None:
            args = {**args, 'offset': reply['structuredContent']['next_offset']}


def verify_import(old, new, directory, pocketbase):
    source = prepare_source(directory / 'source', pocketbase)
    source_hash = digest(source)
    live, backup, restored = (directory / name for name in ('live', 'backup', 'restored'))
    engagement = read(old, 'migration', 'import-sessions', source, '--into', live)['engagement_id']
    for command in ('import-entries', 'import-context-snapshots', 'import-task-progress'):
        read(old, 'migration', command, source, '--into', live)
    saved = read(old, '--data-dir', live, 'backup', '--into', backup)
    assert saved['format'] == ('tinybrain.backup.v2' if pocketbase else 'tinybrain.backup.v1')
    assert digest(source) == source_hash
    timestamp = 'created' if pocketbase else 'created_at'
    tables = [('context_snapshots', 'context-snapshot'), ('task_progress', 'task-progress')]
    expected = {}
    files = {}
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.row_factory = sqlite3.Row
        sessions = [row['id'] for row in db.execute('SELECT id FROM sessions')]
        assert len(sessions) == 2
        if pocketbase:
            collection = db.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()[0]
            for entry, in db.execute('SELECT id FROM memory_entries'):
                shown = read(old, '--data-dir', live, 'memory-entry', 'show', entry)
                for attachment in shown.get('attachments', []):
                    name = attachment['name']
                    files[entry, attachment['field'], name] = (source.parent / 'storage' / collection / entry / name).read_bytes()
            assert len(files) == 3
        for table, command in tables:
            rows = list(db.execute(f'SELECT * FROM {table} ORDER BY {timestamp} DESC, id COLLATE BINARY'))
            assert len(rows) == (1 if pocketbase else 3)
            expected[table] = []
            for row in rows:
                record = read(old, '--data-dir', live, command, 'show', row['id'])
                assert record == {
                    'engagement_id': engagement, 'source_sha256': source_hash, 'session_id': row['session_id'],
                    command.replace('-', '_') + '_id': row['id'], 'legacy_fields': dict(row)}
                expected[table].append(record)

    source.parent.rename(directory / 'archived-source')
    assert read(new, '--data-dir', restored, 'restore', '--from', backup)['engagement_id'] == engagement
    for dest in (live, restored):
        for (entry, field, name), content in files.items():
            assert run(new, '--data-dir', dest, 'memory-entry', 'get-file', entry, field, name) == content
        with mcp_client(new, dest, os.environ.copy()) as request:
            for table, command in tables:
                key = 'snapshot_id' if table == 'context_snapshots' else 'task_id'
                for session in sessions:
                    records = [r for r in expected[table] if r['session_id'] == session]
                    scope = {'session_id': session, 'engagement_id': engagement, 'source_sha256': source_hash}
                    args = {'session_id': session, 'limit': 1}
                    verify_pages(request, table, args, records, scope)
                    if table == 'task_progress':
                        status = 'open' if pocketbase else 'blocked'
                        matching = [r for r in records if r['legacy_fields']['status'] == status]
                        verify_pages(request, table, {**args, 'status': status}, matching, scope)
                    for record in records:
                        reply = request('tools/call', {'name': 'get_' + command.replace('-', '_'),
                                                       'arguments': {key: record['legacy_fields']['id']}})['result']
                        assert not reply.get('isError') and reply['structuredContent'] == record


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-alpha3-upgrade-') as tmp:
        work = Path(tmp).resolve()
        old, new = unpack(args.target, args.previous, args.candidate, work, '4.0.0-alpha.3')
        verify_import(old, new, work / 'sqlite', pocketbase=False)
        verify_import(old, new, work / 'pocketbase', pocketbase=True)
        print(f'{args.target} passed alpha.3 MCP listing and retrieval with live imports and restored v1/v2 backups.')
