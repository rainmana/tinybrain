"""Inject local I/O errors in a disposable notebook on Linux."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import extract_binary, file_hashes, read, run


AREAS = {
    'manifest': 'the manifest',
    'wal': 'the write-ahead log',
    'compactions': 'compaction metadata',
    'compacted': 'a storage table',
}
ORIGINAL = b'original before failure'
BODY = b'possible commit without a receipt'


def trace(log, path, syscall, error):
    command = ['strace', '-f', '-qq', '--kill-on-exit', '-o', log,
               '-e', f'trace={syscall}', '-e', f'inject={syscall}:error={error}']
    if path is not None:
        assert path.exists()
        command.extend(['-P', path])
    return command


def put(binary, live, key, body):
    output = subprocess.check_output([binary, '--data-dir', live, 'observation', 'put',
                                      key, '--source', 'fixture'], input=body, timeout=30)
    return json.loads(output)['created']


def check_reader(binary, root, live):
    log = root / 'reader.log'
    latest = max((live / 'engagement/manifest').glob('*.manifest'))
    before = file_hashes(live)
    proc = subprocess.run([*trace(log, latest, 'openat', 'EIO'), binary, '--data-dir', live, 'doctor'],
                          capture_output=True, timeout=30)
    assert proc.returncode > 0 and not proc.stdout, proc
    assert b'local storage error reading the manifest' in proc.stderr and bytes(root) not in proc.stderr
    assert log.read_text().count('INJECTED') == 3
    assert file_hashes(live) == before


def check_writer(binary, root, seed, case):
    live = root / case
    shutil.copytree(seed, live)
    log = root / f'{case}.log'
    if case == 'staging':
        # Fail the first file sync, before publishing the new manifest.
        component = 'manifest'
        prefix = trace(log, None, 'fsync', 'ENOSPC')
    else:
        # Restrict the error to a directory sync, after file publication.
        component = 'wal' if case == 'mcp' else case
        prefix = trace(log, live / 'engagement' / component, 'fsync', 'ENOSPC' if case == 'mcp' else 'EIO')
    if case == 'mcp':
        with mcp_client(binary, live, os.environ.copy(), allow_write=True, command_prefix=prefix) as request:
            args = dict(id='pending', source='fixture', content_base64=base64.b64encode(BODY).decode())
            reply = request('tools/call', dict(name='store_observation', arguments=args))['result']
            assert reply['isError'] and set(reply['structuredContent']) == {'error'}, reply
            message = reply['structuredContent']['error']
            # The session should still be able to read after the writer closed.
            reply = request('tools/call', dict(name='read_artifact', arguments=dict(id='prior')))['result']
            assert base64.b64decode(reply['structuredContent']['content_base64']) == ORIGINAL
    else:
        proc = subprocess.run([*prefix, binary, '--data-dir', live, 'observation', 'put',
                               'pending', '--source', 'fixture'], input=BODY, capture_output=True, timeout=30)
        assert proc.returncode > 0 and not proc.stdout, proc
        message = proc.stderr.decode()

    assert 'INJECTED' in log.read_text()
    assert f'local storage error writing {AREAS[component]}' in message, message
    assert 'may already be visible' in message and str(root) not in message, message
    if case == 'staging':
        assert file_hashes(live) == file_hashes(seed)
    # A failed directory sync can occur after publication. Discover the
    # outcome before retry and check that the retry never duplicates a record.
    count = read(binary, '--data-dir', live, 'doctor')['counts']['observations']
    assert count in (1, 2)
    if count == 2:
        assert run(binary, '--data-dir', live, 'observation', 'get', 'pending') == BODY
    assert put(binary, live, 'pending', BODY) is (count == 1)
    assert put(binary, live, 'next', b'after recovery')
    backup, restored = root / f'{case}-backup', root / f'{case}-restored'
    receipt = read(binary, '--data-dir', live, 'backup', '--into', backup)
    assert read(binary, 'verify-backup', backup) == receipt
    live.rename(root / f'{case}-offline')
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    assert read(binary, '--data-dir', restored, 'doctor')['counts']['observations'] == 3
    for key, body in [('prior', ORIGINAL), ('pending', BODY), ('next', b'after recovery')]:
        assert run(binary, '--data-dir', restored, 'observation', 'get', key) == body
    print(f'{case}: retry and restore passed, pending record visible before retry = {count == 2}')


# Exceed the pinned Helix durable wait (30 seconds). A single operation
# syncs several WAL entries, so give the process time to finish closing.
DEADLINE_TEST_TIMEOUT = 420


def delayed_sync(log, live):
    return ['strace', '-f', '-qq', '--kill-on-exit', '-o', log,
            '-e', 'trace=fsync', '-P', live / 'engagement/wal',
            '-e', 'inject=fsync:delay_exit=33s']


def restore_after_deadline(binary, live):
    backup = live.with_suffix('.backup')
    restored = live.with_suffix('.restored')
    receipt = read(binary, '--data-dir', live, 'backup', '--into', backup)
    assert read(binary, 'verify-backup', backup) == receipt
    live.rename(live.with_suffix('.offline'))
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == receipt
    assert run(binary, '--data-dir', restored, 'observation', 'get', 'prior') == ORIGINAL
    return restored


def check_observation_deadline(binary, root, seed):
    live, log = root / 'observations', root / 'observations.log'
    shutil.copytree(seed, live)
    command = [binary, '--data-dir', live, 'observation', 'put', 'pending', '--source', 'fixture']
    proc = subprocess.run([*delayed_sync(log, live), *command], input=BODY, capture_output=True,
                          timeout=DEADLINE_TEST_TIMEOUT)
    assert 'DELAYED' in log.read_text()
    assert proc.returncode == 1 and not proc.stdout, proc
    assert b'Query execution deadline exceeded' in proc.stderr, proc.stderr
    assert b'may already be visible' in proc.stderr and b'same ID, source and bytes' in proc.stderr
    assert bytes(root) not in proc.stderr
    assert run(binary, '--data-dir', live, 'observation', 'get', 'pending') == BODY
    assert not put(binary, live, 'pending', BODY)
    restored = restore_after_deadline(binary, live)
    assert read(binary, '--data-dir', restored, 'doctor')['counts']['observations'] == 2
    assert run(binary, '--data-dir', restored, 'observation', 'get', 'pending') == BODY
    print('CLI deadline after commit, identical retry and restore passed')


def check_task_deadline(binary, root, seed):
    live, log = root / 'tasks', root / 'tasks.log'
    shutil.copytree(seed, live)
    session = read(binary, '--data-dir', live, 'session', 'create', '--name', 'Test', '--task-type', 'general')
    env = os.environ.copy()
    with mcp_client(binary, live, env, allow_write=True) as request:
        create = dict(session_id=session['session_id'], task_name='Local task', stage='start', status='pending')
        task = request('tools/call', dict(name='create_task_progress', arguments=create))['result']
        task_id = task['structuredContent']['task_progress_id']

    def history(request):
        params = dict(name='get_task_progress_history', arguments=dict(task_id=task_id))
        return request('tools/call', params)['result']['structuredContent']

    edit = dict(task_id=task_id, stage='review', status='in_progress', base_revision=0, notes='Reviewed')
    update = dict(name='update_task_progress', arguments=edit)
    with mcp_client(binary, live, env, allow_write=True, command_prefix=delayed_sync(log, live)) as request:
        assert history(request)['latest_revision'] == 0
        reply = request('tools/call', update, timeout=DEADLINE_TEST_TIMEOUT)['result']
        assert reply['isError'] and set(reply['structuredContent']) == {'error'}, reply
        message = reply['structuredContent']['error']
        assert 'query deadline' in message and 'may already be visible' in message, message
        assert 'get_task_progress_history' in message and 'base_revision' in message and str(root) not in message
        after = history(request)
        assert after['latest_revision'] == 1 and len(after['revisions']) == 1
        progress = after['revisions'][0]['progress']
        assert all(progress[key] == edit[key] for key in ('stage', 'status', 'notes'))
    assert 'DELAYED' in log.read_text()
    with mcp_client(binary, live, env, allow_write=True) as request:
        assert history(request) == after
        stale = request('tools/call', update)['result']
        assert stale['isError'] and 'revision conflict' in stale['structuredContent']['error']
        assert history(request) == after
    restored = restore_after_deadline(binary, live)
    with mcp_client(binary, restored, env) as request:
        assert history(request) == after
    print('MCP deadline after commit, stale revision protection and restored history passed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--target', help='extract the candidate ZIP for this target instead of using a binary')
    parser.add_argument('--deadlines', action='store_true', help='also delay successful log syncs for several minutes')
    args = parser.parse_args()
    if not sys.platform.startswith('linux') or not __debug__:
        parser.error('requires Linux and Python assertions')
    with tempfile.TemporaryDirectory(prefix='tinybrain-storage-') as work:
        root = Path(work)
        binary = args.candidate.resolve(strict=True)
        if args.target:
            binary = extract_binary(binary, root / 'package', args.target, VERSION)
        assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
        seed = root / 'seed'
        read(binary, '--data-dir', seed, 'init')
        assert put(binary, seed, 'prior', ORIGINAL)
        check_reader(binary, root, seed)
        for case in ['staging', *AREAS, 'mcp']:
            check_writer(binary, root, seed, case)
        if args.deadlines:
            with ThreadPoolExecutor(max_workers=2) as pool:
                tests = [pool.submit(test, binary, root, seed)
                         for test in (check_observation_deadline, check_task_deadline)]
                for test in tests:
                    test.result()


if __name__ == '__main__':
    main()
