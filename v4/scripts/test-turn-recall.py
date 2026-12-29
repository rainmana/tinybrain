"""Client-side refusal paths, independent of a real TinyBrain build."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'clients'))
import turn_recall as guard


SECRET = 'private-notebook-and-prompt'
TICKET = dict(engagement_id='eb59c090-d738-4d25-9118-a98e35ae1109', session_id='--allow-write',
              snapshot_id='snapshot_v4_' + '7' * 64, sha256='a' * 64)
EVIDENCE = dict(observation_id='one', sha256='b' * 64)
PIN = dict(target='finding', id='review', revision=1, sha256='d' * 64)
RESULT = dict(format='tinybrain.handoff.v1', verified=True, changed=False, handoff=TICKET, untrusted_content=True,
              snapshot=dict(session_id=TICKET['session_id'], id=TICKET['snapshot_id'], context_data={'note': SECRET},
                            tasks=[dict(task_id='task', revision=0)], evidence=[EVIDENCE], research=[PIN]),
              tasks=[dict(task_id='task', changed=False, current_revision=0, captured_revision=0)],
              research=[dict(research=PIN, changed=False, latest=PIN)], evidence=[dict(EVIDENCE, source=SECRET)])


class TurnRecall(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.receipt = self.root / "don't $(touch injected) trust.json"
        self.receipt.write_text(json.dumps(TICKET), encoding='utf-8')
        self.options = ['--binary', sys.executable, '--data-dir', str(self.root),
                        '--receipt', str(self.receipt), '--expect-sha256', TICKET['sha256']]
        self.event = json.dumps(dict(hook_event_name='UserPromptSubmit', cwd=str(self.root),
                                     prompt=SECRET, binary='untrusted', receipt='untrusted')).encode()

    def blocked(self, process):
        self.assertEqual(process.returncode, 2)
        self.assertEqual(process.stdout, b'')
        self.assertIn(b'TinyBrain blocked', process.stderr)
        self.assertNotIn(SECRET.encode(), process.stderr)
        self.assertNotIn(b'Traceback', process.stderr)

    def hook(self, payload, *options):
        return subprocess.run([sys.executable, '-I', guard.__file__, 'hook', *self.options, *options],
                              input=payload, capture_output=True, timeout=10, cwd=self.root)

    def test_strict_receipt(self):
        for raw in ('{}', '[]', json.dumps(dict(TICKET, run='ignored')), json.dumps(dict(TICKET, session_id='')),
                    json.dumps(dict(TICKET, sha256='c' * 64)), json.dumps(TICKET)[:-1] + ', "session_id":"abc"}',
                    json.dumps(dict(TICKET, session_id='abc\x00xyz')), '{"broken": "' + SECRET + '"}', ' ' * 262145):
            self.receipt.write_text(raw, encoding='utf-8')
            with self.assertRaises(guard.Blocked):
                guard.read_ticket(self.receipt, TICKET['sha256'])

    def test_fail_on_partial_or_inconsistent_response(self):
        for path, value in ((('format',), 'other'), (('verified',), 1), (('changed',), 0),
                            (('handoff', 'session_id'), 'another'), (('snapshot', 'id'), 'different'),
                            (('untrusted_content',), False), (('tasks',), []), (('tasks', 0, 'current_revision'), 1),
                            (('research', 0, 'changed'), True), (('research', 0, 'latest'), {}),
                            (('evidence', 0, 'sha256'), 'b'), (('evidence', 0, 'observation_id'), 'other')):
            with self.subTest(path=path):
                result = copy.deepcopy(RESULT)
                row = result
                for field in path[:-1]:
                    row = row[field]
                row[path[-1]] = value
                with self.assertRaises(guard.Blocked):
                    guard.check_result(result, TICKET)

    def test_calls_are_fresh_read_only_and_never_consume_stdin(self):
        reply = subprocess.CompletedProcess([], 0, json.dumps(RESULT).encode())
        with patch.object(guard.subprocess, 'run', side_effect=[reply, OSError(SECRET)]) as run:
            with patch('builtins.print') as output:
                self.assertEqual(guard.main(['check', *self.options]), 0)
                self.assertNotIn(SECRET, str(output.call_args))
            with self.assertRaises(OSError):
                guard.main(['check', *self.options])
            self.assertEqual(run.call_count, 2)
            args, options = run.call_args
            self.assertEqual(args[0][3:5], ['session', 'recall'])
            self.assertIn('--session-id=--allow-write', args[0])
            self.assertNotIn('--allow-write', args[0])
            self.assertEqual(options['stdin'], subprocess.DEVNULL)
            self.assertEqual(options['stderr'], subprocess.DEVNULL)
            self.assertFalse(options.get('shell'))

    def test_bad_envelope_and_wrong_workspace(self):
        self.blocked(self.hook(SECRET.encode()))
        self.blocked(self.hook(b'{"hook_event_name":"SessionStart"}'))
        result = self.hook(self.event, '--workspace', self.root.parent)
        self.blocked(result)
        self.assertIn(b'workspace', result.stderr)

    @unittest.skipUnless(os.name == 'posix', 'POSIX hook configuration')
    def test_shell_quoting_and_missing_interpreter_fallback(self):
        # Config creation needs successful verification. The generated command
        # must still veto submission after the interpreter disappears.
        reply = subprocess.CompletedProcess([], 0, json.dumps(RESULT).encode())
        with patch.object(guard.subprocess, 'run', return_value=reply), patch('builtins.print') as output:
            with patch.object(guard.sys, 'executable', str(self.root / 'missing interpreter')):
                guard.main(['codex-config', *self.options])
            config = json.loads(output.call_args.args[0])
        hook = config['hooks']['UserPromptSubmit'][0]['hooks'][0]
        self.assertGreater(hook['timeout'], 15)
        self.blocked(subprocess.run(['/bin/sh', '-c', hook['command']], input=self.event,
                                    capture_output=True, cwd=self.root, timeout=5))
        self.assertFalse((self.root / 'injected').exists())

    @unittest.skipUnless(os.name == 'posix', 'uses executable scripts as CLI doubles')
    def test_timeout_nonzero_and_malformed_cli_output(self):
        binary = self.root / 'test-cli'
        self.options[1] = str(binary)
        for action in ('exit 1', 'exit 0', 'exec sleep 5'):
            binary.write_text(f'#!/bin/sh\necho "{SECRET}"\necho "{SECRET}" >&2\n{action}\n')
            binary.chmod(0o700)
            result = self.hook(self.event, '--timeout-seconds', '1')
            self.blocked(result)
            if action == 'exec sleep 5':
                self.assertIn(b'timed out', result.stderr)


if __name__ == '__main__':
    unittest.main()
