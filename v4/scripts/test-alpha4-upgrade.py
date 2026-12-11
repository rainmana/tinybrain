"""Edit tasks in live imports and backups produced by the published alpha.4 package."""
import argparse
from contextlib import closing
import gzip
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import zipfile

from mcp_test_client import mcp_client
from upgrade_packages import FIXTURES, read, unpack


def verify_failed_write(old, new, work):
    """Force an OS write error after staging begins without filling the runner disk."""
    import resource
    import signal
    import time

    db = work / 'limited-notebook'
    owner = read(old, '--data-dir', db, 'init')['engagement_id']
    args = [new, '--data-dir', db, 'artifact', 'put', 'limited', '--source', 'review']
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          preexec_fn=lambda: signal.signal(signal.SIGXFSZ, signal.SIG_IGN)) as child:
        try:
            deadline = time.monotonic() + 30
            while not (db / 'originals-v1' / '.incoming').exists():
                assert child.poll() is None and time.monotonic() < deadline, 'writer did not reach staging'
                time.sleep(.01)
            resource.prlimit(child.pid, resource.RLIMIT_FSIZE, (65536, 65536))
            data = bytes(262144)
            out, error = child.communicate(data, timeout=30)
            assert child.returncode and not out and b'os error 27' in error, error
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=30)
    assert read(new, '--data-dir', db, 'artifact', 'reconcile')['clean']
    assert read(old, '--data-dir', db, 'doctor')['schema'] == '1'
    assert read(old, '--data-dir', db, 'backup', '--into', work / 'limited-backup')['format'] == 'tinybrain.backup.v1'
    retry = json.loads(subprocess.check_output(args, input=data, timeout=30))
    assert retry['created'] and retry['engagement_id'] == owner and retry['bytes'] == len(data)


def verify(old, new, directory, pocketbase):
    source = directory / 'source' / 'data.db'
    source.parent.mkdir(parents=True)
    if pocketbase:
        with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as archive:
            archive.extractall(source.parent)
    else:
        source.write_bytes(gzip.decompress((FIXTURES / 'baf594f-v3-task-progress.sqlite.gz').read_bytes()))
    live, backup, restored = (directory / name for name in ('live', 'backup', 'restored'))
    for command in ('import-sessions', 'import-entries', 'import-task-progress', 'import-context-snapshots'):
        read(old, 'migration', command, source, '--into', live)
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        task_id, = db.execute('SELECT id FROM task_progress ORDER BY id LIMIT 1').fetchone()
    original = read(old, '--data-dir', live, 'task-progress', 'show', task_id)
    session = read(old, '--data-dir', live, 'session', 'show', original['session_id'])
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        snapshot_ids = [r[0] for r in db.execute('SELECT id FROM context_snapshots WHERE session_id=?', (original['session_id'],))]
    snapshots = [read(old, '--data-dir', live, 'context-snapshot','show',sid) for sid in snapshot_ids]
    read(old, '--data-dir', live, 'backup', '--into', backup)
    source.parent.rename(directory / 'archived')
    read(new, '--data-dir', restored, 'restore', '--from', backup)
    for dest in (live, restored):
        with mcp_client(new, dest, os.environ.copy(), allow_write=True) as request:
            def tool(tool_name, **arguments):
                reply = request('tools/call', {'name': tool_name, 'arguments': arguments})['result']
                assert not reply.get('isError'), reply
                return reply['structuredContent']

            fresh = tool('create_session', name='New notebook session', task_type='general', request_id='new')
            assert tool('get_session', session_id=original['session_id']) == session
            assert session in tool('list_sessions')['sessions'] and fresh in tool('list_sessions')['sessions']
            assert tool('resume_session', session_id=fresh['session_id'])['tasks']['task_progress'] == []
            current = tool('update_task_progress', task_id=task_id, base_revision=0, status='in_progress',
                           stage='checking notebook', notes='Page four')
            assert current['revision'] == 1 and current['task']['notes'] == 'Page four'
            assert current['legacy_fields'] == original['legacy_fields']
            assert current['source_sha256'] == original['source_sha256']
            assert current in tool('list_task_progress', session_id=original['session_id'], status='in_progress')['task_progress']
            capture = tool('create_context_snapshot', session_id=original['session_id'], name='On reopening',
                           task_ids=[task_id], omissions=['No new evidence collected'])
            saved_task = capture['snapshot']['tasks'][0]
            assert saved_task['revision'] == 1 and saved_task['source_sha256'] == original['source_sha256']
            reopened = tool('resume_session', session_id=original['session_id'])
            assert reopened['session'] == session and current in reopened['tasks']['task_progress']
            assert sorted(reopened['snapshots']['context_snapshots'],key=lambda s:s['context_snapshot_id']) == sorted([*snapshots,capture],key=lambda s:s['context_snapshot_id'])
        # Both kinds of sessions coexist. The old import checkpoint still verifies.
        retry = read(new,'migration','import-sessions',directory/'archived'/'data.db','--into',dest,'--resume')
        assert retry['new_sessions'] == 0 and retry['verified_sessions'] == 2
        assert read(new, '--data-dir', dest, 'context-snapshot', 'show', capture['context_snapshot_id']) == capture
        retry = read(new, 'migration', 'import-context-snapshots', directory/'archived'/'data.db', '--into', dest)
        assert retry['new_snapshots'] == 0
        with mcp_client(new, dest, os.environ.copy()) as request:
            history = request('tools/call', {'name':'get_task_progress_history','arguments':{'task_id':task_id}})['result']['structuredContent']
            assert history['original'] == original and history['latest_revision'] == 1
            assert history['revisions'][0]['progress']['notes'] == 'Page four'
        assert read(new, '--data-dir', dest, 'task-progress', 'show', task_id) == current

    # The first native acquisition advances only this copy of the engagement.
    assert read(new, '--data-dir', restored, 'doctor')['schema'] == '1'
    binary = directory / 'review.bin'
    binary.write_bytes(b'original review')
    read(new, '--data-dir', restored, 'artifact', 'put', 'review', '--file', binary, '--source', 'reviewer')
    assert read(new, '--data-dir', restored, 'doctor')['schema'] == '2'
    for command in (['--data-dir', restored, 'doctor'], ['--data-dir', restored, 'backup', '--into', directory/'old-copy']):
        denied = subprocess.run([old, *command], capture_output=True, timeout=60)
        assert denied.returncode and not denied.stdout and b'unsupported' in denied.stderr
    assert not (directory/'old-copy').exists()
    assert read(old, '--data-dir', live, 'doctor')['schema'] == '1'


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-alpha4-upgrade-') as tmp:
        directory = Path(tmp).resolve()
        old, new = unpack(args.target, args.previous, args.candidate, directory, '4.0.0-alpha.4')
        if sys.platform == 'linux':
            verify_failed_write(old, new, directory)
        for layout in ('sqlite', 'pocketbase'):
            verify(old, new, directory / layout, pocketbase=layout == 'pocketbase')
        print(f'{args.target} preserved original alpha.4 task records through updates in live and restored engagements.')
