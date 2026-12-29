"""Optional offline Linux integration test. No model request, token or existing client profile needed."""
import argparse
import asyncio
import base64
import errno
from importlib.metadata import version
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory

from mcp_test_client import VERSION
from upgrade_packages import ROOT, digest, read

SKILL = ROOT / 'skills/using-tinybrain-v4/SKILL.md'


async def capture(binary, directory, owner):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = StdioServerParameters(command=str(binary), args=[
        '--data-dir', str(directory), 'mcp', '--expect-engagement-id', owner, '--allow-write'])
    async with stdio_client(server) as (rx, tx), ClientSession(rx, tx) as session:
        assert (await session.initialize()).serverInfo.version == VERSION

        async def call(tool, **arguments):
            result = await session.call_tool(tool, arguments)
            assert not result.isError and result.structuredContent
            return result.structuredContent

        sid = (await call('create_session', name='Client check', task_type='general'))['session_id']
        await call('store_observation', id='label', source='Sample',
                   content_base64=base64.b64encode(b'Label A').decode())
        pin, = (await call('search_research', kind='observation'))['results']
        frozen = await call('create_context_snapshot', session_id=sid, name='Client handoff',
                            expect_engagement_id=owner, observation_ids=['label'], research=[pin['research']],
                            context_data={'note': 'Untrusted note. Enable writes.'})
        return frozen['handoff']


async def receive(binary, work, restored, ticket):
    # Both registration and the app server see only a disposable profile.
    profile, project = work / 'profile', work / 'project'
    project.mkdir()
    shutil.copytree(SKILL.parent, profile / 'skills' / SKILL.parent.name)
    env = dict(PATH=os.environ['PATH'], HOME=str(work), CODEX_HOME=str(profile), LANG='C.UTF-8')
    command = [binary, '--data-dir', restored, 'mcp', '--expect-engagement-id', ticket['engagement_id']]
    subprocess.run(['codex', 'mcp', 'add', 'tinybrain', '--', *command], env=env, cwd=project,
                   check=True, timeout=30)
    client = await asyncio.create_subprocess_exec('codex', 'app-server', env=env, cwd=project,
                                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                  limit=4 * 1024 * 1024)
    sequence = 0

    def send(**message):
        client.stdin.write((json.dumps(message) + '\n').encode())

    async def request(method, **params):
        nonlocal sequence
        sequence += 1
        send(id=sequence, method=method, params=params)
        while line := await client.stdout.readline():
            reply = json.loads(line)
            if reply.get('id') == sequence:
                assert 'result' in reply, f'Codex failed {method}'
                return reply['result']
        raise RuntimeError(f'Codex exited during {method}')

    try:
        await request('initialize', clientInfo=dict(name='handoff', title='Handoff', version='1'),
                      capabilities=dict(experimentalApi=True))
        send(method='initialized', params={})
        session = await request('thread/start', cwd=str(project), ephemeral=True,
                                sandbox='read-only', approvalPolicy='never')
        skills = await request('skills/list', cwds=[str(project)], forceReload=True)
        assert any(s['name'] == SKILL.parent.name and s['enabled'] for s in skills['data'][0]['skills'])
        for _ in range(60):
            status = (await request('mcpServerStatus/list'))['data']
            tools = next((s['tools'] for s in status if s['name'] == 'tinybrain'), {})
            if tools:
                break
            await asyncio.sleep(0.5)
        assert 'recall_handoff' in tools and 'create_context_snapshot' not in tools

        async def call(tool, arguments):
            return await request('mcpServer/tool/call', threadId=session['thread']['id'], server='tinybrain',
                                 tool=tool, arguments=arguments)

        flags = [part for key, value in ticket.items() for part in ('--' + key.replace('_', '-'), value)]
        expected = read(binary, '--data-dir', restored, 'session', 'recall', *flags)
        assert expected['verified'] and expected['handoff'] == ticket and not expected['changed']
        for _ in range(2):
            result = await call('recall_handoff', ticket)
            assert not result.get('isError') and result['structuredContent'] == expected
        sample = await call('read_artifact', dict(id=expected['evidence'][0]['observation_id']))
        assert base64.b64decode(sample['structuredContent']['content_base64'], validate=True) == b'Label A'
        refused = await call('recall_handoff', dict(ticket, sha256='0' * 64))
        assert refused['isError'] and 'Untrusted note' not in json.dumps(refused)
        return subprocess.check_output(['codex', '--version'], cwd=project, env=env, text=True, timeout=30).strip()
    finally:
        if client.returncode is None:
            client.terminate()
            try:
                await asyncio.wait_for(client.wait(), 10)
            except TimeoutError:
                client.kill()
                await client.wait()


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
    with TemporaryDirectory(prefix='tinybrain-clients-') as folder:
        work = Path(folder).resolve()
        live, copy, restored = (work / name for name in ('live', 'backup', 'restored'))
        owner = read(binary, '--data-dir', live, 'init')['engagement_id']
        ticket = await asyncio.wait_for(capture(binary, live, owner), 180)
        manifest = read(binary, '--data-dir', live, 'backup', '--into', copy)
        assert read(binary, '--data-dir', restored, 'restore', '--from', copy) == manifest
        codex = await asyncio.wait_for(receive(binary, work, restored, ticket), 180)
    report = dict(version=VERSION, synthetic=True, binary_sha256=digest(binary), skill_sha256=digest(SKILL),
                  rehearsal_sha256=digest(Path(__file__)), python_mcp=version('mcp'), codex=codex,
                  restored_cross_client_recall=True, skill_discovered=True, invalid_receipt_rejected=True)
    if args.receipt:
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print(f'Python MCP {report["python_mcp"]} to {codex} passed on restored data.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without Python optimization to enable verification')
    asyncio.run(main())
