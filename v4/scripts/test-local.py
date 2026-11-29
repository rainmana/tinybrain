#!/usr/bin/env python3
"""Exercise the built v4 CLI in separate native processes, using temporary engagements."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import queue
import stat
import subprocess
import tempfile
import threading


@contextmanager
def mcp_client(binary, directory, env, allow_write=False):
    command = [binary, '--data-dir', directory, 'mcp']
    if allow_write:
        command.append('--allow-write')
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, env=env) as child:
        sequence = 0
        replies = queue.Queue()

        def read_replies():
            for line in child.stdout:
                replies.put(line)
            replies.put(None)

        threading.Thread(target=read_replies, daemon=True).start()

        def send(message):
            child.stdin.write(json.dumps(dict(jsonrpc='2.0', **message))+'\n')
            child.stdin.flush()

        def request(method, params=None):
            nonlocal sequence
            sequence += 1
            send(dict(id=sequence, method=method, params=params or {}))
            try:
                line = replies.get(timeout=30)
            except queue.Empty:
                raise AssertionError(f'MCP timeout during {method}') from None
            assert line, (method, child.poll())
            reply = json.loads(line)
            assert reply['id'] == sequence, reply
            return reply

        try:
            handshake = request('initialize', {
                'protocolVersion':'2025-11-25', 'capabilities':{},
                'clientInfo':{'name':'tinybrain-local-test','version':'1'}})['result']
            assert handshake['serverInfo']['name'] == 'tinybrain'
            assert 'tools' in handshake['capabilities']
            send({'method':'notifications/initialized'})
            yield request
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise


def verify_mcp(binary, a, b, root, env, evidence):
    def call(request, name, **arguments):
        return request('tools/call', {'name':name, 'arguments':arguments})

    with mcp_client(binary, a, env) as request:
        tools = {t['name']:t for t in request('tools/list')['result']['tools']}
        assert set(tools) == {'get_observation','read_artifact','search_observations'}
        assert all(t['annotations']['readOnlyHint'] for t in tools.values())
        assert 'id' in tools['get_observation']['inputSchema']['required']
        artifact = call(request, 'read_artifact', id='obs.1')['result']['structuredContent']
        assert base64.b64decode(artifact['content_base64']) == evidence
        assert hashlib.sha256(evidence).hexdigest() == artifact['sha256']
        rejected = call(request, 'store_observation', id='mcp-write', source='test',content_base64='eA==')
        assert 'error' in rejected or rejected['result']['isError']
        invalid = call(request, 'get_observation', id='obs.1', data_dir=str(b))
        assert 'error' in invalid or invalid['result']['isError']
        assert call(request, 'get_observation', id='missing')['result']['isError'] is True
        # Replacing the launch path with a second valid private engagement
        # cannot redirect an already-authorized client.
        old = root/'mcp-original'
        a.rename(old)
        b.rename(a)
        try:
            switched = call(request,'get_observation', id='obs.1')['result']
            assert switched['isError'] and 'identity changed' in switched['structuredContent']['error']
        finally:
            a.rename(b)
            old.rename(a)

    with mcp_client(binary,b,env,allow_write=True) as request:
        data = {'id':'mcp-write','source':'MCP fixture','content_base64':base64.b64encode(b'feldspar').decode()}
        write = call(request,'store_observation',**data)['result']['structuredContent']
        assert write['created'] is True
        assert call(request,'store_observation',**data)['result']['structuredContent']['created'] is False
        hits = call(request,'search_observations',query='feldspar')['result']['structuredContent']['hits']
        assert [hit['key'] for hit in hits] == ['mcp-write']


def run_checks(binary, root):
    home = root / 'home'
    home.mkdir()
    env = {**os.environ, 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / 'config'),
           'HELIX_TELEMETRY_LEVEL': 'basic'}
    env.pop('DO_NOT_TRACK', None)

    def call(path, *command, body=b'', failure=None):
        prefix = [binary, '--data-dir', path] if path is not None else [binary]
        proc = subprocess.run([*prefix, *command], input=body,
                              capture_output=True, env=env, timeout=45)
        if failure is not None:
            assert proc.returncode != 0 and not proc.stdout, command
            assert failure in proc.stderr.decode(), (command, proc.stderr)
        else:
            assert proc.returncode == 0, (command, proc.stderr.decode())
        return proc.stdout

    def parsed(path, *command, **options):
        return json.loads(call(path, *command, **options))

    a, b = root / 'a', root / 'b'
    aid = parsed(a, 'init')['engagement_id']
    bid = parsed(b, 'init')['engagement_id']
    assert aid != bid
    call(a, 'init', failure='already exists')
    assert parsed(a, 'doctor')['engagement_id'] == aid
    evidence = b'\x00\xffsample\noriginal\x00'
    digest = hashlib.sha256(evidence).hexdigest()
    put = ('observation', 'put', 'obs.1', '--source', 'synthetic fixture')
    receipt = parsed(a, *put, body=evidence)
    assert receipt == {'engagement_id': aid, 'observation_id': 'obs.1',
                       'source': 'synthetic fixture', 'sha256': digest,
                       'bytes': len(evidence), 'created': True}
    assert parsed(a, *put, body=evidence)['created'] is False
    call(a, *put, body=b'other', failure='different evidence or source')
    call(a, 'observation', 'put', 'obs.1', '--source', 'new source',
         body=evidence, failure='different evidence or source')
    assert call(a, 'observation', 'get', 'obs.1') == evidence
    metadata = parsed(a, 'observation', 'show', 'obs.1')
    assert metadata['sha256'] == digest and metadata['source'] == 'synthetic fixture'
    assert metadata['ingested_unix_ms'] > 0 and metadata['engagement_id'] == aid
    call(b, 'observation', 'get', 'obs.1', failure='not found')
    parsed(b, *put, body=b'separate engagement')
    assert call(b, 'observation', 'get', 'obs.1') == b'separate engagement'
    for key, content in [('report-a', b'quartz laboratory evidence'),
                         ('report-b', b'graphite inventory')]:
        parsed(a, 'observation', 'put', key, '--source', 'report', body=content)
    assert [h['key'] for h in parsed(a, 'search', 'quartz')['hits']] == ['report-a']
    assert not parsed(b, 'search', 'quartz')['hits']
    assert not parsed(a, 'search', 'absentterm')['hits']
    assert parsed(a, 'doctor')['counts'] == {'observations': 3, 'artifacts': 3}
    call(a, 'observation', 'put', 'oversized', '--source', 'test',
         body=b'x'*(1024*1024+1), failure='exceeds')
    call(a, 'observation', 'put', 'bad/id', '--source', 'test', failure='ID must')
    with locked(a):
        call(a, 'doctor', failure='busy')
        call(a, *put, body=evidence, failure='busy')
    if os.name == 'nt':
        subprocess.run(['icacls', a, '/grant', '*S-1-1-0:(RX)'], check=True, capture_output=True)
        call(a, 'doctor', failure='private')
        subprocess.run(['icacls', a, '/remove:g', '*S-1-1-0'], check=True, capture_output=True)
    else:
        a.chmod(0o755)
        call(a, 'doctor', failure='private')
        a.chmod(0o700)
    alias = root / 'alias'
    directory_link(alias, a)
    call(alias, 'doctor', failure='tinybrain:')
    assert parsed(a, 'doctor')['counts'] == {'observations': 3, 'artifacts': 3}
    backup, restored = root/'backup', root/'restored'
    received = parsed(a, 'backup', '--into', str(backup))
    assert received['engagement_id'] == aid and received['files'] > 0
    for _ in range(2):
        assert parsed(None, 'verify-backup', str(backup)) == received
    call(backup, 'doctor', failure='uninitialized engagement')
    call(a, 'backup', '--into', str(a/'nested'), failure='outside the source')
    call(b, 'restore', '--from', str(backup), failure='already exists')
    assert parsed(restored, 'restore', '--from', str(backup)) == received
    assert parsed(restored, 'doctor') == parsed(a, 'doctor')
    assert call(restored, 'observation', 'get', 'obs.1') == evidence
    assert parsed(restored, 'search', 'quartz') == parsed(a, 'search', 'quartz')
    link = backup/'payload'/'engagement'/'outside'
    directory_link(link, a)
    call(None, 'verify-backup', str(backup), failure='link or special file')
    link.rmdir() if os.name == 'nt' else link.unlink()
    manifest = json.loads((backup/'manifest.json').read_text())
    member = backup/'payload'/next(iter(manifest['files']))
    with member.open('ab') as out:
        out.write(b'corruption')
    call(None, 'verify-backup', str(backup), failure='SHA-256 mismatch')
    failed = root/'rejected-restore'
    call(failed, 'restore', '--from', str(backup), failure='SHA-256 mismatch')
    assert not failed.exists()
    if os.name == 'nt':
        # Read SIDs directly so this check also works on localized installations.
        powershell = '''
        $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $items = @(Get-Item -LiteralPath $env:TINYBRAIN_FIXTURE) + @(Get-ChildItem -Recurse -Force -LiteralPath $env:TINYBRAIN_FIXTURE)
        foreach ($item in $items) {
            $acl = Get-Acl -LiteralPath $item.FullName -ErrorAction Stop
            foreach ($ace in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
                if ($ace.IdentityReference.Value -notin @($sid, 'S-1-5-18')) { throw "Unexpected ACL on $item" }
            }
        }
        '''
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', powershell],
                       env={**env, 'TINYBRAIN_FIXTURE': str(a)}, check=True)
    else:
        for path in [a, *a.rglob('*')]:
            assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0, path
    assert not any(p.is_file() for p in home.rglob('*')), 'unexpected files in isolated home'
    boundary = bytes(range(256)) * 4096
    for key, original in [('max-inline', boundary), ('empty-artifact', b'')]:
        receipt = parsed(b, 'observation', 'put', key, '--source', 'size boundary', body=original)
        assert receipt['bytes'] == len(original)
        assert call(b,'observation','get',key) == original
    # A pair of independent CLI writers compete for the same ID.
    barrier = threading.Barrier(2, timeout=10)
    competing_put = ('observation', 'put', 'competing', '--source', 'concurrency fixture')

    def submit(original):
        barrier.wait()
        return subprocess.run([binary, '--data-dir', b, *competing_put], input=original,
                              capture_output=True, env=env, timeout=45)

    originals = (b'first candidate', b'second candidate')
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, originals))
    winners = [i for i, proc in enumerate(results) if proc.returncode == 0]
    assert len(winners) == 1, [proc.stderr for proc in results]
    winner = winners[0]
    assert json.loads(results[winner].stdout)['created'] is True
    rejected = results[1 - winner]
    assert not rejected.stdout
    assert b'busy' in rejected.stderr or b'different evidence' in rejected.stderr
    assert call(b, 'observation', 'get', 'competing') == originals[winner]
    assert parsed(b, *competing_put, body=originals[winner])['created'] is False
    call(b, *competing_put, body=originals[1 - winner], failure='different evidence')
    verify_mcp(binary,a,b,root,env,evidence)
    assert call(b,'observation','get','mcp-write') == b'feldspar'
    call(a,'observation','get','mcp-write',failure='not found')
    return {'schema': 1, f'{platform.system().lower()}_cli': 'passed', 'mcp_stdio': 'passed', 'mcp_identity_rebinding_rejected': True, 'restarted_byte_sha256': digest,
            'retrieved_binary_bytes': len(evidence), 'counts': {'observations': 3, 'artifacts': 3},
            'distinct_engagements': 2, 'full_text_hit': 'report-a', 'idempotent_retry': True,
            'conflict_preserved_original': True, 'lock_contention_rejected': True,
            'competing_processes_preserved_single_original': True,
            'backup_restored_bytes_graph_and_fts': True, 'corrupt_restore_rejected': True,
            'unsafe_permissions_rejected': True, 'foreign_lookup_empty': True}


def directory_link(link, target):
    if os.name == 'nt':
        # Junction creation does not require the developer-mode symlink privilege.
        subprocess.run(['cmd', '/d', '/c', 'mklink', '/J', str(link), str(target)],
                       check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


@contextmanager
def locked(directory):
    if os.name == 'nt':
        # Use the same documented volume and file index as the native guard.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
        kernel.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(directory), 128, 3, None, 3, 0x02000000, None)
        assert handle != wintypes.HANDLE(-1).value
        try:
            info = (wintypes.DWORD * 13)()  # BY_HANDLE_FILE_INFORMATION
            assert kernel.GetFileInformationByHandle(handle, ctypes.byref(info))
            name = f'Global\\Tinybrain-v4-{info[7]:08x}-{info[11]:08x}{info[12]:08x}'
            mutex = kernel.CreateMutexW(None, False, name)
            assert mutex and ctypes.get_last_error() != 183
            try:
                yield
            finally:
                kernel.CloseHandle(mutex)
        finally:
            kernel.CloseHandle(handle)
        return
    import fcntl
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Acceptance checks require Python assertions to be enabled')
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('binary', type=Path)
    binary = args.parse_args().binary.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='tinybrain-v4-tests-') as tmp:
        print(json.dumps(run_checks(binary, Path(tmp)), indent=2))
