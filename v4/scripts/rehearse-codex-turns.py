"""Check synchronous Codex prompt hooks on six offline turns in a disposable Linux profile."""
import argparse
import asyncio
from contextlib import asynccontextmanager
import errno
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from mcp_test_client import VERSION
from upgrade_packages import ROOT, digest, file_hashes, read

HELPER = ROOT / 'clients/turn_recall.py'


@asynccontextmanager
async def app_server(project, env):
    client = await asyncio.create_subprocess_exec('codex', 'app-server', cwd=project, env=env,
                                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                  limit=4 * 1024 * 1024)
    sequence = 0
    events = []

    def send(**message):
        client.stdin.write((json.dumps(message) + '\n').encode())

    async def receive():
        line = await client.stdout.readline()
        if not line:
            raise RuntimeError('Codex app server exited')
        message = json.loads(line)
        if 'method' in message:
            events.append(message)
        return message

    async def request(method, **params):
        nonlocal sequence
        sequence += 1
        send(id=sequence, method=method, params=params)
        while (reply := await receive()).get('id') != sequence:
            pass
        assert 'result' in reply, f'Codex failed {method}'
        return reply['result']

    async def turn(thread, number, status):
        events.clear()
        result = await request('turn/start', threadId=thread,
                               input=[dict(type='text', text=f'Synthetic prompt {number}', text_elements=[])])
        tid = result['turn']['id']
        while not any(e['method'] == 'turn/completed' and e['params']['turn']['id'] == tid for e in events):
            await receive()
        # The turn itself can be marked completed even when a hook blocked submission.
        runs = [e['params']['run'] for e in events
                if e['method'] == 'hook/completed' and e['params']['turnId'] == tid]
        guard, sentinel = sorted(runs, key=lambda run: run['displayOrder'])
        assert guard['executionMode'] == 'sync' and guard['status'] == status
        assert sentinel['status'] == 'blocked'
        assert 'Synthetic prompt' not in json.dumps(runs) and 'Private note' not in json.dumps(runs)
        if status == 'completed':
            assert any(e['kind'] == 'context' and e['text'].startswith('TinyBrain verified')
                       for e in guard['entries'])

    try:
        await request('initialize', clientInfo=dict(name='turn-check', title='Turn check', version='1'),
                      capabilities=dict(experimentalApi=True))
        send(method='initialized', params={})
        yield request, turn
    finally:
        if client.returncode is None:
            client.terminate()
            try:
                await asyncio.wait_for(client.wait(), 10)
            except TimeoutError:
                client.kill()
                await client.wait()


async def exercise(binary, work):
    project, profile, live, other, receipt = (work / name for name in ('project', 'profile', 'live', 'other', 'pin'))
    project.mkdir()
    helper = work / 'turn recall.py'
    shutil.copyfile(HELPER, helper)
    profile.mkdir()
    env = dict(PATH=os.environ['PATH'], HOME=str(work), CODEX_HOME=str(profile), LANG='C.UTF-8')
    book = (binary, '--data-dir', live)
    owner = read(*book, 'init')['engagement_id']
    assert read(binary, '--data-dir', other, 'init')['engagement_id'] != owner
    sid = read(*book, 'session', 'create', '--name', 'Turn test', '--task-type', 'general')['session_id']
    subprocess.run([*book, 'observation', 'put', 'sample', '--source', 'Synthetic'], input=b'Private note',
                   stdout=subprocess.DEVNULL, check=True, timeout=60)
    ticket = read(*book, 'context-snapshot', 'create', '--session-id', sid, '--name', 'Private note',
                  '--observation-id', 'sample')['handoff']
    receipt.write_text(json.dumps(ticket))
    baseline = file_hashes(live), file_hashes(other)
    command = [sys.executable, '-I', helper, 'codex-config', '--binary', binary, '--data-dir', live,
               '--receipt', receipt, '--expect-sha256', ticket['sha256'], '--workspace', project]
    config = json.loads(subprocess.check_output(command, cwd=project, env=env, timeout=60))
    # An independent sentinel always blocks after collecting both outcomes. Even a
    # successful recall is exercised without allowing the prompt to reach a model.
    hooks = config['hooks']['UserPromptSubmit']
    hooks.append(dict(hooks=[dict(type='command', command='echo "Offline test" >&2; exit 2')]))
    source = profile / 'hooks.json'
    source.write_text(json.dumps(config))
    async with app_server(project, env) as (request, _):
        row, = (await request('hooks/list', cwds=[str(project)]))['data']
        assert not row['errors'] and len(row['hooks']) == 2
        # Trust only these two known commands, only inside this temporary profile.
        trust = []
        for entry, group in zip(row['hooks'], hooks, strict=True):
            assert entry['sourcePath'] == str(source) and entry['command'] == group['hooks'][0]['command']
            trust.append(f'[hooks.state.{json.dumps(entry["key"])}]\ntrusted_hash = {json.dumps(entry["currentHash"])}\n')
    (profile / 'config.toml').write_text(''.join(trust))
    async with app_server(project, env) as (request, turn):
        session = await request('thread/start', cwd=str(project), ephemeral=True, sandbox='read-only',
                                approvalPolicy='never')
        thread = session['thread']['id']
        await turn(thread, 1, 'completed')
        receipt.rename(work / 'held')
        await turn(thread, 2, 'blocked')
        (work / 'held').rename(receipt)
        live.rename(work / 'original')
        other.rename(live)
        await turn(thread, 3, 'blocked')
        live.rename(other)
        (work / 'original').rename(live)
        helper.unlink()
        await turn(thread, 4, 'blocked')
        shutil.copyfile(HELPER, helper)
        await turn(thread, 5, 'completed')
    # A new process and thread must discover the same binding without relying
    # on the preceding process's successful recall.
    async with app_server(project, env) as (request, turn):
        session = await request('thread/start', cwd=str(project), ephemeral=True, sandbox='read-only',
                                approvalPolicy='never')
        await turn(session['thread']['id'], 6, 'completed')
    assert (file_hashes(live), file_hashes(other)) == baseline
    return subprocess.check_output(['codex', '--version'], cwd=project, env=env, text=True, timeout=30).strip()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    try:
        with socket.socket(socket.AF_INET):
            raise SystemExit('Run under docs/v4/tools/deny_network.py')
    except PermissionError as error:
        if error.errno != errno.EPERM:
            raise
    binary = args.binary.resolve(strict=True)
    with TemporaryDirectory(prefix='tinybrain-turns-') as folder:
        codex = await asyncio.wait_for(exercise(binary, Path(folder).resolve()), 240)
    if args.receipt:
        report = dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), helper_sha256=digest(HELPER),
                      rehearsal_sha256=digest(Path(__file__)), codex=codex, fresh_recall_verified=True,
                      missing_receipt_blocked=True, wrong_notebook_blocked=True, missing_hook_blocked=True,
                      restored_receipt_verified=True, client_restart_verified=True)
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print(f'Passed six offline prompt submissions in {codex} with an independent blocking sentinel.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without Python optimization to enable verification')
    asyncio.run(main())
