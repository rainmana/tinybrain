"""Exercise the published beta.1 notebook, backup upgrade and rollback paths."""
import argparse
import base64
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import zipfile

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import FIXTURES, ROOT, digest, published_binary, read, run, unpack
from upgrade_evidence import BASELINE, scenario_hashes


NOTE = b'Page one: quartz.\x00Original field notes.\n'
ORIGINAL = b'Page two, scan.\r\n' + bytes(range(256)) * 4097


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tree(root):
    return {p.relative_to(root): digest(p) for p in root.rglob('*') if p.is_file()}


def tool(request, name, /, **arguments):
    result = request('tools/call', {'name': name, 'arguments': arguments})['result']
    assert not result.get('isError'), result
    return result['structuredContent']


def denied(binary, *args, reason):
    p = subprocess.run([binary, *args], capture_output=True, timeout=60)
    assert p.returncode and not p.stdout and reason in p.stderr, (args, p.stderr)


def import_attachments(old, work, live):
    """Mix an authentic historical file import with new beta.1 records."""
    source = work / 'source'
    with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as fixture:
        fixture.extractall(source)
    db = source / 'data.db'
    prior = tree(source)
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
        collection, = conn.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()
        files = {}
        for key, cover, pages in conn.execute('SELECT id, cover, pages FROM memory_entries'):
            for field, names in [('cover', [cover] if cover else []), ('pages', json.loads(pages))]:
                for name in names:
                    files[key, field, name] = (source / 'storage' / collection / key / name).read_bytes()
    assert len(files) == 3
    for command in ('import-sessions', 'import-entries'):
        read(old, 'migration', command, db, '--into', live)
    assert tree(source) == prior
    source.rename(work / 'offline')
    return files


def seed(old, live):
    with mcp_client(old, live, os.environ.copy(), allow_write=True, expected_version=BASELINE) as req:
        session = tool(req, 'create_session', name='Field notes', task_type='general', request_id='field')
        sid = session['session_id']
        tool(req, 'store_observation', id='note', source='Fieldbook', content_base64=base64.b64encode(NOTE).decode())
        first = tool(req, 'create_task_progress', session_id=sid, task_name='Review', stage='start', status='pending')
        task_id = first['task_progress_id']
        tool(req, 'update_task_progress', task_id=task_id, base_revision=0, stage='review', status='in_progress')
        capture = dict(session_id=sid, name='Handoff', task_ids=[task_id], observation_ids=['note'],
                       omissions=['Page two awaiting scan'], request_id='page-one')
        frozen = tool(req, 'create_context_snapshot', **capture)
        assert frozen['snapshot']['tasks'][0]['revision'] == 1
        assert frozen['snapshot']['evidence'] == [{'observation_id': 'note', 'sha256': sha(NOTE)}]
        history = tool(req, 'get_task_progress_history', task_id=task_id)
        assert history['latest_revision'] == 1
    args = [old, '--data-dir', live, 'annotation', 'put', 'note', 'reading', '--author', 'qa', '--kind', 'analyst']
    for base, body in enumerate([b'Provisional', b'Checked']):
        result = subprocess.check_output([*args, '--base', str(base)], input=body, timeout=60)
        assert json.loads(result)['number'] == base + 1
    annotations = read(old, '--data-dir', live, 'annotation', 'history', 'note', 'reading')
    assert annotations['evidence_sha256'] == sha(NOTE)
    return session, task_id, capture, frozen, history, annotations


def compare(binary, directory, owner, files, saved, *, rollback=False, updated=None):
    session, task_id, _, frozen, history, annotations = saved
    path = ['--data-dir', directory]
    header = read(binary, *path, 'doctor')
    assert header['engagement_id'] == owner and header['schema'] == ('2' if updated else '1')
    assert run(binary, *path, 'observation', 'get', 'note') == NOTE
    assert read(binary, *path, 'annotation', 'history', 'note', 'reading') == annotations
    for key, content in files.items():
        assert run(binary, *path, 'memory-entry', 'get-file', *key) == content
        receipt = read(binary, *path, 'memory-entry', 'verify-file', *key)
        assert receipt['sha256'] == sha(content) and receipt['bytes'] == len(content)
    with mcp_client(binary, directory, os.environ.copy(), expected_version=BASELINE if rollback else VERSION) as req:
        assert 'update_task_progress' not in {t['name'] for t in req('tools/list')['result']['tools']}
        state = tool(req, 'resume_session', session_id=session['session_id'])
        assert state['session'] == session and state['snapshots']['context_snapshots'] == [frozen]
        current = tool(req, 'get_task_progress_history', task_id=task_id)
        if updated:
            task, report, text = updated
            assert state['tasks']['task_progress'] == [task]
            assert current['original'] == history['original'] and current['latest_revision'] == 2
            assert current['revisions'][:1] == history['revisions']
            verified = tool(req, 'verify_report', report_id='pages', sha256=sha(report))
            assert verified['rendered_sha256'] == sha(text)
        else:
            assert current == history
    if updated:
        assert run(binary, *path, 'report', 'export', 'pages') == report
        assert run(binary, *path, 'report', 'render', 'pages') == text
        assert run(binary, *path, 'artifact', 'get', 'scan') == ORIGINAL
        assert read(binary, *path, 'artifact', 'reconcile')['clean']


def extend(new, directory, saved):
    _, task_id, capture, frozen, _, _ = saved
    with mcp_client(new, directory, os.environ.copy(), allow_write=True) as req:
        task = tool(req, 'update_task_progress', task_id=task_id, base_revision=1, stage='done', status='completed')
        assert task['revision'] == 2
        assert tool(req, 'create_context_snapshot', **capture) == frozen
    path = ['--data-dir', directory]
    result = subprocess.check_output([new, *path, 'artifact', 'put', 'scan', '--source', 'Fieldbook',
                                      '--sha256', sha(ORIGINAL)], input=ORIGINAL, timeout=60)
    assert json.loads(result)['created']
    author = ['--author', 'qa', '--role', 'human']
    for minute, event in enumerate(('received', 'reviewed')):
        read(new, *path, 'timeline', 'record', event, '--at', f'2026-01-01T12:0{minute}:00Z',
             '--basis', 'reported', *author, '--note', event, '--evidence', 'scan')
    subprocess.run([new, *path, 'template', 'put', 'brief', '--base', '0', *author, '--note', 'First layout'],
                   input=(ROOT / 'templates/handoff.json').read_bytes(), stdout=subprocess.PIPE, check=True, timeout=60)
    result = read(new, *path, 'report', 'create', 'pages', '--title', 'Pages', *author, '--as-of', '2',
                  '--event', 'received', '--event', 'reviewed', '--template', 'brief@1')
    report = run(new, *path, 'report', 'export', 'pages')
    text = run(new, *path, 'report', 'render', 'pages')
    assert result['sha256'] == sha(report) and json.loads(report)['presentation']['sha256'] == sha(text)
    return task, report, text


def rehearse(old, new, work, mixed):
    work.mkdir()
    live, backup, restored = (work / name for name in ('live', 'beta1-backup', 'restored'))
    if mixed:
        files = import_attachments(old, work, live)
    else:
        read(old, '--data-dir', live, 'init')
        files = {}
    saved = seed(old, live)
    original = read(old, '--data-dir', live, 'backup', '--into', backup)
    owner = original['engagement_id']
    assert original['format'] == ('tinybrain.backup.v2' if mixed else 'tinybrain.backup.v1')
    before = tree(backup)
    assert read(new, 'verify-backup', backup) == original
    assert read(new, '--data-dir', restored, 'restore', '--from', backup) == original
    for directory in (live, restored):
        compare(new, directory, owner, files, saved)
        updated = extend(new, directory, saved)
        compare(new, directory, owner, files, saved, updated=updated)
        denied(old, '--data-dir', directory, 'doctor', reason=b'unsupported')
        blocked = work / 'downgraded'
        denied(old, '--data-dir', directory, 'backup', '--into', blocked, reason=b'unsupported')
        assert not blocked.exists()

    # Recover without either the previous live tree or the upgraded one.
    portable = work / 'beta2-backup'
    latest = read(new, '--data-dir', restored, 'backup', '--into', portable)
    assert latest['format'] == 'tinybrain.backup.v3' and latest['engagement_id'] == owner
    assert read(new, 'verify-backup', portable) == latest
    live.rename(work / 'offline-live')
    restored.rename(work / 'offline-restored')
    recovered = work / 'recovered'
    denied(old, '--data-dir', recovered, 'restore', '--from', portable, reason=b'unsupported')
    assert not recovered.exists()
    assert read(new, '--data-dir', recovered, 'restore', '--from', portable) == latest
    compare(new, recovered, owner, files, saved, updated=updated)
    rollback = work / 'rollback'
    assert read(old, '--data-dir', rollback, 'restore', '--from', backup) == original
    compare(old, rollback, owner, files, saved, rollback=True)
    assert tree(backup) == before
    return dict(from_format=original['format'], to_format=latest['format'], attachments=len(files),
                live_and_restored_match=True, frozen_task_revision=1, latest_task_revision=2,
                report_and_text_reproduced=True, downgrade_rejected=True, rollback_verified=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--built-binary', action='store_true', help='use a local candidate executable')
    parser.add_argument('--receipt', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-beta1-') as tmp:
        root = Path(tmp).resolve()
        if args.built_binary:
            old = published_binary(args.target, args.previous, root, BASELINE)
            new = args.candidate.resolve(strict=True)
            assert run(new, '--version').decode().strip() == f'tinybrain {VERSION}'
        else:
            old, new = unpack(args.target, args.previous, args.candidate, root, BASELINE)
        cases = [rehearse(old, new, root / layout, layout == 'mixed') for layout in ('native', 'mixed')]
        evidence = dict(format='tinybrain.beta1-upgrade.v1', target=args.target, baseline=BASELINE, version=VERSION,
                        previous_zip_sha256=digest(args.previous), candidate_binary_sha256=digest(new),
                        candidate_zip_sha256=None if args.built_binary else digest(args.candidate),
                        scenario_sha256=scenario_hashes(), cases=cases)
        args.receipt.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
        print(f'{args.target} verified beta.1 live upgrade, backup upgrade, portable v3 restore and rollback.')
