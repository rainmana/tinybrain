"""Check a fresh, read-only recall before each synthetic prompt and client dispatch."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import turn_scenario_hashes
from upgrade_packages import ROOT, digest, extract_binary, file_hashes, package_workspace, read


HELPER = 'clients/turn_recall.py'
PRIVATE = 'private-evidence-6342'
PROMPT = 'private-prompt-7351'
CLIENT = """import pathlib, sys
with pathlib.Path(sys.argv[1]).open('ab') as calls:
    calls.write(b'x')
sys.stdout.buffer.write(b'client:' + sys.stdin.buffer.read())
"""


def exercise(binary, helper, work):
    live, restored, other, backup = (work / name for name in ('live', 'restored', 'other', 'backup'))
    receipt, calls = work / 'trusted receipt.json', work / 'client calls'
    client = work / 'one turn.py'
    client.write_text(CLIENT, encoding='utf-8')
    read(binary, '--data-dir', live, 'init')
    read(binary, '--data-dir', other, 'init')
    sid = read(binary, '--data-dir', live, 'session', 'create', '--name', PRIVATE, '--task-type', 'general')['session_id']
    subprocess.run([binary, '--data-dir', live, 'observation', 'put', 'label', '--source', PRIVATE],
                   input=PRIVATE.encode(), capture_output=True, check=True, timeout=60)
    row, = read(binary, '--data-dir', live, 'research', 'search', '--kind', 'observation')['results']
    with mcp_client(binary, live, os.environ.copy(), allow_write=True) as writer:
        task = writer('tools/call', {'name': 'create_task_progress', 'arguments': dict(
            session_id=sid, task_name=PRIVATE, stage='reading', status='pending')})['result']
        task_id = task['structuredContent']['task_progress_id']

    def capture(name, *args):
        return read(binary, '--data-dir', live, 'context-snapshot', 'create', '--session-id', sid,
                    '--name', name, '--context-data', json.dumps({'note': PRIVATE}), *args)['handoff']

    ticket = capture('Baseline', '--observation-id', 'label', '--task-id', task_id,
                     '--research', json.dumps(row['research']))
    replacement = capture('Different capture', '--observation-id', 'label')
    notes = capture('Notes only')
    manifest = read(binary, '--data-dir', live, 'backup', '--into', backup)
    assert read(binary, '--data-dir', restored, 'restore', '--from', backup) == manifest

    def turn(mode, *, db=live, pin=ticket, executable=binary, blocked=False):
        command = [sys.executable, '-I', helper, mode, '--binary', executable, '--data-dir', db,
                   '--receipt', receipt, '--expect-sha256', pin['sha256'], '--timeout-seconds', '45']
        before = calls.read_bytes() if calls.exists() else b''
        payload = PROMPT.encode()
        if mode == 'hook':
            payload = json.dumps(dict(hook_event_name='UserPromptSubmit', session_id='client-session',
                                      prompt=PROMPT)).encode()
        elif mode == 'run':
            command.extend(['--', sys.executable, '-I', client, calls])
        result = subprocess.run(command, input=payload, capture_output=True, timeout=60)
        after = calls.read_bytes() if calls.exists() else b''
        output = result.stdout + result.stderr
        assert PRIVATE.encode() not in output and b'Traceback' not in output
        if blocked:
            assert result.returncode != 0 and result.stderr and not result.stdout, mode
            if mode == 'hook':
                assert result.returncode == 2
        else:
            assert result.returncode == 0 and not result.stderr, (mode, result.returncode)
        if mode == 'run' and not blocked:
            assert after == before + b'x' and result.stdout == b'client:' + payload
        else:
            assert after == before and PROMPT.encode() not in output
        if mode == 'hook' and not blocked:
            assert json.loads(result.stdout)['hookSpecificOutput']['additionalContext']
            assert all(value.encode() not in output for value in pin.values())
        if mode == 'check' and not blocked:
            assert json.loads(result.stdout) == dict(format='tinybrain.turn-recall.v1', verified=True,
                                                      observations=1, research=1, tasks=1)

    def save(pin):
        receipt.write_text(json.dumps(pin), encoding='utf-8')

    baseline = [file_hashes(db) for db in (live, restored, other)]
    save(ticket)
    turn('check')
    turn('hook')
    turn('run')
    turn('run', db=restored)
    turn('hook', db=other, blocked=True)
    turn('hook', executable=work / 'missing', blocked=True)
    turn('run', executable=work / 'missing', blocked=True)
    receipt.unlink()
    turn('run', blocked=True)
    save(replacement)
    turn('hook', pin=replacement)
    turn('hook', blocked=True)
    turn('run', blocked=True)
    save(notes)
    turn('hook', pin=notes, blocked=True)
    save(ticket)
    turn('hook')
    assert [file_hashes(db) for db in (live, restored, other)] == baseline

    # A valid receipt can be unchanged even though the task has moved on.
    with mcp_client(binary, live, os.environ.copy(), allow_write=True) as writer:
        updated = writer('tools/call', {'name': 'update_task_progress', 'arguments': dict(
            task_id=task_id, base_revision=0, stage='completed', status='completed')})['result']
        assert updated['structuredContent']['revision'] == 1
    before = file_hashes(live)
    turn('check', blocked=True)
    turn('hook', blocked=True)
    turn('run', blocked=True)
    assert file_hashes(live) == before and json.loads(receipt.read_bytes()) == ticket
    turn('hook', db=restored)
    # Select only a decision. Its underlying file must still verify, and a
    # subsequent revision must stop a turn even with no task in the capture.
    book = [binary, '--data-dir', live]
    actor = ['--author', 'sam', '--role', 'human']
    for key in ('original', 'replacement'):
        subprocess.run([*book, 'artifact', 'put', key, '--source', PRIVATE], input=key.encode(),
                       capture_output=True, check=True, timeout=60)
    read(*book, 'finding', 'open', 'review', '--title', 'Label', '--asset', 'Sample',
         *actor, '--confidence', 'high', '--evidence', 'original')
    finding, = read(*book, 'research', 'search', '--kind', 'finding')['results']
    decision = capture('Research only', '--research', json.dumps(finding['research']))
    save(decision)
    turn('hook', pin=decision)
    original = live / 'originals-v1' / hashlib.sha256(b'original').hexdigest()
    assert original.read_bytes() == b'original'
    original.write_bytes(b'ORIGINAL')
    turn('run', pin=decision, blocked=True)
    original.write_bytes(b'original')
    turn('run', pin=decision)
    read(*book, 'finding', 'remediate', 'review', '--base', '1', *actor, '--note', PRIVATE,
         '--evidence', 'replacement')
    turn('hook', pin=decision, blocked=True)
    turn('run', pin=decision, blocked=True)
    hashes = turn_scenario_hashes()
    return dict(format='tinybrain.turn-rehearsal.v1', version=VERSION, synthetic=True,
                binary_sha256=digest(binary), helper_sha256=digest(helper), scenario_sha256=hashes,
                rehearsal_sha256=hashes['rehearse-turn-recall.py'],
                repeated_turns_verified=True, scope_mismatch_rejected=True,
                empty_selection_rejected=True, receipt_substitution_rejected=True, unavailable_binary_rejected=True,
                drift_rejected=True, research_drift_rejected=True, corrupted_evidence_rejected=True,
                blocked_command_not_started=True, prompt_private=True,
                restored_recall_verified=True, reads_preserved_files=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if (args.binary and (args.target or args.archive)) or not (args.binary or (args.target and args.archive)):
        parser.error('provide TARGET ARCHIVE or --binary PATH')
    with package_workspace('tinybrain-turn-recall-') as work:
        if args.binary:
            binary, helper = args.binary.absolute(), ROOT / HELPER
        else:
            binary = extract_binary(args.archive, work / 'bin', args.target, VERSION)
            with zipfile.ZipFile(args.archive) as bundle:
                helper = Path(bundle.extract(HELPER, work / 'bin'))
                assert helper.read_bytes() == (ROOT / HELPER).read_bytes()
        report = exercise(binary, helper, work)
    if args.receipt:
        report.update(target=args.target, candidate_zip_sha256=digest(args.archive) if args.archive else None)
        with args.receipt.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write('\n')
    print('Passed fresh per-turn recall, blocked client dispatch, privacy and restored evidence.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without Python optimization to enable verification')
    main()
