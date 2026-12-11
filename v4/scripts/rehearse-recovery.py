"""Rehearse an interrupted alpha.4 import and portable recovery on historical-format fixtures."""
import argparse
import base64
from contextlib import closing
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
import tempfile
import zipfile

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import FIXTURES, digest, kill_after_batch, published_binary, read, run, unpack


TABLES = ('sessions', 'memory_entries', 'relationships', 'context_snapshots', 'task_progress')
FIXTURE = {'sqlite': 'baf594f-v3-task-progress.sqlite.gz', 'pocketbase': 'ff724f1-pb022-entry-files.zip'}


def prepare(directory, layout):
    directory.mkdir(parents=True)
    source = directory / 'data.db'
    archive = FIXTURES / FIXTURE[layout]
    if layout == 'pocketbase':
        with zipfile.ZipFile(archive) as fixture:
            fixture.extractall(directory)
    else:
        source.write_bytes(gzip.decompress(archive.read_bytes()))

    # Grow disposable copies of databases from the historical writers. Preserve the
    # original rows, filenames, metadata, timestamps and PocketBase storage objects.
    with closing(sqlite3.connect(source)) as db:
        owners = [r[0] for r in db.execute('SELECT id FROM sessions ORDER BY id')]
        assert len(owners) == 2
        if layout == 'sqlite':
            left, right = [r[0] for r in db.execute('SELECT id FROM memory_entries ORDER BY id')]
            db.execute("""INSERT INTO relationships(id,source_entry_id,target_entry_id,relationship_type,created_at)
                          VALUES ('review-link',?,?,'references','2025-01-02T03:04:05Z')""", (left, right))
            db.execute("""INSERT INTO notifications(id,type,title,message,created_at)
                          VALUES ('retained-only','note','Review incomplete','Retain the source database','2025-01-02')""")
        created, updated = ('created', 'updated') if layout == 'pocketbase' else ('created_at', 'updated_at')
        db.execute('ALTER TABLE task_progress ADD COLUMN reviewer_note BLOB')
        db.executemany(
            f"""INSERT INTO task_progress(id,session_id,task_name,stage,status,notes,{created},{updated},reviewer_note)
                VALUES (?,?,?,'review','pending',?,'2025-01-02T03:04:05Z','2025-01-02T03:04:05Z',?)""",
            ((f'review{i:09}', owners[i % 2], f'Review audit event {i}', 'Awaiting independent review', i.to_bytes(2, 'big'))
             for i in range(1000)))
        db.commit()
    return source


def original_fields(row):
    def encode(value):
        if isinstance(value, float):
            return {'sqlite_real_bits': struct.pack('>d', value).hex()}
        if isinstance(value, bytes):
            return {'sqlite_blob_base64': base64.b64encode(value).decode()}
        return value
    return {name: encode(value) for name, value in dict(row).items()}


def source_inventory(source, layout):
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = {table: {r['id']: original_fields(r) for r in db.execute(f'SELECT * FROM {table}')}
                for table in TABLES}
        files = {}
        if layout == 'pocketbase':
            collection = db.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()[0]
            for entry in rows['memory_entries'].values():
                for field, names in [('cover', [entry['cover']] if entry['cover'] else []),
                                     ('pages', json.loads(entry['pages']))]:
                    for name in names:
                        path = source.parent / 'storage' / collection / entry['id'] / name
                        files[entry['id'], field, name] = (path.read_bytes(), Path(str(path) + '.attrs').read_bytes())
        else:
            assert db.execute("SELECT count(*) FROM notifications WHERE id='retained-only'").fetchone()[0] == 1
    return rows, files


def compare(binary, directory, layout, rows, files, owner, source_sha):
    def check(record, table, id_field):
        key = record[id_field]
        assert record['engagement_id'] == owner and record['source_sha256'] == source_sha
        assert record['legacy_fields'] == rows[table][key], (table, key)
        return key

    def cli(*args):
        return read(binary, '--data-dir', directory, *args)

    listed = cli('session', 'list')['sessions']
    assert sorted(check(r, 'sessions', 'session_id') for r in listed) == sorted(rows['sessions'])
    for key, row in rows['memory_entries'].items():
        record = cli('memory-entry', 'show', key)
        assert check(record, 'memory_entries', 'memory_entry_id') == key and record['session_id'] == row['session_id']
        assert record['content_sha256'] == hashlib.sha256(row['content'].encode()).hexdigest()
        expected = []
        for (entry, field, name), (content, attrs) in files.items():
            if entry == key:
                expected.append(dict(field=field, name=name, bytes=len(content),
                                     sha256=hashlib.sha256(content).hexdigest(),
                                     storage_attrs_base64=base64.b64encode(attrs).decode()))
        assert record.get('attachments', []) == expected
    for key, row in rows['relationships'].items():
        record = cli('relationship', 'show', key)
        assert check(record, 'relationships', 'relationship_id') == key
        for role in ('source', 'target'):
            entry = row[role + ('_id' if layout == 'pocketbase' else '_entry_id')]
            session = rows['memory_entries'].get(entry, {}).get('session_id')
            assert record[role] == {'entry_id': entry, 'session_id': session}
            assert (role in record['missing_endpoints']) == (session is None)
    for (key, field, name), (content, _) in files.items():
        receipt = cli('memory-entry', 'verify-file', key, field, name)
        assert receipt == dict(format='tinybrain.attachment-verification.v1', engagement_id=owner,
                               memory_entry_id=key, field=field, name=name, source_sha256=source_sha,
                               bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
        assert run(binary, '--data-dir', directory, 'memory-entry', 'get-file', key, field, name) == content

    with mcp_client(binary, directory, os.environ.copy()) as request:
        for table, id_field in [('task_progress', 'task_progress_id'), ('context_snapshots', 'context_snapshot_id')]:
            seen = set()
            for session in rows['sessions']:
                offset = 0
                while True:
                    result = request('tools/call', {'name': 'list_' + table,
                        'arguments': {'session_id': session, 'offset': offset, 'limit': 100}})['result']
                    assert not result.get('isError'), result
                    page = result['structuredContent']
                    assert page['session_id'] == session and page['source_sha256'] == source_sha
                    for record in page[table]:
                        key = check(record, table, id_field)
                        assert key not in seen and record['session_id'] == rows[table][key]['session_id'] == session
                        seen.add(key)
                    if page['next_offset'] is None:
                        break
                    assert page[table] and page['next_offset'] == offset + len(page[table])
                    offset = page['next_offset']
            assert seen == rows[table].keys(), table


def tree_hashes(directory):
    return {p.relative_to(directory).as_posix(): digest(p) for p in directory.rglob('*') if p.is_file()}


def rehearse(old, new, work, layout):
    source = prepare(work / 'original', layout)
    hashes = tree_hashes(source.parent)
    rows, files = source_inventory(source, layout)
    live, backup, restored, scratch = (work / n for n in ('live', 'backup', 'restored', 'scratch'))
    scratch.mkdir()
    owner = read(old, 'migration', 'import-sessions', source, '--into', live)['engagement_id']
    for command in ('import-entries', 'import-relationships', 'import-context-snapshots'):
        read(old, 'migration', command, source, '--into', live)
    args = ('migration', 'import-task-progress', source, '--into', live)
    kill_after_batch(old, args, os.environ.copy(), scratch)
    resume = read(new, *args)
    count = len(rows['task_progress'])
    assert 0 < resume['already_committed'] < count
    assert resume['already_committed'] + resume['new_tasks'] == resume['verified_tasks'] == count
    retry = read(new, *args)
    assert retry['new_tasks'] == 0 and retry['already_committed'] == count
    saved = read(new, '--data-dir', live, 'backup', '--into', backup)
    assert saved['format'] == ('tinybrain.backup.v2' if files else 'tinybrain.backup.v1')
    read(new, 'verify-backup', backup)
    assert tree_hashes(source.parent) == hashes
    source.parent.rename(work / 'offline-source')
    compare(new, live, layout, rows, files, owner, hashes['data.db'])
    live.rename(work / 'offline-live')
    assert read(new, '--data-dir', restored, 'restore', '--from', backup)['engagement_id'] == owner
    compare(new, restored, layout, rows, files, owner, hashes['data.db'])
    assert tree_hashes(work / 'offline-source') == hashes
    return dict(layout=layout, fixture=FIXTURE[layout], fixture_sha256=digest(FIXTURES / FIXTURE[layout]),
                source_sha256=hashes['data.db'], compared_rows={table: len(records) for table, records in rows.items()},
                compared_attachments=len(files), attachment_bytes=sum(len(content) for content, _ in files.values()),
                committed_before_resume=resume['already_committed'], new_on_retry=retry['new_tasks'],
                backup_format=saved['format'], live_and_restored_match=True, source_files_unchanged=len(hashes))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Recovery checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--built-binary', action='store_true',
                        help='use a locally built candidate executable in place of its ZIP')
    parser.add_argument('--receipt', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-recovery-') as tmp:
        root = Path(tmp).resolve()
        if args.built_binary:
            old = published_binary(args.target, args.previous, root, '4.0.0-alpha.4')
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, root, '4.0.0-alpha.4')
        cases = [rehearse(old, new, root / layout, layout) for layout in FIXTURE]
        report = dict(format='tinybrain.recovery-rehearsal.v1', target=args.target,
                      previous_binary_sha256=digest(old), candidate_binary_sha256=digest(new),
                      rehearsal_sha256=digest(Path(__file__)), cases=cases)
        args.receipt.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))
