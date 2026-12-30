"""Run MCP acceptance checks against a real Tinybrain stdio process."""
from contextlib import contextmanager
import json
from pathlib import Path
import queue
import subprocess
import threading
import tomllib


MANIFEST = Path(__file__).resolve().parents[1] / "Cargo.toml"
VERSION = tomllib.loads(MANIFEST.read_text())["package"]["version"]


@contextmanager
def mcp_client(binary, directory, env, allow_write=False, *, expected_version=VERSION,
               kill_after_calls=False, command_prefix=()):
    command = [*command_prefix, binary, '--data-dir', directory, 'mcp']
    if allow_write:
        command.append('--allow-write')
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, encoding='utf-8', env=env) as child:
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

        def request(method, params=None, *, timeout=30):
            nonlocal sequence
            sequence += 1
            send(dict(id=sequence, method=method, params=params or {}))
            try:
                line = replies.get(timeout=timeout)
            except queue.Empty:
                raise AssertionError(f'MCP timeout during {method}') from None
            if not line:
                status = child.poll()
                # Include fatal runtime diagnostics if the process exited.
                # A running server could still have its stderr pipe open.
                detail = child.stderr.read()[-2048:] if status is not None else ''
                raise AssertionError((method, status, detail))
            reply = json.loads(line)
            assert reply['id'] == sequence, reply
            return reply

        try:
            handshake = request('initialize', {
                'protocolVersion':'2025-11-25', 'capabilities':{},
                'clientInfo':{'name':'tinybrain-local-test','version':'1'}})['result']
            assert handshake['serverInfo']['name'] == 'tinybrain'
            assert handshake['serverInfo']['version'] == expected_version, handshake['serverInfo']
            assert 'tools' in handshake['capabilities']
            send({'method':'notifications/initialized'})
            yield request
            if kill_after_calls:
                assert child.poll() is None, 'MCP exited before abrupt stop'
                child.kill()
                status = child.wait(timeout=8)
                assert status != 0, 'Expected abrupt MCP termination'
        finally:
            child.stdin.close()
            try:
                status = child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise
        # A valid final reply can precede an error while the server closes.
        # Check only after normal completion so a failed request stays visible.
        if not kill_after_calls and status:
            raise AssertionError(f'MCP exited with status {status} during shutdown')
